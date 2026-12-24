// Basic DOM-construction smoke test against an isolated local API.
// Not a graphical browser or full interaction test.
import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const base=process.env.TIA_TEST_URL||'http://127.0.0.1:8766';
class Node {
 constructor(tag='div',text=''){this.tagName=tag;this.children=[];this._text=String(text);this.dataset={};this.attributes={};this.className='';this.hidden=false;this.events={};this.classList={add:n=>{this.className+=' '+n},remove:n=>{this.className=this.className.replace(n,'')}}}
 set textContent(x){this._text=String(x);this.children=[]}
 get textContent(){return this._text+this.children.map(x=>x.textContent).join(' ')}
 append(...nodes){for(const n of nodes){if(n instanceof Node)this.children.push(n);else if(typeof n==='string')this.children.push(new Node('#text',n));else throw Error('Invalid element child '+String(n))}}
 replaceChildren(...nodes){this._text='';this.children=[];this.append(...nodes)}
 get firstChild(){return this.children[0]}
 get isConnected(){return true}
 play(){return Promise.resolve()}
 addEventListener(name,fn){this.events[name]=fn}
 setAttribute(k,v){this.attributes[k]=v}
 querySelector(tag){for(const c of this.children){if(c.tagName===tag)return c;const nested=c.querySelector(tag);if(nested)return nested}return null}
 getContext(){return null}
 showModal(){this.open=true}
 close(){this.open=false}
 reset(){}
}
const ids=new Map();
const document={documentElement:new Node('html'),getElementById:id=>{if(!ids.has(id))ids.set(id,new Node('div'));return ids.get(id)},createElement:t=>new Node(t),createTextNode:t=>new Node('#text',t)};
let cookie='';
const request=async(path,opts={})=>{
 const h=new Headers(opts.headers||{});if(cookie)h.set('cookie',cookie);
 const r=await fetch(base+path,{...opts,headers:h});
 const sc=r.headers.get('set-cookie');if(sc)cookie=sc.split(';')[0];
 return r;
};
const context=vm.createContext({window:{addEventListener(){},scrollTo(){}},document,Node,localStorage:{getItem(){return null},setItem(){}},navigator:{},matchMedia:()=>({matches:false}),fetch:request,FormData,Headers,URL,setTimeout:()=>{},clearTimeout:()=>{},confirm:()=>true,console});
let source=['app','camera','device','conversation'].map(f=>fs.readFileSync('app/static/'+f+'.js','utf8')).join('\n').replace(/^'use strict';$/gm,'').replace(/start\(\)\.catch\(\s*\(\)\s*=>\s*showLogin\(\)\s*\);/,'');
source+='\n globalThis.test={api,request:api,async accept(me){csrf=me.csrf;await api("/api/auth/terms","POST",{version:me.terms_version})},render,async init(username="hugotech",password="demo-local-test-password"){await api("/api/auth/login","POST",{username,password});auth=await api("/api/auth/me");csrf=auth.csrf;lang="en";await refreshCases();},async set(v,cid,chatId,interviewId,result,language="en"){lang=language;screen=v;selected=cid;activeChat=chatId;activeInterview=interviewId;activeResult=result;await refreshCases();await render();return $("view").textContent}, audit(){let buttons=0,submits=0;function walk(node){if(node.tagName==="button"){buttons++;if(node.type==="submit"){submits++;}}for(const c of node.children)walk(c)}walk($("view"));return {buttons,submits}}};';
vm.runInContext(source,context);
const t=context.test;
await t.init();const a=await t.api('/cases','POST',{title:'DOM-test fixture',description:'Synthetic'});
const cid=a.id;
await t.api('/cases/'+cid+'/claims','POST',{text:'I left the office at 17:00',source:'Fixture',speaker:'A',event_date:'2026-12-20'});
await t.api('/cases/'+cid+'/claims','POST',{text:'I arrived home at 16:30',source:'Fixture',speaker:'A',event_date:'2026-12-20'});
const fd=new FormData();fd.append('file',new Blob(['A synthetic evidence statement.'],{type:'text/plain'}),'fixture.txt');await t.api('/cases/'+cid+'/evidence','POST',fd);
const inv=await t.api('/cases/'+cid+'/interviews','POST',{title:'Synthetic interview'});
await t.api('/cases/'+cid+'/interviews/'+inv.id+'/turns','POST',{question:'What happened?',answer:'Synthetic response'});
const chat=await t.api('/api/chats','POST',{title:'Test chat',case_id:cid});
await t.api('/api/chats/'+chat.id+'/messages','POST',{text:'How does evidence work?',language:'en'});
const result=await t.api('/cases/'+cid+'/analyse','POST',{focus:'all',language:'en'});
await t.api('/cases/'+cid+'/consents','POST',{scope:'media',granted:true,statement:'Synthetic participant consent for DOM test.'});
await t.api('/cases/'+cid+'/consents','POST',{scope:'external_ai',granted:true,statement:'Synthetic external consent for DOM test.'});
const screens={dashboard:'Record audio',cases:'DOM-test fixture',interviews:'Synthetic interview',evidence:'fixture.txt',analysis:'Potential inconsistencies',reports:'Last saved analysis',chat:'Test chat',knowledge:'Source registry',account:'Security',admin:'User management'};
for(const [screen,expect] of Object.entries(screens)){
 const text=await t.set(screen,cid,chat.id,inv.id,result);
 assert.ok(text.includes(expect),screen+': '+text.slice(0,160));
 assert.ok(!text.includes('[object Object]'),screen+' invalid rendering');
 if(screen==='interviews')assert.ok(text.includes('Start recording')&&text.includes('Who is in the room')&&text.includes('Open report'));
 const en=t.audit();assert.ok(en.buttons>0,screen+' missing buttons');
 const sw=await t.set(screen,cid,chat.id,inv.id,result,'sw');assert.ok(sw.trim()&&!sw.includes('[object Object]'),screen+' invalid SW');const swAudit=t.audit();assert.equal(swAudit.buttons,en.buttons,screen+' buttons differ by language');
 console.log('PASS DOM construction: '+screen+' EN/SW, '+en.buttons+' controls');
}
// Camera selection and preview lifecycle with synthetic browser media devices.
const calls=[],stopped=[];
context.navigator.mediaDevices={getUserMedia:async c=>{
 calls.push(c);const mode=c.video.facingMode.exact||c.video.facingMode.ideal;
 const track={getSettings:()=>({facingMode:mode,deviceId:mode+'-camera'}),stop:()=>stopped.push(mode)};
 return {getTracks:()=>[track],getVideoTracks:()=>[track]};
}};
const vid=await t.api('/cases/'+cid+'/interviews','POST',{title:'Synthetic video interview',mode:'video'});
await t.set('interviews',cid,null,vid.id,null,'en');
function findButton(root,name){if(root.tagName==='button'&&root.textContent===name)return root;for(const child of root.children){const b=findButton(child,name);if(b)return b}return null}
const view=ids.get('view');
assert.ok(findButton(view,'Preview camera'));
assert.ok(findButton(view,'Switch camera'));
assert.equal(calls.length,0,'camera opened before action');
await findButton(view,'Preview camera').events.click();
assert.equal(calls[0].video.facingMode.ideal,'environment');
assert.equal(calls[0].audio,false,'preview must not request microphone');
await findButton(view,'Switch camera').events.click();
assert.equal(calls[1].video.facingMode.exact,'user');
assert.deepEqual(stopped,['environment']);
await t.set('dashboard',cid,null,null,null,'en');
assert.deepEqual(stopped,['environment','user']);
console.log('PASS mocked rear-to-front camera preview, no microphone, release on navigation');
await t.api('/cases/'+cid,'DELETE');
const user='enterprise-dom-'+Date.now();
const o=await t.api('/api/commercial/organizations','POST',{name:'Enterprise DOM fixture',kind:'company',contact:'test@example.invalid',username:user,password:'fictional-enterprise-password'});
await t.api('/api/commercial/organizations/'+o.id,'PATCH',{status:'active',plan:'Business'});
for(const language of ['en','sw']){
 const text=await t.set('commercial',null,null,null,null,language);
 assert.match(text,/Enterprise DOM fixture/);assert.ok(t.audit().buttons>=3);console.log('PASS commercial '+language);
}
await t.request('/api/auth/login','POST',{username:user,password:'fictional-enterprise-password'});
const me=await t.request('/api/auth/me');
await t.accept(me);
await t.init(user,'fictional-enterprise-password');
const branch=await t.api('/api/workspace/branches','POST',{name:'Fixture Branch'});
await t.api('/api/workspace/departments','POST',{name:'Fixture Department',branch_id:branch.id});
for(const language of ['en','sw']){
 const text=await t.set('team',null,null,null,null,language);
 assert.match(text,/Fixture Branch/);assert.match(text,/Fixture Department/);assert.ok(t.audit().buttons>=3);console.log('PASS organization '+language);
}

console.log('24/24 bilingual page construction checks passed (12 pages in each language); browser layout not covered.');
