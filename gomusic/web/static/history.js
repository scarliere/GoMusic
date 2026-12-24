const historyPanel=document.querySelector('#history-view');
const historyRows=document.querySelector('#history-results');
const historyNotice=document.querySelector('#history-notice');
let historyRequest;

historyPanel.addEventListener('toggle',async event=>{
  const panel=event.target;
  if(!panel.open||!panel.classList.contains('listening-stats'))return;
  const output=panel.querySelector('div');
  if(output.childElementCount)return;
  output.textContent='Loading statistics…';
  try{
    const response=await fetch('/history?stats=1&period='+panel.dataset.period,{cache:'no-store'});
    if(!response.ok)throw new Error();
    output.innerHTML=await response.text();
  }catch{
    output.textContent='Could not load statistics. Close and reopen to retry.';
  }
},true);

async function loadHistory(href){
  const url=new URL(href,location.href);
  const period=url.searchParams.get('period')||'all';
  for(const link of historyPanel.querySelectorAll('[data-period]')){
    if(link.dataset.period===period)link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  historyRequest?.abort();
  const controller=new AbortController();
  historyRequest=controller;
  historyRows.setAttribute('aria-busy','true');
  historyRows.inert=true;
  historyNotice.textContent='Loading history…';
  url.searchParams.set('rows','1');
  try{
    const response=await fetch(url,{signal:controller.signal,cache:'no-store'});
    if(!response.ok)throw new Error();
    const html=await response.text();
    if(controller.signal.aborted)return;
    historyRows.innerHTML=html;
    historyNotice.textContent='';
  }catch(error){
    if(controller.signal.aborted)return;
    historyNotice.innerHTML='Could not load this history. <button type="button">Retry</button>';
    historyNotice.querySelector('button').onclick=()=>loadHistory(href);
  }finally{
    if(!controller.signal.aborted){
      historyRows.inert=false;
      historyRows.removeAttribute('aria-busy');
    }
  }
}

historyPanel.addEventListener('click',async event=>{
  const link=event.target.closest('.periods a');
  if(link){
    if(event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
    event.preventDefault();
    if(location.href!==link.href)history.pushState({tool:'/history'},'',link.href);
    if(!link.dataset.period){historyPanel.scrollTop=0;window.scrollTo(0,0)}
    loadHistory(link.href);
    return;
  }
  const button=event.target.closest('[data-track]');
  if(!button)return;
  button.disabled=true;
  try{
    const device=localStorage.getItem('gomusicDeviceId');
    if(!device)throw new Error('Open the player first to register this device.');
    const response=await fetch('/api/queue',{method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({track_id:Number(button.dataset.track),device_id:device})});
    if(!response.ok)throw new Error('Could not queue this song. Refresh the player and try again.');
    button.textContent='Queued ✓';
    toast('Added to Up next.');
  }catch(error){historyNotice.textContent=error.message;button.textContent='Try again';button.disabled=false}
});

if(!document.querySelector('#player-view')){
  addEventListener('popstate',()=>loadHistory(location.href));
}
