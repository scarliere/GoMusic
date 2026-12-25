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
  await ctx.softwareUpdates();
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
  let posted;
  ctx.confirm=()=>true;
  ctx.fetch=async(url,options)=>{posted=[url,JSON.parse(options.body)];return {ok:true,status:202,json:async()=>({})}};
  await nodes['#release-install'].onclick();
  assert.deepEqual(posted,['/api/admin/updates/install',{version:release.version,interrupt:true}]);
  assert.equal(nodes['#release-install'].disabled,true);
}
test().catch(error=>{console.error(error);process.exitCode=1});
