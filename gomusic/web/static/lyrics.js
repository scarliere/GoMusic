let lyricTrack,lyricRequest,lyricLines=[],lyricIndex=-1;
const lyricOutputs=document.querySelectorAll('[data-lyric]');

socket.on('lyrics_ready',id=>{
  if(id===lyricTrack)lyricTrack=undefined;
});

function showLyric(text,next){
  for(const node of lyricOutputs){
    node.textContent=text;
    if(next){
      const preview=document.createElement('span');
      preview.textContent=next;
      node.append(preview);
    }
    node.hidden=!text;
  }
}

function playbackCues(lines){
  // Estimate unmarked breaks only between sung lines. Explicit blank cues take priority.
  const cues=[];
  lines.forEach((line,i)=>{
    cues.push(line);
    const next=lines[i+1];
    if(line[1] && next?.[1] && next[0]-line[0]>=10000){
      cues.push([line[0]+6000,'']);
    }
  });
  return cues;
}

function syncLyrics(){
  const id=current?.track_id;
  if(id!==lyricTrack){
    lyricTrack=id;
    lyricRequest?.abort();
    lyricLines=[];
    lyricIndex=null;
    showLyric('');
    if(!id)return;
    const controller=lyricRequest=new AbortController();
    fetch('/api/tracks/'+id+'/lyrics',{signal:controller.signal})
      .then(response=>response.ok?response.json():[])
      .then(lines=>{if(!controller.signal.aborted)lyricLines=playbackCues(lines)})
      .catch(()=>{}); // Optional lyrics must never interrupt playback.
  }
  if(!lyricLines.length)return;
  const ms=playbackPosition().time*1000;
  let low=0,high=lyricLines.length;
  while(low<high){
    const mid=Math.floor((low+high)/2);
    if(lyricLines[mid][0]<=ms)low=mid+1;
    else high=mid;
  }
  if(lyricIndex!==low-1){
    lyricIndex=low-1;
    let next=low;
    while(next<lyricLines.length && !lyricLines[next][1])next++;
    showLyric(lyricLines[lyricIndex]?.[1]||'...',lyricLines[next]?.[1]);
  }
}

function lyricClock(trackId){
  if(current?.track_id!==trackId)return null;
  return playbackPosition();
}
