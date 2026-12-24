const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const elements = {}, leases = [];
let joinAck, now = 0;
const socket = {
  connected: true,
  timeout() { return this; },
  emit(event, ...args) {
    if (event === 'join_player') joinAck = args[1];
    if (event === 'playback_lease') leases.push(args[0]);
  }
};
const context = vm.createContext({
  document: {querySelector: key => elements[key] ??= {pause() {}}},
  io: () => socket, performance: {now: () => now}, setInterval() {},
  deviceId: 'a', deviceName: 'Alice', location: {pathname: '/'},
  showOwnership() {}, applyPrayerStatus() {}
});
const run = code => vm.runInContext(code, context);
run(fs.readFileSync('gomusic/web/static/player-state.js', 'utf8'));
run('joinPlayback(); applyOwnership({is_master:true})');
leases.shift()(null, true);
joinAck({is_master:false});
assert.equal(run('isMaster'), true, 'a late join acknowledgement must not demote the new owner');

run('renewLease(); applyOwnership({is_master:false})');
leases.shift()(null, true);
assert.equal(run('audio.muted && !isMaster'), true);
run('applyOwnership({is_master:true})');
leases.shift()(null, true);
now = 5001;
run('checkLease()');
assert.equal(run('audio.muted && !isMaster'), true);
