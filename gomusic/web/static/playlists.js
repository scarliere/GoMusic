const $=selector=>document.querySelector(selector),socket=io();
let playlists=[],tracks=[],current=null,selectedIds=[],dirty=false,saving=false,sortable=null;
const deviceId=(()=>{try{return localStorage.getItem('gomusicDeviceId')||''}catch{return''}})();
const esc=value=>{let node=document.createElement('div');node.textContent=value??'';return node.innerHTML};
const fmt=value=>{let seconds=Math.floor(value||0);return `${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`};
async function api(url,options){let response=await fetch(url,options),body=response.status===204?null:await response.json().catch(()=>({error:'Request failed'}));if(!response.ok)throw Object.assign(new Error(body?.error||'Request failed'),{body,status:response.status});return body}
function status(message,error=false){let output=$('#playlist-status');output.textContent=message;output.classList.toggle('error',error)}
let selection=0,listsRequest=0,visibleSongs=80;
function setDirty(value=true){selection++;dirty=value;if(value)status('Unsaved changes')}
function renderPlaylists(){
  $('#playlist-list').innerHTML=playlists.map(item=>`<button class="playlist-card${current?.id===item.id?' active':''}" data-playlist-id="${item.id}"><strong>${esc(item.name)}</strong><small>${item.track_count} song${item.track_count===1?'':'s'} · ${fmt(item.total_duration)}</small><small>Created by ${esc(item.created_by_name)}</small></button>`).join('')||'<p class="empty">No playlists yet.</p>';
}
function renderSongs(availableOnly=false){
  let query=$('#track-search').value.trim().toLowerCase(),selected=new Set(selectedIds);
  let available=tracks.filter(track=>!selected.has(track.id)&&(track.title.toLowerCase().includes(query)||track.artist.toLowerCase().includes(query)));
  $('#available-tracks').innerHTML=available.slice(0,visibleSongs).map(track=>`<div class="song-row"><div class="cover-line"><track-art data-cover-id="${track.id}" data-artist="${esc(track.artist).replaceAll('"','&quot;')}"></track-art><div><strong>${esc(track.title)}</strong><small>${esc(track.artist)} · ${fmt(track.duration)}</small></div></div><button type="button" data-add-track="${track.id}">＋ Add</button></div>`).join('')||'<p class="empty">No matching songs available.</p>';
  if(available.length>visibleSongs){
    const more=document.createElement('button');
    more.type='button';
    more.textContent='Show more songs';
    more.onclick=()=>{visibleSongs+=80;renderSongs(true)};
    $('#available-tracks').append(more);
  }
  if(availableOnly)return;
  let byId=new Map(tracks.map(track=>[track.id,track]));
  for(let track of current?.tracks||[]){
    if(!byId.has(track.id))byId.set(track.id,{...track,title:track.title+' (unavailable)'});
  }
  $('#selected-tracks').innerHTML=selectedIds.map(id=>byId.get(id)).filter(Boolean).map(track=>`<div class="song-row" data-track-id="${track.id}"><button class="drag-handle" type="button" aria-label="Drag ${esc(track.title)}">≡</button><div class="cover-line"><track-art data-cover-id="${track.id}" data-artist="${esc(track.artist).replaceAll('"','&quot;')}"></track-art><div><strong>${esc(track.title)}</strong><small>${esc(track.artist)} · ${fmt(track.duration)}</small></div></div><button type="button" data-remove-track="${track.id}" aria-label="Remove ${esc(track.title)}">×</button></div>`).join('')||'<p class="empty">Add at least one downloaded song.</p>';
  let selectedTracks=selectedIds.map(id=>byId.get(id)).filter(Boolean);$('#playlist-summary').textContent=`${selectedTracks.length} songs · ${fmt(selectedTracks.reduce((sum,track)=>sum+(track.duration||0),0))}`;
  if(sortable)sortable.destroy();sortable=selectedIds.length?Sortable.create($('#selected-tracks'),{draggable:'.song-row',handle:'.drag-handle',animation:150,onEnd:()=>{selectedIds=[...document.querySelectorAll('#selected-tracks .song-row')].map(row=>+row.dataset.trackId);setDirty();renderSongs()}}):null;
}
function resetEditor(){current=null;selectedIds=[];$('#playlist-name').value='';$('#delete-playlist').hidden=$('#queue-order').hidden=$('#queue-shuffled').hidden=true;setDirty(false);status('Choose songs to create a playlist');renderPlaylists();renderSongs();$('#playlist-name').focus()}
async function openPlaylist(id){if(saving)return;if(dirty&&!confirm('Discard your unsaved playlist changes?'))return;const request=++selection;
  let playlist;
  try{playlist=await api(`/api/playlists/${id}`)}
  catch(error){if(request===selection)throw error;return}
  if(request!==selection)return;
  current=playlist;selectedIds=current.tracks.map(track=>track.id);$('#playlist-name').value=current.name;$('#delete-playlist').hidden=$('#queue-order').hidden=$('#queue-shuffled').hidden=false;setDirty(false);status('Playlist loaded');renderPlaylists();renderSongs()}
