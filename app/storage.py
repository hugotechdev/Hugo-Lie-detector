"""SQLite local development and optional PostgreSQL deployment, with additive v1 migration."""
import json, os, sqlite3, hashlib, secrets, contextlib, datetime, base64
from cryptography.fernet import Fernet

URL=os.getenv('DATABASE_URL','sqlite:///./truth_ai.sqlite3')
POSTGRES=URL.startswith(('postgres://','postgresql://','postgresql+psycopg://'))
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def uid():
    return secrets.token_hex(16)
def digest(x):
    return hashlib.sha256(x.encode() if isinstance(x,str) else x).hexdigest()
def setting(name,default=''):
    return os.getenv(name,default)
def cipher():
    secret=setting('DATA_ENCRYPTION_KEY') or setting('SESSION_SECRET')
    if len(secret)<32:
        raise RuntimeError('Configure DATA_ENCRYPTION_KEY or SESSION_SECRET (32+ characters)')
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(secret.encode()).digest()))
def encrypt(x):
    if isinstance(x,str):
        x=x.encode()
    return 'enc:'+cipher().encrypt(x).decode()
def decrypt(x):
    if not x:
        return ''
    return cipher().decrypt(x[4:].encode()).decode() if x.startswith('enc:') else x
def decrypt_bytes(x):
    return cipher().decrypt(x[4:].encode()) if x and x.startswith('enc:') else b''
# Free-text fields holding what people said. Encrypted at rest; legacy plaintext rows stay readable.
SEALED={'participants':('name',),'spoken':('text',),'claims':('text','source','speaker','reviewed_reason'),'turns':('question','answer'),'interviews':('objective','context'),'tia_evidence':('review_reason',),'demo_requests':('contact','purpose')}
def unseal(table,rows):
    """Decrypt the protected columns that are present in the given row or rows."""
    for r in ([rows] if isinstance(rows,dict) else rows or []):
        for k in SEALED[table]:
            if r.get(k):
                r[k]=decrypt(r[k])
    return rows
def password_hash(password):
    salt=secrets.token_hex(16)
    key=hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1,dklen=32)
    return salt+':'+key.hex()
def password_ok(password,stored):
    import hmac
    try:
        salt,key=stored.split(':')
        return hmac.compare_digest(hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt),n=16384,r=8,p=1,dklen=32).hex(),key)
    except (ValueError,TypeError):
        return False

class DB:
    def __init__(self,conn):
        self.c=conn
    def run(self,sql,args=()):
        if POSTGRES:
            # A literal % (LIKE 'audio/%') must be doubled for the PostgreSQL driver.
            sql=sql.replace('%','%%').replace('?','%s')
        return self.c.execute(sql,args)
    def one(self,sql,args=()):
        r=self.run(sql,args).fetchone()
        return dict(r) if r else None
    def all(self,sql,args=()):
        return [dict(r) for r in self.run(sql,args).fetchall()]
    def cols(self,t):
        if POSTGRES:
            return {r['column_name'] for r in self.all('SELECT column_name FROM information_schema.columns WHERE table_name=? AND table_schema=current_schema()',(t,))}
        return {r['name'] for r in self.all('PRAGMA table_info('+t+')')}
@contextlib.contextmanager
def db():
    if POSTGRES:
        import psycopg
        from psycopg.rows import dict_row
        u=URL.replace('postgresql+psycopg://','postgresql://').replace('postgres://','postgresql://')
        c=psycopg.connect(u,row_factory=dict_row)
    else:
        p=URL.removeprefix('sqlite:///')
        c=sqlite3.connect(p,timeout=20)
        c.row_factory=sqlite3.Row
        c.execute('PRAGMA foreign_keys=ON')
        c.execute('PRAGMA busy_timeout=10000')
    try:
        yield DB(c)
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()

