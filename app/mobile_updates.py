"""Public release discovery, independent of the deployed web version."""
import json, os, re, threading, time, urllib.request
from urllib.parse import urlparse

_lock=threading.Lock()
_cache={}
VERSION=re.compile(r"^v(\d+)\.(\d+)\.(\d+)$")
REPO=re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")

def approved_ios_url(value):
    u=urlparse(value)
    return value if u.scheme=='https' and u.netloc in ('apps.apple.com','testflight.apple.com') and u.path not in ('','/') and not u.fragment else None

def select_releases(repo, releases, ios_url=""):
    candidates=[]
    for r in releases:
        m=VERSION.fullmatch(r.get('tag_name',''))
        if not m or r.get('draft') or r.get('prerelease'):
            continue
        candidates.append((tuple(int(x) for x in m.groups()),r))
    result={'android':None,'ios':None}
    for v,r in sorted(candidates,key=lambda item:item[0],reverse=True):
        version='.'.join(map(str,v))
        tag=r['tag_name']
        assets={a.get('name'):a for a in r.get('assets',[]) if a.get('state')=='uploaded' and a.get('size',0)>0}
        apk=assets.get('Hugo-Lie-Detector.apk',{})
        url=apk.get('browser_download_url','')
        prefix=f'https://github.com/{repo}/'
        suffix=f'releases/download/{tag}/Hugo-Lie-Detector.apk'
        if not result['android'] and url[:len(prefix)].lower()==prefix.lower() and url[len(prefix):]==suffix:
            result['android']={'version':version,'url':prefix+suffix}
        if not result['ios'] and approved_ios_url(ios_url) and 'ios-approved.txt' in assets:
            result['ios']={'version':version,'url':ios_url}
    return result

def latest():
    repo=os.getenv('HLD_GITHUB_REPO','').strip()
    if not repo:
        railway_repo=os.getenv('RAILWAY_GIT_REPO_OWNER','')+'/'+os.getenv('RAILWAY_GIT_REPO_NAME','')
        repo=railway_repo if REPO.fullmatch(railway_repo) else 'hugotechdev/Hugo-Lie-detector'
    ios=os.getenv('HLD_IOS_STORE_URL','').strip()
    if not REPO.fullmatch(repo):
        return {'status':'not_configured','android':None,'ios':None}
    key=(repo,ios)
    with _lock:
        now=time.monotonic()
        stored=_cache.get(key)
        if stored and now-stored[0]<60:
            return stored[1]
        try:
            req=urllib.request.Request(f'https://api.github.com/repos/{repo}/releases?per_page=30',headers={'Accept':'application/vnd.github+json','User-Agent':'Hugo-Lie-Detector-Updates'})
            with urllib.request.urlopen(req,timeout=5) as response:
                data=json.loads(response.read(2_000_000))
            if not isinstance(data,list):
                raise ValueError('Malformed releases')
            out={'status':'ok',**select_releases(repo,data,ios)}
        except Exception:
            out={'status':'unavailable','android':None,'ios':None}
        _cache[key]=(now,out)
        return out
