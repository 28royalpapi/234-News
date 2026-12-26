const $ = (id) => document.getElementById(id);
const dayNames = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];
const state = { presenters: [], slots: [], engines: [], readiness: null };

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
async function api(path, options = {}) {
  const headers = {"Content-Type":"application/json","X-Newsroom-Key":$("operator-key").value.trim(),...(options.headers || {})};
  const response = await fetch(path,{...options,headers});
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || "Request failed ("+response.status+")");
  }
  return response.status === 204 ? null : response.json();
}
function badge(status) {
  const value = String(status || "unknown");
  const cls = /approved|passed|connected|ready/i.test(value) ? "good" : /blocked|failed|rejected|not_created|not_connected/i.test(value) ? "bad" : "warn";
  return '<span class="badge '+cls+'">'+esc(value.replaceAll("_"," "))+'</span>';
}
function renderMetrics() {
  const r = state.readiness || {};
  const channel = r.preview_channel_connected ? "Connected" : "Not connected";
  $("metrics").innerHTML = [
    ["Presenter identities",r.presenter_profiles ?? state.presenters.length],
    ["Slots assigned",(r.slots_with_presenter_assignment ?? 0)+" / "+(r.active_schedule_slots ?? 0)],
    ["Cleared TTS engines",r.commercially_cleared_tts_engines ?? 0],
    ["Playout channel",channel]
  ].map(([label,value])=>'<div class="metric"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>').join("");
  $("slot-total").textContent = (r.slots_with_presenter_assignment ?? 0)+" / "+(r.active_schedule_slots ?? 0)+" assigned";
  $("slot-total").className = "badge "+(r.slots_assignment_complete ? "good" : "warn");
}
function renderPresenters() {
  $("presenters").innerHTML = state.presenters.map(p => {
    const initial = p.display_name.slice(0,1).toUpperCase();
    return '<article class="card"><div class="card-head"><div class="identity"><div class="avatar">'+esc(initial)+'</div><div><h2>'+esc(p.display_name)+'</h2><div class="role">234 News · '+esc(p.role.replaceAll("_"," "))+'</div></div></div><span class="gender">'+esc(p.voice_gender)+'</span></div>'+
      '<p class="note">'+esc(p.personality_brief)+'</p><div class="meta"><div><small>Candidate voice</small><strong>'+esc(p.candidate_engine_slug)+' / '+esc(p.candidate_voice_preset)+'</strong></div><div><small>Voice approval</small><strong>'+badge(p.voice_status)+'</strong></div><div><small>Avatar asset</small><strong>'+badge(p.avatar_status)+'</strong></div><div><small>Languages</small><strong>'+esc((p.supported_languages||[]).join(", "))+'</strong></div></div></article>';
  }).join("");
}
function renderSlots() {
  const options = state.presenters.map(p=>'<option value="'+esc(p.slug)+'">'+esc(p.display_name)+'</option>').join("");
  $("slot-rows").innerHTML = state.slots.map(s => {
    const day = dayNames[s.weekday] || "—";
    const time = String(s.start_time||"").slice(0,5);
    return '<tr><td>'+esc(day)+'</td><td>'+esc(time)+'</td><td><strong>'+esc(s.programme)+'</strong></td><td><select data-slot="'+esc(s.slot_id)+'"><option value="">Unassigned</option>'+state.presenters.map(p=>'<option value="'+esc(p.slug)+'" '+(p.slug===s.presenter_slug?'selected':'')+'>'+esc(p.display_name)+'</option>').join("")+'</select></td><td>'+badge(s.voice_status)+'</td><td><button data-save-slot="'+esc(s.slot_id)+'">Save</button></td></tr>';
  }).join("");
}
function renderEngines() {
  $("engines").innerHTML = state.engines.map(e => '<article class="engine"><div class="card-head"><div><strong>'+esc(e.name)+'</strong><small>'+esc(e.engine_type)+' · '+esc((e.supported_languages||[]).join(", "))+'</small></div>'+badge(e.commercial_status)+'</div><small>Code licence: '+esc(e.code_license)+'<br>Weights licence: '+esc(e.weights_license)+'<br>Quality: '+esc(e.evaluation_status)+' · '+(e.enabled ? "Enabled":"Disabled")+'</small><small>'+esc(e.notes)+'</small><small><a href="'+esc(e.repository_url)+'" target="_blank" rel="noopener noreferrer">Review repository ↗</a></small></article>').join("");
}
async function refresh() {
  $("refresh").disabled = true;
  try {
    const [readiness,presenters,slots,engines] = await Promise.all([
      api("/api/presenters/readiness"),api("/api/presenters"),api("/api/presenters/slots"),api("/api/presenters/engines")
    ]);
    state.readiness=readiness;state.presenters=presenters;state.slots=slots;state.engines=engines;
    renderMetrics();renderPresenters();renderSlots();renderEngines();
  } catch (error) {
    $("presenters").innerHTML = '<div class="state error">'+esc(error.message)+'</div>';
    $("slot-rows").innerHTML = '<tr><td colspan="6" class="error">'+esc(error.message)+'</td></tr>';
    $("engines").innerHTML = '<div class="state error">'+esc(error.message)+'</div>';
  } finally {$("refresh").disabled=false;}
}
$("refresh").addEventListener("click",refresh);
$("slot-rows").addEventListener("click",async event=>{
  const button=event.target.closest("[data-save-slot]");
  if(!button)return;
  const slotId=button.dataset.saveSlot;
  const select=$("slot-rows").querySelector('select[data-slot="'+CSS.escape(slotId)+'"]');
  button.disabled=true;
  try {
    await api("/api/presenters/slots/"+encodeURIComponent(slotId),{
      method:"PATCH",body:JSON.stringify({presenter_slug:select.value||null})
    });
    await refresh();
  } catch(error) { alert(error.message);button.disabled=false; }
});
refresh();
