import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const source=fs.readFileSync('app/static/public.js','utf8');
class Element{constructor(){this.dataset={};this.attributes={};this.classList={add(){},remove(){}}}setAttribute(k,v){this.attributes[k]=v}removeAttribute(k){delete this.attributes[k];if(k==='href')delete this.href}}
const ids=new Map();const document={documentElement:{},querySelectorAll:()=>[],getElementById:id=>{if(!ids.has(id))ids.set(id,new Element());return ids.get(id)}};
let data={status:'ok',android:null,ios:null};
const c=vm.createContext({document,localStorage:{getItem:()=>null,setItem(){}},fetch:async()=>({ok:true,json:async()=>data})});
vm.runInContext(source,c);
await vm.runInContext('checkReleases()',c);
assert.equal(ids.get('androidDownload').attributes['aria-disabled'],'true');
assert.equal(ids.get('androidDownload').href,undefined);
data={status:'ok',android:{version:'4.1.0',url:'https://example.invalid'},ios:{version:'4.1.0'}};
await vm.runInContext('checkReleases()',c);
assert.equal(ids.get('androidDownload').href,'/download/android');
assert.equal(ids.get('iosDownload').href,'/download/ios');
ids.get('publicLang').onclick();assert.equal(document.documentElement.lang,'sw');assert.equal(ids.get('androidDownload').textContent,'Pakua APK');
data={status:'unavailable',android:null,ios:null};await vm.runInContext('checkReleases()',c);assert.equal(ids.get('androidDownload').href,undefined);
console.log('PASS public landing: unavailable, published links, bilingual language and failed release discovery');
