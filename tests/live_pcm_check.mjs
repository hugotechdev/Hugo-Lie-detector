import fs from 'node:fs';
import vm from 'node:vm';
import assert from 'node:assert/strict';
const source=fs.readFileSync('app/static/live-pcm.js','utf8');
for(const rate of [24000,44100,48000]){
 let Processor,packets=[];
 const ctx=vm.createContext({sampleRate:rate,ArrayBuffer,DataView,Math,
 AudioWorkletProcessor:class{constructor(){this.port={postMessage:(x)=>packets.push(x),onmessage:null}}},
 registerProcessor:(name,p)=>{assert.equal(name,'hld-pcm');Processor=p}});
 vm.runInContext(source,ctx);
 const instance=new Processor();
 // 1.05 seconds, non-multiple of 100 ms to exercise trailing flush.
 const total=Math.round(rate*1.05);
 for(let offset=0;offset<total;offset+=128){
  const vals=new Float32Array(Math.min(128,total-offset)).fill(.5);
  assert.equal(instance.process([[vals]]),true);
 }
 instance.port.onmessage({data:{type:'flush'}});
 const binary=packets.filter(x=>x instanceof ArrayBuffer);
 const bytes=binary.reduce((sum,x)=>sum+x.byteLength,0);
 assert.equal(bytes,25200*2,'exact output sample count');
 for(const p of binary){
  const view=new DataView(p);
  for(let i=0;i<p.byteLength;i+=2)assert.equal(view.getInt16(i,true),16384);
 }
 assert.equal(packets.at(-1).type,'flushed');
 assert.equal(instance.process([[new Float32Array(128)]]),false);
 console.log('PASS PCM16 resampling '+rate+' → 24000 Hz, trailing flush');
}
