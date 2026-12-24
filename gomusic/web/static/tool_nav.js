if(window.parent!==window){
  document.documentElement.classList.add('embedded');
  document.querySelectorAll('.tool-nav-link').forEach(link=>link.addEventListener('click',event=>{
    event.preventDefault();
    parent.postMessage({type:'gomusic-close-tools'},location.origin);
  }));
}
