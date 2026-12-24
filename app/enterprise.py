"""Enterprise tenancy. Organization IDs come from authenticated memberships, never request bodies."""
import datetime
from fastapi import HTTPException
from . import storage as S

ROLES=('org_admin','branch_manager','department_manager','investigator','analyst','reviewer','viewer')
MANAGERS=('org_admin','branch_manager','department_manager')
READONLY=('reviewer','viewer')
PLANS=('Personal','Professional','Business','Enterprise')
def fail(code,msg):
    raise HTTPException(code,msg)
def active(d,u):
    if not u.get('organization_id'):
        return True
    o=d.one('SELECT status,expires_on FROM organizations WHERE id=?',(u['organization_id'],))
    return bool(o and o['status']=='active' and (not o['expires_on'] or o['expires_on']>=datetime.date.today().isoformat()))
def membership(d,u):
    # Always use current membership rather than a client-supplied tenant.
    row=d.one('SELECT organization_id,branch_id,department_id,org_role,role,active FROM users WHERE id=?',(u['id'],))
    if not row or not row['active'] or not active(d,row):
        fail(403,'Account or organization inactive')
    return {**u,**row}
def scope(u):
    oid=u.get('organization_id')
    if not oid:
        return 'c.organization_id IS NULL AND (c.owner_id=? OR EXISTS (SELECT 1 FROM case_access a WHERE a.case_id=c.id AND a.user_id=? AND ?=\'viewer\'))',(u['id'],u['id'],u['role'])
    base='c.organization_id=?'
    args=[oid]
    r=u.get('org_role')
    if r=='org_admin':
        return base,tuple(args)
    if r=='branch_manager' and u.get('branch_id'):
        return base+' AND c.branch_id=?',tuple(args+[u['branch_id']])
    if r=='department_manager' and u.get('department_id'):
        return base+' AND c.department_id=?',tuple(args+[u['department_id']])
    return base+' AND (c.owner_id=? OR EXISTS (SELECT 1 FROM case_access a WHERE a.case_id=c.id AND a.user_id=? AND ?=\'viewer\'))',tuple(args+[u['id'],u['id'],u['role']])
def location(d,u,branch=None,department=None):
    # explicit location accepted only for org admin; other staff bound to their own location.
    oid=u.get('organization_id')
    if not oid:
        if branch or department:
            fail(422,'No organization')
        return None,None,None
    if u.get('org_role')!='org_admin':
        if branch and branch!=u.get('branch_id') or department and department!=u.get('department_id'):
            fail(403,'Outside your scope')
        branch=u.get('branch_id')
        department=u.get('department_id')
    if branch and not d.one('SELECT id FROM branches WHERE id=? AND organization_id=?',(branch,oid)):
        fail(422,'Invalid branch')
    if department and not d.one('SELECT id FROM departments WHERE id=? AND organization_id=? AND branch_id=?',(department,oid,branch)):
        fail(422,'Invalid department')
    return oid,branch or None,department or None
def case_row(d,cid,u):
    u=membership(d,u)
    clause,args=scope(u)
    c=d.one('SELECT c.* FROM cases c WHERE c.id=? AND '+clause,(cid,*args))
    if not c:
        fail(404,'Case not found')
    c['description']=S.decrypt(c.get('description') or '')
    c['objective']=S.decrypt(c.get('objective') or '')
    return c
def case_list(d,u):
    u=membership(d,u)
    clause,args=scope(u)
    rows=d.all('SELECT c.* FROM cases c WHERE '+clause+' ORDER BY created_at DESC LIMIT 500',args)
    for c in rows:
        c['description']=S.decrypt(c.get('description') or '')[:300]
        c['objective']=S.decrypt(c.get('objective') or '')[:300]
    return rows
def insert_case(d,cid,u,title,description,state='open',branch=None,department=None,priority='normal',objective=''):
    u=membership(d,u)
    oid,bid,did=location(d,u,branch,department)
    d.run('INSERT INTO cases(id,title,description,state,owner_id,created_at,organization_id,branch_id,department_id,priority,objective) VALUES(?,?,?,?,?,?,?,?,?,?,?)',(cid,title,S.encrypt(description),state,u['id'],S.now(),oid,bid,did,priority,S.encrypt(objective)))
def open_case(d,cid,u):
    """Case access for writing. A closed case is a finished record until someone reopens it."""
    c=case_row(d,cid,u)
    if c['state']=='closed':
        fail(409,'Case is closed. Reopen it before making changes. / Kesi imefungwa; ifungue tena kwanza.')
    return c
def manager(d,u):
    u=membership(d,u)
    if not u.get('organization_id') or u.get('org_role') not in MANAGERS:
        fail(403,'Organization manager required')
    return u
def unit_filter(u):
    clause='organization_id=?'
    args=[u['organization_id']]
    if u['org_role']=='branch_manager':
        clause+=' AND branch_id=?'
        args.append(u['branch_id'])
    if u['org_role']=='department_manager':
        clause+=' AND department_id=?'
        args.append(u['department_id'])
    return clause,tuple(args)
