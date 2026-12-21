"""Make isolated offline phone preview from production page UI; no backend or microphone."""
from pathlib import Path
import base64,json,re,sys
root=Path(__file__).resolve().parents[1];static=root/'app/static'
css=(static/'style.css').read_text()
# Retain actual app styles, remove the old unused decorative background images from preview.
css=re.sub(r'url\("data:image/[^"]+"\)', 'none', css)
app=(static/'app.js').read_text().replace('localStorage','demoStorage')
app=app.replace("if('serviceWorker'in navigator)navigator.serviceWorker.register('/assets/sw.js',{scope:'/'}).catch(()=>{});","")
# simulation replaces only external effects; same home, setup, consent & studio rendering.
a=app.index('function recorderPanel(');b=app.index('async function evidenceView()',a)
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
a=app.index('function liveTranscriptionPanel(');b=app.index('async function interviews()',a)
app=app[:a]+'''function liveTranscriptionPanel(cid,i,c,answerForm){
 if(!c.media||!c.external_ai||readonly())return null;
 const feed=box('stack');
 return panel(L('Live Streaming Transcription','Maandishi ya moja kwa moja'),muted(L('Simulated transcription; no AI connection.','Mfano wa maandishi, hakuna muunganisho wa AI.')),btn(L('Start live transcription','Anza maandishi live'),()=>{feed.replaceChildren(p(L('I checked the inventory at nine in the morning.','Nilikagua bidhaa saa tatu asubuhi.')),btn(L('Use as answer draft','Tumia kama rasimu ya jibu'),()=>{answerForm.querySelector('textarea[name="answer"]').value=L('I checked the inventory at nine in the morning.','Nilikagua bidhaa saa tatu asubuhi.');answerForm.querySelector('textarea[name="answer"]').focus()}))},'primary'),feed);
}
'''+app[b:]
# restrict mock demo navigation to supported pages, while keeping original mobile layout
app=app.replace('const content=await views[screen]();','const content=await (["dashboard","interviews","cases"].includes(screen)?views[screen]():Promise.resolve([heading(titleFor(screen)),notice(L("This preview demonstrates the recording workflow. The full module is in the source package.","Mfano huu unaonyesha utaratibu wa kurekodi. Moduli kamili ipo kwenye source package.")),btn(L("Back to Home","Rudi mwanzo"),()=>go("dashboard"))]));')
mock='''const demoStorage={data:{},getItem(k){return this.data[k]||null},setItem(k,v){this.data[k]=v}};
const demoCases=[{id:"case1",title:"Inventory review",state:"open",description:"Example case",created_at:"2026-12-20T09:00:00"}];
let demoInterviews=[],demoConsents={},demoTurns=[],demoRecordings=[];
const demoResponse=(obj,status=200)=>new Response(JSON.stringify(obj),{status,headers:{"Content-Type":"application/json"}});
const demoId=()=>String(Date.now())+'-'+Math.random().toString(36).slice(2);
const demoUser={id:"demo",username:"Demo",role:"admin",language:"en",csrf:"demo"};
window.fetch=async(path,opts={})=>{
 const method=opts.method||"GET",body=opts.body&&typeof opts.body==="string"?JSON.parse(opts.body):{},u=String(path),parts=u.split("/");
 if(u==="/api/auth/me")return demoResponse(demoUser);
 if(u==="/api/auth/language"){demoUser.language=body.language;return demoResponse({});}
 if(u==="/api/auth/login"||u==="/api/auth/logout")return demoResponse({});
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
html=re.sub(r'/assets/icon.png\?v=[\d.]+',icon,html)
html=html.replace('</head>','<style>'+css+'\n.demo-label{font-size:11px;background:#283b63;color:#dce7ff;text-align:center;padding:5px;} .sidebar{z-index:15}</style></head>')
html=html.replace('<div id="workspace" class="workspace" hidden>', '<div id="workspace" class="workspace" hidden>').replace('<div id="view" class="view"', '<div class="demo-label">INTERACTIVE DEMO · No microphone / AI connection</div><div id="view" class="view"')
html=html.replace('</body>','<script>'+mock+app+'</script></body>')
payload=json.dumps(html).replace('<','\\u003c')
outer='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Hugo Lie Detector — mobile preview</title><style>body{margin:0;display:grid;justify-items:center;gap:12px;background:#101827;color:#eef2ff;font-family:system-ui;padding:18px;box-sizing:border-box}h1{margin:0;font-size:18px}p{margin:0;color:#a6b7d5;font-size:13px;text-align:center}iframe{display:block;width:390px;height:844px;max-width:100%;border:8px solid #283247;border-radius:28px;background:#0b1222;box-sizing:content-box;box-shadow:0 10px 45px #0008}@media(max-width:480px){body{padding:0;gap:0}h1,p{display:none}iframe{width:100vw;height:100dvh;border:none;border-radius:0}}</style><h1>Hugo Lie Detector · Mobile preview</h1><p>Tap Record audio / video, enter a fictional briefing, then try consent and sample recording.</p><iframe id="phone" title="Mobile demo"></iframe><script>document.getElementById("phone").srcdoc=PAYLOAD;</script></html>'''.replace('PAYLOAD',payload)
out=Path(sys.argv[1]);out.write_text(outer)
print(out, out.stat().st_size)
