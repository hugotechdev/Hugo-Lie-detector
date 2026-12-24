import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const preview=fs.readFileSync(process.argv[2],'utf8');
const raw=JSON.parse(preview.split('.srcdoc=')[1].split(';</script>')[0]);
let script=raw.split('<script>').at(-1).split('</script>')[0].replace(/start\(\)\.catch\(\s*\(\)\s*=>\s*showLogin\(\)\s*\);/,'');
class Node {
 constructor(tag='div',text=''){this.tagName=tag;this.children=[];this._text=String(text);this.dataset={};this.hidden=false;this.attributes={};this.className='';this.events={};this.classList={add:n=>{this.className+=' '+n},remove:n=>{this.className=this.className.replace(n,'')}}}
 set textContent(x){this._text=String(x);this.children=[]}
 get textContent(){return this._text+this.children.map(x=>x.textContent).join(' ')}
 append(...xs){for(const n of xs){if(n instanceof Node)this.children.push(n);else if(typeof n==='string')this.children.push(new Node('#text',n));else throw Error('Invalid element '+n)}}
 replaceChildren(...xs){this._text='';this.children=[];this.append(...xs)}
 get firstChild(){return this.children[0]}
 addEventListener(k,v){this.events[k]=v}
 setAttribute(k,v){this.attributes[k]=v}
 querySelector(tag){for(const c of this.children){if(c.tagName===tag)return c;const n=c.querySelector(tag);if(n)return n}return null}
 showModal(){this.open=true}
 close(){this.open=false}
 reset(){}
}
const ids=new Map(),document={documentElement:new Node('html'),getElementById:id=>{if(!ids.has(id))ids.set(id,new Node('div'));return ids.get(id)},createElement:t=>new Node(t),createTextNode:t=>new Node('#text',t)};
const context=vm.createContext({document,Node,Response,FormData,URL,navigator:{},window:{addEventListener(){},scrollTo(){}},setTimeout:()=>{},clearTimeout:()=>{},confirm:()=>true,console});
script+='\n globalThis.fetch=window.fetch;globalThis.verify=async()=>{auth=demoUser;csrf=auth.csrf;lang="en";await refreshCases();await render();if(!$("#view".slice(1)).textContent.includes("Record audio"))throw Error("Home not rendered");const r=await api("/api/interviews/quick","POST",{title:"Preview fixture",objective:"Clarify inventory",context:"Demo",mode:"audio",case_id:null});await refreshCases();selected=r.case_id;activeInterview=r.id;screen="interviews";await render();let view=$("view").textContent;if(!view.includes("Record consent"))throw Error("Consent not shown");await api("/cases/"+selected+"/consents","POST",{scope:"media",granted:true,statement:"Demo consent"});await api("/cases/"+selected+"/consents","POST",{scope:"external_ai",granted:true,statement:"Demo consent"});await render();return $("view").textContent;};';
vm.runInContext(script,context);
const view=await context.verify();
assert.ok(view.includes('Start interview')&&view.includes('Voice signal')&&view.includes('NEXT QUESTION'));
assert.ok(view.includes('No microphone or camera is accessed'));
console.log('Offline preview DOM: home, quick interview, consent, audio controls and simulated live transcription passed.');
