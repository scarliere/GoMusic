(()=>{
  const key='gomusicAudioOutput';
  const player=document.querySelector('#audio');
  const media=navigator.mediaDevices;
  if(player){
    if(!player.setSinkId)return;
    async function restore(){
      try{
        await player.setSinkId(localStorage.getItem(key)||'');
      }catch{
        toast('Saved speaker unavailable. Check Audio output in Admin.');
      }
    }
    restore();
    addEventListener('storage',event=>{if(event.key===key)restore()});
    return;
  }
  const select=document.querySelector('#audio-output');
  const status=document.querySelector('#audio-status');
  const choose=document.querySelector('#audio-choose');
  const preview=new Audio();
  const supported=Boolean(preview.setSinkId && media?.enumerateDevices);
  const instructions='Select an output in system sound settings. For browser controls, try localhost on the host in a supported browser.';
  async function refresh(){
    if(!supported){
      status.textContent=instructions;
      return;
    }
    try{
      const devices=await media.enumerateDevices();
      const outputs=devices.filter(d=>d.kind==='audiooutput'&&d.deviceId&&d.deviceId!=='default');
      const current=devices.find(d=>d.kind==='audiooutput'&&d.deviceId==='default');
      select.replaceChildren(new Option(current?.label||'System default',''));
      for(const d of outputs)select.add(new Option(d.label||'Speaker '+select.length,d.deviceId));
      const active=window.parent.document.querySelector('#audio');
      const selected=devices.find(d=>d.kind==='audiooutput' && d.deviceId===active?.sinkId);
      document.querySelector('#audio-current').textContent=active?
        'Player output: '+(active.sinkId?(selected?.label||'Selected device'):(current?.label||'System default')):
        'Open Admin from the player to see its current output.';
      const saved=localStorage.getItem(key)||'';
      select.value=saved;
      if(select.selectedIndex<0){
        select.selectedIndex=0;
        status.textContent='Saved speaker unavailable. Connect it and refresh, or save another output.';
      }else{
        status.textContent='Preferred output: '+select.selectedOptions[0].textContent+
          (outputs.length?'':' · Your browser only exposes the system default.');
      }
    }catch{status.textContent=instructions}
  }
  choose.hidden=!supported||!media?.selectAudioOutput;
  select.disabled=document.querySelector('#audio-save').disabled=!supported;
  document.querySelector('#audio-refresh').onclick=refresh;
  document.querySelector('#audio-permission').hidden=!supported||!choose.hidden||!media?.getUserMedia;
  document.querySelector('#audio-reveal').onclick=async()=>{
    try{
      const stream=await media.getUserMedia({audio:true});
      stream.getTracks().forEach(track=>track.stop());
      await refresh();
    }catch{status.textContent='No additional access granted. Use system sound settings or try another browser.'}
  };
  choose.onclick=async()=>{
    try{
      const result=await media.selectAudioOutput();
      await refresh();
      if(![...select.options].some(item=>item.value===result.deviceId))
        select.add(new Option(result.label||'Selected speaker',result.deviceId));
      select.value=result.deviceId;
      status.textContent='Test the selected speaker or save it as your default.';
    }catch{status.textContent='No speaker selected. Check browser permissions.'}
  };
  document.querySelector('#audio-save').onclick=async()=>{
    const id=select.value;
    try{
      await preview.setSinkId(id);
      const active=window.parent.document.querySelector('#audio');
      if(active)await active.setSinkId(id);
      localStorage.setItem(key,id);
      await refresh();
    }catch{status.textContent='Could not save this output. Check permissions and reconnect the device.'}
  };
  document.querySelector('#audio-test').onclick=async()=>{
    try{
      if(supported)await preview.setSinkId(select.value);
      preview.src='/static/test-tone.wav';
      preview.volume=0.2;
      await preview.play();
      status.textContent='Playing a short test tone on '+select.selectedOptions[0].textContent+'.';
    }catch{status.textContent='Audio test failed. Check the selected output and browser permissions.'}
  };
  addEventListener('room-admin',refresh);
})();
