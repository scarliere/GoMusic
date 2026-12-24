const assert=require("node:assert/strict"),vm=require("node:vm"),fs=require("node:fs");
const screen={},home={},pending=[];
let time=0,ready;
const ctx=vm.createContext({
  socket:{on:(name,handler)=>{assert.equal(name,'lyrics_ready');ready=handler}},
  document:{querySelectorAll:()=>[home,screen]},current:{track_id:1},AbortController,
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
  assert.equal(screen.hidden,true);
  time=2.5;
  ctx.syncLyrics();
  assert.equal(home.textContent,"End");
  time=1.2;
  ctx.syncLyrics();
  ctx.syncLyrics();
  assert.equal(screen.textContent,"Start");
  assert.equal(pending.length,2);
  ready(1);
  ctx.syncLyrics();
  assert.equal(pending.length,2);
  ready(2);
  ctx.syncLyrics();
  assert.equal(pending.length,3);
  pending[2]([[0,'Fresh']]);
  await new Promise(resolve=>setImmediate(resolve));
  ctx.syncLyrics();
  assert.equal(home.textContent,'Fresh');
  ctx.current=null;
  ctx.syncLyrics();
  assert.equal(home.hidden,true);
}
test().catch(error=>{console.error(error);process.exitCode=1});
