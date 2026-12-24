"""Make isolated offline phone preview from production page UI; no backend or microphone."""
from pathlib import Path
import base64, json, re, sys
root=Path(__file__).resolve().parents[1]
static=root/'app/static'
css=(static/'style.css').read_text()
# Retain actual app styles, remove the old unused decorative background images from preview.
css=re.sub(r'url\("data:image/[^"]+"\)', 'none', css)
if len(sys.argv)>2:
    photo=base64.b64encode(Path(sys.argv[2]).read_bytes()).decode()
    css+='\n.demo-camera{background-image:url("data:image/png;base64,'+photo+'");background-size:100% auto;background-position:center 14%;background-repeat:no-repeat}'
app=(static/'app.js').read_text().replace('localStorage','demoStorage')
app=re.sub(r"if\s*\('serviceWorker'\s+in\s+navigator\)\s*navigator\.serviceWorker\.register\('/assets/sw\.js',\s*\{\s*scope:\s*'/'\s*\}\)\.catch\(\s*\(\)\s*=>\s*\{\}\);","",app)
# simulation replaces only external effects; same home, setup, consent & studio rendering.
a=app.index('function recorderPanel(')
b=app.index('async function evidenceView()',a)
app=app[:a]+'''function recorderPanel(cid,c,interviewId=null,mode='audio',onSaved=null){
 if(!c.media||readonly())return null;
 let running=false,ready=false;
 const info=muted(L('Ready · demonstration','Tayari · mfano'));
 const start=btn(mode==='video'?L('Start video','Anza video'):L('Start audio','Anza sauti'),()=>{running=true;ready=false;start.disabled=true;stop.disabled=false;save.disabled=true;info.textContent=L('● Simulated recording in progress','● Mfano wa kurekodi unaendelea')},'primary');
 const stop=btn(L('Stop','Simamisha'),()=>{running=false;ready=true;start.disabled=false;save.disabled=false;info.textContent=L('Sample clip ready to save','Mfano wa rekodi tayari kuhifadhiwa')});
 const save=btn(L('Save recording','Hifadhi rekodi'),async()=>{if(!ready)return;ready=false;save.disabled=true;demoRecordings.push({id:'clip-'+Date.now(),filename:'Demo-'+mode+'.webm',mime:mode==='video'?'video/webm':'audio/webm',recording_role:'answer',created_at:new Date().toISOString()});info.textContent=L('Sample saved in demo only','Mfano umehifadhiwa hapa tu');if(onSaved)await onSaved()});
 stop.disabled=true;save.disabled=true;
 return panel(L('Record interview','Rekodi mahojiano'),box('record-status',glyph(mode),box('stack-tight',info,muted(L('No microphone or camera is accessed in this demo.','Mfano huu hautumii maikrofoni wala kamera.')))),box('media-actions',start,stop,save));
}
'''+app[b:]
a=app.index('function liveTranscriptionPanel(')
b=app.index('async function interviews()',a)
app=app[:a]+'''function liveTranscriptionPanel(cid,i,c,answerForm){
 if(!c.media||!c.external_ai||readonly())return null;
 const feed=box('stack');
 return panel(L('Live Streaming Transcription','Maandishi ya moja kwa moja'),muted(L('Simulated transcription; no AI connection.','Mfano wa maandishi, hakuna muunganisho wa AI.')),btn(L('Start live transcription','Anza maandishi live'),()=>{feed.replaceChildren(p(L('I checked the inventory at nine in the morning.','Nilikagua bidhaa saa tatu asubuhi.')),btn(L('Use as answer draft','Tumia kama rasimu ya jibu'),()=>{answerForm.querySelector('textarea[name="answer"]').value=L('I checked the inventory at nine in the morning.','Nilikagua bidhaa saa tatu asubuhi.');answerForm.querySelector('textarea[name="answer"]').focus()}))},'primary'),feed);
}
let studioActive=null;
function focusedStudio(cid,detail,c,answerForm,drawSuggestions,drawTurns,drawClips,suggestions){
 const status=tag(L('Ready · demo','Tayari · mfano'),'ok'),caption=p(L('Transcript will appear here','Maandishi yataonekana hapa'),'studio-caption'),report=box('studio-report-slot');
 const wave=el('div','studio-wave');wave.textContent='▁▂▃▅▂▆▃▁▂▄▆▂▅▃▁▃▆▃▁▂▅▇▃▂▁';wave.setAttribute('style','color:#69cced');
 let rear=true;const label=muted('Rear camera');
 const preview=btn(L('Preview camera','Angalia kamera'),()=>{status.textContent=L('Preview · demo','Muonekano · mfano')});
 const flip=btn(L('Switch camera','Badili kamera'),()=>{rear=!rear;label.textContent=rear?L('Rear camera','Kamera ya nyuma'):L('Front camera','Kamera ya mbele')});
 const camera=box('studio-video demo-camera',box('studio-camera-hint',glyph('video'),muted(L('Camera preview area','Sehemu ya kamera'))),box('studio-camera-label',status),label);
 const start=btn(L('Start interview','Anza mahojiano'),()=>{status.textContent='● REC · demo';caption.textContent=L('I checked the inventory at nine.','Nilikagua bidhaa saa tatu.');start.hidden=true;end.hidden=false;pause.hidden=false;mark.hidden=false;document.body?.classList.add('studio-recording');},'primary');
 const end=btn(L('End interview','Maliza'),()=>{status.textContent=L('Ended · demo','Imemalizika · mfano');start.hidden=false;end.hidden=true;pause.hidden=true;mark.hidden=true;document.body?.classList.remove('studio-recording');report.replaceChildren(h('h2',L('Interview analysis report','Ripoti ya mahojiano')),muted(L('Sample transcript; no actual recording or analysis.','Mfano wa maandishi; hakuna rekodi halisi.')))},'danger');
 const pause=btn(L('Pause','Sitisha'),()=>{status.textContent=L('Paused · demo','Imesitishwa · mfano')});
 const mark=btn(L('Mark','Alama'),()=>toast(L('Demo marker','Alama ya mfano')));end.hidden=pause.hidden=mark.hidden=true;
 const q=suggestions.suggestions[0];
 const side=box('studio-side',box('studio-next',h('span','NEXT QUESTION','eyebrow'),p(q?.question),btn(L('Use question','Tumia swali'),()=>{toast(L('Sample question selected','Swali la mfano limechaguliwa'))},'text-button')),box('studio-transcript',h('span','LIVE TRANSCRIPT · DEMO','eyebrow'),caption),fold('Live evidence updates',muted('Sample only')),fold('Review answer',answerForm));
 return box('studio-v5',box('studio-main',box('studio-capture',detail.mode==='video'?camera:box('studio-audio-hero',glyph(detail.mode),status),detail.mode==='video'?box('studio-camera-tools',preview,flip):null,box('studio-wave-box',h('strong','Voice signal'),wave)),box('studio-controls',start,pause,end,mark),box('studio-save-status',muted(L('No microphone or camera is accessed in this demo.','Mfano huu hautumii maikrofoni wala kamera.')))),side,report);
}
'''+app[b:]
# restrict mock demo navigation to supported pages, while keeping original mobile layout
app=app.replace('const content = await views[screen]();','const content=await (["dashboard","interviews","cases"].includes(screen)?views[screen]():Promise.resolve([heading(titleFor(screen)),notice(L("This preview demonstrates the recording workflow. The full module is in the source package.","Mfano huu unaonyesha utaratibu wa kurekodi. Moduli kamili ipo kwenye source package.")),btn(L("Back to Home","Rudi mwanzo"),()=>go("dashboard"))]));')
mock='''const demoStorage={data:{},getItem(k){return this.data[k]||null},setItem(k,v){this.data[k]=v}};
const demoCases=[{id:"case1",title:"Inventory review",state:"open",description:"Example case",created_at:"2026-12-20T09:00:00"}];
let demoInterviews=[],demoConsents={},demoTurns=[],demoRecordings=[],demoSignedIn=false;
const demoResponse=(obj,status=200)=>new Response(JSON.stringify(obj),{status,headers:{"Content-Type":"application/json"}});
const demoId=()=>String(Date.now())+'-'+Math.random().toString(36).slice(2);
const demoUser={id:"demo",username:"Demo",role:"admin",language:"en",csrf:"demo"};
window.fetch=async(path,opts={})=>{
 const method=opts.method||"GET",body=opts.body&&typeof opts.body==="string"?JSON.parse(opts.body):{},u=String(path),parts=u.split("/");
 if(u==="/api/auth/me")return demoSignedIn?demoResponse(demoUser):demoResponse({detail:"Sign in required"},401);
 if(u==="/api/auth/language"){demoUser.language=body.language;return demoResponse({});}
 if(u==="/api/auth/login"){demoSignedIn=true;return demoResponse({});}
 if(u==="/api/auth/logout"){demoSignedIn=false;return demoResponse({});}
 if(u==="/cases"&&method==="GET")return demoResponse(demoCases);
 if(u==="/cases"&&method==="POST"){const c={...body,id:demoId(),state:"open",created_at:new Date().toISOString()};demoCases.unshift(c);return demoResponse(c,201);}
 if(u==="/api/interviews/quick"){let cid=body.case_id;if(!cid){cid=demoId();demoCases.unshift({id:cid,title:body.title,state:"open",description:body.objective,created_at:new Date().toISOString()});}const i={...body,id:demoId(),case_id:cid,created_at:new Date().toISOString()};demoInterviews.unshift(i);return demoResponse(i,201);}
 if(parts[1]==="cases"){const cid=parts[2],c=demoCases.find(x=>x.id===cid);if(!c)return demoResponse({detail:"Demo case not found"},404);
 if(parts[3]==="consents"){const x=demoConsents[cid]||{media:false,external_ai:false,history:[]};if(method==="POST"){x[body.scope]=body.granted;x.history.push(body);demoConsents[cid]=x;}return demoResponse(x);}
 if(parts[3]==="report")return demoResponse({case:c,claims:[],metrics:{statements:0,evidence:0,potential_conflicts:0},summary:{}});
 if(parts[3]==="interviews"){if(!parts[4])return demoResponse(demoInterviews.filter(x=>x.case_id===cid));
 const i=demoInterviews.find(x=>x.id===parts[4]);if(!i)return demoResponse({detail:"Not found"},404);
 if(!parts[5])return demoResponse({...i,turns:demoTurns.filter(x=>x.interview_id===i.id),recordings:demoRecordings});
 if(parts[5].startsWith("suggestions")||parts[5]==="ai-questions"){const sw=demoUser.language==="sw";return demoResponse({notice:sw?"Mfano wa mapendekezo; si hitimisho.":"Sample questions, not conclusions.",suggestions:[{question:sw?"Eleza kilichotokea kwa maneno yako.":"Please describe what happened in your own words.",reason:"Open account"},{question:sw?"Ni kumbukumbu gani zinaweza kuhakiki maelezo haya?":"Which records can help verify this account?",reason:"Independent corroboration"}]});}
 if(parts[5]==="turns"){demoTurns.push({...body,interview_id:i.id,claim_id:"demo",id:demoId()});return demoResponse({},201);}
 }}
 return demoResponse({detail:"This action is unavailable in the offline preview. No private data is transmitted."},400);
};
'''
html=(static/'index.html').read_text()
html=re.sub(r'<link[^>]+>', '',html)
html=re.sub(r'<script defer src="[^"]+">\s*</script>', '',html)
icon='data:image/png;base64,'+base64.b64encode((static/'icon.png').read_bytes()).decode()
html=re.sub(r'/assets/icon\.png(?:\?v=[\d.]+)?',icon,html)
icon512='data:image/png;base64,'+base64.b64encode((static/'icon-512.png').read_bytes()).decode()
html=re.sub(r'/assets/icon-512\.png(?:\?v=[\d.]+)?',icon512,html)
html=html.replace('</head>','<style>'+css+'\n.demo-label{font-size:11px;background:#283b63;color:#dce7ff;text-align:center;padding:5px;}</style></head>')
html=html.replace('<div id="workspace" class="workspace" hidden>', '<div id="workspace" class="workspace" hidden>').replace('<div id="view" class="view"', '<div class="demo-label">INTERACTIVE DEMO · No microphone / AI connection</div><div id="view" class="view"')
html=html.replace('id="loginUsername" name="username"','id="loginUsername" placeholder="demo" name="username"').replace('id="loginPassword" name="password"','id="loginPassword" placeholder="demo-only" name="password"')
html=html.replace('</body>','<script>'+mock+app+'</script></body>')
payload=json.dumps(html).replace('<','\\u003c')
outer='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>HUGO Interview Intelligence — UI preview</title><style>
*{box-sizing:border-box}body{margin:0;background:#0a1020;color:#eef2ff;font-family:system-ui;padding:16px;display:grid;justify-items:center;gap:12px}header{width:min(100%,1260px);display:flex;align-items:center;justify-content:space-between;gap:10px;flex-wrap:wrap}h1{margin:0;font-size:17px}p{margin:4px 0 0;color:#a6b7d5;font-size:12px}button{background:#202c45;color:#e8efff;border:1px solid #405173;padding:9px 14px;border-radius:8px;font:inherit;font-size:12px;cursor:pointer}button[aria-pressed=true]{background:#6653bc;border-color:#8877dc}iframe{display:block;width:min(1260px,100%);height:calc(100dvh - 100px);min-height:570px;border:1px solid #34445e;border-radius:13px;background:#0b1222;box-shadow:0 12px 40px #0006}iframe.phone{width:390px;max-width:100%;height:844px;min-height:0;border:7px solid #283247;border-radius:27px}@media(max-width:500px){body{padding:0;gap:0}header{padding:9px 12px}h1{font-size:14px}p{font-size:11px}iframe,iframe.phone{width:100%;height:calc(100dvh - 88px);min-height:480px;border:0;border-radius:0}}
</style><header><div><h1>HUGO Interview Intelligence · UI preview</h1><p>Offline demo: use username demo and password demo-only. Do not use real credentials.</p></div><div><button id="desktop" aria-pressed="true">Computer</button> <button id="mobile" aria-pressed="false">Phone</button></div></header><iframe id="phone" title="Interactive UI demo"></iframe><script>const frame=document.getElementById("phone");function mode(phone){frame.classList.toggle("phone",phone);document.getElementById("desktop").setAttribute("aria-pressed",String(!phone));document.getElementById("mobile").setAttribute("aria-pressed",String(phone))}document.getElementById("desktop").onclick=()=>mode(false);document.getElementById("mobile").onclick=()=>mode(true);if(innerWidth<500)mode(true);</script><script>document.getElementById("phone").srcdoc=PAYLOAD;</script></html>'''.replace('PAYLOAD',payload)

out=Path(sys.argv[1])
out.write_text(outer)
print(out, out.stat().st_size)
