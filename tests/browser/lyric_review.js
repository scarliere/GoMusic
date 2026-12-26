const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const nodes={},events={},row={dataset:{id:9},elements:{namedItem:key=>({defaultValue:key})}};
const get=id=>nodes[id]??={};
let opened,saved;
const document={
  getElementById:id=>get(id.slice(6)),
  addEventListener:(name,fn)=>events[name]=fn,
  querySelector:selector=>{
    assert.equal(selector,'.edit-row[data-id="9"] .lyric-edit');
    return {click(){opened=events.click({target:{closest:()=>({closest:()=>row})}})}};
  }
};
Object.assign(get('editor'),{showModal(){this.open=true},querySelectorAll:()=>[]});
get('search').querySelector=()=>get('submit');
Object.assign(get('source'),{
  replaceChildren(option){this.value=option.value;this.options=[option]},
  add(option){this.options.push(option)}
});
const choice={label:'Test',lines:[[1000,'Start'],[40000,'End']]};
async function api(url,options){
  assert.equal(url,'/api/tracks/9/lyrics/edit');
  const state={status:'Missing',offset:0,duration:50,lines:[],online:true,revision:0};
  if(options){
    saved=JSON.parse(options.body);
    return {...state,status:'Verified',lines:choice.lines};
  }
  return {...state,tuning:{label:"stable-ts",key:"job1",lines:[[1500,"Tuned"]]},automatic:{score:78,delta:6,reason:'check timing',key:'temporary',choice}};
}
vm.runInNewContext(fs.readFileSync('gomusic/web/static/lyric_editor.js','utf8'),{
  document,window:{parent:{}},location:{search:'?lyrics=9'},URLSearchParams,api,
  Option:class{constructor(label,value){this.label=label;this.value=value}},setInterval:()=>0
});
async function check(){
  await opened;
  assert.match(get('warning').textContent,/78 points .*6s difference/);
  assert.equal(get('source').value,'saved');
  assert.equal(get('save').disabled,true);
  get('source').value='tuning';
  get('source').onchange();
  assert.equal(get('line').textContent,'Tuned');
  get('source').value='0';
  get('source').onchange();
  assert.equal(get('line').textContent,'Start');
  get('review').value='Verified';
  await get('save').onclick();
  assert.equal(saved.choice,0);
  assert.equal(saved.search,'temporary');
  assert.equal(get('warning').hidden,true);
}
check().catch(error=>{console.error(error);process.exitCode=1});
