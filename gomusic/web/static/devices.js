$('#assume-control').onclick=()=>{if(!confirm('Move audio playback to this host computer?'))return;socket.emit('assume_control',response=>{if(!response?.ok)alert(response?.error||'Could not assume control')})};
function renderBluetoothStatus(){
  let button=$('#reconnect-speaker'),message=$('#bluetooth-message'),show=Boolean(bluetoothStatus.host_master&&bluetoothStatus.configured&&!bluetoothStatus.ready);
  button.hidden=!show;button.disabled=Boolean(bluetoothStatus.running||bluetoothStatus.cooldown_seconds>0);
  button.textContent=bluetoothStatus.running?'Reconnecting…':bluetoothStatus.connected?`Use ${bluetoothStatus.target_name}`:`Reconnect ${bluetoothStatus.target_name||'speaker'}`;
  message.textContent=bluetoothStatus.host_master&&bluetoothStatus.message?bluetoothStatus.message:'';
}
