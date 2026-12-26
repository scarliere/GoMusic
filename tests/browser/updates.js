const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const nodes={},storage=new Map();
const release={version:'0.16.0-beta.3',notes:'<b>plain text</b>',url:'https://github.com/scarliere/GoMusic/releases/tag/v0.16.0-beta.3'};
const ctx=vm.createContext({
  document:{querySelector:key=>nodes[key]??={},addEventListener(){}},
  window:{frameElement:{}},addEventListener(){},clearTimeout(){},setTimeout(){},
  localStorage:{getItem:key=>storage.get(key),setItem:(key,value)=>storage.set(key,value)},
  fetch:async url=>{
    assert.equal(url,'/api/admin/updates');
    return {ok:true,json:async()=>({installed:'0.16.0-beta.2',channel:'beta',release,enabled:false,signed:false})};
  }
});
vm.runInContext(fs.readFileSync('gomusic/web/static/admin.js','utf8'),ctx);
async function test(){
  const bar=nodes['#release-progress']={removeAttribute(key){delete this[key]}};
  await ctx.softwareUpdates();
  assert.equal(bar.hidden,true);
  assert.equal(nodes['#release-install'].disabled,true);
  assert.equal(nodes['#release-notes'].textContent,release.notes);
  assert.equal(nodes['#release-link'].href,release.url);
  nodes['#release-later'].onclick();
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(nodes['#release-notes'].hidden,true);
  await ctx.softwareUpdates(true);
  assert.equal(nodes['#release-notes'].hidden,false);
  ctx.fetch=async()=>({ok:true,json:async()=>({release,signed:true,enabled:true,portable:true})});
  await ctx.softwareUpdates(true);
  assert.equal(nodes['#release-install'].disabled,false);
  const status=nodes['#release-status'];
  let progress={stage:'Downloading update',received:1048576,total:4194304};
  ctx.fetch=async()=>({ok:true,json:async()=>({release,progress})});
  await ctx.softwareUpdates();
  assert.equal(bar.hidden,false);
  assert.equal(bar.value/bar.max,0.25);
  assert.match(status.textContent,/25%.*1.0 MiB/);
  assert.equal(nodes['#release-check'].disabled,true);
  progress.total=0;
  await ctx.softwareUpdates();
  assert.equal(bar.value,undefined);
  assert.doesNotMatch(status.textContent,/%/);
  progress={stage:'Verifying update'};
  await ctx.softwareUpdates();
  assert.equal(status.textContent,progress.stage);
  let posted;
  ctx.confirm=()=>true;
  ctx.fetch=async()=>({ok:false,status:502,json:async()=>({error:'Verification failed'})});
  await nodes['#release-install'].onclick();
  assert.equal(bar.hidden,true);
  assert.equal(status.textContent,'Verification failed');
  assert.equal(nodes['#release-install'].disabled,false);
  ctx.fetch=async(url,options)=>{posted=[url,JSON.parse(options.body)];return {ok:true,status:202,json:async()=>({})}};
  await nodes['#release-install'].onclick();
  assert.match(status.textContent,/restarting/);
  assert.equal(bar.hidden,false);
  assert.deepEqual(posted,['/api/admin/updates/install',{version:release.version,interrupt:true}]);
  assert.equal(nodes['#release-install'].disabled,true);
  ctx.fetch=async()=>{throw new Error('offline')};
  await ctx.softwareUpdates();
  assert.match(status.textContent,/Waiting for GoMusic/);
  ctx.fetch=async()=>({ok:true,json:async()=>({release:{},installed:release.version})});
  await ctx.softwareUpdates();
  assert.equal(bar.hidden,true);
  assert.match(status.textContent,/Updated to GoMusic/);
  let authenticated=true;
  ctx.showAdmin=value=>authenticated=value;
  ctx.fetch=async()=>({ok:false,status:401,json:async()=>({error:'Sign in'})});
  await ctx.softwareUpdates();
  assert.equal(authenticated,false);
  assert.equal(bar.hidden,true);
  assert.equal(nodes['#release-install'].disabled,true);
}
test().catch(error=>{console.error(error);process.exitCode=1});
