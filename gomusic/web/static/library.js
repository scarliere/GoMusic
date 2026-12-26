let trackRequest, searchDelay, pinnedId=0;
const batchSize=80;
let selecting=false;
const selectedSongs=new Set();
function trackRow(track){
  const details=[track.artist,track.album?.trim(),fmt(track.duration)].filter(Boolean).join(' · ');
  const warning=track.catalog_duration>0
    ? `<span class="duration-warning">Duration mismatch (catalog ${fmt(track.catalog_duration)})</span>`:'';
  const suggestion=track.suggested_title&&!selecting
    ? `<button type="button" class="title-suggestion" data-tool-path="/library/edit" data-edit-id="${track.id}">Title suggestion &rsaquo;</button>`:'';
  const tag=selecting?'label':'div';
  const action=selecting?`<input type="checkbox" value="${track.id}" ${selectedSongs.has(track.id)?'checked':''}>`:`<button class="add" data-id="${track.id}">＋ Queue</button>`;
  return `<${tag} class="track" data-track-id="${track.id}"><track-art class="mini-cover" data-cover-id="${track.id}" data-artist="${esc(track.artist).replaceAll('"','&quot;')}"></track-art><div class="meta"><strong>${esc(track.title)}</strong><small>${esc(details)}</small>${warning}${suggestion}</div>${action}</${tag}>`;
}
async function loadTracks(append=false,refresh=false){
  clearTimeout(searchDelay);
  trackRequest?.abort();
  const request=trackRequest=new AbortController();
  const list=$('#tracks'), more=$('#more-tracks'), status=$('#library-status');
  const params=new URLSearchParams({q:$('#search').value,sort:$('#library-sort').value,direction:$('#library-direction').value});
  if(pinnedId)params.set('focus',pinnedId);
  list.setAttribute('aria-busy','true');
  more.disabled=true;
  status.textContent='';
  let rows=[], hasMore=false;
  const count=refresh?Math.max(batchSize,tracks.length):batchSize;
  try{
    do{
      params.set('limit',Math.min(count-rows.length,200));
      params.set('offset',(append?tracks.length:0)+rows.length);
      const data=await api('/api/tracks?'+params,{signal:request.signal});
      if(request.signal.aborted)return;
      rows.push(...data.tracks);
      hasMore=data.more;
    }while(hasMore&&rows.length<count);
    tracks=append?tracks.concat(rows):rows;
    const markup=rows.map(trackRow).join('');
    if(append)list.insertAdjacentHTML('beforeend',markup);
    else list.innerHTML=markup|| (params.get('q')?'<p>No matching songs.</p>':'<p>No MP3s yet. Add the first one.</p>');
    more.hidden=!hasMore;
    more.textContent='Show more songs';
    more.onclick=()=>loadTracks(true);
    updateRandomControl();
  }catch(error){
    if(request.signal.aborted)return;
    if(!tracks.length)list.replaceChildren();
    status.textContent='Could not load songs. Check your connection.';
    more.textContent='Retry';
    more.hidden=false;
    more.onclick=()=>loadTracks(append,refresh);
  }finally{
    if(!request.signal.aborted){
      list.removeAttribute('aria-busy');
      more.disabled=false;
    }
  }
}
async function revealTrack(id){
  let row=document.querySelector(`[data-track-id="${id}"]`);
  if(!row){
    pinnedId=id;
    $('#search').value='';
    await loadTracks();
    row=document.querySelector(`[data-track-id="${id}"]`);
  }
  if(row){
    row.classList.add('just-added');
    row.scrollIntoView({block:'center'});
  }
}
