(()=>{
  const get=id=>document.getElementById('lyric-'+id);
  const dialog=get('editor'),notice=get('notice'),source=get('source'),review=get('review');
  const scrub=get('scrub'),follow=get('follow'),save=get('save'),search=get('search');
  const headers={'Content-Type':'application/json','X-GoMusic-Lyrics':'1'};
  let id,url,data,lines,offset,live,timer,poll,version=0,choices=[],searchKey;
  const seconds=ms=>(ms>0?'+':'')+(ms/1000).toFixed(1)+'s';

  function preview(){
    const clock=window.parent.lyricClock?.(id);
    follow.disabled=!clock||live;
    if(live&&clock)scrub.value=clock.time;
    const time=live&&clock?clock.time:Number(scrub.value);
    const mode=live&&clock?'Live':'Preview only';
    get('position').textContent=mode+' / '+Math.floor(time/60)+':'+(time%60).toFixed(1).padStart(4,'0');
    let next=lines.findIndex(line=>line[0]>time*1000-offset);
    if(next<0)next=lines.length;
    get('before').textContent=lines[next-2]?.[1]||'';
    get('line').textContent=lines.length?(lines[next-1]?.[1]||'...'):'No timed lyrics';
    get('after').textContent=lines[next]?.[1]||'';
    get('offset').textContent=seconds(offset);
    for(const button of dialog.querySelectorAll('[data-step]')){
      button.disabled=Math.abs(offset+Number(button.dataset.step))>60000;
    }
  }

  function selectSource(){
    const saved=source.value==='saved';
    lines=saved?data.lines:source.value==='local'?data.local:
      source.value==='tuning'?data.tuning.lines:choices[Number(source.value)].lines;
    offset=saved?data.offset:0;
    review.value=saved?data.status:lines.length?'Downloaded':'Missing';
    review.disabled=get('timing').disabled=!lines.length;
    save.disabled=!lines.length&&saved;
    scrub.max=Math.max(1,data.duration,(lines.at(-1)?.[0]||0)/1000+2);
    if(!window.parent.lyricClock?.(id))scrub.value=Math.max(0,((lines[0]?.[0]||0)+offset)/1000);
    preview();
  }

  function load(state){
    data=state;
    choices=[];
    searchKey=null;
    source.replaceChildren(new Option(data.source||(data.lines.length?'Local .lrc file':'No local lyrics'),'saved'));
    if(data.source)source.add(new Option(data.local.length?'Original .lrc file':'Remove alternative (no local file)','local'));
    if(data.tuning)source.add(new Option(data.tuning.label+' / Test suggestion','tuning'));
    const auto=data.automatic,warning=get('warning');
    warning.hidden=!auto;
    if(auto){
      warning.textContent='Review / '+auto.score+' points / '+auto.delta+'s difference '+auto.reason;
      if(auto.choice){
        choices=[auto.choice];
        searchKey=auto.key;
        source.add(new Option('Suggested / '+auto.choice.label+'s','0'));
      }
    }
    search.hidden=!data.online;
    get('offline').hidden=data.online;
    get('body').hidden=false;
    selectSource();
  }

  document.addEventListener('click',async event=>{
    const button=event.target.closest('.lyric-edit');
    if(!button)return;
    const row=button.closest('.edit-row'),request=++version;
    id=Number(row.dataset.id);
    url='/api/tracks/'+id+'/lyrics/';
    const title=row.elements.namedItem('title').defaultValue;
    const artist=row.elements.namedItem('artist').defaultValue;
    get('heading').textContent=title+' / '+artist;
    get('query').value=(title+' '+(artist==='Unknown artist'?'':artist)).trim().slice(0,300);
    get('body').hidden=true;
    get('body').inert=false;
    search.querySelector('button').disabled=false;
    notice.textContent='Loading lyrics...';
    dialog.showModal();
    try{
      const state=await api(url+'edit');
      if(request!==version||!dialog.open)return;
      live=true;
      load(state);
      notice.textContent=state.tuning?'Choose the test suggestion under Lyrics source. Check the timing before saving.':
        'Preview changes here. Save to update all players.';
      timer=setInterval(preview,100);
    }catch(error){if(request===version)notice.textContent=error.message}
  });
  const requested=new URLSearchParams(location.search).get('lyrics');
  if(/^\d+$/.test(requested))document.querySelector('.edit-row[data-id="'+requested+'"] .lyric-edit')?.click();
  get('close').onclick=()=>dialog.close();
  dialog.onclose=()=>{version++;clearInterval(timer);clearTimeout(poll)};
  source.onchange=selectSource;
  scrub.oninput=()=>{live=false;preview()};
  follow.onclick=()=>{live=true;preview()};
  function adjust(value){
    offset=value;
    if(review.value==='Verified')review.value='Downloaded';
    notice.textContent='Unsaved timing adjustment';
    preview();
  }
  get('reset').onclick=()=>adjust(0);
  for(const button of dialog.querySelectorAll('[data-step]')){
    button.onclick=()=>adjust(offset+Number(button.dataset.step));
  }
  search.onsubmit=async event=>{
    event.preventDefault();
    const request=version,button=search.querySelector('button');
    button.disabled=true;
    notice.textContent='Searching in the background...';
    async function check(key){
      try{
        const result=await api(url+'search?key='+encodeURIComponent(key));
        if(request!==version)return;
        if(result.pending){poll=setTimeout(()=>check(key),800);return}
        if(result.error)throw new Error(result.error);
        if(!result.choices.length)throw new Error('No timed matches. Try a different title or artist.');
        if(!['local','saved','tuning'].includes(source.value)){source.value='saved';selectSource()}
        for(const option of [...source.options])if(!['local','saved','tuning'].includes(option.value))option.remove();
        searchKey=key;
        choices=result.choices;
        choices.forEach((match,index)=>source.add(new Option(match.label+'s',String(index))));
        notice.textContent='Choose a match under Lyrics source to preview it.';
        source.focus();
      }catch(error){if(request===version)notice.textContent=error.message}
      if(request===version)button.disabled=false;
    }
    try{
      const result=await api(url+'search',{method:'POST',headers,body:JSON.stringify({query:get('query').value})});
      if(request===version)check(result.key);
    }catch(error){
      if(request===version){notice.textContent=error.message;button.disabled=false}
    }
  };
  save.onclick=async()=>{
    const request=version;
    const choice=['local','saved','tuning'].includes(source.value)?source.value:Number(source.value);
    get('body').inert=true;
    try{
      const state=await api(url+'edit',{method:'PUT',headers,body:JSON.stringify({
        revision:data.revision,signature:data.signature,offset,status:review.value,choice,search:searchKey,tuningKey:data.tuning?.key
      })});
      if(request!==version)return;
      load(state);
      notice.textContent='Saved. All players will use these lyrics.';
    }catch(error){if(request===version)notice.textContent=error.message}
    finally{if(request===version)get('body').inert=false}
  };
})();
