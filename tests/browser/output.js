const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const code=fs.readFileSync('gomusic/web/static/output.js','utf8');
const events={}, nodes={}, saved=new Map();
const select=nodes['#audio-output']={
  options:[], replaceChildren(...items){this.options=items}, add(option){this.options.push(option)},
  get selectedOptions(){return this.options.filter(o=>o.value===this.value)}
};
const devices=[{kind:'audiooutput',deviceId:'office',label:'Office speaker'}];
let sink, stopped=false;
class Audio{
  async setSinkId(id){sink=id}
  async play(){assert.equal(this.src,'/static/test-tone.wav')}
}
const context={
  document:{querySelector(key){if(key==='#audio')return nodes[key];return nodes[key]??={}}},
  navigator:{mediaDevices:{enumerateDevices:async()=>devices,
    getUserMedia:async()=>({getTracks:()=>[{stop(){stopped=true}}]})}},
  Audio,Option:class {constructor(text,value){this.textContent=text;this.value=value}},
  localStorage:{getItem:k=>saved.get(k),setItem:(k,v)=>saved.set(k,v)},
  addEventListener:(type,fn)=>events[type]=fn
};
context.window={parent:{document:context.document}};
async function check(){
  vm.runInNewContext(code,context);
  await events['room-admin']();
  assert.equal(select.options[1].textContent,'Office speaker');
  assert.equal(stopped,false);
  await nodes['#audio-reveal'].onclick();
  assert.equal(stopped,true);
  select.value='office';
  await nodes['#audio-test'].onclick();
  assert.equal(sink,'office');
  assert.equal(saved.size,0);
  await nodes['#audio-save'].onclick();
  assert.equal(saved.get('gomusicAudioOutput'),'office');
  nodes['#audio']=new Audio();
  sink=null;
  vm.runInNewContext(code,context);
  assert.equal(sink,'office');
  saved.clear();
  events.storage({key:'gomusicAudioOutput'});
  assert.equal(sink,'');
  delete nodes['#audio'];
  context.navigator.mediaDevices=undefined;
  vm.runInNewContext(code,context);
  await events['room-admin']();
  assert.equal(select.disabled,true);
  assert.match(nodes['#audio-status'].textContent,/system sound settings/);
}
check().catch(error=>{console.error(error);process.exitCode=1});
