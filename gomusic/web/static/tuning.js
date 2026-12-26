(()=>{
  const form=$('#tuning-search'),provider=$('#tuning-provider'),status=$('#tuning-status');
  const endpoint='/api/admin/lyrics/tuning';
  const install=$('#tuning-install'),pill=$('#tuning-pill'),bar=$('#tuning-progress');
  let timer,version=0,ready=false;
  function showSetup(setup){
    ready=setup.ready;
    $('#tuning-platform').textContent=setup.platform;
    pill.textContent=ready?'Ready':setup.busy?'In progress':setup.error?'Needs attention':'Setup required';
    pill.classList.toggle('ready',ready);
    install.hidden=ready;
    install.disabled=setup.busy;
    install.textContent=setup.error?'Retry':'Download dependencies';
    $('#tuning-components').textContent=Object.entries(setup.components)
      .map(([name,ok])=>name+(ok?' OK':' required')).join(' / ');
    bar.hidden=!setup.busy;
    if(setup.progress)bar.value=setup.progress;
    else bar.removeAttribute('value');
    $('#tuning-step').textContent=setup.message;
  }
  install.onclick=async()=>{
    stop();
    install.disabled=true;
    try{
      showSetup(await api(endpoint+'/setup',{method:'POST'}));
      refresh();
    }catch(error){install.disabled=false;status.textContent=error.message}
  };
  function stop(){clearTimeout(timer);version++}
  function row(song,label,action){
    const li=document.createElement('li'),button=document.createElement('button');
    button.type='button';
    button.disabled=song.state==='Aligning'||(action==='POST'&&!ready);
    button.textContent=label;
    button.onclick=async()=>{
      button.disabled=true;
      try{
        await api(endpoint,{method:action,headers:{'Content-Type':'application/json'},
          body:JSON.stringify({id:song.id,key:song.key,provider:provider.value})});
        refresh();
      }catch(error){status.textContent=error.message;button.disabled=false}
    };
    li.append(song.title+' / '+song.artist+' ',button);
    return li;
  }
  async function refresh(){
    stop();
    if(document.hidden||$('#controls').hidden)return;
    const current=version,query=form.elements[0].value.trim();
    try{
      const data=await api(endpoint+'?q='+encodeURIComponent(query));
      if(current!==version)return;
      showSetup(data.setup);
      const selected=provider.value;
      provider.replaceChildren(...data.providers.map(name=>new Option(name,name)));
      if(data.providers.includes(selected))provider.value=selected;
      status.textContent=!data.installed?'':
        query?(data.matches.length?'Showing up to 25 matches. Tag songs with saved lyrics.':'No matching songs.'):'Search for a song with saved lyrics.';
      const tagged=new Set(data.jobs.map(j=>j.id));
      $('#tuning-matches').replaceChildren(...data.matches.filter(t=>!tagged.has(t.id)).map(t=>row(t,'Tag for tuning','POST')));
      $('#tuning-jobs').replaceChildren(...data.jobs.map(job=>{
        const li=row(job,job.state==='Queued'?'Remove':'Dismiss','DELETE');
        li.append(' '+job.provider+' / '+job.state+' ');
        if(job.state==='Review'){
          const link=document.createElement('a');
          link.href='/library/edit?lyrics='+job.id;
          link.textContent='Review timing';
          li.append(link);
        }
        return li;
      }));
      if(data.setup.busy||data.jobs.some(j=>['Queued','Aligning'].includes(j.state)))timer=setTimeout(refresh,2500);
    }catch(error){
      if(current!==version)return;
      status.textContent=error.message;
      if(!bar.hidden&&error.status!==401&&error.status!==403)timer=setTimeout(refresh,5000);
    }
  }
  if(csrf)refresh();
  form.onsubmit=event=>{event.preventDefault();refresh()};
  addEventListener('room-admin',refresh);
  addEventListener('gomusic-hide',stop);
  document.addEventListener('visibilitychange',refresh);
})();
