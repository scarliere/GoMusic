const $=selector=>document.querySelector(selector);let csrf='';
async function api(url,options={}){let headers={...(options.headers||{})};if(csrf)headers['X-GoMusic-CSRF']=csrf;let response=await fetch(url,{...options,headers});let body=response.status===204?null:await response.json().catch(()=>({error:'Request failed'}));if(!response.ok)throw Object.assign(new Error(body?.error||'Request failed'),{status:response.status});return body}
const playbackLog=$('#playback-log');
let logTimer,logRequest,lastEventList='';
function stopDiagnostics(){
  clearTimeout(logTimer);
  logRequest?.abort();
}
async function refreshDiagnostics(){
  stopDiagnostics();
  if(!playbackLog.open||document.hidden||$('#controls').hidden||window.frameElement?.hidden)return;
  const request=logRequest=new AbortController();
  const health=$('#playback-health');
  try{
    const data=await api('/api/admin/playback-diagnostics',{signal:request.signal});
    if(request.signal.aborted)return;
    const age=data.renewal_age;
    const state=!data.connected?'Waiting for a player':age===null?'Waiting for playback permission':
      age>=7?'Permission expired':age>=5?'Renewal delayed':'Permission active';
    const message=data.owner+' · '+state;
    if(health.textContent!==message)health.textContent=message;
    $('#playback-connection').textContent=[
      data.host_connected?'Host connected':'Host disconnected',
      data.prefer_host?'Host preference on':'Host preference off',
      age===null?'No renewal yet':`Last renewal ${age.toFixed(1)}s ago`
    ].join(' · ');
    const signature=JSON.stringify(data.events);
    if(signature!==lastEventList){
      const list=$('#playback-events');
      const rows=data.events.map(event=>{
        const row=document.createElement('li'),stamp=document.createElement('time');
        const date=new Date(event.at);
        stamp.dateTime=date.toISOString();
        stamp.textContent=date.toLocaleString();
        row.append(stamp,event.detail);
        return row;
      });
      list.replaceChildren(...rows);
      lastEventList=signature;
    }
  }catch(error){
    if(request.signal.aborted)return;
    if(error.status===401||error.status===403){showAdmin(false);return}
    health.textContent='Could not refresh diagnostics. Retrying…';
    $('#playback-connection').textContent='';
  }
  logTimer=setTimeout(refreshDiagnostics,3000);
}
playbackLog.ontoggle=refreshDiagnostics;
document.addEventListener('visibilitychange',refreshDiagnostics);
let artTimer,artRequest,artBefore,artActive=false;
function refreshArtwork(){
  if(artActive||document.hidden||$('#controls').hidden||window.frameElement?.hidden)return;
  artActive=true;
  clearTimeout(artTimer);
  artTimer=setTimeout(refreshArtworkProgress,250);
}
addEventListener('gomusic-library',refreshArtwork);
if(!window.frameElement){
  const updates=io();
  for(const event of ['connect','library_changed','artwork_changed'])updates.on(event,refreshArtwork);
}
const artHistory=$('#art-history'),artSearch=$('#art-search');
function renderArtworkLog(entries){
  const list=$('#art-events');
  $('#art-log-status').textContent=entries.length?
    'Showing '+entries.length+' from the last 1,000 lookups. Select a song for details.':
    artSearch.value||artBefore?'No matching lookups.':'No recorded lookups yet. Use Fix Metadata to retry a cover.';
  $('#art-newest').hidden=!artBefore;
  $('#art-older').hidden=entries.length<50;
  $('#art-older').onclick=()=>{
    artBefore=entries[entries.length-1].id;
    list.scrollTop=0;
    refreshArtworkProgress();
  };
  const previous=new Map(Array.from(list.children,item=>[item.dataset.id,item]));
  const rows=entries.map(entry=>{
    const id=String(entry.id);
    if(previous.has(id))return previous.get(id);
    const item=document.createElement('li'),details=document.createElement('details');
    const summary=document.createElement('summary'),body=document.createElement('p');
    const date=seconds=>new Date(seconds*1000).toLocaleString();
    item.dataset.id=id;
    summary.textContent=`${entry.title} - ${entry.artist} (#${entry.track_id})`;
    const info=document.createElement('span');
    info.className='muted';
    info.style.display='block';
    info.textContent=date(entry.at)+' / '+entry.result;
    summary.append(info);
    body.textContent=['Album: '+(entry.album||'Unresolved'),entry.steps,
      entry.album_due?'Album retry: '+date(entry.album_due):'',
      entry.cover_due?'Cover retry: '+date(entry.cover_due):''].filter(Boolean).join('\n');
    details.append(summary,body);
    item.append(details);
    return item;
  });
  if(rows.length!==list.children.length||rows.some((item,i)=>item!==list.children[i]))list.replaceChildren(...rows);
}
artHistory.ontoggle=refreshArtworkProgress;
$('#art-newest').onclick=()=>{
  artBefore=null;
  refreshArtworkProgress();
};
artSearch.oninput=()=>{
  artBefore=null;
  stopArtworkUpdates();
  artTimer=setTimeout(refreshArtworkProgress,250);
};
function stopArtworkUpdates(){
  artActive=false;
  clearTimeout(artTimer);
  artTimer=null;
  artRequest?.abort();
}
async function refreshArtworkProgress(){
  stopArtworkUpdates();
  if(document.hidden||$('#controls').hidden||window.frameElement?.hidden)return;
  const request=artRequest=new AbortController();
  const activity=$('#art-activity');
  try{
    let query=artHistory.open?'?log='+encodeURIComponent(artSearch.value):'';
    if(query&&artBefore)query+='&before='+artBefore;
    const stats=await api('/api/admin/artwork'+query,{signal:request.signal});
    if(request.signal.aborted)return;
    if(stats.log)renderArtworkLog(stats.log);
    const checked=stats.found+stats.missing;
    const bar=$('#art-progress');
    bar.max=stats.total||1;
    bar.value=checked;
    $('#art-summary').textContent=stats.total?`${checked} of ${stats.total} checked · ${Math.floor(100*checked/stats.total)}%`:'Library empty';
    for(const name of ['found','pending','missing','delayed']){
      $('#art-'+name).textContent=stats[name].toLocaleString();
    }
    $('#art-albums').textContent=(stats.albums_pending||0).toLocaleString();
    const state=stats.current?'Checking '+stats.current:
      stats.pending||stats.albums_pending?'Waiting for the next lookup.':stats.delayed?'Waiting to retry failed lookups.':
      stats.missing?'Missing covers retry weekly. You can also use Fix Metadata.':'Up to date.';
    activity.textContent=stats.available?(stats.online?'':'Online searches disabled. ')+state:
      'Artwork processing unavailable. Install Pillow and restart GoMusic.';
    if(!stats.available||artActive)return;
    artActive=Boolean(stats.current||stats.pending||stats.albums_pending||stats.next_check===0);
    if(!artActive){
      if(stats.next_check!=null){
        artTimer=setTimeout(refreshArtworkProgress,Math.min(2147483647,stats.next_check*1000+1000));
      }
      return;
    }
  }catch(error){
    if(request.signal.aborted)return;
    if(error.status===401||error.status===403){showAdmin(false);return}
    if(artHistory.open)$('#art-log-status').textContent='Could not refresh the log. Retrying...';
    activity.textContent='Unable to refresh artwork counts. Retrying…';
  }
  if(!artTimer)artTimer=setTimeout(refreshArtworkProgress,5000);
}
document.addEventListener('visibilitychange',refreshArtworkProgress);
let lyricRequest=0;
async function lyricJobs(retry=false){
  const version=++lyricRequest,form=$('#lyrics-filter'),counts=$('#lyrics-counts'),log=$('#lyrics-log');
  const query=encodeURIComponent(form.elements[0].value);
  try{
    const data=await api('/api/admin/lyrics?jobs&q='+query+(form.elements[1].checked?'&review':''),
      retry?{method:'POST'}:{});
    if(version!==lyricRequest)return;
    const date=t=>new Date(t*1000).toLocaleString();
    counts.textContent=Object.entries(data.counts).map(([key,n])=>key+' '+n).join(' / ')||'No tracks';
    if(data.cooldown*1000>Date.now())counts.textContent+=' / Paused until '+date(data.cooldown);
    log.replaceChildren();
    for(const job of data.jobs){
      const li=document.createElement('li'),link=document.createElement('a');
      link.href='/library/edit?lyrics='+job.track_id;
      link.textContent=job.title+' / '+job.artist;
      li.append(link,' / '+job.state+' / '+job.attempts+' attempts',
        job.reason?' / '+job.reason:'',job.score!=null?' / '+job.score+' points / '+job.delta+'s difference':'',
        job.due?' / retry '+date(job.due):'');
      log.append(li);
    }
  }catch(error){if(version===lyricRequest)counts.textContent=error.message}
}
$('#lyrics-filter').onsubmit=event=>{event.preventDefault();lyricJobs()};
$('#lyrics-retry').onclick=()=>lyricJobs(true);
async function lyricsSettings(event){
  event.preventDefault();
  const save=$('#lyrics-save'),input=$('#lyrics-contact'),result=$('#lyrics-result');
  const writing=event.type==='submit';
  save.disabled=input.disabled=true;
  try{
    const data=await api('/api/admin/lyrics',writing?{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({contact:input.value.trim()})
    }:{});
    input.value=data.contact;
    lyricJobs();
    result.textContent=data.contact?'Background downloads enabled':'Online lyrics off';
    save.disabled=false;
  }catch(error){
    result.textContent=error.message;
    save.disabled=!writing;
  }finally{input.disabled=false}
}
addEventListener('room-admin',lyricsSettings);
let releaseTimer,releaseRequest=0,installing=false,restartTarget,restartStarted;
function stopReleasePolling(){
  clearTimeout(releaseTimer);
  releaseRequest++;
}
function showUpdateProgress({stage,received=0,total=0}){
  const bar=$('#release-progress');
  bar.hidden=false;
  if(total>0 && received<=total){
    bar.max=total;
    bar.value=received;
    stage+=' - '+Math.floor(received*100/total)+'%';
  }else bar.removeAttribute('value');
  if(received)stage+=' ('+(received/1048576).toFixed(1)+' MiB received)';
  $('#release-status').textContent=stage;
}
async function softwareUpdates(manual=false){
  stopReleasePolling();
  const request=releaseRequest;
  const status=$('#release-status'),check=$('#release-check'),channel=$('#release-channel');
  const install=$('#release-install'),notes=$('#release-notes'),later=$('#release-later');
  check.disabled=channel.disabled=install.disabled=true;
  if(manual)status.textContent='Checking GitHub...';
  later.hidden=notes.hidden=true;
  try{
    const result=await api('/api/admin/updates',manual?{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({channel:channel.value})
    }:{});
    if(request!==releaseRequest)return;
    if(result.progress || installing){
      showUpdateProgress(result.progress||{stage:'Preparing update'});
      releaseTimer=setTimeout(()=>softwareUpdates(),750);
      return;
    }
    $('#release-progress').hidden=true;
    const release=result.release;
    channel.value=result.channel;
    const key='gomusic-remind-'+release.version;
    const show=release.version && (manual || !(Number(localStorage.getItem(key))>Date.now()));
    const message=result.error || (result.checking?'Checking GitHub...':
      show?'Version '+release.version+' available.':release.version?'Reminder set.':'No newer release on this channel.');
    status.textContent='Installed '+result.installed+' - '+message;
    if(restartTarget){
      status.textContent=result.installed===restartTarget?'Updated to GoMusic '+result.installed+'.':
        'Update not applied. Still running GoMusic '+result.installed+'.';
      restartTarget=null;
    }
    notes.hidden=later.hidden=!show;
    notes.textContent=release.notes||'';
    $('#release-link').href=show?release.url:result.releases;
    $('#release-link').textContent=show?'View release notes and downloads':'GitHub releases';
    $('#release-help').textContent=!result.signed?
      'Manual upgrade required. This build has no trusted signing key. Stop GoMusic and back up the entire room before updating.':
      result.enabled && result.portable?'The signed portable update backs up Data and restarts GoMusic. Keep the drive connected.':
      result.enabled?'Updating interrupts playback and backs up the room.':'Use the manual upgrade guide if no compatible signed update is offered.';
    install.disabled=!show || !result.enabled || Boolean(result.checking);
    later.onclick=()=>{
      localStorage.setItem(key,String(Date.now()+86400000));
      softwareUpdates();
    };
    install.onclick=async()=>{
      if(!confirm('Stop playback, back up the room and restart into GoMusic '+release.version+'?'))return;
      stopReleasePolling();
      installing=true;
      later.hidden=true;
      check.disabled=channel.disabled=later.disabled=install.disabled=true;
      showUpdateProgress({stage:'Preparing update'});
      releaseTimer=setTimeout(()=>softwareUpdates(),500);
      try{
        await api('/api/admin/updates/install',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({version:release.version,interrupt:true})});
        stopReleasePolling();
        restartTarget=release.version;
        restartStarted=Date.now();
        if($('#controls').hidden)return;
        showUpdateProgress({stage:'Backing up the room and restarting GoMusic'});
        releaseTimer=setTimeout(()=>softwareUpdates(),3000);
      }catch(error){
        stopReleasePolling();
        $('#release-progress').hidden=true;
        if(error.status===401){showAdmin(false);return}
        if($('#controls').hidden)return;
        status.textContent=error.message;
        later.hidden=notes.hidden=false;
        check.disabled=channel.disabled=install.disabled=false;
        releaseTimer=setTimeout(()=>softwareUpdates(),60000);
      }finally{installing=false;later.disabled=false}
    };
    releaseTimer=setTimeout(()=>softwareUpdates(),result.checking?2000:60000);
  }catch(error){
    if(request!==releaseRequest)return;
    if(error.status===401){
      $('#release-progress').hidden=true;
      showAdmin(false);
      return;
    }
    if(installing || (restartTarget && Date.now()-restartStarted<120000)){
      showUpdateProgress({stage:installing?'Waiting for download status':'Waiting for GoMusic to restart'});
      releaseTimer=setTimeout(()=>softwareUpdates(),2000);
      return;
    }
    $('#release-progress').hidden=true;
    status.textContent=error.message;
    releaseTimer=setTimeout(()=>softwareUpdates(),30000);
  }finally{
    if(request===releaseRequest && $('#release-progress').hidden)check.disabled=channel.disabled=false;
  }
}
$('#release-history').ontoggle=async event=>{
  if(!event.target.open)return;
  const list=$('#release-entries');
  list.textContent='Checking backups...';
  try{
    const entries=await api('/api/admin/updates/history');
    list.replaceChildren();
    for(const entry of entries){
      const item=document.createElement('li');
      const rollback=entry.rollback?'Rollback files present':entry.tracked?'Rollback files missing':'No rollback recorded';
      item.textContent=entry.version+' / '+new Date(entry.started*1000).toLocaleString()+' / '+rollback;
      list.append(item);
    }
  }catch(error){list.textContent=error.message}
};
addEventListener('room-admin',()=>softwareUpdates());
addEventListener('gomusic-hide',stopReleasePolling);
$('#release-channel').onchange=$('#release-check').onclick=()=>softwareUpdates(true);
$('#lyrics-settings').onsubmit=lyricsSettings;
function showAdmin(authenticated){$('#login').hidden=authenticated;$('#controls').hidden=!authenticated;$('#logout').hidden=!authenticated;if(authenticated){window.dispatchEvent(new Event('room-admin'));load();refreshPlayers();refreshArtworkProgress();refreshDiagnostics()}else{stopReleasePolling();stopDiagnostics();stopArtworkUpdates();clearLibraryReview();$('#duplicate-status').textContent='Scan to review possible duplicates.'}}
let sessionRequest=0,deviceRequest=0,playersRequest=0;
async function sessionState(){
  const request=++sessionRequest,check=$('#session-check');
  try{
    const state=await api('/api/admin/session');
    if(request!==sessionRequest)return;
    csrf=state.csrf||'';
    check.hidden=true;
    showAdmin(state.authenticated);
  }catch(error){
    if(request!==sessionRequest)return;
    check.innerHTML='Could not check session. <button>Retry</button>';
    check.querySelector('button').onclick=sessionState;
  }
}
addEventListener('gomusic-hide',()=>{
  stopDiagnostics();
  stopArtworkUpdates();
  sessionRequest++;
  deviceRequest++;
  playersRequest++;
  $('#controls').hidden=$('#login').hidden=$('#logout').hidden=true;
  $('#session-check').hidden=false;
});
addEventListener('gomusic-show',sessionState);
async function load(){const request=++deviceRequest;let status=$('#action-status');status.textContent='Loading paired devices…';try{let data=await api('/api/admin/bluetooth');if(request!==deviceRequest)return;$('#mac-audio').hidden=!data.status.supported;
if(!data.status.supported)return;
const selected=$('#output').value||data.target?.output_name;$('#speaker-status').textContent=data.status.message;$('#output').innerHTML='<option value="">Match the Bluetooth device name</option>'+data.outputs.map(name=>`<option>${escapeHtml(name)}</option>`).join('');if(data.outputs.includes(selected))$('#output').value=selected;$('#devices').innerHTML=data.devices.map(device=>`<div class="device"><div><strong>${escapeHtml(device.name)}</strong><div class="muted">${escapeHtml(device.address)} · ${device.connected?'Connected':'Disconnected'}${data.target?.address?.toLowerCase()===device.address.toLowerCase()?' · GoMusic target':''}</div></div><button data-address="${escapeHtml(device.address)}">Use this speaker</button></div>`).join('')||'<p>No paired Bluetooth devices found. Pair one in macOS Settings first.</p>';status.textContent=data.error||''}catch(error){if(request===deviceRequest)status.textContent=error.message}}
function escapeHtml(value){let div=document.createElement('div');div.textContent=value;return div.innerHTML}
$('#login-form').onsubmit=async event=>{event.preventDefault();$('#login-status').textContent='Checking…';try{let result=await api('/api/admin/session',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:$('#password').value})});csrf=result.csrf;$('#password').value='';showAdmin(true)}catch(error){$('#login-status').textContent=error.message}};
$('#devices').onclick=async event=>{let button=event.target.closest('[data-address]');if(!button)return;button.disabled=true;$('#action-status').textContent='Connecting and selecting output…';try{let result=await api('/api/admin/bluetooth/target',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({address:button.dataset.address,output_name:$('#output').value||null})});$('#action-status').textContent=result.message;setTimeout(load,1500)}catch(error){$('#action-status').textContent=error.message}finally{button.disabled=false}};
async function refreshPlayers(change){
  const request=++playersRequest;
  const notice=$('#player-notice');
  notice.textContent='';
  try{
    const data=await api('/api/admin/player',change?{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(change)}:{});
    if(request!==playersRequest)return;
    $('#prefer-host').checked=data.prefer_host;
    const list=$('#player-list');
    list.textContent=data.devices.length?'':'No connected players.';
    for(const device of data.devices){
      const row=document.createElement('div');
      row.className='device';
      row.textContent=device.name+(device.host?' (host)':'')+(device.master?' · Playing here':' · Remote');
      if(!device.master){
        const button=document.createElement('button');
        button.textContent='Move playback here';
        button.onclick=()=>refreshPlayers({sid:device.sid});
        row.append(button);
      }
      list.append(row);
    }
    $('#health').textContent=`Up ${Math.floor(data.uptime/3600)}h ${Math.floor(data.uptime/60)%60}m · ${(data.free_bytes/1073741824).toFixed(1)} GB free · ${data.tracks} tracks · yt-dlp ${data.downloader}${data.prayer_locked?' · Prayer pause':''}`;
  }catch(error){
    if(request!==playersRequest)return;
    if(change?.prefer_host!==undefined)$('#prefer-host').checked=!change.prefer_host;
    notice.textContent=error.message;
  }
}
$('#refresh-players').onclick=()=>refreshPlayers();
$('#prefer-host').onchange=event=>refreshPlayers({prefer_host:event.target.checked});
$('#restart-server').onclick=async event=>{
  if(!confirm('Restart GoMusic for everyone? Playback will briefly stop.'))return;
  const button=event.currentTarget, notice=$('#player-notice');
  button.disabled=true;
  try{
    await api('/api/admin/restart',{method:'POST'});
    notice.textContent='Restarting GoMusic…';
    for(let i=0;i<20;i++){
      await new Promise(resolve=>setTimeout(resolve,1500));
      try{await api('/api/admin/player');location.reload();return}catch{}
    }
    notice.textContent='Server did not respond. Check GoMusic on the host.';
  }catch(error){notice.textContent=error.message}
  finally{button.disabled=false}
};
$('#refresh').onclick=load;$('#logout').onclick=async()=>{await api('/api/admin/session',{method:'DELETE'});csrf='';showAdmin(false)};$('#close').onclick=()=>window.parent!==window?parent.postMessage({type:'gomusic-close-tools'},location.origin):location.assign('/');if(window.parent===window)sessionState();

