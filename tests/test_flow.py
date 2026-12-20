import os
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

_temp = tempfile.TemporaryDirectory()
os.environ['DATABASE_URL'] = 'sqlite:///'+str(Path(_temp.name)/'test.sqlite3')
os.environ['ADMIN_USERNAME'] = 'owner'
os.environ['ADMIN_PASSWORD'] = 'strong-testing-password'
os.environ['SESSION_SECRET'] = 'local_integration_test_secret_1234567890'
from app.main import app

class Flows(unittest.TestCase):
    def test_smoke(self):
        with TestClient(app) as c:
            self.assertEqual(c.get('/health').status_code,200)
            self.assertEqual(c.get('/').status_code,200)  # redirect followed to login
            self.assertEqual(c.get('/cases').status_code,401)
            self.assertEqual(c.post('/api/auth/login',json={'username':'owner','password':'wrong'}).status_code,401)
            self.assertEqual(c.post('/api/auth/login',json={'username':'owner','password':'strong-testing-password'}).status_code,200)
            csrf=c.get('/api/auth/me').json()['csrf_token'];h={'x-csrf-token':csrf}
            self.assertEqual(c.post('/cases',json={'title':'Demo'}).status_code,403)
            r=c.post('/cases',json={'title':'Demo'},headers=h)
            self.assertEqual(r.status_code,201,r.text)
            cid=r.json()['id']
            self.assertEqual(len(c.get('/cases').json()),1)
            r=c.post(f'/cases/{cid}/claims',json={'text':'Nilikuwa ofisini','source':'Interview'},headers=h)
            self.assertEqual(r.status_code,201,r.text)
            clid=r.json()['id']
            r=c.post(f'/cases/{cid}/claims/{clid}/review',json={'status':'supported','reason':'Saw the original note'},headers=h)
            self.assertEqual(r.status_code,200,r.text)
            r=c.post(f'/cases/{cid}/evidence',files={'file':('note.txt',b'hello evidence','text/plain')},headers=h)
            self.assertEqual(r.status_code,201,r.text)
            report=c.get(f'/cases/{cid}/report').json()
            self.assertEqual(report['summary']['reviewed'],1)
            self.assertEqual(len(report['evidence']),1)
            self.assertEqual(c.get(f'/cases/{cid}/report.txt').status_code,200)
            a=c.post(f'/cases/{cid}/analyse',json={'focus':'psychology'},headers=h)
            self.assertEqual(a.status_code,200,a.text)
            self.assertEqual(a.json()['mode'],'offline')
            self.assertEqual(len(c.get(f'/cases/{cid}/analyses').json()),1)
            self.assertEqual(c.delete(f'/cases/{cid}',headers=h).status_code,204)
            self.assertEqual(len(c.get('/cases').json()),0)
            self.assertEqual(c.post('/api/auth/logout',headers=h).status_code,200)
            self.assertEqual(c.get('/cases').status_code,401)
if __name__=='__main__':unittest.main()
