const $ = (id) => document.getElementById(id);
const esc = (value) => String(value ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const dateLabel = (value) => value ? new Date(value).toLocaleString("en-NG",{timeZone:"Africa/Lagos",dateStyle:"medium",timeStyle:"short"}) : "Time not supplied";
let homeHls = null;
function updateClock(){ if($("lagos-clock")) $("lagos-clock").textContent = new Date().toLocaleString("en-NG",{timeZone:"Africa/Lagos",weekday:"short",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit",hour12:false})+" WAT"; }
function artClass(category){const v=String(category||"").toLowerCase();if(/politic|government|election/.test(v))return "red";if(/business|econom|finance/.test(v))return "gold";if(/sport/.test(v))return "blue";if(/security|crime/.test(v))return "dark";return "";}
async function getJson(url){const r=await fetch(url,{cache:"no-store"});if(!r.ok)throw new Error("Request unavailable ("+r.status+")");return r.json();}
function renderStories(rows){
 const target=$("home-story-grid");
 if(!rows.length){target.innerHTML='<div class="empty-editorial"><div class="symbol">✓</div><strong>No approved stories in this view yet</strong><p>Recent material may be in the newsroom research archive, but only corroborated and editorially approved stories appear on the public site. We will not fill this space with unverified headlines.</p></div>';return;}
 target.innerHTML=rows.map(s=>'<article class="story-card"><div class="story-art '+artClass(s.category)+'"><span class="art-label">'+esc(s.category||"News")+'</span></div><div class="story-body"><div class="story-meta"><span class="story-category">'+esc(s.category||"News")+'</span><span>·</span><span>'+esc(s.publisher)+'</span></div><h3>'+esc(s.headline)+'</h3><p>'+esc(s.excerpt||"")+'</p><div class="story-foot"><span>Published '+esc(dateLabel(s.published_at))+'</span><a href="/article/'+encodeURIComponent(s.story_id)+'">Read story ↗</a></div></div></article>').join("");
}
function renderHeadlineTicker(rows){
 const target=$("headline-ticker");
 if(!target)return;
 if(!rows.length){target.innerHTML="<span>No recent approved headlines are available.</span>";return;}
 target.innerHTML=rows.slice(0,6).map(row=>'<a href="/article/'+encodeURIComponent(row.story_id)+'">'+esc(row.headline)+'</a>').join("");
}
async function loadStories(category=""){
 const p=new URLSearchParams({limit:"9"});if(category)p.set("category",category);
 try{
  const rows=await getJson("/api/public/news?"+p);
  renderStories(rows);
  if(!category)renderHeadlineTicker(rows);
 }catch(e){
  $("home-story-grid").innerHTML='<div class="empty-editorial"><strong>News feed unavailable</strong><p>'+esc(e.message)+'</p></div>';
  if(!category)renderHeadlineTicker([]);
 }
}
function stopPlayer(){if(homeHls){homeHls.destroy();homeHls=null;}const v=$("home-live-video");v.pause();v.removeAttribute("src");v.load();}
function playStream(url){
 const v=$("home-live-video");
 if(v.canPlayType("application/vnd.apple.mpegurl")){v.src=url;v.play().catch(()=>{});return;}
 if(window.Hls&&Hls.isSupported()){
  if(homeHls)homeHls.destroy();
  homeHls=new Hls({enableWorker:true,lowLatencyMode:true,backBufferLength:30});
  homeHls.loadSource(url);homeHls.attachMedia(v);homeHls.on(Hls.Events.MANIFEST_PARSED,()=>v.play().catch(()=>{}));
  homeHls.on(Hls.Events.ERROR,(_e,d)=>{if(d.fatal){$("home-live-state").textContent="STREAM INTERRUPTED";$("home-live-message").textContent="The live player lost its feed. Checking again."; }});
 }else{$("home-live-message").textContent="This browser cannot play HLS. Open the full watch page in a modern browser.";}
}
async function loadLive(){
 try{
  const live=await getJson("/api/broadcast/public/live");
  $("home-live-title").textContent=live.title||"234 News Live";
  if(live.live&&live.web_hls_url){
   $("home-live-overlay").classList.add("hidden");$("home-live-state").textContent="LIVE NOW";
   $("home-live-description").textContent="An authorised 234 News broadcast is on air.";
   $("home-live-detail").textContent=live.youtube_watch_url?"Website and YouTube watch link available":"Website stream active";
   if($("home-live-video").dataset.stream!==live.web_hls_url){$("home-live-video").dataset.stream=live.web_hls_url;playStream(live.web_hls_url);}
  }else{
   $("home-live-overlay").classList.remove("hidden");
   $("home-live-state").textContent=live.status==="starting"?"CONNECTING":"OFF AIR";
   $("home-live-message").textContent=live.status==="starting"?"The approved encoder is starting. It is not yet confirmed live.":"There is no authorised 234 News live programme at this moment.";
   $("home-live-description").textContent="When a programme is authorised and on air, the live player will appear here. Published editions are listed below.";
   $("home-live-detail").textContent=live.status==="starting"?"Broadcast starting":"No live stream connected";
   if(live.status!=="starting"){$("home-live-video").dataset.stream="";stopPlayer();}
   else if(live.web_hls_url&&$("home-live-video").dataset.stream!==live.web_hls_url){$("home-live-video").dataset.stream=live.web_hls_url;playStream(live.web_hls_url);}
  }
 }catch{$("home-live-overlay").classList.remove("hidden");$("home-live-state").textContent="STATUS UNAVAILABLE";$("home-live-message").textContent="The live status service could not be reached.";}
}
async function loadVideos(){
 const target=$("home-video-grid");
 try{
  const rows=await getJson("/api/broadcast/public/releases?limit=8");
  if(!rows.length){target.innerHTML='<div class="empty-editorial"><div class="symbol">▶</div><strong>No programme editions have been published yet</strong><p>Approved recordings will appear after a complete programme master has been reviewed and released.</p></div>';return;}
  target.innerHTML=rows.map((x,i)=>{const d=x.destinations||[],w=d.find(v=>v.destination==="website"),y=d.find(v=>v.destination==="youtube");return '<article class="video-card">'+(w?'<video class="archive-player" controls playsinline preload="none" src="'+esc(w.url)+'"></video>':'<div class="video-cover '+(i%3===1?"red":"")+'"><span class="play-icon">▶</span><small>234 NEWS · VIDEO EDITION</small></div>')+'<div class="video-body"><strong>'+esc(x.title)+'</strong><small>'+esc(dateLabel(x.published_at))+'</small><div class="video-links">'+(y?'<a href="'+esc(y.url)+'" target="_blank" rel="noopener">Watch on YouTube ↗</a>':"")+'</div></div></article>';}).join("");
 }catch(e){target.innerHTML='<div class="empty-editorial"><strong>Programme library unavailable</strong><p>'+esc(e.message)+'</p></div>';}
}
async function loadSchedule(){
 const target=$("home-schedule-grid");
 try{
  const days=await getJson("/api/public/schedule");
  const dayNames=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
  const todayName=new Date().toLocaleString("en-US",{timeZone:"Africa/Lagos",weekday:"short"});
  const today=dayNames.indexOf(todayName);
  target.innerHTML=days.map(d=>{const first=d.slots[0],second=d.slots[1];return '<article class="day-card '+(d.weekday===today?"today":"")+'"><strong>'+esc(d.day)+'</strong><small>'+d.slots.length+' scheduled programmes</small>'+(first?'<div class="day-first"><b><a href="/programmes/'+encodeURIComponent(first.slug)+'">'+esc(first.programme)+'</a></b><span>'+esc(first.start_time)+' WAT · '+esc(first.presenter||"Presenter pending")+'</span></div>':'<div class="day-first"><span>No active slots</span></div>')+(second?'<div class="day-first"><b><a href="/programmes/'+encodeURIComponent(second.slug)+'">'+esc(second.programme)+'</a></b><span>'+esc(second.start_time)+' WAT · '+esc(second.presenter||"Presenter pending")+'</span></div>':'')+'<a class="day-more" href="/schedule">View day ↗</a></article>';}).join("");
 }catch(e){target.innerHTML='<div class="empty-editorial"><strong>Programme schedule unavailable</strong><p>'+esc(e.message)+'</p></div>';}
}
$("home-category-chips").addEventListener("click",e=>{const b=e.target.closest("[data-category]");if(!b)return;document.querySelectorAll("#home-category-chips [data-category]").forEach(x=>x.classList.toggle("active",x===b));loadStories(b.dataset.category||"");});
$("mobile-menu").addEventListener("click",()=>{const nav=document.querySelector(".main-nav");nav.style.display=nav.style.display==="flex"?"":"flex";nav.style.flexWrap="wrap";nav.style.padding=nav.style.display==="flex"?"12px 0":"";});
updateClock();setInterval(updateClock,30000);Promise.all([loadStories(),loadLive(),loadVideos(),loadSchedule()]);setInterval(loadLive,15000);document.addEventListener("visibilitychange",()=>{if(!document.hidden)loadLive();});