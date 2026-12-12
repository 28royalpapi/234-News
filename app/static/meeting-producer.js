(() => {
  "use strict";
  const status = document.getElementById("producer-status");
  const micButton = document.getElementById("producer-mic");
  const cameraButton = document.getElementById("producer-camera");
  const leaveButton = document.getElementById("producer-leave");
  const localTile = document.getElementById("producer-video");
  const remoteTile = document.getElementById("guest-video");
  const fragment = new URLSearchParams(window.location.hash.slice(1));
  const serverUrl = fragment.get("server_url");
  const token = fragment.get("token");
  let room = null;
  let micOn = true;
  let cameraOn = true;

  function attach(track, tile) {
    if (!track || !tile) return;
    const element = track.attach();
    if (track.kind === "video") {
      tile.appendChild(element);
      element.autoplay = true;
      element.playsInline = true;
    } else if (track.kind === "audio") {
      document.body.appendChild(element);
    }
  }
  async function connect() {
    if (!serverUrl || !token || !window.LivekitClient) {
      status.textContent = "Producer link is incomplete or expired. Return to the operator dashboard and issue a new short-lived producer link.";
      return;
    }
    // Remove the short-lived bearer token from browser history immediately after reading it.
    history.replaceState(null, "", window.location.pathname);
    const {Room,RoomEvent}=window.LivekitClient;
    room=new Room({adaptiveStream:true,dynacast:true});
    room.on(RoomEvent.TrackSubscribed,(track)=>attach(track,remoteTile));
    room.on(RoomEvent.ParticipantConnected,p=>{status.textContent=p.name+" joined the room.";});
    room.on(RoomEvent.ParticipantDisconnected,p=>{status.textContent=p.name+" left the room.";});
    room.on(RoomEvent.Disconnected,()=>{status.textContent="Disconnected from the interview room.";});
    try{
      await room.connect(serverUrl,token);
      await room.localParticipant.setMicrophoneEnabled(true);
      await room.localParticipant.setCameraEnabled(true);
      room.localParticipant.videoTrackPublications.forEach(pub=>{if(pub.track)attach(pub.track,localTile);});
      room.remoteParticipants.forEach(p=>p.videoTrackPublications.forEach(pub=>{if(pub.track)attach(pub.track,remoteTile);}));
      status.textContent="Connected as 234 News producer. Recording is OFF.";
      micButton.disabled=false;cameraButton.disabled=false;leaveButton.disabled=false;
    }catch(error){status.textContent=error.message||"Producer could not join the room.";}
  }
  micButton.addEventListener("click",async()=>{
    if(!room)return;micOn=!micOn;await room.localParticipant.setMicrophoneEnabled(micOn);
    micButton.textContent=micOn?"Mute microphone":"Unmute microphone";
  });
  cameraButton.addEventListener("click",async()=>{
    if(!room)return;cameraOn=!cameraOn;await room.localParticipant.setCameraEnabled(cameraOn);
    cameraButton.textContent=cameraOn?"Turn camera off":"Turn camera on";
  });
  leaveButton.addEventListener("click",async()=>{if(room)await room.disconnect();});
  connect();
})();