const $=(id)=>document.getElementById(id);
const state={agents:[],jobs:[],occurrences:[],reviewTargets:{stories:[],observations:[]},incidents:[],workflowId:null,workflow:null};
function esc(v){return String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));}
function badge(v){const s=String(v||"unknown");const cls=/completed|healthy|published|live|approved/i.test(s)?"good":/blocked|failed|unavailable|error|rejected/i.test(s)?"bad":"warn";return '<span class="badge '+cls+'">'+esc(s.replaceAll("_"," "))+'</span>';}
async function api(path,options={}){const headers={"Content-Type":"application/json","X-Newsroom-Key":$("operator-key").value.trim(),...(options.headers||{})};const response=await fetch(path,{...options,headers});if(!response.ok)throw new Error(await response.text()||"Request failed ("+response.status+")");return response.status===204?null:response.json();}
function renderMetrics(){const online=state.agents.filter(a=>a.available).length;const queued=state.jobs.filter(j=>["queued","retry","running"].includes(j.status)).length;const failed=state.jobs.filter(j=>["blocked","failed"].includes(j.status)).length;$("metrics").innerHTML=[["Agents registered",state.agents.length],["Agents online",online],["Jobs queued/running",queued],["Jobs blocked/failed",failed]].map(([k,v])=>'<div class="metric"><span>'+esc(k)+'</span><strong>'+esc(v)+'</strong></div>').join("");}
function renderAgents(){$("agents").innerHTML=state.agents.map(a=>'<article class="agent"><strong>'+esc(a.display_name)+'</strong><small>'+esc(a.department)+' · '+esc(a.execution_mode.replaceAll("_"," "))+'</small><small>'+esc(a.responsibility)+'</small><small><b>Autonomy:</b> '+esc((a.autonomy_scope||[]).join(", "))+'</small><small><b>Human gates:</b> '+esc((a.mandatory_human_gates||[]).join(", "))+'</small><div class="agent-foot">'+badge(a.enabled?"enabled":"disabled")+' '+badge(a.available?"working":"standby")+'</div></article>').join("");}
function renderOccurrences(){$("occurrence").innerHTML='<option value="">Choose a programme occurrence</option>'+state.occurrences.map(o=>{const dt=new Date(o.start_at).toLocaleString("en-NG",{weekday:"short",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"});return '<option value="'+esc(o.id)+'">'+esc(o.programme+' · '+dt+' WAT')+'</option>';}).join("");}
function renderJobs(){$("jobs").innerHTML='<table><thead><tr><th>Agent</th><th>Job</th><th>Target</th><th>Status</th><th>Attempt</th><th>Created</th><th>Action</th></tr></thead><tbody>'+state.jobs.map(j=>'<tr><td>'+esc(j.agent_slug)+'</td><td><strong>'+esc(j.job_type)+'</strong></td><td>'+esc((j.target_type||"")+" "+(j.target_id||""))+'</td><td>'+badge(j.status)+'<br><small class="error">'+esc(j.last_error||"")+'</small></td><td>'+esc(j.attempts)+' / '+esc(j.max_attempts)+'</td><td>'+esc(new Date(j.created_at).toLocaleString("en-NG"))+'</td><td>'+(["blocked","failed"].includes(j.status)?'<button data-retry="'+esc(j.id)+'">Retry</button>':"—")+'</td></tr>').join("")+'</tbody></table>';}
function renderWorkflow(){if(!state.workflow){$("workflow-steps").innerHTML='<div class="empty">Start a workflow to view its steps.</div>';return;}const w=state.workflow;$("workflow-result").innerHTML='<strong>'+esc(w.workflow_slug)+'</strong><br>'+badge(w.status)+'<br><small>Run ID: '+esc(w.id)+'</small>';$("workflow-steps").innerHTML=(w.steps||[]).map(s=>'<div class="step"><div class="num">'+esc(s.sequence)+'</div><div><strong>'+esc(s.step_key.replaceAll("_"," "))+' · '+esc(s.agent_slug)+'</strong><small>'+esc(s.blocker||"No blocker recorded.")+'</small></div><div>'+badge(s.status)+'</div></div>').join("");}
function renderReviewTargets(){
  $("review-story").innerHTML='<option value="">Select story</option>'+state.reviewTargets.stories.map(s=>'<option value="'+esc(s.id)+'">'+esc(s.headline+' · '+s.verification_status)+'</option>').join("");
  $("review-observation").innerHTML='<option value="">Select observation</option>'+state.reviewTargets.observations.map(o=>'<option value="'+esc(o.id)+'">'+esc(o.metric_name+' · '+o.value+' '+(o.unit||'')+' · '+(o.reference_period||'period unknown'))+'</option>').join("");
}
function renderIncidents(){
  $("incidents").innerHTML=state.incidents.length?'<table><thead><tr><th>Service</th><th>Severity</th><th>Incident</th><th>Recovery action</th><th>Restarts</th><th>Observed</th><th>Action</th></tr></thead><tbody>'+state.incidents.map(i=>'<tr><td>'+esc(i.service)+'</td><td>'+badge(i.severity)+'</td><td><strong>'+esc(i.incident_type)+'</strong><br>'+esc(i.message)+'</td><td>'+esc(i.recovery_action)+'</td><td>'+esc(i.restart_count)+'</td><td>'+esc(new Date(i.observed_at).toLocaleString("en-NG"))+'</td><td>'+(i.status==="resolved"?'—':'<button data-resolve-incident="'+esc(i.id)+'">Resolve</button>')+'</td></tr>').join("")+'</tbody></table>':'<div class="empty">No open operations incidents.</div>';
}
async function reloadReviewTargets(){
  const [targets,incidents]=await Promise.all([api("/api/orchestration/review-targets"),api("/api/orchestration/operations/incidents?status=open")]);
  state.reviewTargets=targets;state.incidents=incidents;
  renderReviewTargets();renderIncidents();
}
async function reloadJobs(){state.jobs=await api("/api/orchestration/jobs?limit=100");renderJobs();renderMetrics();}
async function refreshAll(){ $("refresh").disabled=true;try{const [agents,jobs,occurrences,reviewTargets,incidents]=await Promise.all([api("/api/orchestration/agents"),api("/api/orchestration/jobs?limit=100"),api("/api/commercial/occurrences?days=7"),api("/api/orchestration/review-targets"),api("/api/orchestration/operations/incidents?status=open")]);state.agents=agents;state.jobs=jobs;state.occurrences=occurrences;state.reviewTargets=reviewTargets;state.incidents=incidents;renderAgents();renderOccurrences();renderJobs();renderReviewTargets();renderIncidents();renderMetrics();}catch(e){$("agents").innerHTML='<div class="empty error">'+esc(e.message)+'</div>';}finally{$("refresh").disabled=false;}}
$("workflow-form").addEventListener("submit",async e=>{e.preventDefault();const occ=$("occurrence").value;const requested_by=e.currentTarget.elements.requested_by.value.trim();if(!occ||!requested_by)return;try{const result=await api("/api/orchestration/workflows/occurrences/"+encodeURIComponent(occ),{method:"POST",body:JSON.stringify({requested_by})});state.workflowId=result.workflow_run_id;await refreshWorkflow();await reloadJobs();}catch(err){alert(err.message);}});
async function refreshWorkflow(){if(!state.workflowId)return;try{state.workflow=await api("/api/orchestration/workflows/"+encodeURIComponent(state.workflowId));renderWorkflow();}catch(e){$("workflow-steps").innerHTML='<div class="empty error">'+esc(e.message)+'</div>';}}
$("reload-workflow").addEventListener("click",refreshWorkflow);
$("reload-jobs").addEventListener("click",reloadJobs);
$("refresh").addEventListener("click",refreshAll);
$("ops-check").addEventListener("click",async()=>{const by=prompt("Name of the operator requesting the health check:");if(!by)return;try{const r=await api("/api/orchestration/operations/health-check?requested_by="+encodeURIComponent(by),{method:"POST"});alert("Health check queued: "+r.job_id);await reloadJobs();}catch(e){alert(e.message);}});
$("jobs").addEventListener("click",async e=>{const b=e.target.closest("[data-retry]");if(!b)return;if(!confirm("Requeue this blocked/failed job?"))return;b.disabled=true;try{await api("/api/orchestration/jobs/"+encodeURIComponent(b.dataset.retry)+"/retry",{method:"POST"});await reloadJobs();}catch(e){alert(e.message);}finally{b.disabled=false;}});
$("queue-story-review").addEventListener("click",async()=>{
  const storyId=$("review-story").value;if(!storyId){alert("Choose a story first.");return;}
  const requestedBy=prompt("Name of editor/operator requesting the verification packet:");if(!requestedBy)return;
  try{const r=await api("/api/orchestration/stories/"+encodeURIComponent(storyId)+"/verification-packet?requested_by="+encodeURIComponent(requestedBy),{method:"POST"});$("review-packet-note").textContent="Story verification packet queued: "+r.job_id;await refreshAll();}catch(e){alert(e.message);}
});
$("queue-data-review").addEventListener("click",async()=>{
  const observationId=$("review-observation").value;if(!observationId){alert("Choose an observation first.");return;}
  const requestedBy=prompt("Name of editor/operator requesting the numeric data review packet:");if(!requestedBy)return;
  try{const r=await api("/api/orchestration/observations/"+encodeURIComponent(observationId)+"/review-packet?requested_by="+encodeURIComponent(requestedBy),{method:"POST"});$("review-packet-note").textContent="Source-data review packet queued: "+r.job_id;await refreshAll();}catch(e){alert(e.message);}
});
$("reload-review-targets").addEventListener("click",reloadReviewTargets);
$("reload-incidents").addEventListener("click",reloadReviewTargets);
$("incidents").addEventListener("click",async(event)=>{
  const button=event.target.closest("[data-resolve-incident]");if(!button)return;
  const reviewer=prompt("Name of the operator resolving this incident:");if(!reviewer)return;
  const note=prompt("Resolution note:");if(!note)return;
  try{await api("/api/orchestration/operations/incidents/"+encodeURIComponent(button.dataset.resolveIncident)+"/resolve",{method:"POST",body:JSON.stringify({resolved_by:reviewer,resolution_note:note})});await reloadReviewTargets();}catch(e){alert(e.message);}
});
refreshAll();
