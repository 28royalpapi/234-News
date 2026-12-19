(() => {
  "use strict";
  const status = document.getElementById("meeting-status");
  const startButton = document.getElementById("start-call");
  const micButton = document.getElementById("mic-toggle");
  const cameraButton = document.getElementById("camera-toggle");
  const leaveButton = document.getElementById("leave-call");
  const localTile = document.getElementById("local-video");
  const remoteTile = document.getElementById("remote-video");
  const code = document.body.dataset.accessCode || "";
  let room = null;
  let micEnabled = true;
  let cameraEnabled = true;
  let clock = null;
  let startedAt = null;

  const setStatus = (message) => { status.textContent = message; };
  const attachTrack = (track, participant, tile) => {
    if (!tile || !track) return;
    const element = track.attach();
    if (track.kind === "video") {
      tile.replaceChildren();
      tile.appendChild(element);
      element.autoplay = true;
      element.playsInline = true;
    } else if (track.kind === "audio") {
      element.autoplay = true;
      document.body.appendChild(element);
    }
  };
  const detachTrack = (track) => {
    if (!track) return;
    track.detach().forEach(element => element.remove());
  };

  async function requestJoinToken() {
    const response = await fetch(
      "/api/guest-relations/public/meeting-access/" + encodeURIComponent(code) + "/token",
      {method:"POST", headers:{"Content-Type":"application/json"}, body:"{}",
       cache:"no-store", credentials:"same-origin"}
    );
    const payload = await response.json().catch(() => ({}));
    if (response.status === 202 || payload.status === "waiting_for_host") {
      setStatus("You are in the waiting room. The producer will admit you shortly.");
      return null;
    }
    if (!response.ok) throw new Error(payload.detail || "The secure meeting link is not available.");
    return payload;
  }

  async function joinCall() {
    if (!window.LivekitClient) throw new Error("The video meeting library could not load. Refresh this page.");
    if (!code || code.length < 35) throw new Error("The private interview link is invalid.");
    startButton.disabled = true;
    setStatus("Checking the interview invitation and waiting-room admission…");
    try {
      let credentials = await requestJoinToken();
      while (!credentials) {
        await new Promise(resolve => setTimeout(resolve, 4000));
        credentials = await requestJoinToken();
      }
      const {Room, RoomEvent} = window.LivekitClient;
      room = new Room({adaptiveStream:true, dynacast:true});
      room.on(RoomEvent.TrackSubscribed, (track, publication, participant) => {
        attachTrack(track, participant, participant.identity.startsWith("guest-") ? remoteTile : remoteTile);
      });
      room.on(RoomEvent.TrackUnsubscribed, track => detachTrack(track));
      room.on(RoomEvent.ParticipantConnected, participant => {
        setStatus(participant.name + " joined the interview.");
      });
      room.on(RoomEvent.ParticipantDisconnected, participant => {
        setStatus(participant.name + " disconnected. The producer has been notified.");
      });
      room.on(RoomEvent.Disconnected, () => {
        setStatus("You have left the interview.");
        micButton.disabled = true;
        cameraButton.disabled = true;
        leaveButton.disabled = true;
        startButton.disabled = false;
        if (clock) clearInterval(clock);
      });
      await room.connect(credentials.server_url, credentials.token);
      await room.localParticipant.setMicrophoneEnabled(true);
      await room.localParticipant.setCameraEnabled(true);
      room.localParticipant.videoTrackPublications.forEach(publication => {
        if (publication.track) attachTrack(publication.track, room.localParticipant, localTile);
      });
      room.remoteParticipants.forEach(participant => {
        participant.videoTrackPublications.forEach(publication => {
          if (publication.track) attachTrack(publication.track, participant, remoteTile);
        });
      });
      micButton.disabled = false;
      cameraButton.disabled = false;
      leaveButton.disabled = false;
      setStatus("Connected. Recording is OFF. Speak naturally and tell the producer if you experience a problem.");
      startedAt = Date.now();
      clock = setInterval(() => {
        const seconds = Math.floor((Date.now()-startedAt)/1000);
        const minutes = String(Math.floor(seconds/60)).padStart(2,"0");
        const remainder = String(seconds%60).padStart(2,"0");
        document.getElementById("call-duration").textContent = minutes+":"+remainder;
      }, 1000);
    } catch (error) {
      setStatus(error.message || "Could not join the interview.");
      startButton.disabled = false;
    }
  }

  micButton.addEventListener("click", async () => {
    if (!room) return;
    micEnabled = !micEnabled;
    await room.localParticipant.setMicrophoneEnabled(micEnabled);
    micButton.textContent = micEnabled ? "Mute microphone" : "Unmute microphone";
  });
  cameraButton.addEventListener("click", async () => {
    if (!room) return;
    cameraEnabled = !cameraEnabled;
    await room.localParticipant.setCameraEnabled(cameraEnabled);
    cameraButton.textContent = cameraEnabled ? "Turn camera off" : "Turn camera on";
  });
  leaveButton.addEventListener("click", async () => {
    if (room) await room.disconnect();
  });
  startButton.addEventListener("click", joinCall);
  window.addEventListener("beforeunload", () => { if (room) room.disconnect(); });
})();