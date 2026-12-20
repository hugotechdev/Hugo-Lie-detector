"""Truth Intelligence AI: complete integration-ready web/API prototype."""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from typing import Literal
from fastapi import FastAPI, HTTPException, Depends, Request, UploadFile, File
from fastapi.responses import FileResponse, RedirectResponse, PlainTextResponse
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, func
from .storage import SessionLocal, Case, Claim, Evidence, Analysis, Audit, init_db
from .brain import baseline, ai_assess

ROOT = Path(__file__).resolve().parent

def timestamp(): return datetime.now(timezone.utc).isoformat()
def new_id(): return str(uuid4())
def configured():
    return all(os.environ.get(x) for x in ('ADMIN_USERNAME','ADMIN_PASSWORD','SESSION_SECRET')) and len(os.getenv('SESSION_SECRET','')) >= 32

def check(request: Request):
    if not configured(): raise HTTPException(503,'Admin configuration missing')
    if request.session.get('user') != os.environ['ADMIN_USERNAME'] or not request.session.get('csrf'):
        raise HTTPException(401,'Login required')
    if request.method not in ('GET','HEAD','OPTIONS'):
        origin=request.headers.get('origin')
        if origin and origin not in ('https://'+request.headers['host'],'http://'+request.headers['host']):
            raise HTTPException(403,'Origin not permitted')
        if not hmac.compare_digest(request.headers.get('x-csrf-token',''),request.session['csrf']):
            raise HTTPException(403,'Invalid CSRF token')
    return os.environ['ADMIN_USERNAME']

from contextlib import asynccontextmanager
@asynccontextmanager
async def lifespan(app):
    init_db()
    yield
