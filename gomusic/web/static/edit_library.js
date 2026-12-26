const status=document.querySelector('#edit-status');
let revision=0,pending=0;
async function api(url,options){let response=await fetch(url,options),body=await response.json().catch(()=>({}));if(!response.ok)throw new Error(body.error||'Request failed');return body}
function editing(){
  return pending||Array.from(document.querySelectorAll('.edit-row input')).some(input=>input.value!==input.defaultValue);
}
async function refreshMetadata(){
  const request=++revision;
  if(editing())return;
  try{
    const response=await fetch('/library/edit',{cache:'no-store'});
    if(!response.ok)throw new Error();
    const html=await response.text();
    if(request!==revision||editing())return;
    const next=new DOMParser().parseFromString(html,'text/html');
    const sections=['#needs-attention','#resolved-library'];
    if(!sections.every(id=>next.querySelector(id)))throw new Error();
    for(const id of sections)document.querySelector(id).replaceWith(next.querySelector(id));
    filterRows();
  }catch(error){
    if(request!==revision)return;
    status.textContent='Could not refresh metadata. ';
    const retry=document.createElement('button');
    retry.textContent='Retry';
    retry.onclick=()=>{status.textContent='';refreshMetadata()};
    status.append(retry);
  }
}
addEventListener('gomusic-library',refreshMetadata);
const kind=document.querySelector('#review-kind'),search=document.querySelector('#review-search');
function filterRows(){
  const query=search.value.trim().toLowerCase();
  let count=0;
  for(const form of document.querySelectorAll('.edit-row')){
    const issues=form.dataset.issues;
    const matches=!kind.value||(kind.value==='any'?!!issues:issues.split(' ').includes(kind.value));
    form.hidden=!matches||!!query&&![form.elements.namedItem('title').value,form.elements.namedItem('artist').value,
      form.querySelector('small').textContent].some(value=>value.toLowerCase().includes(query));
    if(!form.hidden)count++;
  }
  document.querySelector('#review-count').textContent=count+' shown';
}
kind.onchange=search.oninput=filterRows;
filterRows();
async function reviewMetadata(button){
  const form=button.form,action=button.dataset.review,result=form.querySelector('.review-result');
  if(editing()){result.textContent='Save or revert drafts before reviewing.';return}
  const body={action,revision:form.dataset.revision};
  if(action==='undo'){
    body.before=JSON.parse(button.dataset.before);
    if(!confirm('Restore previous metadata?\\n'+body.before.filter(Boolean).join(' / ')))return;
  }
  if(action==='choose')body.token=form.querySelector('.album-options').value;
  pending++;
  button.disabled=true;
  result.textContent=action==='albums'?'Looking for matching recordings...':'Saving...';
  try{
    const data=await api('/api/tracks/'+form.dataset.id+'/review',{method:'POST',
      headers:{'Content-Type':'application/json','X-GoMusic-Metadata':'1'},body:JSON.stringify(body)});
    if(action==='albums'){
      result.textContent=data.albums.length?'':'No matching albums. ';
      if(data.failed.length)result.append('Unavailable: '+data.failed.join(', '));
      if(!data.albums.length)return;
      const select=document.createElement('select'),apply=document.createElement('button');
      select.className='album-options';
      select.setAttribute('aria-label','Matching albums');
      for(const item of data.albums)select.add(new Option([item.name,item.artist,item.provider].filter(Boolean).join(' / '),item.token));
      apply.type='button';
      apply.dataset.review='choose';
      apply.textContent='Save album';
      result.append(select,apply);
      select.focus();
      return;
    }
    toast(({undo:'Previous metadata restored.',choose:'Album saved.',dismiss:'Suggestion dismissed.',restore:'Suggestion restored.'})[action]);
  }catch(error){result.textContent=error.message;return}
  finally{button.disabled=false;pending--}
  refreshMetadata();
}

