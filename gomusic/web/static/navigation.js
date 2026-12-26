// Keep one document per opened tool so navigation preserves drafts and scroll.
const toolNav=document.querySelector('aside nav');
const toolLayer=document.querySelector('#tools-layer');
const toolWait=document.querySelector('#tool-wait');
const toolFrames=new Map();
const positions=new Map();
let activePath='/',editId;
history.scrollRestoration='manual';

function showTool(path){
  const title=toolNav.querySelector('[data-tool-path="'+path+'"]').textContent;
  const retry=document.querySelector('#retry-tool');
  const status=document.querySelector('#tool-status');
  const existing=toolFrames.get(path);
  function display(frame){
    if(activePath!==path||frame!==toolFrames.get(path))return;
    toolWait.hidden=true;
    frame.hidden=false;
    frame.contentWindow.scrollTo(0,positions.get(path)||0);
    frame.contentWindow.dispatchEvent(new Event('gomusic-show'));
    if(path==='/library/edit' && editId){
      const row=frame.contentDocument.querySelector(`.edit-row[data-id="${editId}"]`);
      if(row?.hidden){
        frame.contentDocument.querySelector('#review-kind').value='';
        frame.contentDocument.querySelector('#review-search').value='';
        frame.contentWindow.filterRows();
      }
      row?.scrollIntoView({block:'center'});
      row?.querySelector('.use-title,input[name="title"]')?.focus({preventScroll:true});
      editId=null;
    }
  }
  if(existing?.dataset.ready)return display(existing);
  document.querySelector('#tool-title').textContent=title;
  toolWait.hidden=false;
  retry.hidden=true;
  status.textContent='Loading…';
  retry.onclick=()=>{
    toolFrames.get(path)?.remove();
    toolFrames.delete(path);
    showTool(path);
  };
  if(existing&&!existing.dataset.failed)return;
  function failed(){
    frame.dataset.failed='1';
    if(activePath!==path||toolFrames.get(path)!==frame)return;
    status.textContent='Could not open '+title+'. Check the connection and try again.';
    retry.hidden=false;
  }
  if(existing){
    status.textContent='Could not open '+title+'.';
    retry.hidden=false;
    return;
  }
  const frame=document.createElement('iframe');
  toolFrames.set(path,frame);
  frame.title=title;
  frame.hidden=true;
  frame.src=path;
  const timeout=setTimeout(failed,20000);
  frame.onload=()=>{
    clearTimeout(timeout);
    if(!frame.contentDocument?.documentElement.classList.contains('embedded'))return failed();
    frame.dataset.ready='1';
    display(frame);
  };
  frame.onerror=failed;
  toolLayer.append(frame);
}

function openTools(path,push=true,trackId){
  const link=toolNav.querySelector('a[href="'+path+'"]');
  if(!link||link.hidden)return;
  const player=document.querySelector('#player-view'), panel=document.querySelector('#history-view');
  if(activePath==='/')positions.set('/',player.scrollTop);
  if(activePath==='/history')positions.set('/history',panel.scrollTop);
  const previous=toolFrames.get(activePath);
  if(previous&&!previous.hidden){
    positions.set(activePath,previous.contentWindow.scrollY);
    previous.contentWindow.dispatchEvent(new Event('gomusic-hide'));
    previous.hidden=true;
  }
  editId=Number(trackId);
  activePath=path;
  if(typeof socket!=='undefined'&&socket.connected)socket.emit('playback_section',path);
  if(push&&location.pathname!==path)history.pushState({tool:path},'',path);
  for(const item of toolNav.querySelectorAll('a')){
    item.classList.toggle('active',item===link);
    if(item===link)item.setAttribute('aria-current','page');
    else item.removeAttribute('aria-current');
  }
  link.scrollIntoView({block:'nearest',inline:'nearest'});
  const inHistory=path==='/history';
  document.querySelector('#player-view').hidden=path!=='/';
  document.querySelector('#history-view').hidden=!inHistory;
  toolLayer.hidden=path==='/'||inHistory;
  if(path==='/')player.scrollTop=positions.get('/')||0;
  if(inHistory){
    panel.scrollTop=positions.get(path)||0;
    loadHistory(location.href);
  }
  else if(!toolLayer.hidden)showTool(path);
}
function closeTools(push=true){openTools('/',push)}
document.addEventListener('click',event=>{
  const link=event.target.closest('aside nav a,[data-tool-path],#history-back');
  if(!link||event.metaKey||event.ctrlKey||event.shiftKey||event.altKey)return;
  event.preventDefault();
  openTools(link.dataset.toolPath||'/',true,link.dataset.editId);
});
addEventListener('message',event=>{
  if(event.origin!==location.origin)return;
  const frame=toolFrames.get(activePath);
  if(!frame||event.source!==frame.contentWindow)return;
  const data=event.data;
  if(data?.type==='gomusic-toast')toast(data.message);
  if(data?.type==='gomusic-close-tools'){
    closeTools();
    if(Number.isSafeInteger(Number(data.added))&&Number(data.added)>0)revealTrack(Number(data.added));
  }
});
addEventListener('popstate',()=>openTools(location.pathname,false));

function notifyLibraryChange(){
  for(const frame of toolFrames.values()){
    if(frame.dataset.ready)frame.contentWindow.dispatchEvent(new Event('gomusic-library'));
  }
}
