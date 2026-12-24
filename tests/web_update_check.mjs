import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const src=fs.readFileSync('app/static/app.js','utf8');
const code=src.slice(src.indexOf('const WEB_VERSION'),src.indexOf('const nav '));
let reloads=0,toasts=0,version='5.4.2',available=true,confirmNext=true;
const nodes={webUpdate:{hidden:true},webUpdateText:{},webUpdateReload:{}};
const c=vm.createContext({$:id=>nodes[id],L:(en,sw)=>en,stream:null,liveSession:null,studioActive:null,
 fetch:async()=>{if(!available)throw Error('offline');return {ok:true,json:async()=>({status:'ok',version})}},
 toast:()=>toasts++,confirm:()=>confirmNext,window:{location:{reload:()=>reloads++}}});
vm.runInContext(code,c);
assert.equal(vm.runInContext("newerWebVersion('3.10.0','3.9.9')",c),true);
assert.equal(vm.runInContext("newerWebVersion('5.0.0','5.0.0')",c),false);
assert.equal(vm.runInContext("newerWebVersion('3.4.0-beta','5.0.0')",c),false);
await vm.runInContext('checkWebUpdate()',c);
assert.equal(nodes.webUpdate.hidden,false);
assert.equal(nodes.webUpdateText.textContent,'New update available');
available=false;await vm.runInContext('checkWebUpdate()',c);assert.equal(nodes.webUpdate.hidden,false);
c.stream={};vm.runInContext('applyWebUpdate()',c);assert.equal(reloads,0);assert.equal(toasts,1);
c.stream=null; c.studioActive={hasUnsaved:()=>true};vm.runInContext('applyWebUpdate()',c);assert.equal(reloads,0);
c.studioActive=null;confirmNext=false;vm.runInContext('applyWebUpdate()',c);assert.equal(reloads,0);
confirmNext=true;vm.runInContext('applyWebUpdate()',c);assert.equal(reloads,1);
available=true;version='5.4.1';await vm.runInContext('checkWebUpdate()',c);assert.equal(nodes.webUpdate.hidden,true);
console.log('PASS web update notice: newer version, offline, recording guard, manual confirmation and same version');
