"""Truth Intelligence AI V0.3: password-protected test backend.
The security model uses a single admin username/password from Railway variables.
Not yet suitable for multi-user or sensitive real-world cases.
"""
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4
from typing import Literal
import hmac
import os

from fastapi import FastAPI, HTTPException, Depends, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware
from pydantic import BaseModel, Field
from sqlalchemy import select
from .storage import SessionLocal, Case, Claim, init_db
import secrets

class Credentials(BaseModel):
    username: str
    password: str


def configured():
    return bool(os.getenv('ADMIN_USERNAME') and os.getenv('ADMIN_PASSWORD') and os.getenv('SESSION_SECRET') and len(os.getenv('SESSION_SECRET','')) >= 32)

def auth(request: Request):
    if not configured():
        raise HTTPException(503, 'Missing ADMIN_USERNAME, ADMIN_PASSWORD or SESSION_SECRET (32+ characters)')
    if request.session.get('user') != os.environ['ADMIN_USERNAME'] or not request.session.get('csrf'):
        raise HTTPException(401, 'Login required')
    if request.method not in ('GET', 'HEAD', 'OPTIONS'):
        origin = request.headers.get('origin', '')
        host = request.headers.get('host', '')
        if origin and origin not in ('https://'+host,'http://'+host):
            raise HTTPException(403,'Invalid origin')
        if not secrets.compare_digest(request.headers.get('x-csrf-token',''), request.session['csrf']):
            raise HTTPException(403,'Invalid CSRF token')
    return request.session['user']

def now():
    return datetime.now(timezone.utc).isoformat()

@asynccontextmanager
async def lifespan(app):
    init_db()
    yield

app = FastAPI(title='Truth Intelligence AI', version='0.3.1', lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(SessionMiddleware, secret_key=os.getenv('SESSION_SECRET','unconfigured-not-for-real-auth'), session_cookie='tia_session', max_age=28800, same_site='strict', https_only=bool(os.getenv('RAILWAY_ENVIRONMENT_NAME')), path='/')

@app.middleware('http')
async def secure_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers['Cache-Control'] = 'no-store'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-Frame-Options'] = 'DENY'
    response.headers['Referrer-Policy'] = 'same-origin'
    return response

@app.get('/login', include_in_schema=False)
def login_page(request: Request):
    if configured() and request.session.get('user') == os.getenv('ADMIN_USERNAME'):
        return RedirectResponse('/', status_code=303)
    return FileResponse(Path(__file__).resolve().parent/'static'/'login.html')

@app.post('/api/auth/login')
def login(body:Credentials, request:Request):
    if not configured():
        raise HTTPException(503, 'Admin variables not configured in Railway')
    if not (secrets.compare_digest(body.username,os.environ['ADMIN_USERNAME']) and secrets.compare_digest(body.password,os.environ['ADMIN_PASSWORD'])):
        raise HTTPException(401, 'Incorrect username or password')
    request.session.clear()
    request.session['user'] = os.environ['ADMIN_USERNAME']
    request.session['csrf'] = secrets.token_urlsafe(24)
    return {'ok':True}

@app.get('/api/auth/me')
def me(request:Request):
    auth(request)
    return {'username':request.session['user'],'csrf_token':request.session['csrf']}

@app.post('/api/auth/logout')
def logout(request:Request):
    auth(request)
    request.session.clear()
    return {'ok':True}


class CaseIn(BaseModel):
    title: str = Field(min_length=1, max_length=150)

class ClaimIn(BaseModel):
    text: str = Field(min_length=1, max_length=5000)
    source: str = Field(min_length=1, max_length=300)

class ReviewIn(BaseModel):
    status: Literal['supported','contradicted','unverified']
    reason: str = Field(min_length=5, max_length=2000)

def case_data(c):
    return {'id': c.id, 'title': c.title, 'created_at': c.created_at}

def claim_data(c):
    return {'id':c.id,'case_id':c.case_id,'text':c.text,'source':c.source,'review_status':c.review_status,'reviewed_reason':c.reviewed_reason,'created_at':c.created_at}

def require_case(db, case_id):
    c = db.get(Case, case_id)
    if not c:
        raise HTTPException(404, 'Case not found')
    return c

@app.get('/', include_in_schema=False)
def homepage(request:Request):
    if not configured() or request.session.get('user') != os.getenv('ADMIN_USERNAME'):
        return RedirectResponse('/login',status_code=303)
    return FileResponse(Path(__file__).resolve().parent/'static'/'index.html')

@app.get('/health')
def health():
    return {'status':'ok','version':'0.3.1'}

@app.post('/cases', status_code=201)
def create_case(body: CaseIn, user: str = Depends(auth)):
    with SessionLocal() as db:
        c=Case(id=str(uuid4()),title=body.title.strip(),created_at=now())
        db.add(c);db.commit()
        return case_data(c)

@app.get('/cases')
def list_cases(user: str = Depends(auth)):
    with SessionLocal() as db:
        return [case_data(c) for c in db.scalars(select(Case).order_by(Case.created_at.desc()).limit(100)).all()]

@app.get('/cases/{case_id}')
def get_case(case_id: str, user: str = Depends(auth)):
    with SessionLocal() as db:
        return case_data(require_case(db,case_id))

@app.post('/cases/{case_id}/claims', status_code=201)
def create_claim(case_id: str,body:ClaimIn, user: str = Depends(auth)):
    with SessionLocal() as db:
        require_case(db,case_id)
        c=Claim(id=str(uuid4()),case_id=case_id,text=body.text.strip(),source=body.source.strip(),review_status='unverified',reviewed_reason=None,created_at=now())
        db.add(c);db.commit()
        return claim_data(c)

@app.post('/cases/{case_id}/claims/{claim_id}/review')
def review_claim(case_id:str,claim_id:str,body:ReviewIn, user: str = Depends(auth)):
    with SessionLocal() as db:
        require_case(db,case_id)
        c=db.get(Claim,claim_id)
        if not c or c.case_id!=case_id: raise HTTPException(404,'Claim not found')
        c.review_status=body.status;c.reviewed_reason=body.reason.strip()
        db.commit()
        return claim_data(c)

@app.get('/cases/{case_id}/report')
def report(case_id:str, user: str = Depends(auth)):
    with SessionLocal() as db:
        ca=case_data(require_case(db,case_id))
        claims=[claim_data(c) for c in db.scalars(select(Claim).where(Claim.case_id==case_id).order_by(Claim.created_at,Claim.id)).all()]
    seen={};repeats=[]
    for c in claims:
        key=' '.join(c['text'].casefold().split())
        if key in seen:
            repeats.append({'claim_ids':[seen[key],c['id']],'note':'Same wording repeated; not a contradiction.'})
        else: seen[key]=c['id']
    return {'case':ca,'claims':claims,'same_wording_pairs':repeats,
            'summary':{'claim_count':len(claims),'reviewed':sum(c['review_status']!='unverified' for c in claims),'unverified':sum(c['review_status']=='unverified' for c in claims)},
            'assessment':'No automatic truth or lie determination is made.',
            'follow_up':'Review source evidence and ask neutral clarification questions.'}
