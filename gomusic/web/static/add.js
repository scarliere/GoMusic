const $=selector=>document.querySelector(selector),socket=io();
const fmt=value=>{let seconds=Math.floor(value||0);return `${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`};
const escapeHtml=value=>{let element=document.createElement('div');element.textContent=value??'';return element.innerHTML.replaceAll('"','&quot;')};
async function api(url,options){let response=await fetch(url,options);if(!response.ok){let body=await response.json().catch(()=>({error:'Request failed'}));throw Object.assign(new Error(body.error||'Request failed'),{duplicate:body.duplicate})}return response.status===204?null:response.json()}
function status(message,error=false){let element=$('#search-status');element.textContent=message;element.classList.toggle('error',error)}
socket.on('downloader_version',version=>$('.downloader-version').textContent='yt-dlp '+version);
function failureMessage(error){
  if(/403|sign in|\bbot\b/i.test(error))return 'YouTube refused access. Try another video or ask the host to update yt-dlp.';
  if(/429/.test(error))return 'YouTube is limiting requests. Wait before retrying.';
  if(/timed? out|timeout|network|connection|resolve|temporary failure|HTTP Error 50[234]/i.test(error))return 'Network retries exhausted. Check the server connection and retry.';
  if(/private|unavailable|removed/i.test(error))return 'This video is unavailable. Try another result.';
  if(/ffmpeg|ffprobe|deno/i.test(error))return 'Ask the host to check FFmpeg and Deno.';
  if(/server restart/i.test(error))return 'Server restarted. Retry to finish this download.';
  return 'Could not add this song. Check the details before retrying.';
}
const historyPanel=$('#download-history');
let historyVersion=0,downloadVersion=0;
async function loadHistory(){
  const version=++historyVersion;
  if(!historyPanel.open)return;
  const list=$('#history-list');
  try{
    const rows=await api('/api/downloads/history');
    if(version!==historyVersion)return;
    list.innerHTML=rows.map(row=>`<p>${escapeHtml(row.title)} · ${row.status} · ${new Date(row.updated_at.replace(' ','T')+'Z').toLocaleString()}</p>`).join('')||'<p>No recent downloads.</p>';
  }catch(error){if(version===historyVersion)status('Could not refresh download history. Reopen to retry.',true)}
}
historyPanel.ontoggle=loadHistory;
let previousJobs='';
function renderDownloads(jobs){
  if(!Array.isArray(jobs))return;
  const signature=JSON.stringify(jobs);
  if(signature===previousJobs)return;
  previousJobs=signature;
  for(const job of jobs){
    if(job.status!=='completed')continue;
    for(const button of document.querySelectorAll('.download[data-url]')){
      if(button.dataset.url!==job.url)continue;
      button.disabled=true;
      button.textContent='Already downloaded';
      button.closest('article').classList.add('already-downloaded');
    }
  }
  let target=$('#downloads');
  const open=new Set([...target.querySelectorAll('details[open]')].map(el=>el.closest('article').dataset.jobId));
  if(!jobs.length){target.innerHTML='<p class="muted">No downloads queued.</p>';return}
  let queuedNumber=0;
  target.innerHTML=jobs.map(job=>{
    let label=job.status;
    if(job.status==='queued')label=`queued · position ${++queuedNumber}`;
    if(job.status==='completed')label='Added to library';
    let detail=`${label}${job.speed?' · '+escapeHtml(job.speed):''}${job.eta?' · '+escapeHtml(job.eta)+' remaining':''}`;
    let action=job.status==='completed'?`<a href="/?added=${job.track_id}" class="view-track" data-track-id="${job.track_id}">View</a>`:'';
    if(job.status==='queued')action='<button data-download-action="cancel">Cancel</button>';
    if(job.status==='failed')action=`<div class="download-actions"><button data-download-action="retry">Retry</button><button data-download-action="dismiss">Dismiss</button></div>
      <div class="download-error"><p>${failureMessage(job.error)}</p><details ${open.has(job.id)?'open':''}><summary>Details</summary>${escapeHtml(job.error)}</details></div>`;
    return `<article class="download-job ${job.status}" data-job-id="${job.id}" data-url="${escapeHtml(job.url)}"><div><strong>${escapeHtml(job.title)}</strong><small>${detail}</small></div><div class="progress"><span style="width:${Number(job.progress)||0}%"></span></div><b>${Math.round(Number(job.progress)||0)}%</b>${action}</article>`;
  }).join('');
}
async function loadDownloads(){
  const version=++downloadVersion;
  try{
    const jobs=await api('/api/downloads');
    if(version===downloadVersion)renderDownloads(jobs);
  }catch(error){
    if(version!==downloadVersion)return;
    status('Could not refresh downloads. ',true);
    const retry=document.createElement('button');
    retry.textContent='Retry';
    retry.onclick=()=>{status('');loadDownloads()};
    $('#search-status').append(retry);
  }
}
let lastResults='';
socket.on('downloads_changed',jobs=>{
  downloadVersion++;
  renderDownloads(jobs);
  const results=jobs.map(job=>job.id+job.status).join();
  if(results!==lastResults){lastResults=results;loadHistory()}
});
socket.on('connect',loadDownloads);
setInterval(()=>{if(!socket.connected&&!window.frameElement?.hidden)loadDownloads()},5000);
loadDownloads();
let searchRequest;
$('#youtube-search').onsubmit=async event=>{
  event.preventDefault();
  const query=$('#youtube-query').value.trim(),results=$('#youtube-results');
  searchRequest?.abort();
  const request=searchRequest=new AbortController();
  const pageUrl=new URL(location.href);
  pageUrl.searchParams.set('q',query);
  history.replaceState(null,'',pageUrl);
  try{localStorage.setItem('gomusicYoutubeSearch',query)}catch{}
  status('Searching YouTube…');
  results.setAttribute('aria-busy','true');
  if(!results.childElementCount)results.innerHTML='<div class="skeleton"></div>'.repeat(3);
  try{
    const videos=await api('/api/youtube/search?q='+encodeURIComponent(query),{signal:request.signal});
    if(request.signal.aborted)return;
    status(videos.length?`${videos.length} results · lyric videos first`:'No results found');
    results.innerHTML=videos.map(video=>`<article class="video-card${video.downloaded?' already-downloaded':''}"><img src="${escapeHtml(video.thumbnail)}" alt="" loading="lazy"><div class="video-copy"><div>${video.lyrics?'<span class="lyrics-badge">LYRICS</span>':''}<strong>${escapeHtml(video.title)}</strong></div><small>${escapeHtml(video.channel)} · ${fmt(video.duration)}</small></div>${video.downloaded?'<button class="download downloaded" disabled>Already downloaded</button>':`<button class="download" data-url="${escapeHtml(video.url)}" data-channel="${escapeHtml(video.channel)}" data-duration="${Number(video.duration)||0}" data-title="${escapeHtml(video.title)}">＋ Add</button>`}</article>`).join('')}
  catch(error){
    if(request.signal.aborted)return;
    if(results.querySelector('.skeleton'))results.replaceChildren();
    status(error.message+' ',true);
    const retry=document.createElement('button');
    retry.textContent='Retry';
    retry.onclick=()=>$('#youtube-search').requestSubmit();
    $('#search-status').append(retry);
  }finally{
    if(!request.signal.aborted)results.removeAttribute('aria-busy');
  }
};
document.addEventListener('click',async event=>{
  if(event.target.matches('.view-track')&&window.parent!==window){event.preventDefault();parent.postMessage({type:'gomusic-close-tools',added:event.target.dataset.trackId},location.origin);return}
  if(event.target.matches('.download')){
    const button=event.target;
    const {url,title,channel,duration}=button.dataset;
    const enqueue=allow_duplicate=>api('/api/downloads',{
      method:'POST',headers:{'Content-Type':'application/json'},
      body:JSON.stringify({url,title,channel,duration:Number(duration),allow_duplicate})
    });
    button.disabled=true;
    button.textContent='Checking…';
    try{
      try{await enqueue(false)}
      catch(error){
        const match=error.duplicate;
        if(!match)throw error;
        const length=match.duration?' · '+fmt(match.duration):'';
        if(!confirm(`Possible duplicate — ${match.reason}\n\nIn your library: ${match.artist} — ${match.title}${length}\nSelected: ${title}\n\nDownload this version anyway?`)){
          button.disabled=false;
          button.textContent='＋ Add';
          status('Download cancelled. The library is unchanged.');
          return;
        }
        await enqueue(true);
      }
      button.textContent='Queued ✓';
      status('Song added to the download queue.');
      await loadDownloads();
    }catch(error){button.disabled=false;button.textContent='Try again';status(error.message,true)}
  }
  const action=event.target.dataset.downloadAction;
  if(action){
    const button=event.target,job=button.closest('article'),url='/api/downloads/'+job.dataset.jobId;
    button.disabled=true;
    try{
      await api(action==='dismiss'?url:url+'/'+action,{method:action==='dismiss'?'DELETE':'POST'});
      if(action==='cancel'||action==='dismiss'){
        for(const add of document.querySelectorAll('.download[data-url]')){
          if(add.dataset.url===job.dataset.url){add.disabled=false;add.textContent='＋ Add'}
        }
      }
      await loadDownloads();
    }catch(error){status(error.message,true)}finally{button.disabled=false}
  }
});
const file=$('#file');$('#upload-button').onclick=()=>file.click();
file.onchange=async()=>{let selected=[...file.files];if(!selected.length)return;$('#upload-button').disabled=true;try{for(let [index,item] of selected.entries()){status(`Uploading ${index+1} of ${selected.length}…`);let form=new FormData();form.append('file',item);await api('/api/tracks',{method:'POST',body:form})}status(`${selected.length} MP3 file${selected.length===1?'':'s'} added.`)}catch(error){status(error.message,true)}finally{$('#upload-button').disabled=false;file.value=''}};
let restoredQuery=new URLSearchParams(location.search).get('q');
if(!restoredQuery){try{restoredQuery=localStorage.getItem('gomusicYoutubeSearch')}catch{}}
if(restoredQuery){$('#youtube-query').value=restoredQuery;setTimeout(()=>$('#youtube-search').requestSubmit(),0)}
