"""Offline public and sign-in visual preview; no real account, download, network or recording."""
from pathlib import Path
import base64, json, re, subprocess, sys, tempfile
root=Path(__file__).resolve().parents[1]
static=root/'app/static'
with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/'login.html'
    subprocess.run([sys.executable,str(root/'scripts/make_mobile_preview.py'),str(f)],check=True)
    login=json.loads(f.read_text().split('document.getElementById("phone").srcdoc=',1)[1].split(';</script>',1)[0])
login=login.replace('</body>','<script>for(const id of ["loginPublicLink","loginDownload"]){document.getElementById(id).onclick=e=>{e.preventDefault();parent.previewView("public",id==="loginDownload")}}</script></body>')
public=(static/'public.html').read_text()
public=re.sub(r'<link[^>]+>','',public)
public=re.sub(r'<script defer src="[^"]+"></script>','',public)
public=public.replace('/assets/icon.png','data:image/png;base64,'+base64.b64encode((static/'icon.png').read_bytes()).decode())
public=public.replace('</head>','<style>'+(static/'public.css').read_text()+'</style></head>')
js=(static/'public.js').read_text().replace('localStorage','previewStorage')
js=re.sub(r"await fetch\('/api/mobile/releases',\s*\{\s*cache:\s*'no-store'\s*\}\)", "await Promise.resolve({ok:true,json:async()=>({status:'ok',android:null,ios:null})})",js)
public=public.replace('</body>','<script>const previewStorage={getItem:()=>null,setItem:()=>{}};'+js+'\nfor(const a of document.querySelectorAll("a[href^=\'/login\'],a[href=\'/\']"))a.onclick=e=>{e.preventDefault();parent.previewView("login")};</script></body>')
def payload(html):
    return json.dumps(html).replace('<','\\u003c')
outer='''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>HUGO Interview Intelligence — public and login preview</title><style>
*{box-sizing:border-box}body{margin:0;background:#0b1221;color:#eff3ff;font:14px system-ui;padding:12px;display:grid;justify-items:center;gap:10px}header{width:min(100%,1320px);display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px}h1{font-size:15px;margin:0}small{font-size:11px;color:#a6b6ce}button{font:inherit;font-size:12px;background:#17253a;color:#e7efff;padding:8px 12px;border:1px solid #40516c;border-radius:7px;cursor:pointer}button[aria-pressed=true]{background:#6b58bf;border-color:#947ee4}iframe{display:block;width:min(100%,1320px);height:calc(100dvh - 100px);min-height:530px;border:1px solid #31445f;border-radius:10px;background:#0b1221}iframe.phone{width:390px;max-width:100%;height:844px;border:6px solid #364662;border-radius:23px}@media(max-width:480px){body{padding:5px}iframe.phone{height:calc(100dvh - 115px);border:0;border-radius:0}iframe{height:calc(100dvh - 115px);min-height:440px}}
</style></head><body><header><div><h1>HUGO Interview Intelligence · UI Preview</h1><small>Offline UI; no real downloads. Demo credentials: demo / demo-only.</small></div><div><button id="public" aria-pressed="false">More info</button> <button id="login" aria-pressed="true">Home / Login</button> <button id="computer" aria-pressed="true">Computer</button> <button id="mobile" aria-pressed="false">Phone</button></div></header><iframe id="screen" title="Public and login preview"></iframe><script>
const pages={public:PUBLIC,login:LOGIN};const frame=document.getElementById('screen');function previewView(view,downloads=false){frame.onload=downloads?()=>frame.contentDocument.getElementById("download")?.scrollIntoView():null;frame.srcdoc=pages[view];for(const key of ['public','login'])document.getElementById(key).setAttribute('aria-pressed',String(key===view))}
function device(phone){frame.classList.toggle('phone',phone);document.getElementById('mobile').setAttribute('aria-pressed',String(phone));document.getElementById('computer').setAttribute('aria-pressed',String(!phone))}
document.getElementById('public').onclick=()=>previewView('public');document.getElementById('login').onclick=()=>previewView('login');document.getElementById('computer').onclick=()=>device(false);document.getElementById('mobile').onclick=()=>device(true);previewView('login');if(innerWidth<480)device(true);
</script></body></html>'''.replace('PUBLIC',payload(public)).replace('LOGIN',payload(login))
out=Path(sys.argv[1])
out.write_text(outer)
print(out,out.stat().st_size)
