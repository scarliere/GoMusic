const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const nodes={},events={},pending=[];
let timer,delay;
const document={
  createElement:()=>({dataset:{},style:{},append(...values){this.values=values}}),
  querySelector:key=>nodes[key]??={},
  addEventListener:(name,fn)=>events[name]=fn
};
const ctx=vm.createContext({
  document,window:{frameElement:{}},AbortController,
  setTimeout:(fn,ms)=>{delay=ms;return timer=fn},clearTimeout:()=>timer=null,
  addEventListener:document.addEventListener,
  fetch:(url,options)=>new Promise(resolve=>pending.push({url,signal:options.signal,
    finish:stats=>resolve({ok:true,json:async()=>stats})}))
});
vm.runInContext(fs.readFileSync('gomusic/web/static/admin.js','utf8'),ctx);
async function check(){
  const initial=ctx.refreshArtworkProgress();
  assert.equal(pending[0].url,'/api/admin/artwork');
  pending[0].finish({total:10,albums_pending:3,found:6,missing:2,pending:1,delayed:1,available:true,online:true,current:'Track A'});
  await initial;
  assert.equal(nodes['#art-progress'].value,8);
  assert.equal(nodes['#art-albums'].textContent,'3');
  assert.equal(nodes['#art-summary'].textContent,'8 of 10 checked · 80%');
  assert.equal(nodes['#art-activity'].textContent,'Checking Track A');
  const next=timer();
  events['gomusic-hide']();
  assert.equal(pending[1].signal.aborted,true);
  pending[1].finish({total:0});
  await next;
  assert.equal(timer,null);
  assert.equal(nodes['#art-progress'].value,8);
  events.visibilitychange();
  assert.equal(pending.length,2);

  nodes['#controls'].hidden=false;
  nodes['#playback-log'].open=true;
  const list=document.querySelector('#playback-events');
  list.replaceChildren=(...rows)=>list.rows=rows;
  const diagnostics=nodes['#playback-log'].ontoggle();
  assert.equal(pending[2].url,'/api/admin/playback-diagnostics');
  pending[2].finish({connected:2,owner:'Mac',renewal_age:5.2,host_connected:true,prefer_host:true,
    events:[{at:1700000000000,detail:'Mac → <Phone>'}]});
  await diagnostics;
  assert.equal(nodes['#playback-health'].textContent,'Mac · Renewal delayed');
  assert.equal(list.rows[0].values[1],'Mac → <Phone>');
  const refresh=timer();
  nodes['#playback-log'].open=false;
  await nodes['#playback-log'].ontoggle();
  assert.equal(pending[3].signal.aborted,true);
  pending[3].finish({events:[]});
  await refresh;
  assert.equal(timer,null);
  assert.equal(list.rows.length,1);
  const log=nodes['#art-history'];
  const output=document.querySelector('#art-events');
  output.children=[];
  output.replaceChildren=(...rows)=>output.children=rows;
  log.open=true;
  nodes['#art-search'].value='A & B';
  const history=log.ontoggle();
  assert.equal(pending[4].url,'/api/admin/artwork?log=A%20%26%20B');
  pending[4].finish({total:1,found:0,pending:0,missing:1,delayed:0,online:true,available:true,
    log:[{id:1,title:'<Song>',artist:'A & B',track_id:9,steps:'MusicBrainz: HTTP 503',at:1700000000,album_due:1700003600}]});
  await history;
  assert.equal(timer,null);
  const [summary,body]=output.children[0].values[0].values;
  assert.equal(summary.textContent,'<Song> - A & B (#9)');
  assert.match(body.textContent,/HTTP 503/);
  assert.match(body.textContent,/Album retry/);
  nodes['#lyrics-filter'].elements=[{value:'A & B'},{checked:true}];
  const jobs=document.querySelector('#lyrics-log');
  jobs.replaceChildren=()=>jobs.rows=[];
  jobs.append=row=>jobs.rows.push(row);
  const review=ctx.lyricJobs();
  assert.equal(pending[5].url,'/api/admin/lyrics?jobs&q=A%20%26%20B&review');
  pending[5].finish({counts:{review:1},jobs:[{track_id:9,title:'<Song>',artist:'A & B',
    attempts:1,state:'review',reason:'check timing',score:88,delta:7}]});
  await review;
  assert.equal(jobs.rows[0].values[0].href,'/library/edit?lyrics=9');
  assert.equal(jobs.rows[0].values[0].textContent,'<Song> / A & B');
  assert.match(jobs.rows[0].values.join(''),/88 points .*7s difference/);
  log.open=false;
  const complete={total:1,found:1,pending:0,missing:0,delayed:0,online:true,available:true,next_check:null};
  events['gomusic-library']();
  const added=timer();
  pending[6].finish({...complete,total:2,pending:1});
  await added;
  assert.equal(delay,5000);
  const finished=timer();
  pending[7].finish({...complete,total:2,found:2});
  await finished;
  assert.equal(nodes['#art-activity'].textContent,'Up to date.');
  assert.equal(timer,null);
  ctx.refreshArtwork(1);
  const changed=timer();
  pending[8].finish({...complete,next_check:3600});
  await changed;
  assert.equal(delay,3601000);
}
check().catch(error=>{console.error(error);process.exitCode=1});
