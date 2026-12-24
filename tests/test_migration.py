"""Regression for additive migration from the uploaded v1 schema."""
import os, sys, tempfile, sqlite3, subprocess, unittest
from pathlib import Path
class Migration(unittest.TestCase):
 def test_v1_case_and_claim_preserved(self):
    with tempfile.TemporaryDirectory() as tmp:
        db=Path(tmp)/'legacy.db'
        c=sqlite3.connect(db)
        c.executescript("""
        CREATE TABLE cases(id TEXT PRIMARY KEY,title TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE claims(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id),text TEXT NOT NULL,source TEXT NOT NULL,review_status TEXT NOT NULL,reviewed_reason TEXT,created_at TEXT NOT NULL);
        CREATE TABLE tia_evidence(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id),filename TEXT NOT NULL,content TEXT NOT NULL,sha256 TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE tia_analyses(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id),kind TEXT NOT NULL,result TEXT NOT NULL,created_at TEXT NOT NULL);
        CREATE TABLE tia_audit(id TEXT PRIMARY KEY,action TEXT NOT NULL,subject TEXT,created_at TEXT NOT NULL);
        INSERT INTO cases VALUES('old-case','Legacy case','2026-01-01');
        INSERT INTO claims VALUES('old-claim','old-case','Legacy statement','Original note','unverified',NULL,'2026-01-01');
        INSERT INTO tia_evidence VALUES('old-evidence','old-case','legacy.txt','Legacy evidence','legacy-hash','2026-01-01');
        """);c.commit();c.close()
        env={**os.environ,'DATABASE_URL':'sqlite:///'+str(db),'ADMIN_USERNAME':'legacy-owner','ADMIN_PASSWORD':'legacy-test-password','SESSION_SECRET':'legacy-test-only-secret-32-characters-12345'}
        program="""from fastapi.testclient import TestClient
from app.main import app
with TestClient(app) as c:
    assert c.post('/api/auth/login',json={'username':'legacy-owner','password':'legacy-test-password'}).status_code==200
    cases=c.get('/cases').json()
    assert cases[0]['id']=='old-case'
    report=c.get('/cases/old-case/report').json()
    assert report['claims'][0]['text']=='Legacy statement'
    assert c.get('/cases/old-case/evidence/old-evidence').json()['content']=='Legacy evidence'
"""
        p=subprocess.run([sys.executable,'-c',program],cwd=Path(__file__).resolve().parents[1],env=env,capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
