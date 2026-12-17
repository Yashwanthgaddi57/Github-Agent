import os, uuid, json, hmac
from pathlib import Path
import httpx
from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
app=FastAPI(); security=HTTPBasic()
def auth(c:HTTPBasicCredentials=Depends(security)):
    p=os.getenv('LOGIN_PASSWORD','')
    if not p or not hmac.compare_digest(c.password.encode(),p.encode()) or not hmac.compare_digest(c.username.encode(),os.getenv('LOGIN_USERNAME','admin').encode()):
        raise HTTPException(401,'Authentication required',headers={'WWW-Authenticate':'Basic'})
app.router.dependencies if False else None
DEFAULTS={'list':'github_search_repositories','create':'github_create_repository','delete':'github_delete_repository','file_delete':'github_delete_file','update':'update_repository','files':'github_get_file_contents','branches':'github_list_branches','issues':'github_list_issues','pulls':'github_list_pull_requests','branch_create':'github_create_branch','issue_create':'github_issue_write','pull_create':'github_create_pull_request'}
async def call(op,args):
    try:
        names=json.loads(os.getenv('TOOL_MAP','{}')); name=names.get(op,DEFAULTS[op]); base=os.environ['AGENTTRUST_URL'].rstrip('/')
        if not base.startswith('https://'): raise ValueError()
        async with httpx.AsyncClient(timeout=60) as c:
            r=await c.post(base+'/api/v1/gateway/execute',headers={'Authorization':'Bearer '+os.environ['AGENTTRUST_TOKEN'],'Idempotency-Key':str(uuid.uuid4())},json={'tool':name,'arguments':args})
        if r.status_code==403: raise HTTPException(403,'You are not authorized to perform this action.')
        r.raise_for_status(); d=r.json()
        if not isinstance(d,dict): raise ValueError()
        decision=str(d.get('decision','')).upper(); exec_status=str(d.get('execution_status','')).upper()
        if decision=='REQUIRE_APPROVAL' or exec_status=='PENDING_APPROVAL': return {'pending':True,'message':'Waiting for administrator approval.'}
        if decision=='DENY': raise HTTPException(403,'You are not authorized to perform this action.')
        if exec_status in ('ERROR','FAILED','NOT_EXECUTED') or d.get('simulated') is True: raise ValueError()
        if exec_status!='EXECUTED': raise ValueError()
        return {'data':d.get('result')}
    except HTTPException: raise
    except Exception: raise HTTPException(502,'Unable to complete the request. Contact your administrator. Check the result before retrying a change.')
def owner(): return os.getenv('GITHUB_OWNER','Yashwanthgaddi57')
@app.get('/health')
def health(): return {'status':'ok'}
@app.get('/',response_class=HTMLResponse)
def home(): return Path(__file__).with_name('index.html').read_text()
@app.get('/api/repositories')
async def repos(page:int=1): return await call('list',{'query':'user:'+owner(),'page':max(1,page),'perPage':100})
class Action(BaseModel):
    operation:str
    repo:str=''
    name:str=''
    description:str=''
    private:bool=True
    init_readme:bool=False
    path:str=''
    title:str=''
    body:str=''
    head:str=''
    base:str='main'
    message:str=''
    confirmation:str=''
@app.post('/api/action')
async def action(q:Action):
    o=q.operation; a={'owner':owner(),'repo':q.repo}
    if o=='create':
        a={'name':q.name,'description':q.description,'private':q.private}
        if q.init_readme: a['autoInit']=True
    elif not q.repo: raise HTTPException(400,'Select a repository.')
    elif o=='delete':
        if q.confirmation!=q.repo: raise HTTPException(400,'Confirm repository name.')
    elif o=='update': a.update(description=q.description,private=q.private)
    elif o=='files': a['path']=q.path or '/'
    elif o=='file_delete':
        if not q.path.strip(): raise HTTPException(400,'Enter a file path.')
        a.update(path=q.path.strip(),message=q.message.strip() or ('Delete '+q.path.strip()),branch=q.base or 'main')
    elif o=='branch_create': a.update(branch=q.name,from_branch=q.base)
    elif o=='issue_create': a.update(method='create',title=q.title,body=q.body)
    elif o=='pull_create': a.update(title=q.title,body=q.body,head=q.head,base=q.base)
    elif o not in ('branches','issues','pulls'): raise HTTPException(400,'Unknown operation.')
    return await call(o,a)
