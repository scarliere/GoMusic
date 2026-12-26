const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const clicks=[];
const document={
  querySelectorAll:()=>[],querySelector:()=>({value:"",querySelector:()=>({}),querySelectorAll:()=>[]}),
  addEventListener:(name,handler)=>{if(name==='click')clicks.push(handler)}
};
let allow=false,focused=false;
const ctx=vm.createContext({document,addEventListener(){},confirm:()=>allow});
vm.runInContext(fs.readFileSync('gomusic/web/static/edit_library.js','utf8'),ctx);
const title={defaultValue:"Song - ATL's Version",value:'My draft',focus(){focused=true}};
const suggestion="Song (ATL's Version)";
const target={
  matches:key=>key==='.use-title',
  closest:key=>key==='.title-advice'?{querySelector:()=>({textContent:suggestion})}:null,
  form:{elements:{namedItem:key=>key==='title'?title:null}}
};
for(const handler of clicks)handler({target});
assert.equal(title.value,'My draft');
allow=true;
for(const handler of clicks)handler({target});
assert.equal(title.value,suggestion);
assert.equal(title.defaultValue,"Song - ATL's Version");
assert.equal(focused,true);
