const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const nodes = {};
const $ = key => nodes[key] ??= {querySelectorAll: () => [], setAttribute() {}};
const calls = [];
let rejectQueue = true;
const context = vm.createContext({
  $, esc:String, fmt:String, URLSearchParams, tracks: [], deviceId: 'guest', toast() {},
  async api(url, options) {
    calls.push([url, options]);
    if (url.startsWith('/api/tracks?')) return [8, 4, 7];
    if (rejectQueue) throw Error('Unavailable');
  }
});
for (const name of ['library', 'selection']) {
  vm.runInContext(fs.readFileSync('gomusic/web/static/'+name+'.js','utf8'), context);
}
async function check() {
  const song={title:'Track',artist:'Artist',duration:216,id:5};
  assert.doesNotMatch(context.trackRow(song),/duration-warning/);
  assert.ok(context.trackRow(song).includes('<small>Artist · 216</small>'));
  assert.ok(context.trackRow({...song,album:'  '}).includes('<small>Artist · 216</small>'));
  assert.ok(context.trackRow({...song,album:'Homesick'}).includes('<small>Artist · Homesick · 216</small>'));
  assert.match(context.trackRow({...song,catalog_duration:229}),/Duration mismatch \(catalog 229\)/);
  const suggested={...song,suggested_title:'<unsafe>'};
  assert.match(context.trackRow(suggested),/data-tool-path="\/library\/edit" data-edit-id="5">Title suggestion/);
  assert.doesNotMatch(context.trackRow(suggested),/<unsafe>/);
  $('#select-songs').onclick();
  assert.doesNotMatch(context.trackRow(suggested),/Title suggestion/);
  const pick = (value, checked) => $('#tracks').onchange({target: {type: 'checkbox', value, checked}});
  pick('4', true);
  pick('2', true);
  assert.equal(calls.length, 0);
  $('#search').value = 'New artist';
  await $('#select-filtered').onclick();
  assert.equal(new URLSearchParams(calls[0][0].split('?')[1]).get('q'), 'New artist');
  pick('8', false);
  pick('8', true);
  assert.equal($('#selected-count').textContent, '4 selected');
  await $('#queue-selected').onclick();
  assert.equal($('#song-actions').hidden, false);
  assert.equal($('#selection-status').textContent, 'Unavailable');
  rejectQueue = false;
  await $('#queue-selected').onclick();
  assert.equal(calls.length, 3);
  for (const [url, options] of calls.slice(1)) {
    assert.equal(url, '/api/queue');
    assert.deepEqual(JSON.parse(options.body), {track_ids: [4, 2, 7, 8], device_id: 'guest'});
  }
  assert.equal($('#song-actions').hidden, true);
  $('#select-songs').onclick();
  assert.equal($('#selected-count').textContent, '0 selected');
  $('#cancel-selection').onclick();
  assert.equal($('#select-songs').textContent, 'Select');
}
check().catch(error => {console.error(error); process.exitCode = 1});
