"""Local SQLite API integration; external calls are mocked or disabled."""
import os, tempfile, unittest, json, io, hashlib, base64, struct, time, hmac
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
_tmp=tempfile.TemporaryDirectory()
os.environ.update(DATABASE_URL='sqlite:///'+str(Path(_tmp.name)/'integration.db'),ADMIN_USERNAME='owner',ADMIN_PASSWORD='owner-example-password',SESSION_SECRET='test-only-long-secret-01234567890123456789')
os.environ.pop('OPENAI_API_KEY',None)
from app.main import app
from app import storage as S, brain

class Integration(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
    cls.client=TestClient(app)
    cls.client.__enter__()
 @classmethod
 def tearDownClass(cls):
     cls.client.__exit__(None,None,None)
 def setUp(self):
    self.c=self.client
    self.c.cookies.clear()
    r=self.c.post('/api/auth/login',json={'username':'owner','password':'owner-example-password'})
    self.assertEqual(r.status_code,200,r.text)
    self.me=self.c.get('/api/auth/me').json()
    self.h={'X-CSRF-Token':self.me['csrf']}
 def post(self,path,data=None,status=200,**kw):
    r=self.c.post(path,json=data,headers=self.h,**kw)
    self.assertEqual(r.status_code,status,r.text)
    return r.json() if r.content else None
 def accept(self,c):
    me=c.get('/api/auth/me').json()
    h={'X-CSRF-Token':me['csrf']}
    if me['terms_required']:
        self.assertEqual(c.get('/cases').status_code,403)
        self.assertEqual(c.post('/api/auth/terms',json={'version':'old'},headers=h).status_code,409)
        self.assertEqual(c.post('/api/auth/terms',json={'version':me['terms_version']},headers=h).status_code,200)
    return h
 def new_case(self):
     return self.post('/cases',{'title':'Fictional test'},201)['id']
 def claim(self,cid,text):
     return self.post('/cases/'+cid+'/claims',{'text':text,'source':'synthetic interview','speaker':'A','event_date':'2026-12-20'},201)
 def consent(self,cid,scope,granted=True):
     return self.post('/cases/'+cid+'/consents',{'scope':scope,'granted':granted,'statement':'Fictional test participant permission recorded.'})
 def test_auth_csrf_logout(self):
    self.assertEqual(self.c.post('/cases',json={'title':'blocked'}).status_code,403)
    self.assertEqual(self.c.post('/cases',json={'title':'blocked'},headers={**self.h,'Origin':'https://other.invalid'}).status_code,403)
    self.post('/api/auth/logout',{})
    self.assertEqual(self.c.get('/cases').status_code,401)
 def test_quick_interview(self):
    data={'title':'Quick recording fixture','objective':'Verify a date','context':'Fictional context','mode':'video'}
    before=len(self.c.get('/cases').json())
    self.assertEqual(self.c.post('/api/interviews/quick',json=data).status_code,403)
    self.post('/api/interviews/quick',{**data,'objective':''},422)
    self.assertEqual(len(self.c.get('/cases').json()),before)
    r=self.post('/api/interviews/quick',data,201)
    cid=r['case_id']
    self.assertEqual(len(self.c.get('/cases').json()),before+1)
    detail=self.c.get(f'/cases/{cid}/interviews/{r["id"]}').json()
    self.assertEqual(detail['mode'],'video')
    self.assertEqual(detail['objective'],data['objective'])
    permission=self.c.get(f'/cases/{cid}/consents').json()
    self.assertFalse(permission['media'])
    self.assertFalse(permission['external_ai'])
    existing=self.post('/api/interviews/quick',{**data,'case_id':cid,'mode':'audio'},201)
    self.assertEqual(existing['case_id'],cid)
    self.assertEqual(len(self.c.get('/cases').json()),before+1)
    self.post('/api/interviews/quick',{**data,'case_id':'not-owned'},404)
    self.assertEqual(self.c.patch('/cases/'+cid,json={'title':'Closed','state':'closed'},headers=self.h).status_code,200)
    self.post('/api/interviews/quick',{**data,'case_id':cid},409)
 def test_studio_timeline_and_report(self):
    cid=self.new_case()
    inv=self.post('/cases/'+cid+'/interviews',{'title':'Fictional studio','mode':'video'},201)
    base='/cases/'+cid+'/interviews/'+inv['id']
    event={'id':'event-demo-00000001','kind':'mark','at_seconds':2.5,'text':'Example marker'}
    self.post(base+'/studio-events',event,403)
    self.consent(cid,'media')
    self.post(base+'/studio-events',event)
    self.post(base+'/studio-events',event)
    self.post(base+'/studio-events',{'id':'event-demo-00000002','kind':'draft','at_seconds':3,'text':'Draft text'},403)
    self.consent(cid,'external_ai')
    self.post(base+'/studio-events',{'id':'event-demo-00000002','kind':'draft','at_seconds':3,'text':'Draft text'})
    self.post(base+'/studio-events',{'id':'event-demo-00000003','kind':'signal_sample','at_seconds':4,'measurements':{'dbfs':-25,'face_movement':3.1,'body_movement':2.0,'blinks_per_minute':18}})
    self.post(base+'/studio-events',{'id':'event-demo-00000004','kind':'signal_sample','at_seconds':4,'measurements':{'lie_probability':80}},422)
    self.post(base+'/draft-questions',{'text':'I do not remember','language':'en'})
    r=self.c.get(base+'/studio-report').json()
    self.assertEqual(len(r['events']),3)
    self.assertEqual(r['turns'],[])
    self.assertEqual(r['counts']['supported'],0)
    self.assertEqual(self.c.get(base+'/studio-report.docx').status_code,200)
    with S.db() as d:
        self.assertTrue(d.one('SELECT payload FROM studio_events WHERE id=?',(event['id'],))['payload'].startswith('enc:'))
    self.assertEqual(self.c.get('/cases/'+cid+'/interviews/not-found/studio-report').status_code,404)
 def test_face_tracker_files(self):
    import gzip, tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as folder, patch('app.main.FACE_FILES',Path(folder)):
        path='/assets/face/0.4.1633559619/'
        self.assertEqual(self.c.get(path+'face_mesh.js').status_code,404)
        (Path(folder)/'face_mesh.js.gz').write_bytes(gzip.compress(b'let ready'))
        r=self.c.get(path+'face_mesh.js')
        self.assertEqual((r.status_code,r.text),(200,'let ready'))
        self.assertIn('immutable',r.headers['cache-control'])
        self.assertNotIn("'unsafe-eval'",r.headers['content-security-policy'])
        self.assertEqual(self.c.get(path+'secret.js').status_code,404)
 def test_release_discovery(self):
    from app.mobile_updates import select_releases
    repo='example/hugo'
    def release(v,apk=True,ios=False,pre=False):
        tag='v'+v
        assets=[]
        if apk:
            assets.append({'name':'Hugo-Lie-Detector.apk','state':'uploaded','size':1,'browser_download_url':f'https://github.com/{repo}/releases/download/{tag}/Hugo-Lie-Detector.apk'})
        if ios:
            assets.append({'name':'ios-approved.txt','state':'uploaded','size':1})
        return {'tag_name':tag,'draft':False,'prerelease':pre,'assets':assets}
    releases=[release('3.9.0',ios=True),release('3.10.0'),release('9.0.0',pre=True),release('4.0.0',apk=False)]
    result=select_releases(repo,releases,'https://testflight.apple.com/join/demo')
    self.assertEqual(result['android']['version'],'3.10.0')
    self.assertEqual(result['ios']['version'],'3.9.0')
    self.assertIsNone(select_releases(repo,releases,'https://bad.example/')['ios'])
    releases[1]['assets'][0]['browser_download_url']='https://malicious.example/a.apk'
    self.assertEqual(select_releases(repo,releases)['android']['version'],'3.9.0')
    with patch.dict(os.environ,{'HLD_GITHUB_REPO':'invalid-repo'}):
        self.assertEqual(self.c.get('/api/mobile/releases').json()['status'],'not_configured')
    from app import mobile_updates as M
    with patch.dict(os.environ,{'HLD_GITHUB_REPO':'','RAILWAY_GIT_REPO_OWNER':'','RAILWAY_GIT_REPO_NAME':''}), patch.object(M.urllib.request,'urlopen') as fetch:
        M._cache.clear()
        fetch.return_value.__enter__.return_value.read.return_value=b'[]'
        self.assertEqual(M.latest()['status'],'ok')
        self.assertIn('/repos/hugotechdev/Hugo-Lie-detector/releases',fetch.call_args.args[0].full_url)
        M._cache.clear()

 def test_case_lifecycle_report_and_conflict(self):
    cid=self.new_case()
    a=self.claim(cid,'I left the office at 17:00')
    self.claim(cid,'I arrived home at 16:30')
    self.post(f'/cases/{cid}/claims/{a["id"]}/review',{'status':'supported','reason':'Synthetic document review'})
    report=self.c.get(f'/cases/{cid}/report').json()
    self.assertEqual(report['summary']['reviewed'],1)
    self.assertEqual(len(report['conflicts']),1)
    self.assertEqual(self.c.get(f'/cases/{cid}/report.txt').status_code,200)
    result=self.post(f'/cases/{cid}/analyse',{'focus':'all','language':'en'})
    self.assertEqual(len(result['modules']),10)
    self.assertEqual(result['mode'],'local')
    self.assertTrue(result['references'])
    hist=self.c.get(f'/cases/{cid}/analyses').json()
    self.assertEqual(hist[0]['result']['input_digest'],result['input_digest'])
    self.assertEqual(self.c.delete(f'/cases/{cid}',headers=self.h).status_code,204)
    self.assertEqual(self.c.get(f'/cases/{cid}').status_code,404)
 def test_case_isolation(self):
    cid=self.new_case()
    name='analyst-'+S.uid()[:10]
    self.post('/api/admin/users',{'username':name,'password':'independent-password','role':'analyst'},201)
    with TestClient(app) as other:
        self.assertEqual(other.post('/api/auth/login',json={'username':name,'password':'independent-password'}).status_code,200)
        h={'X-CSRF-Token':other.get('/api/auth/me').json()['csrf']}
        self.assertEqual(other.get('/cases').json(),[])
        self.assertEqual(other.get('/cases/'+cid).status_code,404)
        self.assertEqual(other.post('/cases/'+cid+'/claims',json={'text':'x','source':'y'},headers=h).status_code,404)
        self.assertEqual(other.get('/api/admin/users').status_code,403)
 def test_evidence_integrity_and_review(self):
    cid=self.new_case()
    path=f'/cases/{cid}/evidence'
    data=b'Synthetic evidence content'
    r=self.c.post(path,files={'file':('test.txt',data,'text/plain')},headers=self.h)
    self.assertEqual(r.status_code,201,r.text)
    eid=r.json()['id']
    detail=self.c.get(path+'/'+eid).json()
    self.assertEqual(detail['content'],data.decode())
    self.assertEqual(detail['sha256'],hashlib.sha256(data).hexdigest())
    self.assertEqual(self.c.get(path+'/'+eid+'/download').content,data)
    self.post(path+'/'+eid+'/review',{'status':'verified','reason':'Byte integrity reviewed only'})
    with S.db() as d:
        row=d.one('SELECT raw,content FROM tia_evidence WHERE id=?',(eid,))
        self.assertTrue(row['raw'].startswith('enc:'))
        self.assertNotIn(data.decode(),row['content'])
    self.assertEqual(self.c.post(path,files={'file':('x.exe',b'x')},headers=self.h).status_code,415)
    self.assertEqual(self.c.delete(path+'/'+eid,headers=self.h).status_code,204)
 def test_media_consent(self):
    cid=self.new_case()
    path=f'/cases/{cid}/evidence'
    self.assertEqual(self.c.post(path,files={'file':('test.wav',b'fake')},headers=self.h).status_code,403)
    self.consent(cid,'media')
    import wave
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes(1600))
    r=self.c.post(path,files={'file':('test.wav',buf.getvalue())},headers=self.h)
    self.assertEqual(r.status_code,201,r.text)
    self.assertEqual(self.c.post(path+'/'+r.json()['id']+'/transcribe',json={'language':'en'},headers=self.h).status_code,403)
    self.consent(cid,'media',False)
    self.assertFalse(self.c.get('/cases/'+cid+'/consents').json()['media'])
 def test_external_consent_and_offline_provider(self):
    cid=self.new_case()
    self.assertEqual(self.c.post(f'/cases/{cid}/analyse',json={'external':True},headers=self.h).status_code,403)
    self.consent(cid,'external_ai')
    r=self.post(f'/cases/{cid}/analyse',{'external':True})
    self.assertEqual(r['mode'],'offline')
    self.consent(cid,'external_ai',False)
    self.assertEqual(self.c.post(f'/cases/{cid}/analyse',json={'external':True},headers=self.h).status_code,403)
 def test_interview(self):
    cid=self.new_case()
    i=self.post(f'/cases/{cid}/interviews',{'title':'Interview'},201)['id']
    t=self.post(f'/cases/{cid}/interviews/{i}/turns',{'question':'What happened?','answer':'I was at work','speaker':'A'})
    r=self.c.get(f'/cases/{cid}/interviews/{i}').json()
    self.assertEqual(r['turns'][0]['claim_id'],t['claim_id'])
    self.assertEqual(self.c.get(f'/cases/{cid}/report').json()['summary']['claim_count'],1)
 def test_v3_interview_briefing_and_suggestions(self):
    cid=self.new_case()
    root=f'/cases/{cid}/interviews'
    iid=self.post(root,{'title':'Test session','objective':'Clarify delivery time','context':'Synthetic delivery log','mode':'video'},201)['id']
    path=root+'/'+iid
    self.assertEqual(self.c.get(path).json()['objective'],'Clarify delivery time')
    before=self.c.get(path+'/suggestions?language=en').json()
    self.assertEqual(before['mode'],'local_rules')
    t=self.post(path+'/turns',{'question':'When was it delivered?','answer':'I am not sure','speaker':'A'})
    after=self.c.get(path+'/suggestions?language=en').json()
    self.assertEqual(after['latest_turn_id'],t['id'])
    self.assertTrue(any(q['kind']=='clarify' for q in after['suggestions']))
    other=self.new_case()
    self.assertEqual(self.c.get(f'/cases/{other}/interviews/{iid}/suggestions').status_code,404)
 def test_v3_local_acoustic_analysis(self):
    import shutil,wave,math
    if not shutil.which('ffmpeg'):
        self.skipTest('FFmpeg unavailable')
    cid=self.new_case()
    self.consent(cid,'media')
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b''.join(struct.pack('<h',int(10000*math.sin(2*math.pi*200*n/8000))) for n in range(8000)))
    uploaded=self.c.post(f'/cases/{cid}/evidence',files={'file':('test.wav',buf.getvalue())},headers=self.h)
    self.assertEqual(uploaded.status_code,201,uploaded.text)
    uri=f'/cases/{cid}/evidence/{uploaded.json()["id"]}/acoustics'
    result=self.post(uri,{})
    self.assertAlmostEqual(result['periodic_hz_median'],200,delta=12)
    self.assertEqual(result['decoded_seconds'],1)
    self.assertEqual(result['clipped_percent'],0)
    self.consent(cid,'media',False)
    self.assertEqual(self.c.post(uri,json={},headers=self.h).status_code,403)
 def test_v31_recording_link_video_and_observations(self):
    import subprocess,shutil
    if not shutil.which('ffmpeg'):
        self.skipTest('FFmpeg unavailable')
    cid=self.new_case()
    other=self.new_case()
    i=self.post(f'/cases/{cid}/interviews',{'title':'Synthetic visual session','objective':'Check source'},201)['id']
    self.consent(cid,'media')
    self.consent(other,'media')
    with tempfile.TemporaryDirectory() as t:
        f=Path(t)/'video.mp4'
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','color=c=blue:s=160x120:r=10','-t','2','-c:v','mpeg4',str(f)],check=True)
        data=f.read_bytes()
    fail=self.c.post(f'/cases/{other}/evidence?interview_id={i}',files={'file':('video.mp4',data)},headers=self.h)
    self.assertEqual(fail.status_code,404)
    upload=self.c.post(f'/cases/{cid}/evidence?interview_id={i}&recording_role=baseline',files={'file':('video.mp4',data)},headers=self.h)
    self.assertEqual(upload.status_code,201,upload.text)
    eid=upload.json()['id']
    root=f'/cases/{cid}/evidence/{eid}'
    result=self.post(root+'/vision',{})
    self.assertGreaterEqual(result['sampled_frames'],3)
    self.assertTrue(all(a['frame_change_percent']==0 for a in result['frames'][1:]))
    self.assertEqual(self.c.get(root+'/observations').json()[0]['kind'],'video')
    self.assertEqual(self.c.get(root+'/play').content,data)
    self.assertEqual(self.c.get(f'/cases/{cid}/interviews/{i}').json()['recordings'][0]['recording_role'],'baseline')
    self.assertEqual(self.c.get(f'/cases/{cid}/timeline').json()['sources'][0]['id'],eid)
    self.consent(cid,'media',False)
    self.assertEqual(self.c.get(root+'/play').status_code,403)
    self.assertEqual(self.c.get(root+'/observations').status_code,403)
    self.assertEqual(self.c.post(root+'/vision',headers=self.h,json={}).status_code,403)
 def test_provider_transcription_and_ai_questions(self):
    import wave
    cid=self.new_case()
    self.consent(cid,'media')
    self.consent(cid,'external_ai')
    iid=self.post(f'/cases/{cid}/interviews',{'title':'Synthetic interview','objective':'Check time'},201)['id']
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes(1600))
    r=self.c.post(f'/cases/{cid}/evidence?interview_id={iid}',files={'file':('test.wav',buf.getvalue())},headers=self.h)
    self.assertEqual(r.status_code,201,r.text)
    eid=r.json()['id']
    with patch('app.speech.transcribe',return_value='Synthetic response') as sent:
        self.assertEqual(self.post(f'/cases/{cid}/evidence/{eid}/transcribe',{'language':'en'})['transcript'],'Synthetic response')
        self.assertEqual(sent.call_args.args[2],'audio/mpeg')
    with patch('app.brain.provider',return_value={'mode':'provider','suggestions':{'questions':[{'text':'What do you remember?','refs':[]}]}}):
        r=self.post(f'/cases/{cid}/interviews/{iid}/ai-questions',{'language':'en'})
        self.assertEqual(r['suggestions'][0]['question'],'What do you remember?')
    self.consent(cid,'external_ai',False)
    self.assertEqual(self.c.post(f'/cases/{cid}/evidence/{eid}/transcribe',json={'language':'en'},headers=self.h).status_code,403)
    self.assertEqual(self.c.post(f'/cases/{cid}/interviews/{iid}/ai-questions',json={'language':'en'},headers=self.h).status_code,403)
 def test_v32_live_transcription_relay(self):
    import asyncio
    from contextlib import asynccontextmanager
    from starlette.websockets import WebSocketDisconnect
    cid=self.new_case()
    self.consent(cid,'media')
    self.consent(cid,'external_ai')
    iid=self.post(f'/cases/{cid}/interviews',{'title':'Live test','objective':'Verify synthetic stream'},201)['id']
    path=f'/cases/{cid}/interviews/{iid}/live-transcription'
    forwarded=[]
    class FakeProvider:
        def __init__(self):
            self.events=asyncio.Queue()
            self.events.put_nowait(json.dumps({'type':'session.created'}))
            self.n=0
        async def send(self,raw):
            event=json.loads(raw)
            forwarded.append(event)
            if event['type']=='session.update':
                await self.events.put(json.dumps({'type':'session.updated'}))
            if event['type']=='input_audio_buffer.commit':
                self.n+=1
                iid='mock-'+str(self.n)
                for response in [{'type':'conversation.item.input_audio_transcription.delta','item_id':iid,'delta':'Synthetic'}, {'type':'input_audio_buffer.committed','item_id':iid},{'type':'conversation.item.input_audio_transcription.completed','item_id':iid,'transcript':'Synthetic only'}]:
                    await self.events.put(json.dumps(response))
        async def recv(self):
            return await self.events.get()
    @asynccontextmanager
    async def fake(key,safety_id):
        self.assertEqual(key,'test-key')
        yield FakeProvider()
    with patch.dict(os.environ,{'OPENAI_API_KEY':'test-key'}),patch('app.live_transcription.connect_provider',fake):
        with self.c.websocket_connect(path,headers={'origin':'http://testserver'}) as ws:
            ws.send_json({'type':'start','csrf':self.me['csrf'],'language':'both'})
            self.assertEqual(ws.receive_json()['type'],'ready')
            ws.send_bytes(bytes(4800))
            ws.send_json({'type':'commit'})
            seen=[]
            while 'completed' not in seen:
                message=ws.receive_json()
                seen.append(message['type'])
            self.assertIn('delta',seen)
            self.assertIn('committed',seen)
            ws.send_json({'type':'stop'})
            self.assertEqual(ws.receive_json()['type'],'finishing')
            self.assertEqual(ws.receive_json()['type'],'finished')
        self.assertEqual(forwarded[0]['session']['audio']['input']['transcription']['languages'],['sw','en'])
        self.assertEqual(forwarded[1]['type'],'input_audio_buffer.append')
        self.assertEqual(len(base64.b64decode(forwarded[1]['audio'])),4800)
        self.assertEqual(len(self.c.get(f'/cases/{cid}/interviews/{iid}').json()['turns']),0)
        # Active relay checks consent again even when the client sends nothing.
        with self.c.websocket_connect(path,headers={'origin':'http://testserver'}) as ws:
            ws.send_json({'type':'start','csrf':self.me['csrf'],'language':'en'})
            self.assertEqual(ws.receive_json()['type'],'ready')
            self.consent(cid,'external_ai',False)
            self.assertEqual(ws.receive_json()['type'],'error')
        self.consent(cid,'external_ai',True)
        with self.assertRaises(WebSocketDisconnect):
            with self.c.websocket_connect(path,headers={'origin':'https://untrusted.invalid'}):
                pass
        self.consent(cid,'external_ai',False)
        with self.c.websocket_connect(path,headers={'origin':'http://testserver'}) as ws:
            ws.send_json({'type':'start','csrf':self.me['csrf'],'language':'sw'})
            self.assertEqual(ws.receive_json()['type'],'error')
    # Cross-case access and bad anti-CSRF token reject before connecting upstream.
    self.consent(cid,'external_ai',True)
    other=self.new_case()
    with patch.dict(os.environ,{'OPENAI_API_KEY':'test-key'}),patch('app.live_transcription.connect_provider',fake):
        for url,token in [(f'/cases/{other}/interviews/{iid}/live-transcription',self.me['csrf']),(path,'invalid')]:
            with self.c.websocket_connect(url,headers={'origin':'http://testserver'}) as ws:
                ws.send_json({'type':'start','csrf':token,'language':'en'})
                self.assertEqual(ws.receive_json()['type'],'error')
 def test_chat_and_retrieval(self):
    cid=self.new_case()
    i=self.post('/api/chats',{'case_id':cid,'title':'Research'},201)['id']
    r=self.post(f'/api/chats/{i}/messages',{'text':'How does evidence integrity work?','language':'en'})
    self.assertTrue(r['references'])
    self.assertIn('Local knowledge retrieval',r['text'])
    self.assertEqual(len(self.c.get('/api/chats/'+i).json()['messages']),2)
    self.assertEqual(self.c.delete('/api/chats/'+i,headers=self.h).status_code,204)
 def test_knowledge_approval(self):
    word='uniquealpineknowledge'+S.uid()[:6]
    i=self.post('/api/knowledge',{'title':'Original test','domain':'Forensic','reference':'Synthetic source','license':'test material','content':word+' is a synthetic keyword for retrieval validation.'},201)['id']
    self.assertFalse(any(x['source_id']==i for x in self.c.get('/api/knowledge/search/query',params={'q':word}).json()))
    self.post('/api/knowledge/'+i+'/status',{'status':'approved'})
    self.assertTrue(any(x['source_id']==i for x in self.c.get('/api/knowledge/search/query',params={'q':word}).json()))
    self.post('/api/knowledge/'+i+'/status',{'status':'retired'})
    self.assertFalse(any(x['source_id']==i for x in self.c.get('/api/knowledge/search/query',params={'q':word}).json()))
 def test_evaluation(self):
    r=self.post('/api/admin/evaluate',{})
    self.assertEqual(r['passed'],r['total'])
    self.assertTrue(self.c.get('/api/admin/audit').json())
 def test_provider_validation(self):
    class Resp:
        def __init__(self,p):
            self.p=p
        def __enter__(self):
            return io.StringIO(json.dumps({'choices':[{'message':{'content':json.dumps(self.p)}}]}))
        def __exit__(self,*args):
            pass
    valid={'observations':[{'text':'Statement recorded.','refs':['A']}],'alternative_explanations':[],'questions':[]}
    with patch.dict(os.environ,{'OPENAI_API_KEY':'fake'}),patch('urllib.request.urlopen',return_value=Resp(valid)):
        self.assertEqual(brain.provider({}, {'A'})['mode'],'provider')
    invalid={'observations':[{'text':'Statement recorded.','refs':['fake']}],'alternative_explanations':[],'questions':[]}
    with patch.dict(os.environ,{'OPENAI_API_KEY':'fake'}),patch('urllib.request.urlopen',return_value=Resp(invalid)):
        self.assertEqual(brain.provider({}, {'A'})['mode'],'unavailable')
 def test_viewer_share_and_revoke(self):
    cid=self.new_case()
    name='viewer-'+S.uid()[:8]
    v=self.post('/api/admin/users',{'username':name,'password':'viewer-password-long','role':'viewer'},201)
    self.post('/cases/'+cid+'/access',{'username':name})
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'username':name,'password':'viewer-password-long'})
        h={'X-CSRF-Token':c.get('/api/auth/me').json()['csrf']}
        self.assertEqual(c.get('/cases/'+cid).status_code,200)
        self.assertEqual(c.post('/cases/'+cid+'/claims',json={'text':'x','source':'y'},headers=h).status_code,403)
        self.assertEqual(self.c.delete('/cases/'+cid+'/access/'+v['id'],headers=self.h).status_code,204)
        self.assertEqual(c.get('/cases/'+cid).status_code,404)
 def test_source_versions_and_restore(self):
    data={'title':'Versioned source','domain':'Cognitive','reference':'Synthetic test','license':'test','content':'Original source about test and logical evaluation.'}
    i=self.post('/api/knowledge',data,201)['id']
    self.post('/api/knowledge/'+i+'/status',{'status':'approved'})
    r=self.c.put('/api/knowledge/'+i,json={**data,'content':'Revised source about a changed synthetic concept.'},headers=self.h)
    self.assertEqual(r.status_code,200,r.text)
    self.assertEqual(r.json()['status'],'pending')
    versions=self.c.get('/api/knowledge/'+i+'/versions').json()
    self.assertTrue(len(versions)>=2)
    self.post('/api/knowledge/'+i+'/restore/'+versions[0]['id'],{})
    self.assertEqual(self.c.get('/api/knowledge/'+i).json()['content'],data['content'])
 def test_draft_claim_extraction_and_stale_report(self):
    cid=self.new_case()
    path='/cases/'+cid+'/evidence'
    r=self.c.post(path,files={'file':('note.txt',b'This is one reported statement. Another sentence is available.')},headers=self.h)
    self.assertEqual(r.status_code,201,r.text)
    drafts=self.c.get(path+'/'+r.json()['id']+'/drafts').json()
    self.assertEqual(len(drafts),2)
    self.post('/cases/'+cid+'/analyse',{})
    self.assertFalse(self.c.get('/cases/'+cid+'/report').json()['latest_analysis']['stale'])
    self.claim(cid,'New evidence statement')
    self.assertTrue(self.c.get('/cases/'+cid+'/report').json()['latest_analysis']['stale'])
 def test_user_mfa(self):
    name='mfa-'+S.uid()[:10]
    self.post('/api/admin/users',{'username':name,'password':'mfa-password-long','role':'analyst'},201)
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'username':name,'password':'mfa-password-long'})
        h={'X-CSRF-Token':c.get('/api/auth/me').json()['csrf']}
        secret=c.post('/api/auth/mfa/start',headers=h,json={}).json()['secret']
        key=base64.b32decode(secret+'='*((8-len(secret)%8)%8))
        hh=hmac.new(key,struct.pack('>Q',int(time.time()//30)),hashlib.sha1).digest()
        o=hh[-1]&15
        code=str((struct.unpack('>I',hh[o:o+4])[0]&0x7fffffff)%1000000).zfill(6)
        self.assertEqual(c.post('/api/auth/mfa/confirm',headers=h,json={'code':code}).status_code,200)
        c.post('/api/auth/logout',headers=h)
        c.cookies.clear()
        self.assertEqual(c.post('/api/auth/login',json={'username':name,'password':'mfa-password-long'}).status_code,401)
        self.assertEqual(c.post('/api/auth/login',json={'username':name,'password':'mfa-password-long','otp':code}).status_code,200)

 def test_enterprise_tenants_units_registration_and_payments(self):
    prefix='ent'+S.uid()[:8]
    pw='enterprise-test-secret'
    def org(suffix):
        name=prefix+suffix
        payload={'name':name,'kind':'company','contact':'fictional@example.invalid','username':name,'password':pw}
        oid=self.post('/api/commercial/organizations',payload,201)['id']
        pending=TestClient(app)
        self.assertEqual(pending.post('/api/auth/login',json={'username':name,'password':pw}).status_code,401)
        self.post_status(oid,'active')
        return oid,name
    def login(name):
        c=TestClient(app)
        self.assertEqual(c.post('/api/auth/login',json={'username':name,'password':pw}).status_code,200)
        return c,self.accept(c)
    def post(c,h,path,data,status=201):
        r=c.post(path,json=data,headers=h)
        self.assertEqual(r.status_code,status,r.text)
        return r.json()
    a,an=org('a')
    b,bn=org('b')
    ca,ha=login(an)
    cb,hb=login(bn)
    branch=post(ca,ha,'/api/workspace/branches',{'name':'Dar'})['id']
    other_branch=post(ca,ha,'/api/workspace/branches',{'name':'Tanga'})['id']
    dept=post(ca,ha,'/api/workspace/departments',{'name':'Operations','branch_id':branch})['id']
    foreign=post(cb,hb,'/api/workspace/branches',{'name':'Foreign'})['id']
    post(ca,ha,'/api/workspace/departments',{'name':'Cross tenant','branch_id':foreign},404)
    def member(suffix,role,branch_id=None,department_id=None):
        name=prefix+suffix
        i=post(ca,ha,'/api/workspace/members',{'username':name,'password':pw,'org_role':role,'branch_id':branch_id,'department_id':department_id})['id']
        c,h=login(name)
        return i,c,h
    manager,cm,hm=member('manager','branch_manager',branch)
    analyst,cu,hu=member('analyst','investigator',branch,dept)
    reviewer,cv,hv=member('reviewer','reviewer',branch,dept)
    post(cm,hm,'/api/workspace/members',{'username':prefix+'escalate','password':pw,'org_role':'org_admin'},403)
    post(cu,hu,'/cases',{'title':'forged','branch_id':other_branch},403)
    text='Long fictional case note. '*1000
    caseid=post(cu,hu,'/cases',{'title':'Case A','description':text,'objective':'Check records','priority':'high'})['id']
    second=post(ca,ha,'/cases',{'title':'Other branch','branch_id':other_branch})['id']
    self.assertEqual(cu.get('/cases/'+caseid).json()['description'],text.strip())
    self.assertEqual(cm.get('/cases/'+caseid).status_code,200)
    self.assertEqual(cm.get('/cases/'+second).status_code,404)
    self.assertEqual(ca.get('/cases/'+caseid).status_code,200)
    self.assertEqual(cb.get('/cases/'+caseid).status_code,404)
    self.assertEqual(self.c.get('/cases/'+caseid).status_code,404)
    self.assertEqual(cb.get('/cases/'+caseid+'/report').status_code,404)
    item=cu.post('/cases/'+caseid+'/evidence',headers=hu,files={'file':('private.txt',b'fictional private case evidence')})
    self.assertEqual(item.status_code,201,item.text)
    eid=item.json()['id']
    self.assertEqual(cb.get(f'/cases/{caseid}/evidence/{eid}/download').status_code,404)
    self.assertEqual(self.c.get(f'/cases/{caseid}/evidence/{eid}').status_code,404)
    self.assertEqual(ca.get(f'/cases/{caseid}/evidence/{eid}').status_code,200)
    self.assertEqual(cv.get('/cases/'+caseid).status_code,404)
    post(cu,hu,'/cases/'+caseid+'/access',{'username':prefix+'reviewer'},200)
    self.assertEqual(cv.get('/cases/'+caseid).status_code,200)
    post(cv,hv,'/cases/'+caseid+'/claims',{'text':'bad','source':'test'},403)
    made=post(cu,hu,'/cases/'+caseid+'/claims',{'text':'Fictional statement','source':'test'})['id']
    self.assertEqual(post(cv,hv,f'/cases/{caseid}/claims/{made}/review',{'status':'supported','reason':'Checked record'},200)['review_status'],'supported')
    post(cv,hv,f'/cases/{caseid}/evidence/{eid}/review',{'status':'verified','reason':'Checked file'},200)
    post(ca,ha,'/cases/'+caseid+'/assign',{'user_id':analyst},200)
    self.assertEqual(ca.get('/api/admin/users').status_code,403)
    self.assertEqual(cb.get('/api/commercial/organizations').status_code,403)
    self.assertEqual(ca.get('/api/commercial/organizations/'+b+'/members').status_code,403)
    self.assertEqual(cm.post('/api/workspace/members/'+analyst+'/reset',headers=hm,json={'password':'new-test-password-long'}).status_code,200)
    self.assertEqual(cu.get('/cases').status_code,401)
    self.assertEqual(cu.post('/api/auth/login',json={'username':prefix+'analyst','password':'new-test-password-long'}).status_code,200)
    amount={'amount_minor':50000,'currency':'TZS','reference':'fictional-1','paid_on':'2026-12-21'}
    self.post('/api/commercial/organizations/'+a+'/payments',amount,201)
    self.post('/api/commercial/organizations/'+a+'/payments',amount,409)
    self.assertEqual(len(self.c.get('/api/commercial/organizations/'+a+'/payments').json()),1)
    self.post_status(a,'suspended')
    self.assertEqual(cu.get('/cases').status_code,401)
    self.assertEqual(cb.get('/cases').status_code,200)
    for c in (ca,cb,cm,cu,cv):
        c.close()
 def post_status(self,oid,status):
    r=self.c.patch('/api/commercial/organizations/'+oid,json={'status':status,'plan':'Business'},headers=self.h)
    self.assertEqual(r.status_code,200,r.text)
 def test_enterprise_document_upload_and_background(self):
    from openpyxl import Workbook
    cid=self.post('/cases',{'title':'Fictional background','description':'Long text '*2100,'objective':'Check invoice'},201)['id']
    self.assertEqual(len(self.c.get('/cases/'+cid).json()['description']),20999)
    w=Workbook()
    w.active.append(['Synthetic item',123])
    buf=io.BytesIO()
    w.save(buf)
    r=self.c.post('/cases/'+cid+'/evidence',headers=self.h,files={'file':('records.xlsx',buf.getvalue(),'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')})
    self.assertEqual(r.status_code,201,r.text)
    eid=r.json()['id']
    self.assertIn('Synthetic item',self.c.get('/cases/'+cid+'/evidence/'+eid).json()['content'])
    result=self.post('/cases/'+cid+'/analyse',{})
    self.assertIn('background-'+cid,result['references'])
    self.assertFalse(self.c.get('/cases/'+cid+'/report').json()['latest_analysis']['stale'])
    with S.db() as d:
        self.assertTrue(d.one('SELECT description FROM cases WHERE id=?',(cid,))['description'].startswith('enc:'))
    self.assertEqual(self.c.patch('/cases/'+cid,json={'title':'Updated','description':'Different background'},headers=self.h).status_code,200)
    self.assertTrue(self.c.get('/cases/'+cid+'/report').json()['latest_analysis']['stale'])
 def test_access_request_approval_and_expiry(self):
    name='public'+S.uid()[:10]
    pw='test-signup-password'
    ask={'name':'Fictional individual','kind':'individual','contact':'fake@example.invalid','purpose':'Fictional professional interviews','terms':True}
    with TestClient(app) as c:
        self.assertEqual(c.post('/api/register',json={}).status_code,404)
        self.assertEqual(c.post('/api/access-requests',json={**ask,'terms':False}).status_code,422)
        self.assertEqual(c.post('/api/access-requests',json={**ask,'kind':'company'}).status_code,422)
        self.assertEqual(c.post('/api/access-requests',json=ask).status_code,201)
        self.assertEqual(c.get('/api/commercial/requests').status_code,401)
        row=self.c.get('/api/commercial/requests').json()[0]
        self.assertEqual(row['contact'],ask['contact'])
        with S.db() as d:
            self.assertTrue(d.one('SELECT contact FROM demo_requests WHERE id=?',(row['id'],))['contact'].startswith('enc:'))
        oid=self.post('/api/commercial/organizations',{'name':ask['name'],'kind':'individual','contact':ask['contact'],'username':name,'password':pw},201)['id']
        self.assertEqual(self.c.patch('/api/commercial/requests/'+row['id'],json={'status':'approved'},headers=self.h).status_code,200)
        self.assertEqual(c.post('/api/auth/login',json={'username':name,'password':pw}).status_code,401)
        self.post_status(oid,'active')
        self.assertEqual(c.post('/api/auth/login',json={'username':name,'password':pw}).status_code,200)
        h=self.accept(c)
        self.assertEqual(c.get('/api/workspace').json()['organization']['id'],oid)
        self.assertEqual(c.post('/api/workspace/members',json={'username':name+'x','password':pw,'org_role':'analyst'},headers=h).status_code,403)
        # Platform staff can recover the customer's administrator; the customer can see that it happened.
        owner=self.c.get(f'/api/commercial/organizations/{oid}/members').json()[0]['id']
        self.post(f'/api/commercial/organizations/{oid}/members/{owner}/reset',{'password':'recovered-password'})
        self.assertEqual(c.get('/cases').status_code,401)
        self.assertEqual(c.post('/api/auth/login',json={'username':name,'password':'recovered-password'}).status_code,200)
        self.assertIn('password_reset_by_platform',[x['action'] for x in c.get('/api/workspace/audit').json()])
        r=self.c.patch('/api/commercial/organizations/'+oid,json={'status':'active','plan':'Personal','expires_on':'2000-01-01'},headers=self.h)
        self.assertEqual(r.status_code,200,r.text)
        self.assertEqual(c.get('/cases').status_code,401)
 def test_platform_manages_customers(self):
    import datetime
    name='cust'+S.uid()[:8]
    pw='customer-test-password'
    oid=self.post('/api/commercial/organizations',{'name':name,'kind':'company','contact':'0755000000','username':name,'password':pw},201)['id']
    root='/api/commercial/organizations/'+oid
    first=self.post(root+'/renew',{'months':1,'plan':'Business','amount_minor':150000,'reference':'TX-1'})['expires_on']
    second=self.post(root+'/renew',{'months':12,'plan':'Enterprise'})['expires_on']
    self.assertGreater(first,datetime.date.today().isoformat())
    self.assertEqual(int(second[:4]),int(first[:4])+1)
    self.post(root+'/renew',{'months':1,'plan':'Business','amount_minor':5,'reference':'TX-1'},409)
    self.post(root+'/renew',{'months':1,'plan':'Business','amount_minor':5},422)
    # Month ends clamp, and a lapsed subscription restarts from today.
    with S.db() as d:
        d.run('UPDATE organizations SET expires_on=? WHERE id=?',('2099-01-31',oid))
    self.assertEqual(self.post(root+'/renew',{'months':1,'plan':'Business'})['expires_on'],'2099-02-28')
    with S.db() as d:
        d.run('UPDATE organizations SET expires_on=? WHERE id=?',('2020-01-01',oid))
    self.assertEqual(self.post(root+'/renew',{'months':1,'plan':'Business'})['expires_on'],first)
    self.assertTrue(any(x['currency']=='TZS' and x['this_month']>=150000 for x in self.c.get('/api/commercial/revenue').json()['totals']))
    member=self.post(root+'/members',{'username':name+'.b','password':pw,'org_role':'investigator'},201)['id']
    self.post(root+'/members',{'username':name+'.c','password':pw,'org_role':'branch_manager'},422)
    detail=self.c.get(root).json()
    owner=next(m['id'] for m in detail['members'] if m['org_role']=='org_admin')
    self.assertEqual(detail['payments'][0]['reference'],'TX-1')
    self.post(root+f'/members/{owner}/toggle',{},409)
    patch_role=lambda i,role:self.c.patch(root+'/members/'+i,json={'org_role':role},headers=self.h).status_code
    self.assertEqual(patch_role(owner,'viewer'),409)
    self.assertEqual(patch_role(member,'org_admin'),200)
    self.assertEqual(patch_role(owner,'viewer'),200)
    with TestClient(app) as c:
        self.assertEqual(c.post('/api/auth/login',json={'username':name+'.b','password':pw}).status_code,200)
        h=self.accept(c)
        for path in ('','/members'):
            self.assertEqual(c.get(root+path).status_code,403)
        self.assertEqual(c.get('/api/commercial/revenue').status_code,403)
        self.assertEqual(c.post(root+'/renew',json={'months':36,'plan':'Enterprise'},headers=h).status_code,403)
        cid=c.post('/cases',json={'title':'Private title'},headers=h).json()['id']
        self.assertNotIn('Private title',self.c.get(root).text)
        self.assertEqual(self.c.get('/cases/'+cid).status_code,404)
        self.post(root+f'/members/{member}/reset',{'password':'another-long-password'})
        self.assertEqual(c.get('/cases').status_code,401)
        other=self.post('/api/commercial/organizations',{'name':name+'2','kind':'company','contact':'0755000000','username':name+'2','password':pw},201)['id']
        self.post(f'/api/commercial/organizations/{other}/members/{member}/reset',{'password':'another-long-password'},404)
 def test_own_password_and_rate_limits(self):
    name='pw-'+S.uid()[:10]
    self.post('/api/admin/users',{'username':name,'password':'first-password-long','role':'analyst'},201)
    with TestClient(app) as c, patch.dict(os.environ,{'HLD_TRUST_PROXY':'1'}):
        login=lambda pw,ip:c.post('/api/auth/login',json={'username':name,'password':pw},headers={'X-Real-IP':ip}).status_code
        self.assertEqual(login('first-password-long','203.0.113.1'),200)
        h={'X-CSRF-Token':c.get('/api/auth/me').json()['csrf']}
        change=lambda old:c.post('/api/auth/password',json={'current_password':old,'password':'second-password-long'},headers=h).status_code
        self.assertEqual(change('wrong'),422)
        self.assertEqual(change('first-password-long'),200)
        for _ in range(8):
            self.assertEqual(login('guess','203.0.113.2'),401)
        self.assertEqual(login('guess','203.0.113.2'),429)
        self.assertEqual(login('second-password-long','203.0.113.3'),200)
 def test_statements_sealed_and_legacy_upgraded(self):
    cid=self.new_case()
    i=self.post(f'/cases/{cid}/interviews',{'title':'Sealed','objective':'Secret objective'},201)['id']
    self.post(f'/cases/{cid}/interviews/{i}/turns',{'question':'Private question?','answer':'Private answer','speaker':'Asha'})
    with S.db() as d:
        d.run('INSERT INTO claims(id,case_id,text,source,review_status,created_at) VALUES(?,?,?,?,?,?)',('legacy-'+cid,cid,'Old plain statement','Old note','unverified',S.now()))
        S.seal_existing(d)
        for t,cols in {'claims':('text','source'),'turns':('question','answer')}.items():
            for row in d.all(f'SELECT * FROM {t}'):
                self.assertTrue(all(row[k].startswith('enc:') for k in cols))
    texts=[x['text'] for x in self.c.get(f'/cases/{cid}/report').json()['claims']]
    self.assertEqual(sorted(texts),['Old plain statement','Private answer'])
    self.assertEqual(self.c.get(f'/cases/{cid}/interviews').json()[0]['objective'],'Secret objective')
 def test_closed_case_is_read_only(self):
    cid=self.new_case()
    a=self.claim(cid,'Recorded before closing')
    self.consent(cid,'media')
    self.assertEqual(self.c.patch('/cases/'+cid,json={'title':'Done','state':'closed'},headers=self.h).status_code,200)
    self.post(f'/cases/{cid}/claims',{'text':'late','source':'x'},409)
    self.post(f'/cases/{cid}/claims/{a["id"]}/review',{'status':'supported','reason':'late review'},409)
    self.assertEqual(self.c.post(f'/cases/{cid}/evidence',files={'file':('a.txt',b'late')},headers=self.h).status_code,409)
    self.assertEqual(self.c.patch('/cases/'+cid,json={'title':'Renamed','state':'closed'},headers=self.h).status_code,409)
    self.consent(cid,'media',False)
    self.assertEqual(self.c.get(f'/cases/{cid}/report').status_code,200)
    self.assertEqual(self.c.patch('/cases/'+cid,json={'title':'Again','state':'open'},headers=self.h).status_code,200)
    self.claim(cid,'After reopening')
 def test_playback_ranges_retry_and_download_links(self):
    import wave
    cid=self.new_case()
    self.consent(cid,'media')
    i=self.post(f'/cases/{cid}/interviews',{'title':'Clip'},201)['id']
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(bytes(1600))
    data=buf.getvalue()
    send=lambda:self.c.post(f'/cases/{cid}/evidence?interview_id={i}',files={'file':('a.wav',data)},headers=self.h).json()['id']
    eid=send()
    self.assertEqual(send(),eid)
    play=lambda r:self.c.get(f'/cases/{cid}/evidence/{eid}/play',headers={'Range':r})
    self.assertEqual((play('bytes=0-1').status_code,play('bytes=0-1').content),(206,data[:2]))
    self.assertEqual(play('bytes=-5').content,data[-5:])
    self.assertEqual(play('bytes=10-').headers['content-range'],f'bytes 10-{len(data)-1}/{len(data)}')
    self.assertEqual(play(f'bytes={len(data)}-').status_code,416)
    link=self.post('/api/downloads',{'kind':'evidence','case_id':cid,'item_id':eid},201)['path']
    self.post('/api/downloads',{'kind':'evidence','case_id':'other','item_id':eid},404)
    with TestClient(app) as phone:
        self.assertEqual(phone.get(link).content,data)
        self.assertEqual(phone.get(link).status_code,404)
        for kind in ('case_report','interview_report','interview_data'):
            r=phone.get(self.post('/api/downloads',{'kind':kind,'case_id':cid,'item_id':i},201)['path'])
            self.assertEqual(r.status_code,200)
            self.assertIn('attachment',r.headers['content-disposition'])
 def test_conflict_rules_context(self):
    c=lambda i,t,s='A',d='2026-12-01':{'id':i,'text':t,'speaker':s,'event_date':d}
    found=lambda a,b:len(brain.candidates([a,b])[1])
    self.assertEqual(found(c('1','Niliondoka ofisini 17:00'),c('2','Nilifika nyumbani 16:30')),1)
    self.assertEqual(found(c('1','I left the office at 17:00'),c('2','I arrived home at 16:30','B')),0)
    self.assertEqual(found(c('1','I left the office at 17:00'),c('2','I arrived home at 16:30','A','2026-12-02')),0)
    self.assertEqual(found(c('1','I was there'),c('2',"I wasn't there")),1)
 def test_public_home_login_download_routes(self):
    from app import mobile_updates
    with TestClient(app) as c:
        front=c.get('/')
        self.assertEqual(front.status_code,200)
        self.assertNotIn('Every answer.',front.text)
        self.assertNotIn('loginVisualSub',front.text)
        self.assertIn('id="loginDownload"',front.text)
        self.assertIn('id="loginForm"',front.text)
        self.assertIn('href="/about"',front.text)
        self.assertIn('href="/about#download"',front.text)
        self.assertIn('id="androidDownload"',c.get('/about').text)
        self.assertIn('id="iosDownload"',c.get('/about').text)
        self.assertNotIn('Take your workspace with you.',c.get('/about').text)
        self.assertIn('/login?demo=1',c.get('/about').text)
        self.assertNotIn('id="loginForm"',c.get('/about').text)
        self.assertIn('id="loginForm"',c.get('/login').text)
        self.assertEqual(c.get('/assets/public.css').status_code,200)
        self.assertEqual(c.get('/assets/public.js').status_code,200)
        self.assertEqual(c.get('/assets/../storage.py').status_code,404)
        with patch.object(mobile_updates,'latest',return_value={'status':'ok','android':None,'ios':None}):
            self.assertEqual(c.get('/download/android').status_code,404)
            self.assertEqual(c.get('/get-app',follow_redirects=False).headers['location'],'/about#download')
        stable={'status':'ok','android':{'version':'4.1.0','url':'https://github.com/example/hugo/releases/download/v4.1.0/Hugo-Lie-Detector.apk'},'ios':{'version':'4.1.0','url':'https://apps.apple.com/app/id123'}}
        with patch.object(mobile_updates,'latest',return_value=stable):
            self.assertEqual(c.get('/get-app',follow_redirects=False).headers['location'],'/download/android')
            for platform in ('android','ios'):
                r=c.get('/download/'+platform,follow_redirects=False)
                self.assertEqual(r.status_code,303)
                self.assertEqual(r.headers['location'],stable[platform]['url'])
        with patch.object(mobile_updates,'latest',return_value={'status':'unavailable','android':None,'ios':None}):
            self.assertEqual(c.get('/download/ios').status_code,404)
if __name__=='__main__':
    unittest.main()
