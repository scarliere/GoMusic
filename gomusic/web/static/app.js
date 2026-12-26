function newId(){
  if(globalThis.crypto?.randomUUID)return crypto.randomUUID();
  let bytes=new Uint8Array(16);if(globalThis.crypto?.getRandomValues)crypto.getRandomValues(bytes);else for(let index=0;index<bytes.length;index++)bytes[index]=Math.floor(Math.random()*256);
  bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;let hex=[...bytes].map(value=>value.toString(16).padStart(2,'0')).join('');
  return `${hex.slice(0,8)}-${hex.slice(8,12)}-${hex.slice(12,16)}-${hex.slice(16,20)}-${hex.slice(20)}`;
}
function stored(key,value){try{if(value!==undefined)localStorage.setItem(key,value);return localStorage.getItem(key)}catch{return null}}
let deviceId=stored('gomusicDeviceId')||newId();stored('gomusicDeviceId',deviceId);let deviceName='';
$('#ownership').after($('#prayer-banner'));
$('#ownership').append($('#assume-control'));
function showNameDialog(editing=false){
  let modal=$('#name-modal'),input=$('#name-input'),cancel=$('#name-cancel');
  const setup=document.getElementById?.('host-audio');if(setup)setup.hidden=editing;
  $('#name-dialog-title').textContent=editing?'Edit your name':'Welcome to '+document.title;
  $('#name-dialog-copy').textContent=editing?'This name appears when you add songs to the room.':'Choose the name everyone will see when you add songs to the room.';
  $('#name-submit').textContent=editing?'Save name':'Join the room';cancel.hidden=!editing;input.value=editing?deviceName:'';modal.hidden=false;setTimeout(()=>{input.focus();input.select()},0);
  return new Promise(resolve=>{
    $('#name-form').onsubmit=async event=>{
      event.preventDefault();
      const name=input.value.trim();
      if(!name)return;
      const password=document.getElementById?.('new-admin');
      if(password){
        const error=$('#setup-error');
        if(password.value.trim().length<8||password.value!==$('#repeat-admin').value){
          error.textContent='Use at least 8 characters and enter the same password twice.';
          return;
        }
        $('#name-submit').disabled=true;
        try{
          await api('/api/host/admin-setup',{method:'POST',
            headers:{'Content-Type':'application/json','X-GoMusic-Setup':password.dataset.token},
            body:JSON.stringify({password:password.value})});
        }catch{
          error.textContent='Admin setup failed. Reload this page on the host and try again.';
          return;
        }finally{$('#name-submit').disabled=false}
      }
      document.getElementById?.('first-run')?.remove();
      modal.hidden=true;
      resolve(name);
    };
    cancel.onclick=()=>{modal.hidden=true;resolve(null)};
  });
}
async function requestName(){
  let saved=stored('gomusicDeviceName');if(saved&&!saved.startsWith('Guest ')&&!document.getElementById?.('first-run')){deviceName=saved;return saved}
  let name=await showNameDialog();deviceName=name;stored('gomusicDeviceName',name);return name;
}
async function api(url,options){let response=await fetch(url,options);if(!response.ok)throw new Error(await response.text());return response.status===204?null:response.json()}
async function register(){await requestName();$('#device-name').textContent='Joining…';let device=await api('/api/devices',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:deviceId,name:deviceName})});$('#device-name').textContent=deviceName;$('#device-ip').textContent=device.display_ip||device.ip;$('#edit-device-name').disabled=false;registered=true}
$('#edit-device-name').onclick=async()=>{let name=await showNameDialog(true);if(!name||name===deviceName)return;let oldName=deviceName,button=$('#edit-device-name');button.disabled=true;$('#device-name').textContent='Saving…';try{await api('/api/devices',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:deviceId,name})});deviceName=name;stored('gomusicDeviceName',name);$('#device-name').textContent=name}catch(error){$('#device-name').textContent=oldName;alert(`Could not update your name: ${error.message}`)}finally{button.disabled=false}};
function esc(value){let element=document.createElement('div');element.textContent=value;return element.innerHTML}
function setLabels(track){$('#cover').track=$('#footer-cover').track=track;$('#now-title').textContent=$('#footer-title').textContent=track.title;$('#now-artist').textContent=$('#footer-artist').textContent=track.artist}
function clearLabels(){$('#cover').track=$('#footer-cover').track=null;$('#now-title').textContent='Pick the first track';$('#now-artist').textContent='The room is ready';$('#footer-title').textContent='Nothing playing';$('#footer-artist').textContent='GoMusic';$('#elapsed').textContent='0:00';$('#duration').textContent='0:00';$('#progress').value=0;$('#progress').max=0;$('#play').textContent='▶'}
function applyRemoteState(remote){
  if(!remote)return;
  remotePlayback={...remote,received:performance.now()};
  suppress=true;
  started=false;
  if(remote.track){current=remote.track;setLabels(remote.track)}else{current=null;clearLabels()}
  let shownTime=Number(remote.time)||0;
  let remoteDuration=Number(remote.track?.duration)||0;$('#elapsed').textContent=fmt(shownTime);$('#duration').textContent=fmt(remoteDuration);$('#progress').max=remoteDuration;$('#progress').value=Math.min(shownTime,remoteDuration||shownTime);$('#play').textContent=remote.paused?'▶':'Ⅱ';
  if(Number.isFinite(Number(remote.volume)))$('#volume').value=Math.max(0,Math.min(1,Number(remote.volume)));
  if(isMaster)audio.volume=remote.volume??audio.volume;
  if(isMaster&&remote.track){
    let source='/media/'+remote.track.filename;if(audio.getAttribute('src')!==source)audio.src=source;
    let target=shownTime;
    try{audio.currentTime=target}catch{}
    if(remote.paused||prayerStatus.locked)audio.pause();
    else startAudio();
  }else if(audio.getAttribute('src')){
    audio.pause();audio.removeAttribute('src');audio.load();
  }
  setTimeout(()=>suppress=false,100);
  updateRandomControl();
}
function renderProgress(){
  const {time,duration}=playbackPosition();
  $('#elapsed').textContent=fmt(time);
  $('#duration').textContent=fmt(duration);
  $('#progress').max=duration;
  $('#progress').value=time;
}
function animateRemoteProgress(){
  syncLyrics();
  if(!isMaster&&remotePlayback?.track)renderProgress();
  requestAnimationFrame(animateRemoteProgress);
}
requestAnimationFrame(animateRemoteProgress);
function showOwnership(status,promoted=false){
  let panel=$('#ownership'),message=$('#ownership-message');panel.classList.toggle('master',isMaster);$('#assume-control').hidden=!status.can_assume_control;
  if(isMaster)message.textContent='You are the main — music will play through your audio';
  else message.textContent=`Listening through ${status.master_name||'the main player'} · you are ${status.position||'?'} in line`;
  for(let control of [$('#play'),$('#next'),$('#previous'),$('#progress'),$('#volume')])control.classList.toggle('remote-control',!isMaster);
  if(!isMaster||promoted)applyRemoteState(status.state||{track:null,paused:true,time:0});
  if(promoted){
    suppress=false;
    maybeStartQueue();
  }
  renderBluetoothStatus();
}
$('#reconnect-speaker').onclick=()=>socket.emit('reconnect_bluetooth',response=>{if(!response?.ok)alert(response?.message||'Could not reconnect speaker');if(response?.status){bluetoothStatus=response.status;renderBluetoothStatus()}});
document.addEventListener('click',async event=>{
  const button=event.target.closest('.add,.remove');
  if(!button||button.disabled)return;
  button.disabled=true;
  try{
    if(button.matches('.add')){
      await api('/api/queue',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({track_id:+button.dataset.id,device_id:deviceId})});
      toast('Song added to Up next');
    }else{
      await api('/api/queue/'+button.dataset.id,{method:'DELETE'});
      toast('Song removed from Up next');
    }
  }catch(error){toast('Queue change failed. Please try again.')}
  finally{button.disabled=false}
});
function togglePlayback(){if(prayerStatus.locked)return;if(!audio.src)return next();audio.paused?startAudio():audio.pause();broadcast()}
$('#play').onclick=()=>isMaster?togglePlayback():socket.emit('player_command',{type:'toggle'});
$('#next').onclick=()=>{if(isMaster)return next();let answer=prompt('Are you sure you want to skip this track? If yes, type SKIP');if(answer==='SKIP')socket.emit('player_command',{type:'next',confirmation:'SKIP'})};
$('#search').oninput=()=>{
  pinnedId=0;
  trackRequest?.abort();
  clearTimeout(searchDelay);
  $('#more-tracks').disabled=true;
  searchDelay=setTimeout(()=>loadTracks(),180);
};
$('#volume').oninput=event=>{if(isMaster){audio.volume=event.target.value;broadcast()}else socket.emit('player_command',{type:'volume',value:+event.target.value})};$('#progress').oninput=event=>{if(prayerStatus.locked)return;if(isMaster){audio.currentTime=event.target.value;broadcast()}else socket.emit('player_command',{type:'seek',value:+event.target.value})};
for(let control of [$('#library-sort'),$('#library-direction')])control.onchange=()=>{stored('gomusicLibrarySort',$('#library-sort').value);stored('gomusicLibraryDirection',$('#library-direction').value);pinnedId=0;loadTracks()};
$('#library-sort').value=stored('gomusicLibrarySort')||'alpha';$('#library-direction').value=stored('gomusicLibraryDirection')||'asc';
$('#random-count').oninput=event=>{$('#random-label-count').textContent=event.target.value||'0'};
$('#random-fill').onsubmit=async event=>{event.preventDefault();let button=event.submitter,count=+$('#random-count').value;button.disabled=true;$('#random-status').textContent='Choosing songs…';try{let result=await api('/api/queue/random',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({count,device_id:deviceId})});$('#random-status').textContent='';toast(`Added ${result.added} random song${result.added===1?'':'s'}.`);}catch(error){$('#random-status').textContent=error.message}finally{button.disabled=false}};
audio.onplaying=()=>{
  if(!isMaster||prayerStatus.locked)return;
  started=true;
  broadcast();
};
audio.ontimeupdate=()=>{checkLease();if(isMaster)renderProgress();if(isMaster&&!suppress&&performance.now()-lastStatusBroadcast>=1000){lastStatusBroadcast=performance.now();broadcast()}};audio.onended=next;audio.onplay=audio.onpause=()=>{$('#play').textContent=audio.paused?'▶':'Ⅱ'};
socket.on('artwork_changed',id=>{
  refreshArtwork(id);
  for(const frame of toolFrames.values()){
    if(frame.dataset.ready)frame.contentWindow.refreshArtwork?.(id);
  }
});
socket.on('queue_changed',items=>{if(queueDragging){pendingQueue=items;return}queue=items;renderQueue();maybeStartQueue()});socket.on('library_changed',()=>{
  loadTracks(false,true).then(maybeStartQueue);
  notifyLibraryChange();
});
socket.on('player_state',applyRemoteState);socket.on('playback_ownership',applyOwnership);
const downloadStates=new Map();
socket.on('downloads_changed',jobs=>{
  for(const job of jobs){
    const previous=downloadStates.get(job.id);
    if(previous&&previous!==job.status&&['completed','failed'].includes(job.status)){
      toast((job.status==='completed'?'Downloaded: ':'Download failed: ')+job.title);
    }
    downloadStates.set(job.id,job.status);
  }
  for(const id of downloadStates.keys())if(!jobs.some(job=>job.id===id))downloadStates.delete(id);
});
socket.on('bluetooth_status',status=>{bluetoothStatus=status||{};renderBluetoothStatus()});
function applyPrayerStatus(status){
  prayerStatus=status||{locked:false};
  const banner=$('#prayer-banner'),link=$('a[href="/settings/prayer"]');
  if(status.active!==undefined){
    link.hidden=!status.active;
    banner.hidden=!status.active;
    if(!status.active && location.pathname==='/settings/prayer')closeTools();
  }
  for(const control of [$('#play'),$('#next'),$('#previous'),$('#progress')])control.disabled=!!status.locked;
  if(status.active===false){
    $('#prayer-countdown').textContent='';
    return;
  }
  if(status.locked){
    audio.pause();
    $('#resume-audio').hidden=true;
  }
  const message=$('#prayer-message');
  banner.classList.toggle('locked',!!status.locked);
  banner.classList.toggle('error',!!status.source_error);
  if(status.locked)message.textContent='Playback paused for '+status.lock_prayer;
  else if(status.next){
    const day=status.next.day==='tomorrow'?'Tomorrow':'Today';
    message.textContent='Next prayer: '+status.next.prayer+' '+day+' at '+fmtClock(status.next.time);
  }else message.textContent=status.source_error?'Prayer schedule unavailable — using any cached times':'No upcoming prayer time is cached';
}
setInterval(()=>{
  if(prayerStatus.active!==false)$('#prayer-countdown').textContent=prayerCountdown();
  window.renderDisplay?.();
},1000);
let prayerRevision=0,prayerTimer;
function receivePrayerStatus(status){
  applyPrayerStatus(status);
  if(prayerTimer!==undefined)clearTimeout(prayerTimer);
  prayerTimer=undefined;
  if(!status.active)return;
  // Use the room clock so a guest's timezone cannot shift the next refresh.
  const now=Date.parse(status.server_now);
  if(!Number.isFinite(now))return;
  const midnight=Date.parse(status.server_now.replace(/T[\d:.]+/,'T00:00:00'))+86400000;
  const next=status.next?.at ? Date.parse(status.next.at) : midnight;
  if(!Number.isFinite(next) || !Number.isFinite(midnight))return;
  const delay=Math.max(1000,Math.min(next,midnight)-now+1000);
  prayerTimer=setTimeout(()=>refreshPrayerStatus().catch(()=>{}),delay);
}
async function refreshPrayerStatus(){
  const revision=++prayerRevision;
  try{
    const status=await api('/api/prayer-status');
    if(revision===prayerRevision)receivePrayerStatus(status);
  }catch(error){
    if(revision===prayerRevision && prayerStatus.active!==false && socket.connected){
      if(prayerTimer!==undefined)clearTimeout(prayerTimer);
      prayerTimer=setTimeout(()=>refreshPrayerStatus().catch(()=>{}),60000);
    }
    throw error;
  }
}
socket.on('prayer_status',status=>{
  prayerRevision++;
  receivePrayerStatus(status);
  if(!status.locked){
    if(pendingOwnership?.state&&elected)joinPlayback();
    else maybeStartQueue();
  }
});socket.on('prayer_command',command=>{if(!isMaster)return;if(command.type==='pause'){audio.pause();broadcast()}if(command.type==='resume'){startAudio();broadcast()}});
socket.on('player_command',command=>{if(!isMaster)return;if(command.type==='toggle')togglePlayback();if(command.type==='next')next();if(command.type==='volume'&&Number.isFinite(command.value)){audio.volume=Math.max(0,Math.min(1,command.value));broadcast()}if(command.type==='seek'&&Number.isFinite(command.value)){audio.currentTime=Math.max(0,command.value);broadcast()}});
socket.on('room_name',name=>{
  document.title=name;
  document.querySelectorAll('[data-room-name]').forEach(node=>node.textContent=name);
});
socket.on('room_locked',()=>location.replace('/join'));
socket.on('connect_error',error=>{
  if(error.message==='Connection rejected by server')location.replace('/join');
});
socket.on('disconnect',()=>{stopMaster();queueReady=false;queue=[];remotePlayback=null;$('#auto-dj').disabled=true;$('#ownership').classList.remove('master');$('#ownership-message').textContent='Disconnected — waiting to rejoin…'});
socket.on('connect',async()=>{
  for(const frame of toolFrames.values()){
    if(frame.dataset.ready)frame.contentWindow.refreshArtworkProgress?.();
  }
  if(!registered)return;
  try{
    const response=await fetch('/api/version',{cache:'no-store',signal:AbortSignal.timeout(3000)});
    if(response.ok && (await response.json()).version!==document.body.dataset.version){
      location.reload();
      return;
    }
  }catch{} // A failed version check must not block rejoining.
  if(socket.connected){
    refreshPrayerStatus().catch(()=>{});
    joinPlayback().then(loadQueue);
  }
});
register().then(async()=>{await joinPlayback();const added=Number(new URLSearchParams(location.search).get('added'));
  await Promise.all([Number.isSafeInteger(added)&&added>0?revealTrack(added):loadTracks(),loadQueue(),refreshPrayerStatus(),api('/api/host-capabilities').then(capabilities=>{let link=$('#admin-link');if(link)link.hidden=!capabilities.is_host})])}).catch(error=>{$('#device-name').textContent='Connection failed';$('#device-ip').textContent=error.message;if(!registered){
    $('#tracks').innerHTML='<p>Could not join the room. <button type="button">Retry</button></p>';
    $('#tracks').removeAttribute('aria-busy');
    $('#tracks button').onclick=()=>location.reload();
  }
  toast('Could not connect to the room. Please refresh.')});