SCHEMA=[
"""CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, password_hash TEXT NOT NULL, role TEXT NOT NULL, language TEXT NOT NULL DEFAULT 'sw', active INTEGER NOT NULL DEFAULT 1, mfa_secret TEXT, created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,csrf TEXT NOT NULL,expires BIGINT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY,title TEXT NOT NULL,created_at TEXT NOT NULL,owner_id TEXT REFERENCES users(id),description TEXT DEFAULT '',state TEXT DEFAULT 'open')""",
"""CREATE TABLE IF NOT EXISTS case_access(case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,created_at TEXT NOT NULL,PRIMARY KEY(case_id,user_id))""",
"""CREATE TABLE IF NOT EXISTS claims(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,text TEXT NOT NULL,source TEXT NOT NULL,review_status TEXT NOT NULL DEFAULT 'unverified',reviewed_reason TEXT,created_at TEXT NOT NULL,speaker TEXT DEFAULT '',event_date TEXT DEFAULT '')""",
"""CREATE TABLE IF NOT EXISTS tia_evidence(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,filename TEXT NOT NULL,content TEXT NOT NULL,sha256 TEXT NOT NULL,created_at TEXT NOT NULL,mime TEXT DEFAULT 'text/plain',raw TEXT DEFAULT '',status TEXT DEFAULT 'unverified',review_reason TEXT DEFAULT '',extraction TEXT DEFAULT 'text')""",
"""CREATE TABLE IF NOT EXISTS tia_analyses(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,kind TEXT NOT NULL,result TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS tia_audit(id TEXT PRIMARY KEY,action TEXT NOT NULL,subject TEXT,created_at TEXT NOT NULL,actor TEXT,detail TEXT DEFAULT '')""",
"""CREATE TABLE IF NOT EXISTS consents(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,actor TEXT NOT NULL,scope TEXT NOT NULL,granted INTEGER NOT NULL,statement TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS interviews(id TEXT PRIMARY KEY,case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,title TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS turns(id TEXT PRIMARY KEY,interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,question TEXT NOT NULL,answer TEXT NOT NULL,claim_id TEXT,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY,user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,case_id TEXT REFERENCES cases(id) ON DELETE CASCADE,title TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS messages(id TEXT PRIMARY KEY,chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,role TEXT NOT NULL,text TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS knowledge_sources(id TEXT PRIMARY KEY,title TEXT NOT NULL,domain TEXT NOT NULL,reference TEXT NOT NULL,license TEXT NOT NULL,status TEXT NOT NULL,version INTEGER NOT NULL,content TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS knowledge_versions(id TEXT PRIMARY KEY,source_id TEXT NOT NULL REFERENCES knowledge_sources(id) ON DELETE CASCADE,version INTEGER NOT NULL,snapshot TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS knowledge_chunks(id TEXT PRIMARY KEY,source_id TEXT NOT NULL REFERENCES knowledge_sources(id) ON DELETE CASCADE,ordinal INTEGER NOT NULL,content TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS evaluation_runs(id TEXT PRIMARY KEY,actor TEXT NOT NULL,result TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS studio_events(id TEXT PRIMARY KEY,interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,kind TEXT NOT NULL,at_seconds REAL NOT NULL,payload TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS interview_media(evidence_id TEXT PRIMARY KEY REFERENCES tia_evidence(id) ON DELETE CASCADE,interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,recording_role TEXT NOT NULL DEFAULT 'answer')""",
"""CREATE TABLE IF NOT EXISTS media_observations(id TEXT PRIMARY KEY,evidence_id TEXT NOT NULL REFERENCES tia_evidence(id) ON DELETE CASCADE,kind TEXT NOT NULL,result TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS app_settings(k TEXT PRIMARY KEY,v TEXT NOT NULL)""",
]
SCHEMA += [
"""CREATE TABLE IF NOT EXISTS participants(id TEXT PRIMARY KEY,interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,name TEXT NOT NULL,role TEXT NOT NULL,voiceprint TEXT NOT NULL DEFAULT '',intro_evidence_id TEXT REFERENCES tia_evidence(id) ON DELETE SET NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS clips(id TEXT PRIMARY KEY,interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,at_seconds REAL NOT NULL,role TEXT NOT NULL DEFAULT 'answer',state TEXT NOT NULL,note TEXT NOT NULL DEFAULT '',separated INTEGER NOT NULL DEFAULT 0,features TEXT NOT NULL DEFAULT '',evidence_id TEXT REFERENCES tia_evidence(id) ON DELETE SET NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS spoken(id TEXT PRIMARY KEY,interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,clip_id TEXT NOT NULL REFERENCES clips(id) ON DELETE CASCADE,start_s REAL NOT NULL,end_s REAL NOT NULL,voice_key TEXT NOT NULL,participant_id TEXT REFERENCES participants(id) ON DELETE SET NULL,sure INTEGER NOT NULL DEFAULT 0,voice TEXT NOT NULL DEFAULT '',text TEXT NOT NULL DEFAULT '',text_state TEXT NOT NULL DEFAULT 'pending',edited INTEGER NOT NULL DEFAULT 0,claim_id TEXT,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS device_recordings(id TEXT PRIMARY KEY,interview_id TEXT NOT NULL REFERENCES interviews(id) ON DELETE CASCADE,user_id TEXT REFERENCES users(id) ON DELETE SET NULL,name TEXT NOT NULL,mime TEXT NOT NULL,size BIGINT NOT NULL,seconds REAL NOT NULL,at_seconds REAL NOT NULL,sha256 TEXT NOT NULL,created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS demo_requests(id TEXT PRIMARY KEY,name TEXT NOT NULL,organization TEXT NOT NULL,kind TEXT NOT NULL,contact TEXT NOT NULL,purpose TEXT NOT NULL,terms_version TEXT NOT NULL,status TEXT NOT NULL DEFAULT 'new',created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS terms_acceptances(user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,version TEXT NOT NULL,accepted_at TEXT NOT NULL,ip TEXT NOT NULL DEFAULT '',PRIMARY KEY(user_id,version))""",
"""CREATE TABLE IF NOT EXISTS organizations(id TEXT PRIMARY KEY,name TEXT NOT NULL,kind TEXT NOT NULL,contact TEXT NOT NULL DEFAULT '',plan TEXT NOT NULL,status TEXT NOT NULL,expires_on TEXT DEFAULT '',created_at TEXT NOT NULL)""",
"""CREATE TABLE IF NOT EXISTS branches(id TEXT PRIMARY KEY,organization_id TEXT NOT NULL REFERENCES organizations(id),name TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(organization_id,name))""",
"""CREATE TABLE IF NOT EXISTS departments(id TEXT PRIMARY KEY,organization_id TEXT NOT NULL REFERENCES organizations(id),branch_id TEXT NOT NULL REFERENCES branches(id),name TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(branch_id,name))""",
"""CREATE TABLE IF NOT EXISTS commercial_payments(id TEXT PRIMARY KEY,organization_id TEXT NOT NULL REFERENCES organizations(id),amount_minor BIGINT NOT NULL,currency TEXT NOT NULL,reference TEXT NOT NULL,paid_on TEXT NOT NULL,created_at TEXT NOT NULL,UNIQUE(organization_id,reference))""",
]
ADD={'turns':{'origin':"TEXT NOT NULL DEFAULT ''"},'interview_media':{'analysed':'INTEGER NOT NULL DEFAULT 0'},'participants':{'introduced_at':"TEXT NOT NULL DEFAULT ''"},'interviews':{'transcript_state':"TEXT NOT NULL DEFAULT 'none'",'transcript_note':"TEXT NOT NULL DEFAULT ''",'objective':"TEXT DEFAULT ''",'context':"TEXT DEFAULT ''",'mode':"TEXT DEFAULT 'audio'"},'cases':{'owner_id':'TEXT','description':"TEXT DEFAULT ''",'state':"TEXT DEFAULT 'open'"},
'claims':{'speaker':"TEXT DEFAULT ''",'event_date':"TEXT DEFAULT ''"},
'tia_evidence':{'mime':"TEXT DEFAULT 'text/plain'",'raw':"TEXT DEFAULT ''",'status':"TEXT DEFAULT 'unverified'",'review_reason':"TEXT DEFAULT ''",'extraction':"TEXT DEFAULT 'text'"},
'tia_audit':{'actor':'TEXT','detail':"TEXT DEFAULT ''"}}
ADD['users']={'organization_id':'TEXT','branch_id':'TEXT','department_id':'TEXT','org_role':'TEXT'}
ADD['cases'].update({'organization_id':'TEXT','branch_id':'TEXT','department_id':'TEXT','priority':"TEXT DEFAULT 'normal'",'objective':"TEXT DEFAULT ''"})
def seal_existing(d):
    """One-way upgrade: encrypt statements written before 5.2.0. Already sealed rows are skipped."""
    for table,cols in SEALED.items():
        for col in cols:
            rows=d.all(f"SELECT id,{col} AS v FROM {table} WHERE {col} IS NOT NULL AND {col}<>'' AND {col} NOT LIKE ?",('enc:%',))
            for r in rows:
                d.run(f'UPDATE {table} SET {col}=? WHERE id=?',(encrypt(r['v']),r['id']))
