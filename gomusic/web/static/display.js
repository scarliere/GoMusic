// The display reads the existing player and never joins the playback election.
const displayPanel=$('#display');
const displayButton=$('#open-display');
const hostDisplay=!displayButton.hidden;
let displayedQueue;
function renderDisplay(){
  if(!displayPanel.open)return;
  const {time,duration}=playbackPosition();
  const paused=isMaster?audio.paused:remotePlayback?.paused;
  const status=prayerStatus.locked
    ? [prayerStatus.lock_prayer||'Prayer pause',prayerCountdown()].filter(Boolean).join(' · ')
    : !current?'Ready to play':paused?'Paused':'Now playing';
  $('#display-status').textContent=socket.connected?status:'Reconnecting…';
  $('#display-cover').track=current;
  $('#display-title').textContent=current?.title||'Pick the first track';
  $('#display-artist').textContent=current?.artist||'The room is ready';
  $('#display-time').textContent=fmt(time);
  $('#display-duration').textContent=fmt(duration);
  $('#display-progress').max=duration||1;
  $('#display-progress').value=time;
  $('#display-dj').textContent=autoDJ?'Auto DJ on':'Auto DJ off';
  $('#display-empty').hidden=queue.length>0;
  $('#display-empty').textContent=autoDJ?'Auto DJ will choose the next song':'The queue is open';
  if(displayedQueue!==queue){
    displayedQueue=queue;
    $('#display-queue').replaceChildren(...queue.slice(0,3).map(song=>{
      const item=document.createElement('li');
      const artist=document.createElement('span');
      artist.textContent=song.artist;
      item.append(song.title,artist);
      return item;
    }));
  }
}
let inviteRequest=0;
function refreshDisplayInvite(){
  const request=++inviteRequest;
  const qr=$('#display-qr');
  $('#display-invite').hidden=true;
  qr.removeAttribute('src');
  if(!displayPanel.open||!socket.connected||displayButton.hidden)return;
  if(hostDisplay){
    qr.src='/api/display/qr?t='+Date.now();
  }else{
    socket.emit('display_qr',src=>{
      if(src&&request===inviteRequest)qr.src=src;
    });
  }
}
$('#display-qr').onload=()=>{
  $('#display-invite').hidden=!displayPanel.open||!socket.connected||displayButton.hidden;
};
if(!hostDisplay){
  const setAssigned=assigned=>{
    displayButton.hidden=!assigned;
    if(!assigned&&displayPanel.open)displayPanel.close();
  };
  socket.on('playback_ownership',status=>setAssigned(status.is_master&&status.assigned_playback));
  socket.on('disconnect',()=>setAssigned(false));
}
socket.on('room_name',refreshDisplayInvite);
socket.on('connect',refreshDisplayInvite);
socket.on('disconnect',refreshDisplayInvite);
let enteredFullscreen=false;
displayButton.onclick=async()=>{
  if(displayButton.hidden)return;
  displayPanel.showModal();
  document.body.classList.add('display-open');
  renderDisplay();
  refreshDisplayInvite();
  if(document.fullscreenElement||!document.fullscreenEnabled)return;
  try{
    await document.documentElement.requestFullscreen();
    enteredFullscreen=true;
    if(!displayPanel.open)await document.exitFullscreen();
  }catch{
    // The modal also fills the viewport when native fullscreen is unavailable.
  }
};
$('#close-display').onclick=()=>displayPanel.close();
displayPanel.onclose=()=>{
  document.body.classList.remove('display-open');
  refreshDisplayInvite();
  if(enteredFullscreen&&document.fullscreenElement)document.exitFullscreen();
  enteredFullscreen=false;
};
document.addEventListener('fullscreenchange',()=>{
  if(enteredFullscreen&&!document.fullscreenElement)displayPanel.close();
});
