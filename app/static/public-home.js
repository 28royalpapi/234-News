const $=id=>document.getElementById(id);
function esc(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function dateLabel(value){return value?new Date(value).toLocaleString("en-NG",{dateStyle:"medium",timeStyle:"short"}):"Date not supplied";}
async function get(url){const r=await fetch(url,{cache:"no-store"});if(!r.ok)throw new Error("Public news feed unavailable");return r.json();}
async function loadNews(){
 try{const rows=await get("/api/public/news?limit=9");$("news-grid").innerHTML=rows.length?rows.map(s=>'<article class="story"><div class="meta">'+esc(s.publisher)+' · Published '+esc(dateLabel(s.published_at))+' · Retrieved '+esc(dateLabel(s.retrieved_at))+'</div><h3>'+esc(s.headline)+'</h3><p>'+esc(s.excerpt||"")+'</p><div class="source">Evidence: '+esc(s.verification_status.replaceAll("_"," "))+'</div><a href="/article/'+encodeURIComponent(s.story_id)+'">Read verified story ↗</a></article>').join(""):'<div class="empty">No stories have passed publication approval yet.</div>';}
 catch(e){$("news-grid").innerHTML='<div class="empty">'+esc(e.message)+'</div>';}
}
async function loadLive(){
 try{const live=await get("/api/broadcast/public/live");$("live-title").textContent=live.title||"234 News Live";$("live-badge").textContent=live.live?"LIVE NOW":live.status==="starting"?"CONNECTING":"OFF AIR";$("live-dot").className="dot"+(live.live?" live":"");$("live-copy").textContent=live.live?"An authorised 234 News broadcast is on air now.":live.status==="starting"?"The encoder is starting. Open the watch page to follow its status.":"There is no authorised live programme at this moment. Browse the latest verified stories or watch published programmes.";}
 catch(e){$("live-badge").textContent="STATUS UNAVAILABLE";$("live-copy").textContent=e.message;}
}
async function loadProgrammes(){
 try{const rows=await get("/api/broadcast/public/releases?limit=6");$("programmes").innerHTML=rows.length?rows.map(r=>'<article class="programme"><h3>'+esc(r.title)+'</h3><small>'+esc(dateLabel(r.published_at))+'</small><br><a href="/watch">Watch on 234 News ↗</a>'+((r.destinations||[]).some(d=>d.destination==="youtube")?'<br><a target="_blank" rel="noopener noreferrer" href="'+esc(r.destinations.find(d=>d.destination==="youtube").url)+'">YouTube ↗</a>':"")+'</article>').join(""):'<div class="empty">No programme recordings have been published yet.</div>';}
 catch(e){$("programmes").innerHTML='<div class="empty">'+esc(e.message)+'</div>';}
}
Promise.all([loadNews(),loadLive(),loadProgrammes()]);
setInterval(loadLive,15000);
