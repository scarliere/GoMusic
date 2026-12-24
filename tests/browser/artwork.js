const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
let Cover;
class Element {
  dataset={coverId:'3',artist:'A Band'};
  style={setProperty(){}};
  images=[];
  setAttribute(){}
  hasAttribute(){return false}
  querySelector(){return this.images[0]}
  append(img){this.images.push(img);img.remove=()=>{this.images=this.images.filter(item=>item!==img)}}
  set textContent(value){this.fallback=value;this.images=[]}
}
const ctx=vm.createContext({
  HTMLElement:Element, Image:class {style={}},
  customElements:{define(name,type){Cover=type}}
});
vm.runInContext(fs.readFileSync('gomusic/web/static/artwork.js','utf8'),ctx);
const cover=new Cover();
cover.connectedCallback();
assert.equal(cover.fallback,'AB');
const first=cover.images[0];
assert.equal(first.loading,'lazy');
assert.equal(first.src,'/api/tracks/3/artwork?size=250');
first.onerror();
assert.equal(cover.images.length,0);
ctx.refreshArtwork(3);
const stale=cover.images[0];
cover.track={track_id:5,artist:'Five'};
stale.onload();
assert.equal(cover.images.length,1);
assert.equal(cover.images[0].src,'/api/tracks/5/artwork?size=250');
cover.images[0].onload();
ctx.refreshArtwork(5);
assert.equal(cover.images.length,2);
cover.images[1].onload();
assert.equal(cover.images.length,1);
cover.disconnectedCallback();
ctx.refreshArtwork(5);
assert.equal(cover.images.length,1);
