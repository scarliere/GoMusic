const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const nodes={},requests=[],noop=()=>{};
const document={
  querySelector:key=>nodes[key]??={classList:{toggle:noop},setAttribute:noop,removeAttribute:noop,querySelectorAll:()=>[]},
  createElement:()=>({set textContent(value){this.innerHTML=value}}),
  addEventListener:noop
};
const context=vm.createContext({
  document,io:()=>({on:noop}),setInterval:noop,location:new URL('http://room/add'),
  history:{replaceState:noop},URL,URLSearchParams,AbortController,
  fetch(url,options){
    if(!options)return Promise.resolve({ok:true,json:async()=>[]});
    return new Promise(resolve=>requests.push({signal:options.signal,finish:title=>resolve({
      ok:true,json:async()=>[{title,thumbnail:'img',channel:'artist',url:'url'}]
    })}));
  }
});
vm.runInContext(fs.readFileSync('gomusic/web/static/add.js','utf8'),context);
async function check(){
  const results=document.querySelector('#youtube-results');
  function search(value){
    document.querySelector('#youtube-query').value=value;
    return nodes['#youtube-search'].onsubmit({preventDefault:noop});
  }
  const first=search('first');
  assert.match(results.innerHTML,/skeleton/);
  requests[0].finish('Initial');
  await first;
  results.childElementCount=1;
  const stale=search('old'),latest=search('new');
  assert.match(results.innerHTML,/Initial/);
  assert.equal(requests[1].signal.aborted,true);
  requests[2].finish('Latest');
  await latest;
  requests[1].finish('Old');
  await stale;
  assert.match(results.innerHTML,/Latest/);
  assert.doesNotMatch(results.innerHTML,/Old/);
}
check().catch(error=>{console.error(error);process.exitCode=1});
