(()=>{
  const section=document.querySelector('#host-audio');
  const setup=section.dataset.setup;
  const select=document.querySelector('#host-output');
  const notice=document.querySelector('#host-notice');
  const current=document.querySelector('#host-current');
  const refresh=document.querySelector('#host-refresh');
  const apply=document.querySelector('#host-apply');
  const test=document.querySelector('#host-test');
  const join=document.querySelector('#name-submit');
  const tone=new Audio('/static/test-tone.wav');
  tone.volume=0.2;
  const endpoint='/api/host/audio';
  async function devices(write=false){
    const id=select.value;
    refresh.disabled=apply.disabled=select.disabled=test.disabled=true;
    if(write&&join)join.disabled=true;
    notice.textContent=write?'Switching output…':'Checking devices…';
    try{
      const options={headers:{}};
      if(setup)options.headers['X-GoMusic-Setup']=setup;
      if(write){
        options.method='POST';
        options.headers['Content-Type']='application/json';
        options.body=JSON.stringify({id});
      }
      const data=await api(endpoint,options);
      const active=data.devices.find(d=>d.id===data.current);
      const saved=data.devices.find(d=>d.available&&d.id===data.saved?.id);
      current.textContent='Current: '+(active?.name||'System default')+
        (data.saved?' · Saved: '+data.saved.name+(saved?'':' (unavailable)'):'');
      select.replaceChildren(...data.devices.map(d=>{
        const option=new Option(d.name+(d.available?'':' (disconnected)'),d.id);
        option.disabled=!d.available;
        return option;
      }));
      const preferred=saved||active||data.devices.find(d=>d.available);
      if(preferred)select.value=preferred.id;
      if(!data.devices.length)select.add(new Option('No outputs detected',''));
      select.disabled=apply.disabled=!preferred;
      notice.textContent=preferred?'':'Connect a speaker in system settings, then refresh.';
      if(write){
        notice.textContent='System output saved. Use Test current output to check the sound.';
        try{
          const audio=window.parent.document.querySelector('#audio');
          if(audio?.setSinkId)await audio.setSinkId('');
          localStorage.setItem('gomusicAudioOutput','');
          if(!setup)document.querySelector('#audio-refresh').click();
        }catch{
          notice.textContent='System output saved. Select System default in the browser audio controls.';
        }
      }
    }catch(error){
      select.replaceChildren(new Option('System default',''));
      current.textContent='';
      notice.textContent=write?'Could not confirm the change. Check system sound settings and refresh.':
        'Native controls unavailable. Use system sound settings or refresh after connecting your speaker.';
    }finally{
      refresh.disabled=test.disabled=false;
      if(write&&join)join.disabled=false;
    }
  }
  select.onchange=()=>{
    notice.textContent='Select Apply & remember to change the system output before testing.';
  };
  refresh.onclick=()=>devices();
  apply.onclick=()=>devices(true);
  test.onclick=async()=>{
    try{
      tone.currentTime=0;
      await tone.play();
      notice.textContent='Playing a short tone through the current system output.';
    }catch{notice.textContent='Could not play a tone. Check system sound settings.'}
  };
  if(setup)devices();
  else addEventListener('room-admin',()=>devices());
})();
