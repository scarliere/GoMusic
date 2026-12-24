const $=selector=>document.querySelector(selector),audio=$('#audio'),socket=io();
let tracks=[],queue=[],current=null,suppress=false,advancing=false,isMaster=false,registered=false,lastStatusBroadcast=0,remotePlayback=null,prayerStatus={locked:false},bluetoothStatus={},queueSortable=null,queueDragging=false,pendingQueue=null,dragBaseIds=[];
const fmt=value=>{let seconds=Math.floor(value||0);return `${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`};
const fmtClock=value=>{let match=/^(\d{1,2}):(\d{2})$/.exec(value||'');if(!match)return value||'';let hour=+match[1],suffix=hour>=12?'PM':'AM';return `${hour%12||12}:${match[2]} ${suffix}`};
let started=false;
function state(){return {track:current,started,paused:audio.paused,time:audio.currentTime||0,volume:audio.volume}}
function broadcast(){if(isMaster&&!suppress)socket.emit('player_state',state())}
let autoDJ=false, queueReady=false, elected=false, leaseUntil=0, generation=0, pendingOwnership=null;
function startAudio(){
  checkLease();
  if(!isMaster||prayerStatus.locked||!audio.src)return;
  $('#resume-audio').hidden=true;
  const turn=generation,source=audio.src;
  audio.play().catch(error=>{
    if(turn!==generation||!isMaster||prayerStatus.locked||audio.src!==source||error?.name==='AbortError')return;
    $('#resume-audio').hidden=false;
    if(audio.paused){suppress=false;broadcast()}
  });
}
$('#resume-audio').onclick=startAudio;
function play(item){
  if(!isMaster||prayerStatus.locked)return;
  started=false;
  suppress=false;
  current={...item,play_id:newId()};
  audio.src='/media/'+item.filename;
  setLabels(item);
  startAudio();broadcast();
}
let pendingPick=null;
async function next(){
  checkLease();
  if(!isMaster||advancing||prayerStatus.locked)return;
  advancing=true;
  const turn=generation;
  try{
    let pick=null;
    if(!queue.length&&autoDJ){
      pick=await new Promise(resolve=>{
        pendingPick=resolve;
        socket.timeout(5000).emit('dj_next',(err,track)=>resolve(err?null:track));
      });
      pendingPick=null;
      checkLease();
      if(!isMaster||turn!==generation||prayerStatus.locked)return;
      if(!autoDJ)pick=null;
    }
    const queued=queue[0], item=queued||pick;
    if(item){
      play(queued||{...pick,from_dj:true});
      if(queued)await api('/api/queue/'+queued.id,{method:'DELETE'});
    }else{
      audio.pause();current=null;audio.removeAttribute('src');audio.load();
      $('#resume-audio').hidden=true;clearLabels();broadcast();
    }
  }catch(error){$('#random-status').textContent=error.message}
  finally{advancing=false;updateRandomControl()}
}
function maybeStartQueue(){
  if(!isMaster||prayerStatus.locked)return;
  if(queue.length&&pendingPick)return pendingPick(null);
  if(!current&&!audio.src&&(queue.length||(autoDJ&&queueReady)))next();
}
function applyOwnership(status){
  applyPrayerStatus({...prayerStatus,locked:status.prayer_locked,lock_prayer:status.prayer_name});
  $('#auto-dj').disabled=false;
  autoDJ=Boolean(status.auto_dj);
  $('#auto-dj').checked=autoDJ;
  if(!status.is_master){
    const stopping=elected;
    stopMaster();
    if(stopping)socket.emit('playback_stopped');
  }else if(!isMaster){
    elected=true;
    $('#ownership-message').textContent='Waiting for playback handoff…';
    pendingOwnership=status;
    renewLease();
    return;
  }
  showOwnership(status);
}
function stopMaster(){
  generation++;
  elected=false;isMaster=false;pendingOwnership=null;leaseUntil=0;
  audio.muted=true;audio.pause();$('#resume-audio').hidden=true;
}
function renewLease(){
  if(!elected||!socket.connected)return;
  const turn=generation, sent=performance.now();
  socket.timeout(4500).emit('playback_lease',(error,granted)=>{
    if(error)return;
    if(turn!==generation||!elected||performance.now()-sent>=5000)return;
    if(!granted){
      if(isMaster){stopMaster();joinPlayback()}
      return;
    }
    leaseUntil=Math.max(leaseUntil,sent+5000);
    if(isMaster)return;
    isMaster=true;audio.muted=false;
    showOwnership(pendingOwnership,true);pendingOwnership=null;
  });
}
setInterval(renewLease,2000);
function checkLease(){
  if(isMaster&&performance.now()>=leaseUntil){
    stopMaster();
    $('#ownership-message').textContent='Audio paused. Rejoining the room…';
    if(socket.connected)joinPlayback();
  }
}
setInterval(checkLease,500);
function joinPlayback(){
  // Only playback_ownership changes the owner. The join reply can arrive after a handoff.
  const identity={device_id:deviceId,name:deviceName,section:location.pathname};
  return new Promise(resolve=>socket.emit('join_player',identity,resolve));
}

function playbackPosition(){
  if(!current)return {time:0,duration:0};
  const duration=(isMaster&&audio.duration)||Number(current.duration)||0;
  let time=isMaster?audio.currentTime:Number(remotePlayback?.time)||0;
  if(!isMaster&&remotePlayback&&!remotePlayback.paused&&!prayerStatus.locked){
    time+=Math.max(0,(performance.now()-remotePlayback.received)/1000);
  }
  return {time:duration?Math.min(time,duration):time,duration};
}
function prayerCountdown(){
  if(!prayerStatus.locked||!prayerStatus.resume_at)return '';
  return 'Resumes in '+fmt(Math.max(0,Math.ceil((Date.parse(prayerStatus.resume_at)-Date.now())/1000)));
}
