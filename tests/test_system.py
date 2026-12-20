"""Local SQLite API integration; external calls are mocked or disabled."""
import os,tempfile,unittest,json,io,hashlib,base64,struct,time,hmac
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
_tmp=tempfile.TemporaryDirectory()
os.environ.update(DATABASE_URL='sqlite:///'+str(Path(_tmp.name)/'integration.db'),ADMIN_USERNAME='owner',ADMIN_PASSWORD='owner-example-password',SESSION_SECRET='test-only-long-secret-01234567890123456789')
os.environ.pop('OPENAI_API_KEY',None)
from app.main import app
from app import storage as S,brain,evaluation

class Integration(unittest.TestCase):
 @classmethod
 def setUpClass(cls):
    cls.client=TestClient(app);cls.client.__enter__()
 @classmethod
 def tearDownClass(cls):cls.client.__exit__(None,None,None)
 def setUp(self):
    self.c=self.client
    self.c.cookies.clear();r=self.c.post('/api/auth/login',json={'username':'owner','password':'owner-example-password'});self.assertEqual(r.status_code,200,r.text)
    self.me=self.c.get('/api/auth/me').json();self.h={'X-CSRF-Token':self.me['csrf']}
 def post(self,path,data=None,status=200,**kw):
    r=self.c.post(path,json=data,headers=self.h,**kw);self.assertEqual(r.status_code,status,r.text);return r.json() if r.content else None
 def new_case(self):return self.post('/cases',{'title':'Fictional test'},201)['id']
 def claim(self,cid,text):return self.post('/cases/'+cid+'/claims',{'text':text,'source':'synthetic interview','speaker':'A','event_date':'2026-12-20'},201)
 def consent(self,cid,scope,granted=True):return self.post('/cases/'+cid+'/consents',{'scope':scope,'granted':granted,'statement':'Fictional test participant permission recorded.'})
 def test_auth_csrf_logout(self):
    self.assertEqual(self.c.post('/cases',json={'title':'blocked'}).status_code,403)
    self.assertEqual(self.c.post('/cases',json={'title':'blocked'},headers={**self.h,'Origin':'https://other.invalid'}).status_code,403)
    self.post('/api/auth/logout',{});self.assertEqual(self.c.get('/cases').status_code,401)
 def test_case_lifecycle_report_and_conflict(self):
    cid=self.new_case();a=self.claim(cid,'I left the office at 17:00');self.claim(cid,'I arrived home at 16:30')
    self.post(f'/cases/{cid}/claims/{a["id"]}/review',{'status':'supported','reason':'Synthetic document review'})
    report=self.c.get(f'/cases/{cid}/report').json();self.assertEqual(report['summary']['reviewed'],1);self.assertEqual(len(report['conflicts']),1)
    self.assertEqual(self.c.get(f'/cases/{cid}/report.txt').status_code,200)
    result=self.post(f'/cases/{cid}/analyse',{'focus':'all','language':'en'})
    self.assertEqual(len(result['modules']),10);self.assertEqual(result['mode'],'local');self.assertTrue(result['references'])
    hist=self.c.get(f'/cases/{cid}/analyses').json();self.assertEqual(hist[0]['result']['input_digest'],result['input_digest'])
    self.assertEqual(self.c.delete(f'/cases/{cid}',headers=self.h).status_code,204)
    self.assertEqual(self.c.get(f'/cases/{cid}').status_code,404)
 def test_case_isolation(self):
    cid=self.new_case();name='analyst-'+S.uid()[:10]
    self.post('/api/admin/users',{'username':name,'password':'independent-password','role':'analyst'},201)
    with TestClient(app) as other:
        self.assertEqual(other.post('/api/auth/login',json={'username':name,'password':'independent-password'}).status_code,200)
        h={'X-CSRF-Token':other.get('/api/auth/me').json()['csrf']}
        self.assertEqual(other.get('/cases').json(),[]);self.assertEqual(other.get('/cases/'+cid).status_code,404)
        self.assertEqual(other.post('/cases/'+cid+'/claims',json={'text':'x','source':'y'},headers=h).status_code,404)
        self.assertEqual(other.get('/api/admin/users').status_code,403)
 def test_evidence_integrity_and_review(self):
    cid=self.new_case();path=f'/cases/{cid}/evidence';data=b'Synthetic evidence content'
    r=self.c.post(path,files={'file':('test.txt',data,'text/plain')},headers=self.h);self.assertEqual(r.status_code,201,r.text);eid=r.json()['id']
    detail=self.c.get(path+'/'+eid).json();self.assertEqual(detail['content'],data.decode());self.assertEqual(detail['sha256'],hashlib.sha256(data).hexdigest())
    self.assertEqual(self.c.get(path+'/'+eid+'/download').content,data)
    self.post(path+'/'+eid+'/review',{'status':'verified','reason':'Byte integrity reviewed only'})
    with S.db() as d:
        row=d.one('SELECT raw,content FROM tia_evidence WHERE id=?',(eid,));self.assertTrue(row['raw'].startswith('enc:'));self.assertNotIn(data.decode(),row['content'])
    self.assertEqual(self.c.post(path,files={'file':('x.exe',b'x')},headers=self.h).status_code,415)
    self.assertEqual(self.c.delete(path+'/'+eid,headers=self.h).status_code,204)
 def test_media_consent(self):
    cid=self.new_case();path=f'/cases/{cid}/evidence'
    self.assertEqual(self.c.post(path,files={'file':('test.wav',b'fake')},headers=self.h).status_code,403)
    self.consent(cid,'media')
    import wave
    buf=io.BytesIO()
    with wave.open(buf,'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(8000);w.writeframes(bytes(1600))
    r=self.c.post(path,files={'file':('test.wav',buf.getvalue())},headers=self.h);self.assertEqual(r.status_code,201,r.text)
    self.assertEqual(self.c.post(path+'/'+r.json()['id']+'/transcribe',json={'language':'en'},headers=self.h).status_code,403)
    self.consent(cid,'media',False);self.assertFalse(self.c.get('/cases/'+cid+'/consents').json()['media'])
 def test_external_consent_and_offline_provider(self):
    cid=self.new_case()
    self.assertEqual(self.c.post(f'/cases/{cid}/analyse',json={'external':True},headers=self.h).status_code,403)
    self.consent(cid,'external_ai');r=self.post(f'/cases/{cid}/analyse',{'external':True});self.assertEqual(r['mode'],'offline')
    self.consent(cid,'external_ai',False);self.assertEqual(self.c.post(f'/cases/{cid}/analyse',json={'external':True},headers=self.h).status_code,403)
 def test_interview(self):
    cid=self.new_case();i=self.post(f'/cases/{cid}/interviews',{'title':'Interview'},201)['id']
    t=self.post(f'/cases/{cid}/interviews/{i}/turns',{'question':'What happened?','answer':'I was at work','speaker':'A'})
    r=self.c.get(f'/cases/{cid}/interviews/{i}').json();self.assertEqual(r['turns'][0]['claim_id'],t['claim_id']);self.assertEqual(self.c.get(f'/cases/{cid}/report').json()['summary']['claim_count'],1)
 def test_chat_and_retrieval(self):
    cid=self.new_case();i=self.post('/api/chats',{'case_id':cid,'title':'Research'},201)['id'];r=self.post(f'/api/chats/{i}/messages',{'text':'How does evidence integrity work?','language':'en'})
    self.assertTrue(r['references']);self.assertIn('Local knowledge retrieval',r['text']);self.assertEqual(len(self.c.get('/api/chats/'+i).json()['messages']),2)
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
    r=self.post('/api/admin/evaluate',{});self.assertEqual(r['passed'],r['total']);self.assertTrue(self.c.get('/api/admin/audit').json())
 def test_provider_validation(self):
    class Resp:
        def __init__(self,p):self.p=p
        def __enter__(self):return io.StringIO(json.dumps({'choices':[{'message':{'content':json.dumps(self.p)}}]}))
        def __exit__(self,*args):pass
    valid={'observations':[{'text':'Statement recorded.','refs':['A']}],'alternative_explanations':[],'questions':[]}
    with patch.dict(os.environ,{'OPENAI_API_KEY':'fake'}),patch('urllib.request.urlopen',return_value=Resp(valid)):
        self.assertEqual(brain.provider({}, {'A'})['mode'],'provider')
    invalid={'observations':[{'text':'Statement recorded.','refs':['fake']}],'alternative_explanations':[],'questions':[]}
    with patch.dict(os.environ,{'OPENAI_API_KEY':'fake'}),patch('urllib.request.urlopen',return_value=Resp(invalid)):
        self.assertEqual(brain.provider({}, {'A'})['mode'],'unavailable')
 def test_viewer_share_and_revoke(self):
    cid=self.new_case();name='viewer-'+S.uid()[:8]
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
    self.assertEqual(r.status_code,200,r.text);self.assertEqual(r.json()['status'],'pending')
    versions=self.c.get('/api/knowledge/'+i+'/versions').json();self.assertTrue(len(versions)>=2)
    self.post('/api/knowledge/'+i+'/restore/'+versions[0]['id'],{})
    self.assertEqual(self.c.get('/api/knowledge/'+i).json()['content'],data['content'])
 def test_draft_claim_extraction_and_stale_report(self):
    cid=self.new_case();path='/cases/'+cid+'/evidence'
    r=self.c.post(path,files={'file':('note.txt',b'This is one reported statement. Another sentence is available.')},headers=self.h)
    self.assertEqual(r.status_code,201,r.text)
    drafts=self.c.get(path+'/'+r.json()['id']+'/drafts').json();self.assertEqual(len(drafts),2)
    self.post('/cases/'+cid+'/analyse',{})
    self.assertFalse(self.c.get('/cases/'+cid+'/report').json()['latest_analysis']['stale'])
    self.claim(cid,'New evidence statement')
    self.assertTrue(self.c.get('/cases/'+cid+'/report').json()['latest_analysis']['stale'])
 def test_user_mfa(self):
    name='mfa-'+S.uid()[:10];self.post('/api/admin/users',{'username':name,'password':'mfa-password-long','role':'analyst'},201)
    with TestClient(app) as c:
        c.post('/api/auth/login',json={'username':name,'password':'mfa-password-long'});h={'X-CSRF-Token':c.get('/api/auth/me').json()['csrf']}
        secret=c.post('/api/auth/mfa/start',headers=h,json={}).json()['secret'];key=base64.b32decode(secret+'='*((8-len(secret)%8)%8))
        hh=hmac.new(key,struct.pack('>Q',int(time.time()//30)),hashlib.sha1).digest();o=hh[-1]&15;code=str((struct.unpack('>I',hh[o:o+4])[0]&0x7fffffff)%1000000).zfill(6)
        self.assertEqual(c.post('/api/auth/mfa/confirm',headers=h,json={'code':code}).status_code,200);c.post('/api/auth/logout',headers=h);c.cookies.clear()
        self.assertEqual(c.post('/api/auth/login',json={'username':name,'password':'mfa-password-long'}).status_code,401)
        self.assertEqual(c.post('/api/auth/login',json={'username':name,'password':'mfa-password-long','otp':code}).status_code,200)

if __name__=='__main__':unittest.main()
