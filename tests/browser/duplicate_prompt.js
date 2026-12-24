const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const nodes={},attempts=[];
let click,allow=false;
const noop=()=>{};
const document={
  querySelector:key=>nodes[key]??={querySelectorAll:()=>[],classList:{toggle:noop}},
  addEventListener(name,fn){if(name==='click')click=fn}
};
const context=vm.createContext({
  document, io:()=>({on:noop}),setInterval:noop,location:{search:''},URLSearchParams,
  confirm(message){assert.match(message,/Coldplay — Yellow/);return allow},
  async fetch(url,options){
    if(!options)return {ok:true,json:async()=>[]};
    const body=JSON.parse(options.body);
    attempts.push(body.allow_duplicate);
    return body.allow_duplicate?{ok:true,json:async()=>({})}:
      {ok:false,json:async()=>({error:'Possible duplicate',duplicate:{title:'Yellow',artist:'Coldplay',reason:'Matching title and artist'}})};
  }
});
vm.runInContext(fs.readFileSync('gomusic/web/static/add.js','utf8'),context);
const button={matches:q=>q==='.download',dataset:{title:'Yellow (Lyrics)',url:'https://youtu.be/abc'}};
async function check(){
  await click({target:button});
  assert.deepEqual(attempts,[false]);
  assert.equal(button.disabled,false);
  allow=true;
  await click({target:button});
  assert.deepEqual(attempts,[false,false,true]);
  assert.equal(button.textContent,'Queued ✓');
}
check().catch(error=>{console.error(error);process.exitCode=1});
