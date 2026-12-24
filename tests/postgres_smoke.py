"""Run only against a dedicated test PostgreSQL database."""
import os, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
assert os.environ.get('DATABASE_URL','').startswith('postgresql://')
from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as c:
    assert c.get('/health').status_code==200
    assert c.post('/api/auth/login',json={'username':os.environ['ADMIN_USERNAME'],'password':os.environ['ADMIN_PASSWORD']}).status_code==200
    h={'X-CSRF-Token':c.get('/api/auth/me').json()['csrf']}
    r=c.post('/cases',json={'title':'PostgreSQL CI fixture'},headers=h)
    assert r.status_code==201,r.text
    cid=r.json()['id']
    assert c.post(f'/cases/{cid}/claims',json={'text':'Fictional case','source':'test'},headers=h).status_code==201
    assert c.post(f'/cases/{cid}/analyse',json={},headers=h).status_code==200
    assert c.get('/api/commercial/organizations').status_code==200
    oid=c.post('/api/commercial/organizations',json={'name':'CI customer','contact':'0755000000','username':'ci-customer','password':'ci-customer-password'},headers=h).json()['id']
    assert c.post(f'/api/commercial/organizations/{oid}/renew',json={'months':1,'plan':'Business','amount_minor':1000,'reference':'CI-1'},headers=h).status_code==200
    detail=c.get(f'/api/commercial/organizations/{oid}').json()
    assert detail['usage']['stored_bytes']==0 and len(detail['members'])==1
    assert c.get('/api/commercial/revenue').json()['totals'][0]['total']==1000
    assert c.get(f'/cases/{cid}/report').json()['claims'][0]['text']=='Fictional case'
    assert c.delete(f'/cases/{cid}',headers=h).status_code==204
print('PostgreSQL smoke passed')
