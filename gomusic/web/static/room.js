const access=$('#room-access'), pin=$('#room-pin'), urls=$('#room-urls'), roomStatus=$('#room-status');
const prayerActive=$('#prayer-active');
const qrEnabled=$('#qr-enabled'), qr=$('#room-qr');
access.onchange=()=>{
  pin.required=access.value==='set';
  $('#pin-label').hidden=!pin.required;
  if(!pin.required)pin.value='';
};
urls.onchange=()=>{
  const link=$('#room-link');
  link.textContent=link.href=urls.value;
  if(!qr.hidden)qr.src='/api/admin/room/qr/'+urls.selectedIndex;
};
async function roomSettings(change){
  $('#save-room').disabled=true;
  qr.hidden=true;
  qr.removeAttribute('src');
  roomStatus.textContent=change?'Saving…':'';
  try{
    const data=await api('/api/admin/room',change?{
      method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(change)
    }:{});
    $('#room-name').value=data.name;
    document.querySelectorAll('[data-room-name]').forEach(node=>node.textContent=data.name);
    access.querySelector('[value="keep"]').disabled=!data.protected;
    access.value=data.protected?'keep':'open';
    access.onchange();
    access.dataset.saved=access.value;
    urls.replaceChildren(...data.urls.map(url=>new Option(url,url)));
    urls.hidden=data.urls.length<2;
    prayerActive.defaultChecked=prayerActive.checked=data.prayer_active;
    document.querySelector('a[href="/settings/prayer"]').hidden=!data.prayer_active;
    qrEnabled.defaultChecked=qrEnabled.checked=data.qr_enabled;
    qr.hidden=!data.qr_enabled||!data.urls.length;
    $('#invite-help').textContent=!data.urls.length?'No LAN address available. Check the network and server binding.':
      data.urls.length>1?'Choose the address on your guests’ network.':'Share this link with guests on the same LAN.';
    if(data.urls.length)urls.onchange();
    roomStatus.textContent=change?'Room saved.':'';
    $('#save-room').disabled=false;
  }catch(error){
    roomStatus.textContent=error.message;
    if(change)$('#save-room').disabled=false;
  }
}
$('#room-form').onsubmit=event=>{
  event.preventDefault();
  const change={name:$('#room-name').value};
  if(prayerActive.checked!==prayerActive.defaultChecked)change.prayer_active=prayerActive.checked;
  if(qrEnabled.checked!==qrEnabled.defaultChecked)change.qr_enabled=qrEnabled.checked;
  if(access.value!==access.dataset.saved)change.pin=access.value==='set'?pin.value:'';
  roomSettings(change);
};
addEventListener('room-admin',()=>roomSettings());
addEventListener('gomusic-hide',()=>{pin.value=''});
