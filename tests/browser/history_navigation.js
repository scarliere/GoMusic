const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const noop=()=>{};
const sections=[],requests=[], elements={}, events={};
const filters=['all','today','week'].map(period=>({
  dataset:{period}, href:'http://room/history?period='+period,
  setAttribute(){this.current=true},removeAttribute(){this.current=false}
}));
const document={
  querySelector(key){
    return elements[key]??={classList:{toggle:noop},after:noop,append:noop};
  },
  addEventListener:noop
};
const nav=document.querySelector('aside nav');
const links=['/','/history','/add','/playlists','/library/edit'].map(path=>({
  path,classList:{toggle:noop},scrollIntoView:noop,setAttribute:noop,removeAttribute:noop
}));
nav.querySelector=selector=>links.find(link=>selector.includes('"'+link.path+'"'));
nav.querySelectorAll=()=>links;
const frames=[];
document.createElement=()=>({
  dataset:{},contentDocument:{documentElement:{classList:{contains:()=>true}}},
  contentWindow:{dispatchEvent:noop,scrollTo(x,y){this.scrollY=y}},remove:noop
});
document.querySelector('#tools-layer').append=frame=>frames.push(frame);
const panel=document.querySelector('#history-view');
panel.querySelectorAll=()=>filters;
panel.addEventListener=(type,callback)=>panel[type]=callback;
const rows=document.querySelector('#history-results');
Object.assign(rows,{innerHTML:'placeholder',setAttribute:noop,removeAttribute:noop});
const location=new URL('http://room/');
const ctx=vm.createContext({
  document,URL,Event,clearTimeout:noop,AbortController,location,history:{pushState(state,title,href){location.href=new URL(href,location.href).href}},
  window:{scrollTo:noop},setTimeout:noop,setInterval:noop,requestAnimationFrame:noop,
  io:()=>({on:noop,connected:true,emit:(name,path)=>{if(name==='playback_section')sections.push(path)}}),addEventListener:(type,fn)=>events[type]=fn,
  fetch:(url,options)=>new Promise(resolve=>requests.push({url,signal:options.signal,finish:text=>resolve({ok:true,text:async()=>text})}))
});
for(const file of ['navigation','history','player-state','library','queue','auto-dj','devices','app'])vm.runInContext(fs.readFileSync('gomusic/web/static/'+file+'.js','utf8'),ctx);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
function click(link){
  panel.click({target:{closest:()=>link},preventDefault:noop});
}
async function check(){
  const player=elements['#player-view'],audio=elements['#audio'];
  player.scrollTop=270;
  audio.paused=false;
  audio.src='song.mp3';
  ctx.openTools('/history');
  player.scrollTop=0;
  assert.equal(panel.hidden,false);
  assert.equal(elements['#tools-layer'].hidden,true);
  assert.equal(rows.innerHTML,'placeholder');
  assert.equal(requests[0].url.searchParams.get('rows'),'1');
  requests[0].finish('all plays');
  await tick();
  click(filters[1]);
  assert.equal(rows.innerHTML,'all plays');
  assert.equal(rows.inert,true);
  click(filters[2]);
  assert.equal(requests[1].signal.aborted,true);
  assert.equal(filters[2].current,true);
  requests[2].finish('this week');
  requests[1].finish('stale today');
  await tick();
  assert.equal(rows.innerHTML,'this week');
  assert.equal(rows.inert,false);
  location.href=filters[1].href;
  events.popstate();
  assert.equal(requests[3].url.searchParams.get('period'),'today');
  requests[3].finish('today');
  await tick();
  assert.equal(rows.innerHTML,'today');
  ctx.closeTools();
  assert.equal(player.scrollTop,270);
  ctx.openTools('/add');
  ctx.openTools('/playlists');
  frames[0].onload();
  assert.equal(frames[0].hidden,true);
  assert.equal(elements['#tool-wait'].hidden,false);
  frames[1].onerror();
  assert.equal(elements['#retry-tool'].hidden,false);
  elements['#retry-tool'].onclick();
  frames[2].onload();
  frames[2].contentWindow.draft='New playlist';
  frames[2].contentWindow.scrollY=345;
  location.pathname='/add';
  events.popstate();
  frames[2].contentWindow.scrollY=0;
  assert.equal(frames[0].hidden,false);
  location.pathname='/playlists';
  events.popstate();
  assert.equal(frames[2].contentWindow.scrollY,345);
  assert.equal(frames[2].contentWindow.draft,'New playlist');
  assert.equal(frames.length,3);
  assert.deepEqual(sections.slice(-4),['/add','/playlists','/add','/playlists']);
  assert.equal(audio.paused,false);
  assert.equal(audio.src,'song.mp3');
  ctx.closeTools();
  assert.equal(panel.hidden,true);
  assert.equal(elements['#player-view'].hidden,false);
  ctx.openTools('/library/edit',true,'33');
  let focused;
  frames[3].contentDocument.querySelector=selector=>({
    scrollIntoView:noop,querySelector:()=>({focus(){focused=selector}})
  });
  frames[3].onload();
  assert.equal(focused,'.edit-row[data-id="33"]');
  ctx.openTools('/library/edit',true,'12');
  assert.equal(focused,'.edit-row[data-id="12"]');
  assert.equal(audio.paused,false);
}
check().catch(error=>{console.error(error);process.exitCode=1});