async function loadLists(){const request=++listsRequest;const data=await Promise.all([api('/api/playlists'),api('/api/tracks?sort=alpha&direction=asc')]);if(request!==listsRequest)return false;[playlists,tracks]=data;renderPlaylists();renderSongs();return true}
$('#new-playlist').onclick=()=>{if(saving)return;if(!dirty||confirm('Discard your unsaved playlist changes?'))resetEditor()};
$('#track-search').oninput=()=>{visibleSongs=80;renderSongs(true)};$('#playlist-name').oninput=()=>setDirty();
document.addEventListener('click',event=>{let playlist=event.target.closest('[data-playlist-id]');if(playlist)openPlaylist(+playlist.dataset.playlistId).catch(error=>status(error.message,true));let add=event.target.closest('[data-add-track]');if(add){selectedIds.push(+add.dataset.addTrack);setDirty();renderSongs()}let remove=event.target.closest('[data-remove-track]');if(remove){selectedIds=selectedIds.filter(id=>id!==+remove.dataset.removeTrack);setDirty();renderSongs()}});
$('#playlist-form').onsubmit=async event=>{event.preventDefault();if(saving)return;if(!selectedIds.length)return status('Add at least one song',true);saving=true;selection++;$('#playlist-form').inert=true;let body={name:$('#playlist-name').value.trim(),track_ids:selectedIds,device_id:deviceId};if(current)body.revision=current.revision;try{current=await api(current?`/api/playlists/${current.id}`:'/api/playlists',{method:current?'PUT':'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});dirty=false;await loadLists();$('#delete-playlist').hidden=$('#queue-order').hidden=$('#queue-shuffled').hidden=false;status('Playlist saved')}catch(error){status(error.message,true)}finally{saving=false;$('#playlist-form').inert=false}};
$('#delete-playlist').onclick=async()=>{if(!current||!confirm(`Delete “${current.name}”?`))return;saving=true;selection++;$('#playlist-form').inert=true;try{await api(`/api/playlists/${current.id}`,{method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify({revision:current.revision})});await loadLists();resetEditor();status('Playlist deleted')}catch(error){status(error.message,true)}finally{saving=false;$('#playlist-form').inert=false}};
async function queueCurrent(randomized){if(!current||saving)return;saving=true;try{let result=await api(`/api/playlists/${current.id}/queue`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({device_id:deviceId,randomized})});toast(`Added ${result.added} song${result.added===1?'':'s'} to Up Next${randomized?' in random order':''}`)}catch(error){status(error.message,true)}finally{saving=false}}
$('#queue-order').onclick=()=>queueCurrent(false);$('#queue-shuffled').onclick=()=>queueCurrent(true);
socket.on('playlists_changed',async change=>{if(saving)return;if(dirty){status('This playlist collection changed elsewhere. Save will check for conflicts.',true);return}refreshLists()});
async function refreshLists(){
  const before=selection,request=listsRequest+1;
  try{
    if(!await loadLists()||dirty||selection!==before||!current)return;
    if(playlists.some(item=>item.id===current.id))await openPlaylist(current.id);
    else resetEditor();
  }catch(error){
    if(request!==listsRequest)return;
    status('Could not refresh playlists. ',true);
    const retry=document.createElement('button');
    retry.type='button';
    retry.textContent='Retry';
    retry.onclick=()=>{status('');refreshLists()};
    $('#playlist-status').append(retry);
  }
}
if(window.parent===window)socket.on('artwork_changed',id=>refreshArtwork(id));
socket.on('library_changed',refreshLists);
refreshLists();
