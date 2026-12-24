"""Recordings to a confirmed conversation. Voices are stand-ins; no model or network is used."""
import io, os, tempfile, unittest, urllib.error, wave
from pathlib import Path
from unittest.mock import patch
import numpy as np
from fastapi.testclient import TestClient
_tmp=tempfile.TemporaryDirectory()
os.environ.setdefault('DATABASE_URL','sqlite:///'+str(Path(_tmp.name)/'transcripts.db'))
os.environ.setdefault('ADMIN_USERNAME','owner')
os.environ.setdefault('ADMIN_PASSWORD','owner-example-password')
os.environ.setdefault('SESSION_SECRET','test-only-long-secret-01234567890123456789')
from app import speakers, speech, storage as S, transcripts
from app.main import app

JUMA,ASHA=np.eye(8,dtype='float32')[0],np.eye(8,dtype='float32')[1]
def sound(seconds=1,seed=0):
    out=io.BytesIO()
    with wave.open(out,'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(np.random.default_rng(seed).integers(-900,900,int(16000*seconds),dtype='<i2').tobytes())
    return out.getvalue()
def spans(*rows):
    return lambda path:[{'start':a,'end':b,'voice':v} for a,b,v in rows]
class Matching(unittest.TestCase):
 def test_samples_decide_and_weak_matches_are_flagged(self):
    between=(JUMA+ASHA)/np.sqrt(2)
    items=[{'clip':'c','start':0,'end':2,'voice':JUMA},{'clip':'c','start':2.2,'end':2.5,'voice':None},{'clip':'c','start':3,'end':6,'voice':ASHA},{'clip':'c','start':6.4,'end':8,'voice':between}]
    speakers.assign(items,{'j':JUMA,'a':ASHA})
    self.assertEqual([x['key'] for x in items[:3]],['p:j','p:j','p:a'])
    self.assertEqual([x['sure'] for x in items],[True,False,True,False])
 def test_without_samples_voices_are_grouped(self):
    rng=np.random.default_rng(1)
    near=lambda v:(lambda x:x/np.linalg.norm(x))(v+rng.normal(0,.05,8).astype('float32'))
    items=[{'clip':'c','start':i*3,'end':i*3+2,'voice':near(JUMA if i%2 else ASHA)} for i in range(8)]
    for count in (2,None):
        speakers.assign(items,{},count)
        self.assertEqual([x['key'] for x in items],['v:1','v:2']*4)
        self.assertFalse(any(x['sure'] for x in items))
 def test_turns_join_one_voice_but_not_across_clips(self):
    row=lambda clip,a,b,k:{'clip':clip,'start':a,'end':b,'key':k,'sure':True}
    t=speakers.turns([row(1,0,1,'p:j'),row(1,1.5,2,'p:j'),row(1,2.4,3,'p:a'),row(2,3.1,4,'p:a')])
    self.assertEqual([(x['clip'],x['start'],x['end']) for x in t],[(1,0,2),(1,2.4,3),(2,3.1,4)])
class Provider(unittest.TestCase):
 def test_request_and_failures(self):
    class Reply(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self,*a): pass
    with patch.dict(os.environ,{'OPENAI_API_KEY':'k','OPENAI_TRANSCRIPTION_MODEL':'whisper-1'}),patch('time.sleep'):
        with patch('urllib.request.urlopen',return_value=Reply(b'{"text":" Habari "}')) as sent:
            self.assertEqual(speech.transcribe(b'x',context='Lengo',terms=['Asha <b>','Asha <b>']),'Habari')
        body=sent.call_args.args[0].data.decode()
        for part in ('gpt-transcribe','name="languages[]"\r\n\r\nsw','name="keywords[]"\r\n\r\nAsha b\r\n','name="prompt"'):
            self.assertIn(part,body)
        self.assertNotIn('whisper',body)
        self.assertNotIn('name="language"',body)
        error=lambda code:urllib.error.HTTPError('u',code,'secret detail',{},io.BytesIO())
        with patch('urllib.request.urlopen',side_effect=[error(500),Reply(b'{"text":"Sawa"}')]):
            self.assertEqual(speech.transcribe(b'x'),'Sawa')
        with patch('urllib.request.urlopen',side_effect=error(401)) as sent,self.assertRaises(speech.SpeechError) as e:
            speech.transcribe(b'x')
        self.assertEqual(sent.call_count,1)
        self.assertNotIn('secret',str(e.exception))
class Conversation(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
    cls.c=TestClient(app)
    cls.c.__enter__()
    r=cls.c.post('/api/auth/login',json={'username':'owner','password':'owner-example-password'})
    cls.h={'X-CSRF-Token':r.json()['csrf_token']}
 @classmethod
 def tearDownClass(cls):
    cls.c.__exit__(None,None,None)
 def call(self,method,path,data=None,status=200,**kw):
    r=self.c.request(method,path,json=data,headers=self.h,**kw)
    self.assertEqual(r.status_code,status,r.text)
    return r.json()
 def consent(self,scope,granted=True):
    self.call('POST',f'/cases/{self.cid}/consents',{'scope':scope,'granted':granted,'statement':'Fictional permission recorded'})
 def settle(self):
    transcripts._jobs.join()
    return self.call('GET',self.base+'/transcript')
 def setUp(self):
    r=self.call('POST','/api/interviews/quick',{'title':'Mahojiano','objective':'Pesa za duka','interviewee':'Asha','interviewers':['Juma']},201)
    self.cid,self.base=r['case_id'],f"/cases/{r['case_id']}/interviews/{r['id']}"
    self.id=r['id']
    self.consent('media')
    p=self.call('GET',self.base)['participants']
    self.juma,self.asha=p[0]['id'],p[1]['id']
    self.assertEqual([(x['name'],x['role'],x['introduced']) for x in p],[('Juma','interviewer',False),('Asha','interviewee',False)])
    self.ready=patch('app.speakers.ready',return_value=True)
    self.ready.start()
    self.addCleanup(self.ready.stop)
 def introduce(self,who,vector):
    with patch('app.speakers.sample',return_value=vector):
        r=self.c.post(f'{self.base}/participants/{who}/voice',files={'file':('i.wav',sound(seed=int(vector.argmax())+5))},headers=self.h)
    self.assertEqual(r.status_code,200,r.text)
 def record(self,at,seed,status=202,data=None):
    clip=f'sound-{self.id[:12]}-{seed}'
    r=self.c.post(f'{self.base}/sound/{clip}?at_seconds={at}',files={'file':('c.wav',data or sound(12,seed))},headers=self.h)
    self.assertEqual(r.status_code,status,r.text)
    return clip
 def test_participant_limits(self):
    self.call('POST',self.base+'/participants',{'name':'Neema','role':'interviewee'},409)
    for n in ('Neema','Baraka'):
        self.call('POST',self.base+'/participants',{'name':n},201)
    self.call('POST',self.base+'/participants',{'name':'Zawadi'},409)
    with S.db() as d:
        self.assertTrue(all(r['name'].startswith('enc:') for r in d.all('SELECT name FROM participants')))
 def test_conversation_to_statements(self):
    self.introduce(self.juma,JUMA)
    self.introduce(self.asha,ASHA)
    said=iter(['Ulikuwa wapi?','Niliondoka ofisini saa kumi na moja jioni.','Ulifika saa ngapi?','Nilifika nyumbani saa kumi jioni.'])
    self.consent('external_ai')
    with patch('app.speakers.pieces',spans((0,1,JUMA),(1.5,4,ASHA))),patch.dict(os.environ,{'OPENAI_API_KEY':'k'}),patch('app.transcripts.ThreadPoolExecutor',lambda n:__import__('concurrent.futures').futures.ThreadPoolExecutor(1)),patch('app.speech.transcribe',side_effect=lambda *a,**k:next(said)) as sent:
        self.record(0,1)
        self.record(60,2)
        t=self.settle()
    self.assertEqual((t['state'],t['unwritten'],sent.call_count),('ready',0,4),t)
    self.assertEqual([c['state'] for c in t['clips']],['done','done'])
    self.assertEqual([u['participant_id'] for u in t['utterances']],[self.juma,self.asha]*2)
    self.assertEqual([u['clip_at'] for u in t['utterances']],[0,0,60,60])
    self.assertEqual(sent.call_args.kwargs['terms'],['Juma','Asha'])
    t=self.call('POST',self.base+'/transcript/confirm')
    self.assertEqual(t['state'],'confirmed')
    self.record(120,3,409)
    report=self.call('GET',f'/cases/{self.cid}/report')
    self.assertEqual([(c['speaker'],c['text'][:9]) for c in report['claims']],[('Asha','Niliondok'),('Asha','Nilifika ')])
    self.assertEqual(report['conflicts'][0]['type'],'timeline_candidate')
    self.assertEqual(self.call('GET',self.base)['turns'][0]['question'],'Ulikuwa wapi?')
    # Neither the sound nor the voice measurements are left on the server.
    with S.db() as d:
        self.assertEqual(d.one('SELECT COUNT(*) AS n FROM tia_evidence WHERE case_id=?',(self.cid,))['n'],0)
        self.assertEqual({r['voiceprint'] for r in d.all('SELECT voiceprint FROM participants WHERE interview_id=?',(self.id,))},{''})
        self.assertEqual({r['voice'] for r in d.all('SELECT voice FROM spoken WHERE interview_id=?',(self.id,))},{''})
    # A confirmed conversation is fixed until reopened, and reopening protects reviewed statements.
    first=t['utterances'][1]['id']
    self.call('PATCH',f'{self.base}/transcript/{first}',{'text':'x'},409)
    self.call('POST',f"/cases/{self.cid}/claims/{report['claims'][0]['id']}/review",{'status':'supported','reason':'Checked record'})
    self.call('POST',self.base+'/transcript/reopen',status=409)
    self.call('POST',f"/cases/{self.cid}/claims/{report['claims'][0]['id']}/review",{'status':'unverified','reason':'Checked again'})
    self.assertEqual(self.call('POST',self.base+'/transcript/reopen')['state'],'ready')
    self.assertEqual(self.call('GET',f'/cases/{self.cid}/report')['claims'],[])
    self.assertTrue(all(p['introduced'] and not p['measured'] for p in self.call('GET',self.base)['participants']))
 def test_no_external_consent_sends_nothing_and_corrections_apply_to_a_voice(self):
    with patch('app.speakers.pieces',spans((0,2,JUMA),(2.5,5,ASHA),(6,8,JUMA))),patch.dict(os.environ,{'OPENAI_API_KEY':'k'}),patch('app.speech.transcribe') as sent:
        self.record(0,3)
        t=self.settle()
    sent.assert_not_called()
    self.assertEqual([u['participant_id'] for u in t['utterances']],[None]*3)
    a,b,_=t['utterances']
    self.call('PATCH',f"{self.base}/transcript/{a['id']}",{'text':'Unaitwa nani?'})
    self.call('POST',self.base+'/transcript/confirm',status=422)
    t=self.call('PATCH',f"{self.base}/transcript/{a['id']}",{'participant_id':self.juma,'whole_voice':True})
    self.assertEqual([u['participant_id'] for u in t['utterances']],[self.juma,None,self.juma])
    # Voices keep their names in the next piece, even when they speak in another order.
    with patch('app.speakers.pieces',spans((0,2,ASHA),(2.5,5,JUMA))):
        self.record(60,4)
        t=self.settle()
    self.assertEqual([u['voice_key'] for u in t['utterances']],['v:1','v:2','v:1','v:2','v:1'])
    self.assertEqual([u['participant_id'] for u in t['utterances']][3:],[None,self.juma])
    self.call('PATCH',f"{self.base}/transcript/{b['id']}",{'participant_id':self.asha,'whole_voice':True})
    self.call('PATCH',f"{self.base}/transcript/{b['id']}",{'text':'Naitwa Asha.'})
    self.assertEqual(self.call('POST',self.base+'/transcript/confirm')['state'],'confirmed')
 def test_provider_outage_keeps_work_and_sending_again_fills_gaps(self):
    self.introduce(self.asha,ASHA)
    self.consent('external_ai')
    with patch.dict(os.environ,{'OPENAI_API_KEY':'k'}):
        with patch('app.speakers.pieces',spans((0,2,ASHA),(5,7,ASHA))),patch('app.speech.transcribe',side_effect=speech.SpeechError('down')):
            self.record(0,4)
            t=self.settle()
        self.assertEqual((t['state'],t['clips'][0]['state'],t['unwritten']),('ready','failed',2))
        with patch('app.speakers.pieces') as cut,patch('app.speech.transcribe',return_value='Sawa'):
            self.record(0,4)
            t=self.settle()
            cut.assert_not_called()
    self.assertEqual(([u['text'] for u in t['utterances']],t['clips'][0]['state']),(['Sawa','Sawa'],'done'))
    t=self.call('POST',self.base+'/transcript',{'again':True})
    self.assertEqual((t['utterances'],t['clips'][0]['state']),([],'needed'))
 def test_restart_asks_the_device_again(self):
    with patch('app.transcripts.enqueue'):
        clip=self.record(0,5)
    self.assertEqual(self.call('GET',self.base+'/transcript')['state'],'working')
    transcripts.recover()
    t=self.call('GET',self.base+'/transcript')
    self.assertEqual((t['state'],t['clips'][0]['id'],t['clips'][0]['state']),('ready',clip,'needed'))
 def test_unreadable_sound(self):
    self.record(0,6,data=b'not a recording')
    t=self.settle()
    self.assertEqual(t['clips'][0]['state'],'failed')
 def test_interview_files_are_refused_and_fingerprints_are_fixed(self):
    r=self.c.post(f'/cases/{self.cid}/evidence?interview_id={self.id}',files={'file':('c.wav',sound())},headers=self.h)
    self.assertEqual(r.status_code,409)
    item={'name':'Mahojiano.webm','mime':'video/webm','size':1000,'seconds':12.5,'sha256':'a'*64}
    path=self.base+'/device-recordings/recording-00000001'+self.id[:8]
    self.assertEqual(self.call('PUT',path,item)[0]['recorded_by'],'owner')
    self.call('PUT',path,item)
    self.call('PUT',path,{**item,'sha256':'b'*64},409)
    self.assertEqual(self.call('GET',self.base+'/studio-report')['device_recordings'][0]['sha256'],'a'*64)
    self.assertEqual(self.c.get(self.base+'/studio-report.docx').status_code,200)
if __name__=='__main__':
    unittest.main()