def bring_conversations(d):
    """Version 5.3.0 tied each spoken part to a recording on the server. Copy those parts to the clips they belong to.
    The old table is kept under another name, so nothing is lost if this version has to be taken back."""
    if not d.cols('utterances'):
        return
    at={}
    for e in d.all("SELECT payload,at_seconds FROM studio_events WHERE kind='clip'"):
        at[json.loads(decrypt(e['payload'])).get('evidence_id')]=e['at_seconds']
    for m in d.all('SELECT m.evidence_id,m.interview_id,e.created_at,(SELECT MIN(clip_at) FROM utterances u WHERE u.evidence_id=m.evidence_id) AS clip_at FROM interview_media m JOIN tia_evidence e ON e.id=m.evidence_id WHERE m.analysed=1 AND NOT EXISTS (SELECT 1 FROM clips c WHERE c.id=m.evidence_id)'):
        d.run("INSERT INTO clips(id,interview_id,at_seconds,state,separated,evidence_id,created_at) VALUES(?,?,?,'done',1,?,?)",(m['evidence_id'],m['interview_id'],m['clip_at'] if m['clip_at'] is not None else at.get(m['evidence_id'],0),m['evidence_id'],m['created_at']))
    d.run('INSERT INTO spoken(id,interview_id,clip_id,start_s,end_s,voice_key,participant_id,sure,text,text_state,edited,claim_id,created_at) SELECT id,interview_id,evidence_id,start_s,end_s,voice_key,participant_id,sure,text,text_state,edited,claim_id,created_at FROM utterances u WHERE NOT EXISTS (SELECT 1 FROM spoken s WHERE s.id=u.id)')
    d.run("UPDATE participants SET introduced_at=created_at WHERE intro_evidence_id IS NOT NULL AND introduced_at=''")
    d.run("UPDATE interviews SET transcript_state='none',transcript_note='' WHERE transcript_state<>'confirmed'")
    n=1
    while d.cols(f'utterances_before_54_{n}'):
        n+=1
    d.run(f'ALTER TABLE utterances RENAME TO utterances_before_54_{n}')
