let toastTimer;
function toast(message){
  if(window.parent!==window&&document.documentElement.classList.contains('embedded')){
    parent.postMessage({type:'gomusic-toast',message},location.origin);
    return;
  }
  const box=document.getElementById('toast');
  clearTimeout(toastTimer);
  box.textContent=message;
  toastTimer=setTimeout(()=>{box.textContent=''},3600);
}