$('#update-downloader').onclick=async event=>{
  const button=event.currentTarget,status=$('#update-status');
  button.disabled=true;
  status.textContent='Checking for yt-dlp updates…';
  try{
    const result=await api('/api/admin/yt-dlp/update',{method:'POST'});
    status.textContent='Installed yt-dlp '+result.version;
  }catch(error){status.textContent=error.message}
  finally{button.disabled=false}
};

let pairs=[], healthRequest;
function clearLibraryReview(){
  healthRequest?.abort();
  pairs=[];
  for(const id of ['health-counts','health-details','duplicate-list'])$('#'+id).replaceChildren();
  $('#review-filter').hidden=true;
}
function label(tag,text){
  const node=document.createElement(tag);
  node.textContent=text;
  return node;
}
async function refreshHealth(){
  healthRequest?.abort();
  const request=healthRequest=new AbortController();
  const status=$('#health-status'), counts=$('#health-counts'), details=$('#health-details');
  status.textContent='Reading the library index...';
  try{
    const data=await api('/api/admin/library-health',{signal:request.signal});
    if(request.signal.aborted)return;
    counts.replaceChildren();
    details.replaceChildren();
    status.textContent='Based on the library index. Restart after restoring missing files. Categories can overlap.';
    for(const [key,title] of Object.entries({available:'Available',missing:'Missing files',metadata:'Check metadata',duration:'Unknown duration'})){
      const item=data[key], box=document.createElement('div');
      box.append(label('dt',title),label('dd',item.count??item));
      counts.append(box);
      if(!item.count)continue;
      const group=document.createElement('details'), files=document.createElement('ul');
      group.append(label('summary',title+' ('+item.files.length+' of '+item.count+')'),files);
      for(const name of item.files)files.append(label('li',name));
      details.append(group);
    }
  }catch(error){
    if(request.signal.aborted)return;
    if(error.status===401||error.status===403)return showAdmin(false);
    status.textContent=error.message;
  }
}
addEventListener('room-admin',refreshHealth);
$('#refresh-health').onclick=refreshHealth;

