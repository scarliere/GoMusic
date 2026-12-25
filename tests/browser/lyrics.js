const assert=require("node:assert/strict"),vm=require("node:vm"),fs=require("node:fs");
const screen={},home={},pending=[];
for(const node of [home,screen]){
  node.append=child=>node.preview=child.textContent;
  Object.defineProperty(node,'textContent',{
    set(text){this.line=text;this.preview=undefined},
    get(){return this.line}
  });
}
let time=0,ready;
const ctx=vm.createContext({
  socket:{on:(name,handler)=>{assert.equal(name,'lyrics_ready');ready=handler}},
  document:{createElement:()=>({}),querySelectorAll:()=>[home,screen]},current:{track_id:1},AbortController,
  playbackPosition:()=>({time}),
  fetch:url=>new Promise(resolve=>pending.push(lines=>resolve({ok:true,json:async()=>lines})))
});
vm.runInContext(fs.readFileSync("gomusic/web/static/lyrics.js","utf8"),ctx);
async function test(){
  ctx.syncLyrics();
  ctx.current={track_id:2};
  ctx.syncLyrics();
  pending[1]([[1000,"Start"],[2000,"End"]]);
  pending[0]([[0,"Old song"]]);
  await new Promise(resolve=>setImmediate(resolve));
  ctx.syncLyrics();
  for(const node of [home,screen]){
    assert.equal(node.hidden,false);
    assert.equal(node.textContent,'...');
    assert.equal(node.preview,'Start');
  }
  time=2.5;
  ctx.syncLyrics();
  assert.equal(home.textContent,"End");
  assert.equal(home.preview,undefined);
  time=1.2;
  ctx.syncLyrics();
  ctx.syncLyrics();
  assert.equal(screen.textContent,"Start");
  assert.equal(screen.preview,'End');
  assert.equal(home.preview,'End');
  time=0;
  ctx.syncLyrics();
  assert.equal(home.textContent,'...');
  assert.equal(pending.length,2);
  ready(1);
  ctx.syncLyrics();
  assert.equal(pending.length,2);
  ready(2);
  ctx.syncLyrics();
  assert.equal(pending.length,3);
  pending[2]([[0,'Fresh'],[10000,'Verse'],[11500,''],[12000,''],[15000,'Chorus']]);
  await new Promise(resolve=>setImmediate(resolve));
  ctx.syncLyrics();
  assert.equal(home.textContent,'Fresh');
  for(const [at,line,next] of [
    [5.9,'Fresh','Verse'],[6,'Fresh','Verse'],[9.9,'Fresh','Verse'],
    [10,'Verse','Chorus'],[11.5,'...','Chorus'],[14,'...','Chorus'],
    [15,'Chorus',undefined],[7,'Fresh','Verse']
  ]){
    time=at;
    ctx.syncLyrics();
    for(const node of [home,screen]){
      assert.equal(node.textContent,line);
      assert.equal(node.preview,next);
    }
  }
  ctx.current={track_id:3};
  ctx.syncLyrics();
  pending[3]([]);
  await new Promise(resolve=>setImmediate(resolve));
  ctx.syncLyrics();
  assert.equal(screen.hidden,true);
  ctx.current=null;
  ctx.syncLyrics();
  assert.equal(home.hidden,true);
}
test().catch(error=>{console.error(error);process.exitCode=1});