def init():
    with db() as d:
        for sql in SCHEMA:
            d.run(sql)
        for t,cols in ADD.items():
            existing=d.cols(t)
            for col,typ in cols.items():
                if col not in existing:
                    d.run(f'ALTER TABLE {t} ADD COLUMN {col} {typ}')
        for t,col in [('cases','organization_id'),('users','organization_id'),('cases','owner_id'),('claims','case_id'),('tia_evidence','case_id'),('tia_analyses','case_id'),('messages','chat_id'),('knowledge_chunks','source_id'),('consents','case_id'),('sessions','user_id'),('participants','interview_id'),('clips','interview_id'),('spoken','interview_id'),('spoken','clip_id'),('device_recordings','interview_id')]:
            d.run(f'CREATE INDEX IF NOT EXISTS idx_{t}_{col} ON {t}({col})')
        bring_conversations(d)
        seal_existing(d)
        username=setting('ADMIN_USERNAME').strip().lower()
        password=setting('ADMIN_PASSWORD')
        if username and password and not d.one('SELECT id FROM users WHERE username=?',(username,)):
            if len(password)<12 or len(setting('SESSION_SECRET'))<32:
                raise RuntimeError('Admin password requires 12+ and SESSION_SECRET 32+ characters')
            i=uid()
            d.run('INSERT INTO users(id,username,password_hash,role,created_at) VALUES(?,?,?,?,?)',(i,username,password_hash(password),'admin',now()))
        admin=d.one('SELECT id FROM users WHERE role=? ORDER BY created_at LIMIT 1',('admin',))
        if admin:
            d.run('UPDATE cases SET owner_id=? WHERE owner_id IS NULL',(admin['id'],))
        d.run('DELETE FROM sessions WHERE expires<?',(int(datetime.datetime.now().timestamp()),))
def log(d,actor,action,subject=None,detail=''):
    d.run('INSERT INTO tia_audit(id,action,subject,actor,detail,created_at) VALUES(?,?,?,?,?,?)',(uid(),action,subject,actor,detail[:1000],now()))
