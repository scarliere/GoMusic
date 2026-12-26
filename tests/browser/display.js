const assert=require('node:assert/strict');
const fs=require('node:fs'),vm=require('node:vm');
const nodes={},noop=()=>{};
const classes=new Set();
const document={
  body:{classList:{add:name=>classes.add(name),remove:name=>classes.delete(name)}},
  addEventListener:noop,
  querySelector(key){
    return nodes[key]??={
      showModal(){this.open=true},
      close(){this.open=false;this.onclose()},
      removeAttribute(name){delete this[name]},
      replaceChildren(...items){this.children=items}
    };
  },
  createElement(){return {append(title){this.title=title}}}
};
const socket={connected:true,on:noop,emit(){assert.fail('Display sent a playback command')}};
const ctx=vm.createContext({document,io:()=>socket,setInterval:noop,performance:{now:()=>3000}});
for(const file of ['player-state','display']){
  vm.runInContext(fs.readFileSync('gomusic/web/static/'+file+'.js','utf8'),ctx);
}
vm.runInContext(`
  current={title:'First song',artist:'Singer',duration:120};
  remotePlayback={time:30,received:1000,paused:false};
  queue=[{title:'Second song',artist:'Band'}];
  autoDJ=true;
`,ctx);
async function check(){
  for(let i=0;i<3;i++){
    await nodes['#open-display'].onclick();
    assert.ok(classes.has('display-open'));
    assert.equal(nodes['#display-title'].textContent,'First song');
    assert.equal(nodes['#display-time'].textContent,'0:32');
    assert.equal(nodes['#display-queue'].children[0].title,'Second song');
    assert.equal(nodes['#display-dj'].textContent,'Auto DJ on');
    assert.equal(nodes['#display-invite'].hidden,true);
    assert.equal(vm.runInContext('isMaster',ctx),false);
    nodes['#close-display'].onclick();
    assert.ok(!classes.has('display-open'));
    assert.equal(nodes['#display'].open,false);
  }
  vm.runInContext("prayerStatus={locked:true,lock_prayer:'Zohor',resume_at:new Date(Date.now()+60000)}",ctx);
  await nodes['#open-display'].onclick();
  assert.match(nodes['#display-status'].textContent,/Zohor.*Resumes in/);
  assert.equal(nodes['#display-time'].textContent,'0:30');
}
async function guestCheck(){
  const events={};
  let reply;
  const guestSocket={...socket,emit(event,callback){
    assert.equal(event,'display_qr');
    reply=callback;
  },on(event,listener){(events[event]??=[]).push(listener)}};
  const emit=(event,data)=>events[event].forEach(listener=>listener(data));
  const button=nodes['#open-display'];
  button.hidden=true;
  nodes['#display'].close();
  delete nodes['#display-qr'];
  const guest=vm.createContext({document,io:()=>guestSocket,setInterval:noop,performance:{now:()=>0}});
  for(const file of ['player-state','display']){
    vm.runInContext(fs.readFileSync('gomusic/web/static/'+file+'.js','utf8'),guest);
  }
  emit('playback_ownership',{is_master:true,assigned_playback:false});
  await button.onclick();
  assert.equal(nodes['#display'].open,false);
  for(const loss of ['playback_ownership','disconnect']){
    emit('playback_ownership',{is_master:true,assigned_playback:true});
    assert.equal(button.hidden,false);
    await button.onclick();
    assert.equal(nodes['#display'].open,true);
    reply('data:image/png;base64,test');
    nodes['#display-qr'].onload();
    assert.equal(nodes['#display-invite'].hidden,false);
    emit('room_name','New room');
    assert.equal(nodes['#display-invite'].hidden,true);
    assert.ok(classes.has('display-open'));
    emit(loss,{is_master:false});
    assert.ok(!classes.has('display-open'));
    reply('stale');
    assert.equal(nodes['#display-qr'].src,undefined);
    assert.equal(button.hidden,true);
    assert.equal(nodes['#display'].open,false);
  }
}
check().then(guestCheck).catch(error=>{console.error(error);process.exitCode=1});