async function change(button,action){
  if(button.disabled)return;
  button.disabled=true;
  pending++;
  try{
    await action();
    toast(status.textContent);
  }catch(error){status.textContent=error.message;return}
  finally{button.disabled=false;pending--}
  refreshMetadata();
}
document.querySelector('#resolve-all').onclick=event=>change(event.currentTarget,async()=>{
  status.textContent='Resolving metadata…';
  const result=await api('/api/tracks/resolve',{method:'POST'});
  status.textContent=`Resolved ${result.resolved}, ${result.remaining} still need review.`;
});
document.addEventListener('submit',event=>{
  const form=event.target;
  if(!form.matches('.edit-row'))return;
  event.preventDefault();
  change(form.querySelector('button[type="submit"]'),async()=>{
    const title=form.elements.namedItem('title'),artist=form.elements.namedItem('artist');
    const values={title:title.value,artist:artist.value};
    await api('/api/tracks/'+form.dataset.id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(values)});
    if(values.title!==title.defaultValue)form.querySelector('.use-title')?.closest('.title-advice').remove();
    if(values.artist!==artist.defaultValue)form.querySelector('.use-artist')?.closest('.title-advice').remove();
    title.defaultValue=values.title;
    artist.defaultValue=values.artist;
    status.textContent='Metadata saved.';
  });
});
document.addEventListener('click',event=>{
  if(event.target.matches('[data-review]'))return reviewMetadata(event.target);
  if(event.target.matches('.use-title')||event.target.matches('.use-artist')){
    const field=event.target.matches('.use-title')?'title':'artist';
    const input=event.target.form.elements.namedItem(field);
    const suggestion=event.target.closest('.title-advice').querySelector('strong').textContent;
    if(input.value!==input.defaultValue && input.value!==suggestion && !confirm('Replace your unsaved '+field+'?'))return;
    input.value=suggestion;
    input.focus();
    return;
  }
  if(!event.target.matches('.delete-song'))return;
  const form=event.target.closest('.edit-row'),fields=form.elements;
  const title=fields.namedItem('title').value.trim(),artist=fields.namedItem('artist').value.trim();
  if(!confirm(`Permanently delete “${title}” by ${artist}?\n\nThis removes the downloaded MP3 from the host and cannot be undone.`))return;
  change(event.target,async()=>{
    status.textContent='Deleting song…';
    await api('/api/tracks/'+form.dataset.id,{method:'DELETE'});
    form.remove();
    status.textContent='Song and downloaded MP3 deleted.';
  });
});

const dialog=document.querySelector('#art-dialog'),fileInput=document.querySelector('#art-file');
const artStatus=document.querySelector('#art-status'),preview=dialog.querySelector('track-art');
document.addEventListener('click',event=>{
  const button=event.target.closest('.cover-edit');
  if(!button)return;
  const form=button.closest('.edit-row');
  document.querySelector('#art-title').textContent=form.elements.namedItem('title').defaultValue;
  preview.track={track_id:form.dataset.id,artist:form.elements.namedItem('artist').defaultValue};
  artStatus.textContent='Upload a JPEG, PNG or WebP up to 8 MB. Custom covers stay until reset.';
  dialog.showModal();
  checkCover();
});
document.querySelector('#close-art').onclick=()=>dialog.close();
document.querySelector('#choose-art').onclick=()=>fileInput.click();
fileInput.onchange=()=>{
  const file=fileInput.files[0];
  fileInput.value='';
  if(file)updateCover('upload',file);
};
for(const button of dialog.querySelectorAll('[data-art-action]')){
  button.onclick=()=>updateCover(button.dataset.artAction);
}
let checkTimer,checkVersion=0;
dialog.onclose=()=>{clearTimeout(checkTimer);checkVersion++};
async function checkCover(){
  clearTimeout(checkTimer);
  const version=++checkVersion,id=preview.trackId;
  try{
    const state=await api('/api/tracks/'+id+'/artwork/status');
    if(version!==checkVersion||!dialog.open)return;
    const waiting=['pending','reset','refresh'].includes(state.source);
    dialog.querySelector('[data-art-action="refresh"]').hidden=!state.online||state.source==='manual';
    artStatus.textContent={
      archive:'Cover Art Archive · MusicBrainz release',
      embedded:'Embedded MP3 artwork',
      album:'Shared album artwork',
      deezer:'Deezer album artwork',
      itunes:'iTunes album artwork',
      manual:'Custom cover saved. Reset to resume automatic matching.',
      missing:'No matching cover found. You can upload your own.',
      unavailable:'Install Pillow on the host to enable artwork.',
      delayed:'Lookup unavailable. GoMusic will retry later.'
    }[state.source]||'Checking artwork in the background…';
    if(waiting)checkTimer=setTimeout(checkCover,3000);
    else refreshArtwork(id);
  }catch(error){if(version===checkVersion)artStatus.textContent='Could not check artwork.'}
}
async function updateCover(action,file){
  if(action==='reset'&&!confirm('Remove any custom cover and restore automatic artwork?'))return;
  if(file?.size>8*1024*1024){artStatus.textContent='Choose an image up to 8 MB.';return}
  clearTimeout(checkTimer);
  checkVersion++;
  const id=preview.trackId;
  const buttons=dialog.querySelectorAll('button:not(#close-art)');
  for(const button of buttons)button.disabled=true;
  artStatus.textContent='Updating artwork…';
  try{
    await api('/api/tracks/'+id+'/artwork?action='+action,{
      method:'POST',headers:{'X-GoMusic-Artwork':'1'},body:file
    });
    if(preview.trackId===id&&dialog.open)checkCover();
  }catch(error){
    if(preview.trackId===id)artStatus.textContent=error.message;
  }finally{
    for(const button of buttons)button.disabled=false;
  }
}
