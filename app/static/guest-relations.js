const guestApi = (path, options={}) => api("/api/guest-relations"+path, options);
function renderGuestSummary(data) {
  const total = Object.values(data.guests || {}).reduce((a,b)=>a+Number(b),0);
  const invites = Object.values(data.invitations || {}).reduce((a,b)=>a+Number(b),0);
  const interviews = Object.values(data.interviews || {}).reduce((a,b)=>a+Number(b),0);
  $("guest-summary").innerHTML = [
    ["Guest profiles",total],["Invitations",invites],["Interviews",interviews],
    ["SMTP",data.email?.configured ? "Configured" : "Not configured"],
    ["Meeting provider",data.meetings?.configured ? "Configured" : "Not configured"]
  ].map(([label,value])=>'<article class="stat-card"><div class="stat-label">'+esc(label)+'</div><div class="stat-value">'+esc(value)+'</div></article>').join("");
  $("guest-status-note").textContent = data.automation_boundary || "";
}
function renderGuestList(rows) {
  $("guest-list").innerHTML = rows.length ? rows.map(row =>
    '<article class="article-row"><div class="article-main"><strong>'+esc(row.full_name)+'</strong>'+
    '<div class="article-meta">'+esc(row.professional_title || "Title not supplied")+
    (row.current_organisation ? " · "+esc(row.current_organisation) : "")+
    (row.primary_expertise ? " · "+esc(row.primary_expertise) : "")+'</div>'+
    '<p class="muted small">'+esc(row.suitability_reason || "No relevance explanation supplied")+'</p>'+
    '<small>'+Number(row.source_count)+' source records · '+Number(row.contact_count)+' public contact routes · '+esc(row.relationship_status)+'</small>'+
    '</div></article>'
  ).join("") : '<div class="empty-state">No guest profiles have been added yet. Add only people supported by public professional sources.</div>';
}
function renderInvitationList(rows) {
  $("guest-invitations").innerHTML = rows.length ? rows.map(row =>
    '<article class="article-row"><div class="article-main"><strong>'+esc(row.full_name)+' · '+esc(row.programme || "Programme pending")+'</strong>'+
    '<div class="article-meta">'+esc(row.topic)+' · '+esc(row.status)+'</div>'+
    '<small>'+esc(row.proposed_start_at || "Time not proposed")+' · '+Number(row.duration_minutes)+' min · '+esc(row.format)+'</small>'+
    '<details><summary>Invitation details</summary><p>'+esc(row.subject)+'</p></details></div></article>'
  ).join("") : '<div class="empty-state">No invitations have been prepared.</div>';
}
function renderInterviewList(rows) {
  $("guest-interviews").innerHTML = rows.length ? rows.map(row =>
    '<article class="article-row"><div class="article-main"><strong>'+esc(row.full_name || "Guest pending")+' · '+esc(row.programme || "Programme")+'</strong>'+
    '<div class="article-meta">'+esc(row.topic)+' · '+esc(row.status)+' · '+esc(row.attendance_status)+'</div>'+
    '<small>Proposed: '+esc(row.proposed_start_at || "Not set")+' · Confirmed: '+esc(row.confirmed_start_at || "Not confirmed")+'</small>'+
    '</div></article>'
  ).join("") : '<div class="empty-state">No interviews are scheduled.</div>';
}
async function refreshGuestRelations() {
  const [summary, guests, invitations, interviews] = await Promise.all([
    guestApi("/summary"), guestApi("/guests"), guestApi("/invitations"), guestApi("/interviews")
  ]);
  renderGuestSummary(summary);
  renderGuestList(guests);
  renderInvitationList(invitations);
  renderInterviewList(interviews);
  const guestSelect = $("invite-guest");
  guestSelect.innerHTML = '<option value="">Choose a guest</option>'+guests.map(g=>'<option value="'+esc(g.id)+'">'+esc(g.full_name)+'</option>').join("");
  $("invite-programme").innerHTML = '<option value="">Choose a programme</option>'+
    (await api("/api/programme-catalog")).map(p=>'<option value="'+esc(p.id)+'">'+esc(p.name)+'</option>').join("");
}
$("guest-create-form")?.addEventListener("submit", async event => {
  event.preventDefault();
  const value = id => $(id).value.trim();
  const sourceUrl = value("guest-source-url");
  const contactEmail = value("guest-professional-email");
  const contacts = contactEmail ? [{
    method_type:"professional_email",contact_value:contactEmail,
    source_url:value("guest-contact-source") || sourceUrl,classification:"public_professional"
  }] : [];
  const payload = {
    full_name:value("guest-name"),professional_title:value("guest-title") || null,
    current_organisation:value("guest-organisation") || null,
    primary_expertise:value("guest-expertise") || null,
    expertise_areas:value("guest-expertise") ? [value("guest-expertise")] : [],
    discovery_query:value("guest-topic") || null,
    relevance_score:Number(value("guest-relevance") || 0),
    suitability_reason:value("guest-relevance-reason"),
    profile_url:value("guest-profile-url") || null,
    sources:[{source_type:"official_profile",source_url:sourceUrl,
      publisher:value("guest-source-publisher") || null,title:"Public professional profile",
      excerpt:value("guest-source-excerpt"),supports_claim:value("guest-relevance-reason")}],
    contacts
  };
  try {
    await guestApi("/guests",{method:"POST",body:JSON.stringify(payload)});
    event.target.reset();
    showToast("Source-backed guest profile saved for editorial review.");
    await refreshGuestRelations();
  } catch(error) { showToast("Guest profile was not saved: "+error.message); }
});
$("invite-guest")?.addEventListener("change", async event=>{
  const id=event.target.value;
  $("invite-contact").innerHTML='<option value="">Loading public contact routes…</option>';
  if(!id){$("invite-contact").innerHTML='<option value="">Choose a guest first</option>';return;}
  try{
    const detail=await guestApi("/guests/"+encodeURIComponent(id));
    const rows=(detail.contacts||[]).filter(c=>c.method_type==="professional_email" && c.classification==="public_professional");
    $("invite-contact").innerHTML='<option value="">Choose a public professional email</option>'+
      rows.map(c=>'<option value="'+esc(c.id)+'">'+esc(c.contact_value)+'</option>').join("");
    if(!rows.length) $("invite-contact").innerHTML='<option value="">No eligible public professional email</option>';
  }catch(error){$("invite-contact").innerHTML='<option value="">Could not load contacts</option>';showToast(error.message);}
});
$("guest-invitation-form")?.addEventListener("submit", async event=>{
  event.preventDefault();
  const local=$("invite-start").value;
  if(!local){showToast("Choose a proposed date and time.");return;}
  const payload={
    guest_id:$("invite-guest").value,contact_method_id:$("invite-contact").value,
    programme_id:$("invite-programme").value,topic:$("invite-topic").value.trim(),
    proposed_start_at:local+":00+01:00",duration_minutes:Number($("invite-duration").value),
    format:$("invite-format").value,
    recording_notice:$("invite-recording-notice").value.trim()
  };
  try{
    const result=await guestApi("/invitations",{method:"POST",body:JSON.stringify(payload)});
    $("invitation-preview").textContent=result.subject+"\n\n"+result.body;
    showToast("Invitation drafted. It has not been sent; editor approval is still required.");
    await refreshGuestRelations();
  }catch(error){showToast("Invitation draft failed: "+error.message);}
});
$("guest-refresh")?.addEventListener("click",()=>refreshGuestRelations().catch(error=>showToast(error.message)));
document.addEventListener("DOMContentLoaded",()=>{
  if($("guest-relations")) refreshGuestRelations().catch(error=>{
    $("guest-status-note").textContent="Guest Relations API is not available: "+error.message;
  });
});
