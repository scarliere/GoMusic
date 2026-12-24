function setAutoDJ(enabled){
  autoDJ=Boolean(enabled);
  $('#auto-dj').checked=autoDJ;
  if(autoDJ)maybeStartQueue();
}
$('#auto-dj').onchange=event=>{
  const control=event.target;
  control.disabled=true;
  socket.timeout(5000).emit('set_auto_dj',control.checked,(error,ok)=>{
    control.disabled=!socket.connected;
    if(error||!ok){
      control.checked=autoDJ;
      $('#random-status').textContent='Could not change Auto DJ. Reconnect and try again.';
    }else $('#random-status').textContent='';
  });
};
socket.on('auto_dj',setAutoDJ);
