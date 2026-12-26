const $=(id)=>document.getElementById(id);
const state={occurrences:[],masters:[],releases:[],sessions:[],readiness:null,channel:null,whatsapp:null};
function esc(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function badge(v){const s=String(v||"unknown");const cls=/ready|approved|published|live|healthy|connected/i.test(s)?"good":/failed|blocked|rejected|error|offline|unavailable/i.test(s)?"bad":"warn";return '<span class="badge '+cls+'">'+esc(s.replaceAll("_"," "))+'</span>';}
async function api(path,options={}){const headers={"Content-Type":"application/json","X-Newsroom-Key":$("operator-key").value.trim(),...(options.headers||{})};const response=await fetch(path,{...options,headers});if(!response.ok)throw new Error(await response.text()||"Request failed ("+response.status+")");return response.status===204?null:response.json();}
function renderMetrics(){const ready=state.masters.filter(m=>m.status==="ready").length;const pending=state.releases.filter(r=>["draft","approved","publishing","partial"].includes(r.status)).length;const active=state.sessions.filter(s=>["live","live_web_only","starting"].includes(s.status)).length;$("metrics").innerHTML=[["Ready masters",ready],["Pending releases",pending],["Active sessions",active],["YouTube channel",state.channel?.connected?"connected":"not connected"]].map(([k,v])=>'<div class="metric"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>').join("");}
function renderReadiness(){const r=state.readiness||{};const data=[["Public media directory",r.public_media_directory_configured],["Public website URL",r.app_public_url_configured],["Public HLS URL",r.public_hls_base_url_configured],["Private playout service",r.playout_service_configured&&r.playout_token_configured],["Media gateway target",r.mediamtx_publish_target_configured],["Broadcast secret encryption",r.broadcast_secret_encryption_ready],["YouTube OAuth",r.youtube_oauth_configured],["Website live readiness",r.live_broadcast_ready],["YouTube live readiness",r.youtube_live_ready]];$("readiness").innerHTML=data.map(([name,ok])=>'<div class="status-item"><small>'+esc(name)+'</small><strong>'+badge(ok?"configured":"not configured")+'</strong></div>').join("");}
function renderChannel(){$("youtube-channel").textContent=state.channel?.connected?("Connected channel: "+(state.channel.channel_title||state.channel.channel_id)+" · "+state.channel.channel_id):("YouTube channel: "+(state.channel?.reason||"not checked"));}
function renderOccurrences(){$("occurrence").innerHTML='<option value="">Choose scheduled programme</option>'+state.occurrences.map(o=>{const d=new Date(o.start_at).toLocaleString("en-NG",{weekday:"short",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"});return '<option value="'+esc(o.id)+'">'+esc(o.programme+' · '+d+' WAT')+'</option>';}).join("");}
function renderMasters(){$("master").innerHTML='<option value="">Select a completed master</option>'+state.masters.filter(m=>m.status==="ready").map(m=>'<option value="'+esc(m.id)+'">'+esc(m.occurrence_id+' · '+m.segment_count+' segments · '+m.duration_seconds+'s')+'</option>').join("");$("masters").innerHTML='<table><thead><tr><th>Occurrence</th><th>Segments</th><th>Duration</th><th>Status</th><th>Checksum</th><th>Blocker</th></tr></thead><tbody>'+state.masters.map(m=>'<tr><td>'+esc(m.occurrence_id)+'</td><td>'+esc(m.segment_count)+'</td><td>'+esc(m.duration_seconds||"—")+'s</td><td>'+badge(m.status)+'</td><td><small>'+esc((m.checksum_sha256||"").slice(0,16))+'</small></td><td>'+esc(m.last_error||"")+'</td></tr>').join("")+'</tbody></table>';}
function renderReleases(){$("release").innerHTML='<option value="">Select approved release</option>'+state.releases.filter(r=>r.status==="approved").map(r=>'<option value="'+esc(r.id)+'">'+esc(r.title+' · '+r.id.slice(0,8))+'</option>').join("");$("releases").innerHTML='<table><thead><tr><th>Programme</th><th>Release</th><th>Status</th><th>Approved by</th><th>Publication</th><th>Actions</th></tr></thead><tbody>'+state.releases.map(r=>'<tr><td>'+esc(r.programme||r.occurrence_id)+'</td><td><strong>'+esc(r.title)+'</strong><br><small>'+esc(r.id)+'</small></td><td>'+badge(r.status)+'</td><td>'+esc(r.approved_by||"—")+'</td><td>'+esc(r.published_at?new Date(r.published_at).toLocaleString("en-NG"):"—")+'</td><td>'+(
r.status==="draft"?'<button data-review="'+esc(r.id)+'">Review</button>':
r.status==="approved"||r.status==="partial"?'<button class="primary" data-publish="'+esc(r.id)+'">Publish</button>':"—"
)+'</td></tr>').join("")+'</tbody></table>';}
function renderSessions(){$("sessions").innerHTML='<table><thead><tr><th>Title</th><th>Status</th><th>Website</th><th>YouTube</th><th>Started</th><th>Actions</th></tr></thead><tbody>'+state.sessions.map(s=>'<tr><td><strong>'+esc(s.title)+'</strong><br><small>'+esc(s.id)+'</small></td><td>'+badge(s.status)+'</td><td>'+esc(s.web_hls_url?"HLS configured":"not configured")+'</td><td>'+badge(s.youtube_lifecycle_status||"unknown")+(s.youtube_watch_url?'<br><a href="'+esc(s.youtube_watch_url)+'" target="_blank" rel="noopener noreferrer">Watch ↗</a>':"")+'</td><td>'+esc(s.started_at?new Date(s.started_at).toLocaleString("en-NG"):"—")+'</td><td>'+(
s.status==="prepared"?'<button class="primary" data-start="'+esc(s.id)+'">Start</button>':
["live","live_web_only","starting"].includes(s.status)?'<button data-check="'+esc(s.id)+'">Check YouTube</button> <button class="danger" data-stop="'+esc(s.id)+'">Stop</button>':"—"
)+'</td></tr>').join("")+'</tbody></table>';}
async function loadWhatsAppStatus(){
 try{
  const response=await fetch("/api/broadcast/whatsapp/channel-status",{cache:"no-store"});
  if(!response.ok)throw new Error("Channel status not available");
  state.whatsapp=await response.json();
  const open=$("wa-open-channel");
  if(state.whatsapp.channel_url){open.href=state.whatsapp.channel_url;open.hidden=false;}
  else{open.hidden=true;}
  $("wa-status").textContent=state.whatsapp.configured
   ?"Channel link configured. A Channel admin still publishes the prepared update."
   :"Add WHATSAPP_CHANNEL_URL in the server environment to connect the destination link.";
 }catch{
  $("wa-status").textContent="WhatsApp Channel composer is available; channel link is not configured on the server yet.";
 }
}

async function loadAll(){ $("refresh").disabled=true;try{const [readiness,masters,releases,sessions,occurrences,channel]=await Promise.all([api("/api/broadcast/readiness"),api("/api/broadcast/masters"),api("/api/broadcast/releases"),api("/api/broadcast/live/sessions"),api("/api/commercial/occurrences?days=30"),api("/api/broadcast/youtube/channel")]);state.readiness=readiness;state.masters=masters;state.releases=releases;state.sessions=sessions;state.occurrences=occurrences;state.channel=channel;renderReadiness();renderMasters();renderReleases();renderSessions();renderOccurrences();renderChannel();renderMetrics();}catch(e){$("readiness").innerHTML='<div class="empty error">'+esc(e.message)+'</div>';}finally{$("refresh").disabled=false;loadWhatsAppStatus();}}
$("assemble-form").addEventListener("submit",async e=>{e.preventDefault();const id=$("occurrence").value;const who=e.currentTarget.elements.requested_by.value.trim();if(!id||!who)return;try{const x=await api("/api/broadcast/occurrences/"+encodeURIComponent(id)+"/assemble?requested_by="+encodeURIComponent(who),{method:"POST"});$("assemble-note").textContent="Assembly job queued: "+x.job_id+" · "+x.status;await 
loadAll();}catch(err){$("assemble-note").textContent=err.message;}});
$("release-form").addEventListener("submit",async e=>{e.preventDefault();const raw=Object.fromEntries(new FormData(e.currentTarget).entries());raw.tags=raw.tags?raw.tags.split(",").map(x=>x.trim()).filter(Boolean):[];try{const r=await api("/api/broadcast/releases",{method:"POST",body:JSON.stringify(raw)});alert("Release draft saved: "+r.id);e.currentTarget.reset();await loadAll();}catch(err){alert(err.message);}});
$("releases").addEventListener("click",async e=>{const b=e.target.closest("button");if(!b)return;try{if(b.dataset.review){const reviewer=prompt("Name of the editor approving this programme release:");if(!reviewer)return;const approve=confirm("Approve this completed programme for website/YouTube publication?");await api("/api/broadcast/releases/"+encodeURIComponent(b.dataset.review)+"/review",{method:"POST",body:JSON.stringify({reviewer_name:reviewer,approve,review_note:"Named editor reviewed the completed programme master."})});}else if(b.dataset.publish){const who=prompt("Name of the operator queueing publication:");if(!who)return;const res=await api("/api/broadcast/releases/"+encodeURIComponent(b.dataset.publish)+"/publish?requested_by="+encodeURIComponent(who),{method:"POST"});alert("Publication jobs queued: "+JSON.stringify(res.jobs));}await loadAll();}catch(err){alert(err.message);}});
$("live-form").addEventListener("submit",async e=>{e.preventDefault();const raw=Object.fromEntries(new FormData(e.currentTarget).entries());try{const r=await api("/api/broadcast/live/sessions",{method:"POST",body:JSON.stringify(raw)});alert("Live session prepared. YouTube: "+(r.youtube_connected?"prepared":"not connected"));e.currentTarget.reset();await loadAll();}catch(err){alert(err.message);}});
$("sessions").addEventListener("click",async e=>{const b=e.target.closest("button");if(!b)return;try{if(b.dataset.start){const who=prompt("Name of the editor/operator authorising the live start:");if(!who)return;const r=await api("/api/broadcast/live/sessions/"+encodeURIComponent(b.dataset.start)+"/start?started_by="+encodeURIComponent(who),{method:"POST"});alert("Website stream: "+r.website_stream+" · YouTube: "+r.youtube_stream);}else if(b.dataset.check){const who=prompt("Name of operator checking the stream:");if(!who)return;const r=await api("/api/broadcast/live/sessions/"+encodeURIComponent(b.dataset.check)+"/check-youtube?checked_by="+encodeURIComponent(who),{method:"POST"});alert("Website: "+r.website_stream+" · YouTube: "+r.youtube_stream);}else if(b.dataset.stop){const who=prompt("Name of operator ending broadcast:");if(!who)return;await api("/api/broadcast/live/sessions/"+encodeURIComponent(b.dataset.stop)+"/stop?stopped_by="+encodeURIComponent(who),{method:"POST"});}await loadAll();}catch(err){alert(err.message);}});
$("refresh").addEventListener("click",loadAll);$("load-masters").addEventListener("click",loadAll);$("load-releases").addEventListener("click",loadAll);$("load-sessions").addEventListener("click",loadAll);$("channel-check").addEventListener("click",async()=>{try{state.channel=await api("/api/broadcast/youtube/channel");renderChannel();renderMetrics();}catch(e){alert(e.message);}});

$("wa-generate").addEventListener("click",async()=>{
 const title=$("wa-title").value.trim(),summary=$("wa-summary").value.trim();
 if(!title||!summary){$("wa-status").textContent="Add a headline and a short update first.";return;}
 const related=[];
 for(const line of $("wa-related").value.split(/\\r?\\n/).map(x=>x.trim()).filter(Boolean)){
  const parts=line.split("|");
  if(parts.length<2){$("wa-status").textContent="Each related link must use: Label | https://...";return;}
  related.push({label:parts.shift().trim(),url:parts.join("|").trim()});
 }
 try{
  $("wa-generate").disabled=true;
  const result=await api("/api/broadcast/whatsapp/channel-draft",{method:"POST",body:JSON.stringify({
   title,summary,category:$("wa-category").value.trim()||null,
   article_url:$("wa-article").value.trim()||null,
   video_url:$("wa-video").value.trim()||null,
   related_links:related
  })});
  $("wa-output").value=result.body;
  $("wa-copy").disabled=false;
  $("wa-status").textContent=result.posting_instruction;
 }catch(err){$("wa-status").textContent="Could not build WhatsApp update: "+err.message;}
 finally{$("wa-generate").disabled=false;}
});
$("wa-copy").addEventListener("click",async()=>{
 const value=$("wa-output").value;
 if(!value)return;
 try{
  await navigator.clipboard.writeText(value);
  $("wa-status").textContent="Copied. Paste it into the 234 News WhatsApp Channel as an authorised admin.";
 }catch{
  $("wa-output").focus();$("wa-output").select();
  $("wa-status").textContent="Select and copy the prepared text, then paste it into WhatsApp.";
 }
});

loadAll();
