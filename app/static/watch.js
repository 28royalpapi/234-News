const $ = (id) => document.getElementById(id);
let hlsInstance = null;
let refreshHandle = null;
function esc(value){return String(value??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function setStatus(status,text){
  $("status").className="status "+(status==="live"?"live":status==="connecting"?"connecting":"");
  $("status-text").textContent=text;
}
function stopPlayer(){
  if(hlsInstance){hlsInstance.destroy();hlsInstance=null;}
  const video=$("live-video");
  video.pause();video.removeAttribute("src");video.load();
  $("placeholder").style.display="grid";
}
function startPlayer(url){
  const video=$("live-video");
  $("placeholder").style.display="none";
  if(video.canPlayType("application/vnd.apple.mpegurl")){
    video.src=url;
    video.play().catch(()=>{});
    return;
  }
  if(window.Hls && Hls.isSupported()){
    hlsInstance=new Hls({enableWorker:true,lowLatencyMode:true,backBufferLength:30});
    hlsInstance.loadSource(url);
    hlsInstance.attachMedia(video);
    hlsInstance.on(Hls.Events.MANIFEST_PARSED,()=>video.play().catch(()=>{}));
    hlsInstance.on(Hls.Events.ERROR,(_event,data)=>{
      if(data.fatal){
        setStatus("connecting","STREAM INTERRUPTED");
        $("broadcast-explanation").textContent="The stream endpoint is responding but the video player has lost the feed.";
      }
    });
  }else{
    $("placeholder").style.display="grid";
    $("placeholder").querySelector("p").textContent="This browser cannot play HLS directly. Open the authorised YouTube stream below or try another modern browser.";
  }
}
async function refreshLive(){
  try{
    const response=await fetch("/api/broadcast/public/live",{cache:"no-store"});
    if(!response.ok)throw new Error("Live broadcast status unavailable");
    const live=await response.json();
    $("player-title").textContent=live.title||"234 NEWS LIVE";
    $("programme-title").textContent=live.title||"No current programme";
    const links=[];
    if(live.youtube_watch_url){
      links.push('<div class="schedule-item"><strong>YouTube live</strong><small><a href="'+esc(live.youtube_watch_url)+'" target="_blank" rel="noopener noreferrer">Watch on YouTube ↗</a></small></div>');
    }
    links.push('<div class="schedule-item"><strong>234 News website</strong><small>Live HLS player</small></div>');
    $("watch-links").innerHTML=links.join("");
    if(live.live && live.web_hls_url){
      setStatus("live","LIVE NOW");
      $("broadcast-explanation").textContent="234 News is broadcasting the approved programme on the website.";
      $("stream-detail").textContent=live.youtube_watch_url?"Website and YouTube destinations are available.":"Website output is live; YouTube is not connected for this session.";
      const current=$("live-video").src;
      if(!current || current!==live.web_hls_url)startPlayer(live.web_hls_url);
    }else if(live.status==="starting" && live.web_hls_url){
      setStatus("connecting","CONNECTING");
      $("broadcast-explanation").textContent="The encoder is starting. The player will connect when the first live media segments are available.";
      $("stream-detail").textContent="Broadcast is starting; this is not yet confirmed live.";
      const current=$("live-video").src;
      if(!current || current!==live.web_hls_url)startPlayer(live.web_hls_url);
    }else{
      setStatus("offline","OFF AIR");
      $("broadcast-explanation").textContent="There is no authorised 234 News live programme at this time. Recently published recordings are listed below.";
      $("stream-detail").textContent="No live stream is connected.";
      stopPlayer();
    }
  }catch(error){
    setStatus("offline","STATUS UNAVAILABLE");
    $("broadcast-explanation").textContent=error.message;
    $("stream-detail").textContent="The live status endpoint could not be reached.";
  }
}
async function refreshReleases(){
  try{
    const response=await fetch("/api/broadcast/public/releases",{cache:"no-store"});
    if(!response.ok)throw new Error("Published programme feed unavailable");
    const items=await response.json();
    if(!items.length){$("releases").innerHTML='<div class="empty">No programme recordings have been published yet.</div>';return;}
    $("releases").innerHTML=items.map(item=>{
      const when=item.published_at?new Date(item.published_at).toLocaleString("en-NG",{dateStyle:"medium",timeStyle:"short"}):"Recently published";
      const website=(item.destinations||[]).find(d=>d.destination==="website");
      const youtube=(item.destinations||[]).find(d=>d.destination==="youtube");
      return '<article class="release"><div class="meta">'+esc(when)+'</div><h3>'+esc(item.title)+'</h3><p>'+esc(item.description||"234 News programme recording.")+'</p>'+
        (website?'<a href="'+esc(website.url)+'" target="_blank" rel="noopener noreferrer">Watch on 234 News ↗</a>':'')+
        (youtube?'<a href="'+esc(youtube.url)+'" target="_blank" rel="noopener noreferrer">Watch on YouTube ↗</a>':'')+
        '</article>';
    }).join("");
  }catch(error){$("releases").innerHTML='<div class="empty">'+esc(error.message)+'</div>';}
}
async function refresh(){await Promise.all([refreshLive(),refreshReleases()]);}
refresh();
refreshHandle=setInterval(refreshLive,10000);
document.addEventListener("visibilitychange",()=>{if(!document.hidden)refresh();});
