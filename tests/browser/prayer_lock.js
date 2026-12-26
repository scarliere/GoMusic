const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const noop = () => {};
const elements = {}, handlers = {}, timers = new Map(), intervals = [];
const document = {
  addEventListener: noop,
  querySelector(key) {
    return elements[key] ??= {classList: {toggle: noop}, append: noop, after: noop};
  }
};
const audio = document.querySelector('#audio');
let starts = 0;
Object.assign(audio, {
  paused: true, src: '', getAttribute: () => audio.src,
  play() { starts++; return Promise.resolve(); },
  pause() { audio.paused = true; }
});
const context = vm.createContext({
  location:{pathname:"/"},document, performance, io: () => ({connected:true, timeout(){return this}, on(name, handler) { handlers[name] = handler; }, emit(name, ack) { if(name==='playback_lease')ack(null,true); }}),
  setTimeout(fn,ms){timers.set(fn,ms);return fn}, clearTimeout(fn){timers.delete(fn)}, setInterval(fn,ms){intervals.push(ms)}, requestAnimationFrame: noop, addEventListener: noop,
  fetch: () => new Promise(noop)
});
for(const script of ['player-state', 'library', 'queue', 'auto-dj', 'devices', 'app'])
  vm.runInContext(fs.readFileSync('gomusic/web/static/'+script+'.js','utf8'),context);
vm.runInContext("queue=[{filename:'test.mp3'}]", context);
handlers.playback_ownership({is_master:true, prayer_locked:true, prayer_name:'Test', state:null});
assert.equal(starts, 0);
assert.equal(elements['#play'].disabled, true);
handlers.player_state({track:{filename:'test.mp3'}, paused:false});
assert.equal(starts, 0);
handlers.prayer_status({locked:false});
elements['#play'].onclick();
assert.equal(starts, 1);
handlers.prayer_status({active:false,locked:false});
assert.equal(elements['#prayer-banner'].hidden,true);
assert.equal(elements['a[href="/settings/prayer"]'].hidden,true);
assert.equal(elements['#play'].disabled,false);
handlers.prayer_status({active:true,locked:false,enabled:false});
assert.equal(elements['#prayer-banner'].hidden,false);
assert.equal(elements['a[href="/settings/prayer"]'].hidden,false);

assert.ok(!intervals.includes(30000));
const schedule={active:true,enabled:false,locked:false,server_now:'2026-12-26T15:58:00+08:00',
  next:{at:'2026-12-26T16:00:00+08:00',time:'16:00',prayer:'Test',day:'today'}};
handlers.prayer_status(schedule);
assert.ok([...timers.values()].includes(121000));
handlers.prayer_status({active:false,locked:false});
assert.ok(![...timers.values()].includes(121000));
handlers.prayer_status({...schedule,server_now:'2026-12-26T23:59:00+08:00',next:null});
assert.ok([...timers.values()].includes(61000));
