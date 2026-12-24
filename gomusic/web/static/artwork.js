// Each page keeps references only to mounted thumbnails, including lazy ones.
const mountedCovers=new Map();
class TrackArt extends HTMLElement{
  connectedCallback(){
    this.setAttribute('aria-hidden','true');
    this.trackId=undefined;
    this.track={track_id:this.dataset.coverId,artist:this.dataset.artist};
  }
  disconnectedCallback(){
    const group=mountedCovers.get(this.trackId);
    group?.delete(this);
    if(!group?.size)mountedCovers.delete(this.trackId);
  }
  set track(value){
    const id=Number(value?.track_id)||0,artist=value?.artist||'';
    if(id===this.trackId&&artist===this.artist)return;
    this.disconnectedCallback();
    this.trackId=id;
    this.artist=artist;
    if(id){
      if(!mountedCovers.has(id))mountedCovers.set(id,new Set());
      mountedCovers.get(id).add(this);
    }
    this.textContent=artist&&artist!=='Unknown artist'
      ?artist.trim().split(/\s+/).slice(0,2).map(word=>Array.from(word)[0]).join('').toUpperCase():'♪';
    let hash=0;
    for(const char of artist)hash=(hash*31+char.codePointAt(0))|0;
    this.style.setProperty('--hue',Math.abs(hash)%360);
    this.load();
  }
  load(){
    if(!this.trackId)return;
    const img=new Image();
    img.alt='';
    img.decoding='async';
    img.loading=this.hasAttribute('large')?'eager':'lazy';
    const old=this.querySelector('img');
    this.pending?.remove();
    this.pending=img;
    img.onload=()=>{
      if(this.pending!==img)return;
      this.pending=null;
      img.style.opacity='1';
      old?.remove();
    };
    img.onerror=()=>{
      if(this.pending!==img)return;
      this.pending=null;
      img.remove();
      old?.remove();
    };
    img.src='/api/tracks/'+this.trackId+'/artwork?size='+(this.hasAttribute('large')?'500':'250');
    this.append(img);
  }
}
customElements.define('track-art',TrackArt);
function refreshArtwork(id){
  for(const node of mountedCovers.get(id)||[])node.load();
}
