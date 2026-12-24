const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const noop = () => {};
const elements = {}, handlers = {};
const document = {
  addEventListener: noop, createElement:()=>({innerHTML:""}),
  querySelector(key) {
    return elements[key] ??= {classList: {toggle: noop, remove:noop}, append: noop, after: noop};
  }
};
const removed=[], states=[];
let delayedPick;
let now = 0, picks = 0, blocked = true;
const audio = document.querySelector('#audio');
Object.assign(audio, {
  paused:true, src:'', getAttribute:()=>audio.src,
  play() {
    if(blocked)return Promise.reject(new Error('autoplay'));
    audio.paused=false;
    return Promise.resolve();
  },
  pause(){audio.paused=true}, removeAttribute(){audio.src=''}, load:noop
});
const socket = {
  connected:true, timeout(){return this},
  on(name, handler){handlers[name]=handler},
  emit(name, value, ack){
    if(name==='player_state')states.push(value);
    if(name==='playback_lease')value(null,true);
    if(name==='dj_next'&&picks===3){delayedPick=value;return}
    if(name==='dj_next')value(null,{filename:'pick'+(++picks)+'.mp3'});
    if(name==='set_auto_dj'){handlers.auto_dj(value);ack(null,true)}
    if(name==='reconnect_bluetooth')assert.fail('Unexpected speaker reconnection');
  }
};
const context=vm.createContext({
  location:{pathname:"/"},document, performance:{now:()=>now}, io:()=>socket, setTimeout:noop, setInterval:noop,
  requestAnimationFrame:noop, addEventListener:noop, fetch:(url,options)=>{
    if(options?.method!=='DELETE')return new Promise(noop);
    removed.push(url);
    return Promise.resolve({ok:true,status:204});
  }
});
for(const script of ['player-state', 'library', 'queue', 'auto-dj', 'devices', 'app'])
  vm.runInContext(fs.readFileSync('gomusic/web/static/'+script+'.js','utf8'),context);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
async function check(){
  vm.runInContext('queueReady=true',context);
  handlers.playback_ownership({is_master:true,prayer_locked:false,state:null,auto_dj:false});
  const slider=elements['#auto-dj'];
  assert.equal(picks,0);
  slider.checked=true;
  slider.onchange({target:slider});
  await tick();
  assert.equal(audio.src,'/media/pick1.mp3');
  assert.equal(elements['#resume-audio'].hidden,false);
  assert.equal(states.some(state=>state.started),false);
  blocked=false;
  elements['#resume-audio'].onclick();
  assert.equal(audio.paused,false);
  audio.onplaying();
  assert.equal(states.at(-1).started,true);
  assert.equal(states.at(-1).track.from_dj,true);
  const playId=states.at(-1).track.play_id;
  assert.ok(playId);
  handlers.auto_dj(false);
  assert.equal(audio.paused,false);
  await audio.onended();
  assert.equal(audio.src,'');
  handlers.prayer_status({locked:true, lock_prayer:'Test'});
  handlers.auto_dj(true);
  await tick();
  assert.equal(picks,1);
  handlers.prayer_status({locked:false});
  await tick();
  assert.equal(picks,2);
  assert.equal(audio.paused,false);
  const first={id:1,filename:'first.mp3',added_by:'Sam'}, second={id:2,filename:'second.mp3'};
  handlers.queue_changed([first]);
  await tick();
  assert.equal(audio.src,'/media/pick2.mp3');
  assert.equal(audio.paused,false);
  assert.deepEqual(removed,[]);
  handlers.queue_changed([first,second]);
  handlers.player_state({track:{filename:'pick2.mp3',from_dj:true},time:30,paused:false});
  assert.equal(audio.paused,false);
  assert.deepEqual(removed,[]);
  await audio.onended();
  assert.equal(audio.src,'/media/first.mp3');
  audio.onplaying();
  assert.equal(states.at(-1).track.added_by,'Sam');
  assert.notEqual(states.at(-1).track.play_id,playId);
  handlers.queue_changed([second]);
  assert.equal(audio.src,'/media/first.mp3');
  await audio.onended();
  assert.equal(audio.src,'/media/second.mp3');
  handlers.queue_changed([]);
  assert.equal(audio.src,'/media/second.mp3');
  assert.equal(picks,2);
  await audio.onended();
  assert.equal(audio.src,'/media/pick3.mp3');
  assert.deepEqual(removed,['/api/queue/1','/api/queue/2']);
  const pending=audio.onended();
  handlers.queue_changed([first]);
  await tick();
  assert.equal(audio.src,'/media/first.mp3');
  delayedPick(null,{filename:'late.mp3'});
  await pending;
  assert.equal(audio.src,'/media/first.mp3');
  now=6000;
  audio.ontimeupdate();
  assert.equal(audio.paused,true);
  assert.equal(audio.muted,true);
}
check().catch(error=>{console.error(error);process.exitCode=1});
