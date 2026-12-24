(()=>{
  const toggle=$('#select-songs'), options=$('#selection-options'), bar=$('#song-actions');
  const list=$('#tracks'), status=$('#selection-status'), dialog=$('#song-dialog');
  const form=$('#selection-form'), save=$('#save-songs'), error=$('#song-error');
  const playlist=$('#song-playlist'), operation=$('#song-operation');
  let busy=false, preview=null;

  function update(){
    const count=selectedSongs.size;
    $('#selected-count').textContent=count+' selected';
    for(const button of bar.querySelectorAll('button'))button.disabled=busy||(!count&&button.id!=='cancel-selection');
    toggle.disabled=busy;
    options.inert=list.inert=busy;
  }
  function mode(on){
    selecting=on;
    selectedSongs.clear();
    toggle.textContent=on?'Cancel':'Select';
    toggle.setAttribute('aria-pressed',String(on));
    options.hidden=bar.hidden=!on;
    if(tracks.length)list.innerHTML=tracks.map(trackRow).join('');
    status.textContent='';
    update();
  }
  function sync(){
    for(const box of list.querySelectorAll('input[type=checkbox]'))box.checked=selectedSongs.has(+box.value);
    update();
  }
  function message(err){
    try{return JSON.parse(err.message).error||err.message}catch{return err.message}
  }
  async function run(fn){
    if(busy)return;
    busy=true;
    update();
    status.textContent='';
    try{await fn()}
    catch(err){status.textContent=message(err);toast(status.textContent)}
    finally{busy=false;update()}
  }
  toggle.onclick=()=>mode(!selecting);
  $('#cancel-selection').onclick=()=>mode(false);
  list.onchange=event=>{
    const box=event.target;
    if(!selecting||box.type!=='checkbox')return;
    if(box.checked)selectedSongs.add(+box.value);
    else selectedSongs.delete(+box.value);
    update();
  };
  $('#clear-songs').onclick=()=>{selectedSongs.clear();sync()};
  function selectResults(filtered){
    return run(async()=>{
      const params=new URLSearchParams({ids:1,q:filtered?$('#search').value:'',
        sort:$('#library-sort').value,direction:$('#library-direction').value});
      if(pinnedId)params.set('focus',pinnedId);
      const ids=await api('/api/tracks?'+params);
      for(const id of ids)selectedSongs.add(id);
      sync();
      if(!ids.length)status.textContent='No matching songs.';
    });
  }
  $('#select-all').onclick=()=>selectResults(false);
  $('#select-filtered').onclick=()=>selectResults(true);
  function send(url,body,method='POST'){
    return api(url,{method,headers:{'Content-Type':'application/json','X-GoMusic-Selection':'1'},
      body:JSON.stringify(body)});
  }
  $('#queue-selected').onclick=()=>run(async()=>{
    const ids=[...selectedSongs];
    await send('/api/queue',{device_id:deviceId,track_ids:ids});
    mode(false);
    toast('Queued '+ids.length+' songs.');
  });

  function openDialog(rows){
    preview=rows;
    error.textContent='';
    $('#playlist-options').hidden=!!rows;
    if(operation)$('#manage-options').hidden=!rows;
    $('#song-dialog-title').textContent=(rows?'Manage songs':'Add to playlist')+' ('+selectedSongs.size+')';
    save.textContent='Save';
    save.disabled=false;
    dialog.showModal();
  }
  playlist.onchange=()=>$('#new-list-name').hidden=!!playlist.value;
  $('#playlist-selected').onclick=()=>run(async()=>{
    if(selectedSongs.size>500)throw Error('Select up to 500 songs for a playlist.');
    const playlists=await api('/api/playlists');
    form.reset();
    playlist.replaceChildren(new Option('Create playlist',''));
    for(const item of playlists)playlist.add(new Option(item.name,item.id));
    playlist.onchange();
    openDialog(null);
  });
  async function addPlaylist(){
    const ids=[...selectedSongs], url='/api/playlists';
    if(!playlist.value){
      await send(url,{device_id:deviceId,name:$('#song-playlist-name').value,track_ids:ids});
      return;
    }
    const path=url+'/'+playlist.value;
    const item=await api(path);
    const merged=new Set(item.tracks.map(track=>track.id));
    for(const id of ids)merged.add(id);
    if(merged.size===item.tracks.length)throw Error('All selected songs are already in this playlist.');
    await send(path,{name:item.name,revision:item.revision,track_ids:[...merged]},'PUT');
  }
  const changes=()=>Object.fromEntries(['artist','title'].map(key=>[key,$('#song-'+key).value.trim()]).filter(([,v])=>v));
  function showPreview(){
    const action=operation.value, fields=changes();
    $('#edit-fields').hidden=action!=='edit';
    $('#delete-warning').hidden=action!=='remove';
    $('#identify-note').hidden=action!=='identify';
    save.textContent={edit:'Apply changes',remove:'Delete files',identify:'Start identification'}[action];
    save.disabled=action==='edit'?!Object.keys(fields).length:action==='remove'&&$('#delete-confirm').value!=='DELETE';
    const nodes=preview.map(track=>{
      const item=document.createElement('li');
      item.textContent=track.artist+' - '+track.title;
      if(action==='edit')item.textContent+=' → '+(fields.artist||track.artist)+' - '+(fields.title||track.title);
      if(action==='remove')item.textContent+=' ('+track.filename+')';
      if(action==='identify'&&track.metadata_source==='manual')item.textContent+=' (skipped)';
      return item;
    });
    $('#song-preview').replaceChildren(...nodes);
  }
  const endpoint='/api/tracks/selection';
  if(operation){
    $('#manage-selected').onclick=()=>run(async()=>{
      const rows=await send(endpoint,{action:'preview',track_ids:[...selectedSongs]});
      form.reset();
      openDialog(rows);
      showPreview();
    });
    $('#manage-options').oninput=showPreview;
  }
  async function progress(){
    try{
      const job=await api(endpoint+'/status');
      status.textContent='Identification: '+job.done+' of '+job.total+' checked, '+job.resolved+' updated.';
      if(job.done<job.total)setTimeout(progress,2000);
      else toast(status.textContent);
    }catch{status.textContent='Could not check identification progress.'}
  }
  $('#dismiss-songs').onclick=()=>dialog.close();
  dialog.oncancel=event=>{if(form.inert)event.preventDefault()};
  form.onsubmit=async event=>{
    event.preventDefault();
    if(form.inert||save.disabled)return;
    form.inert=true;
    error.textContent='Saving...';
    const action=preview?operation.value:'playlist';
    try{
      if(!preview)await addPlaylist();
      else{
        const result=await send(endpoint,{action,track_ids:[...selectedSongs],preview,
          fields:changes(),confirm:$('#delete-confirm').value});
        if(result.failed?.length){
          selectedSongs.clear();
          for(const id of result.failed)selectedSongs.add(id);
          sync();
          dialog.close();
          status.textContent=result.failed.length+' songs need attention. Check playback, file access and tags before retrying.';
          toast(status.textContent);
          return;
        }
      }
      dialog.close();
      mode(false);
      toast({playlist:'Playlist saved.',edit:'Metadata updated.',remove:'Songs removed.',identify:'Identification started.'}[action]);
      if(action==='identify')progress();
    }catch(err){error.textContent=message(err)}
    finally{form.inert=false}
  };
})();