function renderPairs(){
  const list=$('#duplicate-list'), pending=pairs.filter(p=>p.choice==='pending').length;
  $('#duplicate-status').textContent=pairs.length?pending+' pending, '+(pairs.length-pending)+' reviewed.':'No likely duplicates found.';
  $('#review-filter').hidden=!pairs.length;
  list.replaceChildren();
  const waiting=$('#review-kind').value==='pending';
  const visible=pairs.filter(p=>(p.choice==='pending')===waiting);
  if(pairs.length&&!visible.length)list.append(label('p',waiting?'No pairs waiting for review.':'No reviewed pairs yet.'));
  let shown=0;
  function more(){
    const chunk=visible.slice(shown,shown+25);
    shown+=chunk.length;
    for(const pair of chunk){
      const row=document.createElement('article'), actions=document.createElement('div');
      actions.className='row';
      row.append(label('strong',pair.reason));
      for(const key of ['left','right']){
        const track=pair[key], seconds=Math.floor(track.duration||0);
        const duration=seconds?Math.floor(seconds/60)+':'+String(seconds%60).padStart(2,'0'):'Unknown duration';
        const song=label('p',(key==='left'?'A. ':'B. ')+track.artist+' - '+track.title+' / '+duration);
        song.append(label('small',track.filename+(track.source_id?' / YouTube ID '+track.source_id:'')));
        row.append(song);
      }
      const options={left:'Prefer A',right:'Prefer B',both:'Keep both'};
      if(!waiting)row.append(label('p','Saved choice: '+options[pair.choice]));
      const message=label('p','');
      message.setAttribute('role','status');
      for(const [choice,title] of Object.entries(waiting?options:{pending:'Undo review'})){
        const button=label('button',title);
        button.onclick=async()=>{
          for(const node of actions.children)node.disabled=true;
          try{
            await api('/api/admin/duplicates/'+pair.left.id+'/'+pair.right.id,{
              method:'PUT',headers:{'Content-Type':'application/json'},
              body:JSON.stringify({choice,previous:pair.choice,signature:pair.signature})
            });
            if(!pairs.includes(pair))return;
            pair.choice=choice;
            renderPairs();
          }catch(error){
            if(error.status===401||error.status===403)return showAdmin(false);
            message.textContent=error.message;
            for(const node of actions.children)node.disabled=error.status===409;
          }
        };
        actions.append(button);
      }
      row.append(actions,message);
      list.append(row);
    }
    if(shown<visible.length){
      const button=label('button','Show more pairs');
      button.onclick=()=>{button.remove();more()};
      list.append(button);
    }
  }
  more();
}
$('#review-kind').onchange=renderPairs;
$('#scan-duplicates').onclick=async event=>{
  const button=event.currentTarget, status=$('#duplicate-status'), token=csrf;
  button.disabled=true;
  pairs=[];
  $('#duplicate-list').replaceChildren();
  $('#review-filter').hidden=true;
  status.textContent='Comparing songs...';
  try{
    const result=await api('/api/admin/duplicates');
    if($('#controls').hidden||csrf!==token)return;
    pairs=result;
    $('#review-kind').value=pairs.some(p=>p.choice==='pending')?'pending':'done';
    renderPairs();
  }catch(error){
    if(error.status===401||error.status===403)return showAdmin(false);
    status.textContent=error.message;
  }finally{button.disabled=false}
};