app=FastAPI(title='Truth Intelligence AI', version='1.0-integration', lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(SessionMiddleware,secret_key=os.getenv('SESSION_SECRET','not-configured-for-production'),session_cookie='tia_session',max_age=28800,same_site='strict',https_only=bool(os.getenv('RAILWAY_ENVIRONMENT_NAME')))
@app.middleware('http')
async def headers(request,call_next):
    r=await call_next(request)
    r.headers['X-Content-Type-Options']='nosniff'
    r.headers['X-Frame-Options']='DENY'
    r.headers['Cache-Control']='no-store'
    r.headers['Content-Security-Policy']="default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'"
    return r

class Credentials(BaseModel):
    username:str
    password:str
class CaseIn(BaseModel): title:str=Field(min_length=1,max_length=150)
class ClaimIn(BaseModel):
    text:str=Field(min_length=1,max_length=5000)
    source:str=Field(min_length=1,max_length=300)
class ReviewIn(BaseModel):
    status:Literal['supported','contradicted','unverified']
    reason:str=Field(min_length=5,max_length=2000)
class RequestAnalysis(BaseModel): focus:Literal['investigation','psychology','spiritual','reasoning']='investigation'

def cd(c):return {'id':c.id,'title':c.title,'created_at':c.created_at}
def cld(c):return {'id':c.id,'case_id':c.case_id,'text':c.text,'source':c.source,'review_status':c.review_status,'reviewed_reason':c.reviewed_reason,'created_at':c.created_at}
def ed(e):return {'id':e.id,'case_id':e.case_id,'filename':e.filename,'sha256':e.sha256,'created_at':e.created_at,'content':e.content}
def require_case(db,cid):
    c=db.get(Case,cid)
    if c is None:raise HTTPException(404,'Case not found')
    return c
def audit(db,action,subject=None):db.add(Audit(id=new_id(),action=action,subject=subject,created_at=timestamp()))
def get_records(db,cid):
    require_case(db,cid)
    claims=[cld(c) for c in db.scalars(select(Claim).where(Claim.case_id==cid).order_by(Claim.created_at)).all()]
    evidence=[ed(e) for e in db.scalars(select(Evidence).where(Evidence.case_id==cid)).all()]
    return claims,evidence

@app.get('/health')
def health(): return {'status':'ok'}
@app.get('/login',include_in_schema=False)
def login_page(request:Request):
    if configured() and request.session.get('user')==os.environ['ADMIN_USERNAME']:return RedirectResponse('/',status_code=303)
    return FileResponse(ROOT/'static'/'login.html')
@app.get('/',include_in_schema=False)
def homepage(request:Request):
    if not configured() or request.session.get('user')!=os.getenv('ADMIN_USERNAME'):return RedirectResponse('/login',status_code=303)
    return FileResponse(ROOT/'static'/'index.html')
@app.post('/api/auth/login')
def login(body:Credentials,request:Request):
    if not configured():raise HTTPException(503,'ADMIN_USERNAME, ADMIN_PASSWORD and SESSION_SECRET required')
    valid=hmac.compare_digest(body.username,os.environ['ADMIN_USERNAME']) and hmac.compare_digest(body.password,os.environ['ADMIN_PASSWORD'])
    if not valid:raise HTTPException(401,'Incorrect username or password')
    request.session.clear();request.session['user']=body.username;request.session['csrf']=secrets.token_urlsafe(32)
    return {'ok':True}
@app.get('/api/auth/me')
def me(request:Request):
    check(request)
    return {'username':request.session['user'],'csrf_token':request.session['csrf']}
@app.post('/api/auth/logout')
def logout(request:Request,user:str=Depends(check)):
    request.session.clear();return {'ok':True}

@app.get('/cases')
def cases(user:str=Depends(check)):
    with SessionLocal() as db:return [cd(c) for c in db.scalars(select(Case).order_by(Case.created_at.desc()).limit(200)).all()]
@app.post('/cases',status_code=201)
def create(body:CaseIn,user:str=Depends(check)):
    with SessionLocal() as db:
        c=Case(id=new_id(),title=body.title.strip(),created_at=timestamp());db.add(c);audit(db,'case_created',c.id);db.commit();return cd(c)
@app.get('/cases/{cid}')
def one(cid:str,user:str=Depends(check)):
    with SessionLocal() as db:return cd(require_case(db,cid))
@app.patch('/cases/{cid}')
def rename(cid:str,body:CaseIn,user:str=Depends(check)):
    with SessionLocal() as db:
        c=require_case(db,cid);c.title=body.title.strip();audit(db,'case_renamed',cid);db.commit();return cd(c)
@app.delete('/cases/{cid}',status_code=204)
def remove(cid:str,user:str=Depends(check)):
    with SessionLocal() as db:
        require_case(db,cid)
        for model in (Analysis,Evidence,Claim):db.execute(delete(model).where(model.case_id==cid))
        db.execute(delete(Case).where(Case.id==cid));audit(db,'case_deleted',cid);db.commit()

@app.post('/cases/{cid}/claims',status_code=201)
def add_claim(cid:str,body:ClaimIn,user:str=Depends(check)):
    with SessionLocal() as db:
        require_case(db,cid);c=Claim(id=new_id(),case_id=cid,text=body.text.strip(),source=body.source.strip(),review_status='unverified',created_at=timestamp());db.add(c);audit(db,'claim_created',cid);db.commit();return cld(c)
@app.post('/cases/{cid}/claims/{claim_id}/review')
def review_claim(cid:str,claim_id:str,body:ReviewIn,user:str=Depends(check)):
    with SessionLocal() as db:
        require_case(db,cid);c=db.get(Claim,claim_id)
        if c is None or c.case_id!=cid:raise HTTPException(404,'Claim not found')
        c.review_status=body.status;c.reviewed_reason=body.reason.strip();audit(db,'claim_reviewed',cid);db.commit();return cld(c)
@app.delete('/cases/{cid}/claims/{claim_id}',status_code=204)
def remove_claim(cid:str,claim_id:str,user:str=Depends(check)):
    with SessionLocal() as db:
        require_case(db,cid);c=db.get(Claim,claim_id)
        if c is None or c.case_id!=cid:raise HTTPException(404,'Claim not found')
        db.delete(c);audit(db,'claim_deleted',cid);db.commit()

@app.post('/cases/{cid}/evidence',status_code=201)
async def upload(cid:str,file:UploadFile=File(...), user:str=Depends(check)):
    name=Path(file.filename or 'upload.txt').name[:200]
    if Path(name).suffix.lower() not in ('.txt','.md','.csv'):
        raise HTTPException(415,'Only UTF-8 .txt, .md and .csv evidence supported')
    data=await file.read(1024*1024+1)
    if len(data)>1024*1024:raise HTTPException(413,'1 MB limit')
    try:text=data.decode('utf-8')
    except UnicodeDecodeError:raise HTTPException(422,'UTF-8 file required')
    with SessionLocal() as db:
        require_case(db,cid);e=Evidence(id=new_id(),case_id=cid,filename=name,content=text,sha256=hashlib.sha256(data).hexdigest(),created_at=timestamp());db.add(e);audit(db,'evidence_uploaded',cid);db.commit();return ed(e)
@app.get('/cases/{cid}/evidence')
def list_evidence(cid:str,user:str=Depends(check)):
    with SessionLocal() as db:
        _,ev=get_records(db,cid)
        return [{k:v for k,v in e.items() if k!='content'} for e in ev]
@app.delete('/cases/{cid}/evidence/{eid}',status_code=204)
def remove_evidence(cid:str,eid:str,user:str=Depends(check)):
    with SessionLocal() as db:
        require_case(db,cid);e=db.get(Evidence,eid)
        if not e or e.case_id!=cid:raise HTTPException(404,'Evidence not found')
        db.delete(e);audit(db,'evidence_deleted',cid);db.commit()

@app.get('/cases/{cid}/report')
def report(cid:str,user:str=Depends(check)):
    with SessionLocal() as db:
        case=cd(require_case(db,cid));claims,ev=get_records(db,cid)
    b=baseline(claims,ev)
    return {'case':case,'claims':claims,'evidence':[{k:v for k,v in e.items() if k!='content'} for e in ev],
            'summary':{'claim_count':len(claims),'reviewed':b['counts']['supported']+b['counts']['contradicted'],'unverified':b['counts']['unverified']},
            'same_wording_pairs':b['repetitions'],'assessment':b['assessment'],'follow_up':' '.join(b['next_steps']),'metrics':b['counts']}
@app.get('/cases/{cid}/report.txt')
def report_download(cid:str,user:str=Depends(check)):
    r=report(cid,user)
    lines=['TRUTH INTELLIGENCE AI - CASE SUMMARY',r['case']['title'],'',f"Statements: {r['summary']['claim_count']}",f"Unverified: {r['summary']['unverified']}",'']
    lines += [f"[{c['id']}] {c['text']} | {c['source']} | {c['review_status']}" for c in r['claims']]
    lines.extend(['',r['assessment'],r['follow_up'],'This report cannot establish truthfulness or guilt.'])
    return PlainTextResponse('\n'.join(lines), headers={'Content-Disposition':f'attachment; filename="case-{cid}.txt"'})
@app.post('/cases/{cid}/analyse')
def analyse(cid:str,body:RequestAnalysis,user:str=Depends(check)):
    with SessionLocal() as db:claims,ev=get_records(db,cid)
    result=ai_assess(claims,ev,body.focus)
    with SessionLocal() as db:
        analysis=Analysis(id=new_id(),case_id=cid,kind=body.focus,result=__import__('json').dumps(result,ensure_ascii=False),created_at=timestamp());db.add(analysis);audit(db,'analysis_created',cid);db.commit()
    return {'id':analysis.id,**result}
@app.get('/cases/{cid}/analyses')
def history(cid:str,user:str=Depends(check)):
    import json
    with SessionLocal() as db:
        require_case(db,cid)
        return [{'id':a.id,'kind':a.kind,'result':json.loads(a.result),'created_at':a.created_at} for a in db.scalars(select(Analysis).where(Analysis.case_id==cid).order_by(Analysis.created_at.desc()).limit(30)).all()]
