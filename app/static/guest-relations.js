const guestApi = (path, options={}) => api("/api/guest-relations"+path, options);
let guestDiscoveryCandidates = [];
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
    '<button class="button button-secondary research-guest-profile" data-id="'+esc(row.id)+'" type="button">Generate cited research profile</button>'+
    '</div></article>'
  ).join("") : '<div class="empty-state">No guest profiles have been added yet. Add only people supported by public professional sources.</div>';
}
function renderInvitationList(rows) {
  $("guest-invitations").innerHTML = rows.length ? rows.map(row =>
    '<article class="article-row"><div class="article-main"><strong>'+esc(row.full_name)+' · '+esc(row.programme || "Programme pending")+'</strong>'+
    '<div class="article-meta">'+esc(row.topic)+' · '+esc(row.status)+'</div>'+
    '<small>'+esc(row.proposed_start_at || "Time not proposed")+' · '+Number(row.duration_minutes)+' min · '+esc(row.format)+'</small>'+
    '<details><summary>Invitation details</summary><p>'+esc(row.subject)+'</p></details>'+
    (["awaiting_editorial_approval","approved_for_sending"].includes(row.status) ? '<button class="button button-primary approve-send-invitation" data-id="'+esc(row.id)+'" data-guest="'+esc(row.full_name)+'" type="button">Approve &amp; send this invitation</button>' : '')+
    (row.status === "sending" ? '<p class="article-meta">An SMTP send attempt is still active. Repeat sends and reconciliation are blocked.</p>' : '')+
    ((row.status === "send_uncertain" || row.status === "queued" || row.send_reconciliation_available) ? '<p class="article-meta status-warn">Send outcome uncertain. Check the sent mailbox or provider logs before allowing a retry.</p>'+
      '<div class="button-row"><button class="button button-secondary reconcile-invitation-send" data-id="'+esc(row.id)+'" data-decision="confirm_sent" type="button">Confirm message was sent</button>'+
      '<button class="button button-danger reconcile-invitation-send" data-id="'+esc(row.id)+'" data-decision="confirm_not_sent" type="button">Confirm message was not sent</button></div>' : '')+
    '</div></article>'
  ).join("") : '<div class="empty-state">No invitations have been prepared.</div>';
}

function renderGuestResponseList(rows) {
  $("guest-responses").innerHTML = rows.length ? rows.map(row => {
    const reviewControls = row.requires_human_review
      ? '<div class="button-row">'+
        '<button class="button button-secondary review-guest-response" data-id="'+esc(row.id)+'" data-intent="acceptance">Review as acceptance</button>'+
        '<button class="button button-secondary review-guest-response" data-id="'+esc(row.id)+'" data-intent="decline">Review as declined</button>'+
        '<button class="button button-secondary review-guest-response" data-id="'+esc(row.id)+'" data-intent="reschedule">Review as reschedule</button>'+
        '<button class="button button-secondary review-guest-response" data-id="'+esc(row.id)+'" data-intent="request_information">Review as information request</button>'+
        '<button class="button button-danger review-guest-response" data-id="'+esc(row.id)+'" data-intent="unsubscribe">Mark do not contact</button>'+
        '<button class="button button-secondary review-guest-response" data-id="'+esc(row.id)+'" data-intent="bounce">Mark address bounced</button></div>'
      : row.intent === "unsubscribe"
        ? '<small>Automatically suppressed after the recipient requested no further contact.</small>'
        : row.intent === "bounce"
          ? '<small>Automatically suppressed after a delivery failure. Only this address was disabled.</small>'
          : '<small>Reviewed by '+esc(row.reviewed_by || "system")+' · '+esc(row.reviewed_at || "automatically actioned")+'</small>';
    const availabilityControl = !row.requires_human_review && row.intent === "acceptance" && row.interview_id
      ? '<div class="guest-availability-controls"><label>Guest-proposed available time (WAT)<input type="datetime-local" class="guest-available-time" data-id="'+esc(row.id)+'"></label>'+
        '<button class="button button-secondary record-guest-time" data-id="'+esc(row.id)+'" data-interview="'+esc(row.interview_id)+'">Record exact availability</button>'+
        (row.proposed_times && row.proposed_times.length
          ? '<label>Confirm one exact time<select class="guest-accepted-time" data-id="'+esc(row.id)+'">'+row.proposed_times.map(value=>'<option value="'+esc(value)+'">'+esc(new Date(value).toLocaleString("en-NG",{timeZone:"Africa/Lagos"}))+'</option>').join("")+'</select></label>'+
            '<button class="button button-primary confirm-guest-booking" data-id="'+esc(row.id)+'" data-interview="'+esc(row.interview_id)+'">Confirm agreed booking</button>'
          : '')+'</div>'
      : row.intent === "acceptance" && !row.interview_id
        ? '<small>Create an interview proposal linked to this invitation before recording availability.</small>'
        : '';
    return '<article class="article-row"><div class="article-main"><strong>'+esc(row.full_name)+' · '+esc(row.programme || "Programme")+'</strong>'+
      '<div class="article-meta">'+esc(row.intent.replaceAll("_"," "))+' · '+esc(row.received_at || "")+
      ' · '+(row.requires_human_review ? "editor review required" :
        row.intent === "unsubscribe" ? "do-not-contact applied" :
        row.intent === "bounce" ? "email address suppressed" : "reviewed")+'</div>'+
      '<p>'+esc(row.subject || "Guest response")+'</p>'+
      '<p class="muted small">'+esc(row.body_excerpt || "")+'</p>'+
      '<small>Topic: '+esc(row.topic)+' · invitation: '+esc(row.invitation_status)+'</small>'+
      reviewControls+availabilityControl+
      (row.review_note ? '<p class="muted small">Review note: '+esc(row.review_note)+'</p>' : '')+
      '</div></article>';
  }).join("") : '<div class="empty-state">No guest responses have been received.</div>';
}
async function renderMeetingRooms(rows) {
  if (!rows.length) {
    $("guest-meeting-rooms").innerHTML = '<div class="empty-state">No meeting rooms have been provisioned.</div>';
    return;
  }
  const roomHtml = [];
  for (const room of rows) {
    let guests = [];
    try { guests = await guestApi("/meeting-rooms/"+encodeURIComponent(room.id)+"/guests"); }
    catch (_) { /* Keep the room row visible even if its roster endpoint fails. */ }
    roomHtml.push(
      '<article class="article-row"><div class="article-main"><strong>'+esc(room.topic || "Interview room")+'</strong>'+
      '<div class="article-meta">'+esc(room.provider)+' · '+esc(room.status)+' · '+Number(room.admitted_count)+'/'+Number(room.guest_access_count)+' guests admitted</div>'+
      '<small>Expires: '+esc(room.expires_at || "")+'</small>'+
      guests.map(g=>'<div class="guest-admission-row"><span>'+esc(g.full_name)+' · '+(g.admitted_at ? "admitted" : "waiting")+'</span>'+
        (g.admitted_at ? '' : '<button class="button button-secondary admit-meeting-guest" data-room="'+esc(room.id)+'" data-guest="'+esc(g.guest_id)+'" type="button">Admit guest</button>')+
        '</div>').join("")+
      '<div class="button-row"><button class="button button-secondary producer-meeting-link" data-id="'+esc(room.id)+'" type="button">Open producer room</button>'+
      '<button class="button button-danger end-meeting-room" data-id="'+esc(room.id)+'" type="button">End room</button></div>'+
      '</div></article>'
    );
  }
  $("guest-meeting-rooms").innerHTML = roomHtml.join("");
}
function renderInterviewList(rows) {
  $("guest-interviews").innerHTML = rows.length ? rows.map(row => {
    const controls = row.status === "confirmed" && !row.editorial_approved
      ? '<button class="button button-secondary approve-interview" data-id="'+esc(row.id)+'" type="button">Approve interview for production</button>'
      : row.status === "confirmed" && row.editorial_approved && !row.meeting_room_id
        ? '<button class="button button-primary create-meeting-room" data-id="'+esc(row.id)+'" type="button">Create secure meeting room</button>'
        : row.meeting_room_id
          ? '<small>Meeting room: '+esc(row.meeting_room_status || "provisioned")+'</small>'
          : '';
    return '<article class="article-row"><div class="article-main"><strong>'+esc(row.full_name || "Guest pending")+' · '+esc(row.programme || "Programme")+'</strong>'+
      '<div class="article-meta">'+esc(row.topic)+' · '+esc(row.status)+' · '+esc(row.attendance_status)+'</div>'+
      '<small>Proposed: '+esc(row.proposed_start_at || "Not set")+' · Confirmed: '+esc(row.confirmed_start_at || "Not confirmed")+'</small>'+
      '<div class="button-row">'+controls+'</div></div></article>';
  }).join("") : '<div class="empty-state">No interviews are scheduled.</div>';
}
function renderGuestDiscovery(result) {
  guestDiscoveryCandidates = result.candidates || [];
  $("guest-discovery-results").innerHTML = guestDiscoveryCandidates.length ? guestDiscoveryCandidates.map((item,index)=>
    '<article class="article-row"><div class="article-main"><strong>'+esc(item.name_hint || item.title)+'</strong>'+
    '<div class="article-meta">'+esc(item.publisher)+' · relevance '+Number(item.relevance_score)+'/100 · unreviewed</div>'+
    '<p class="muted small">'+esc(item.snippet || item.evidence_excerpt)+'</p>'+
    '<a class="text-link" href="'+esc(item.source_url)+'" target="_blank" rel="noopener noreferrer">Open source page</a> '+
    '<button class="button button-secondary use-guest-candidate" data-index="'+index+'" type="button">Review this candidate</button>'+
    '</div></article>'
  ).join("") : '<div class="empty-state">No candidates were found. Try a more specific area of expertise.</div>';
}
$("guest-discovery-form")?.addEventListener("submit",async event=>{
  event.preventDefault();
  const topic=$("guest-discovery-topic").value.trim();
  const expertise=$("guest-discovery-expertise").value.trim();
  $("guest-discovery-results").innerHTML='<div class="empty-state">Searching public professional directories…</div>';
  try{
    const query=new URLSearchParams({topic,expertise,limit:"8"});
    const result=await guestApi("/discover?"+query.toString());
    renderGuestDiscovery(result);
    showToast("Found "+result.candidate_count+" public-source research leads. Credentials remain unverified.");
  }catch(error){
    $("guest-discovery-results").innerHTML='<div class="empty-state">'+esc(error.message)+'</div>';
    showToast("Guest discovery is unavailable: "+error.message);
  }
});
document.addEventListener("click",event=>{
  const button=event.target.closest(".use-guest-candidate");
  if(!button)return;
  const item=guestDiscoveryCandidates[Number(button.dataset.index)];
  if(!item)return;
  $("guest-name").value=item.name_hint || item.title || "";
  $("guest-title").value=item.title || "";
  $("guest-organisation").value=item.publisher || "";
  $("guest-source-url").value=item.source_url || "";
  $("guest-profile-url").value=item.source_url || "";
  $("guest-source-publisher").value=item.publisher || "";
  $("guest-source-excerpt").value=item.evidence_excerpt || item.snippet || "";
  $("guest-relevance").value=Number(item.relevance_score || 0);
  $("guest-relevance-reason").value="Potential match for the programme topic based on the linked public page and these matching terms: "+(item.matched_terms||[]).join(", ")+". Credentials still require editorial verification.";
  $("guest-professional-email").value=(item.public_professional_emails||[])[0] || "";
  $("guest-contact-source").value=item.contact_source_url || item.source_url || "";
  showToast("Candidate details copied into the review form. Check every field before saving.");
  $("guest-create-form").scrollIntoView({behavior:"smooth",block:"start"});
});
async function refreshGuestRelations() {
  const [summary, guests, invitations, responses, interviews, meetings] = await Promise.all([
    guestApi("/summary"), guestApi("/guests"), guestApi("/invitations"),
    guestApi("/responses"), guestApi("/interviews"), guestApi("/meeting-rooms")
  ]);
  renderGuestSummary(summary);
  renderGuestList(guests);
  renderInvitationList(invitations);
  renderGuestResponseList(responses);
  renderInterviewList(interviews);
  await renderMeetingRooms(meetings);
  const guestOptions = '<option value="">Choose a guest</option>'+guests.map(g=>'<option value="'+esc(g.id)+'">'+esc(g.full_name)+'</option>').join("");
  $("invite-guest").innerHTML = guestOptions;
  $("interview-guest").innerHTML = guestOptions;
  const programmeOptions = '<option value="">Choose a programme</option>'+
    (await api("/api/programme-catalog")).map(p=>'<option value="'+esc(p.id)+'">'+esc(p.name)+'</option>').join("");
  $("invite-programme").innerHTML = programmeOptions;
  $("interview-programme").innerHTML = programmeOptions;
  $("interview-invitation").innerHTML = '<option value="">Choose the related invitation</option>'+
    invitations.map(item=>'<option value="'+esc(item.id)+'" data-guest="'+esc(item.guest_id || "")+'">'+esc(item.full_name+' · '+item.topic+' · '+item.status)+'</option>').join("");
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
$("interview-guest")?.addEventListener("change",()=>{
  const guestId=$("interview-guest").value;
  const options=[...$("interview-invitation").options];
  options.forEach(option=>{
    if(!option.value)return;
    option.hidden=Boolean(guestId && option.dataset.guest && option.dataset.guest!==guestId);
  });
  $("interview-invitation").value="";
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
$("interview-proposal-form")?.addEventListener("submit",async event=>{
  event.preventDefault();
  const local=$("interview-proposed-start").value;
  if(!local){showToast("Choose a proposed interview date and time.");return;}
  const payload={
    guest_id:$("interview-guest").value,
    invitation_id:$("interview-invitation").value,
    programme_id:$("interview-programme").value,
    topic:$("interview-topic").value.trim(),
    proposed_start_at:local+":00+01:00",
    duration_minutes:Number($("interview-duration").value),
    format:$("interview-format").value,
    backup_title:$("interview-backup-title").value.trim(),
    backup_rundown:[],
    fallback_after_minutes:Number($("interview-fallback-minutes").value)
  };
  try{
    const result=await guestApi("/interviews",{method:"POST",body:JSON.stringify(payload)});
    showToast("Interview proposal and fallback created. Guest time is not confirmed yet.");
    event.target.reset();
    $("interview-duration").value="20";
    $("interview-fallback-minutes").value="5";
    await refreshGuestRelations();
  }catch(error){showToast("Interview proposal failed: "+error.message);}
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
document.addEventListener("click",async event=>{
  const reconcile=event.target.closest(".reconcile-invitation-send");
  if(reconcile){
    const reviewedBy=window.prompt("Enter the editor's name reconciling the SMTP attempt:");
    if(!reviewedBy || !reviewedBy.trim())return;
    const checked=window.confirm("Have you checked the sent mailbox or SMTP/provider logs and confirmed the actual outcome?");
    if(!checked)return;
    const note=window.prompt("Record what you checked (minimum 10 characters):");
    if(!note || note.trim().length<10)return;
    reconcile.disabled=true;
    try{
      const result=await guestApi("/invitations/"+encodeURIComponent(reconcile.dataset.id)+"/reconcile-send",{
        method:"POST",body:JSON.stringify({decision:reconcile.dataset.decision,reviewed_by:reviewedBy.trim(),mail_system_checked:true,review_note:note.trim()})
      });
      showToast(result.retry_allowed ? "Checked as not sent. It is now eligible for one controlled retry." : "Recorded as sent. Recipient delivery is still not confirmed.");
      await refreshGuestRelations();
    }catch(error){showToast("Send reconciliation failed: "+error.message);}
    finally{reconcile.disabled=false;}
    return;
  }
  const button=event.target.closest(".approve-send-invitation");
  if(!button)return;
  const editor=window.prompt("Enter the editor's name to approve this individual invitation:");
  if(!editor || !editor.trim())return;
  const confirmed=window.confirm("Send this invitation to "+button.dataset.guest+"? This sends one message only.");
  if(!confirmed)return;
  button.disabled=true;
  try{
    const result=await guestApi("/invitations/"+encodeURIComponent(button.dataset.id)+"/approve-send",{
      method:"POST",body:JSON.stringify({approved_by:editor.trim()})
    });
    showToast(result.sent ? "SMTP accepted the invitation. Recipient delivery is not yet confirmed." : "Invitation was not sent.");
    await refreshGuestRelations();
  }catch(error){showToast("Invitation not sent: "+error.message);}
  finally{button.disabled=false;}
});
$("guest-poll-mailbox")?.addEventListener("click",async()=>{
  const button=$("guest-poll-mailbox");
  button.disabled=true;
  try{
    const result=await guestApi("/mailbox/poll",{method:"POST"});
    showToast(result.responses_processed+" replies processed; "+result.unmatched_left_unread+" unmatched messages left unread.");
    await refreshGuestRelations();
  }catch(error){showToast("Mailbox poll unavailable: "+error.message);}
  finally{button.disabled=false;}
});
document.addEventListener("click",async event=>{
  const review=event.target.closest(".review-guest-response");
  if(review){
    const editor=window.prompt("Enter the editor's name to review this guest reply:");
    if(!editor || !editor.trim())return;
    const note=window.prompt("Optional review note (check the original message):") || "";
    review.disabled=true;
    try{
      await guestApi("/responses/"+encodeURIComponent(review.dataset.id)+"/review",{
        method:"POST",body:JSON.stringify({intent:review.dataset.intent,reviewed_by:editor.trim(),review_note:note})
      });
      showToast("Guest reply reviewed as "+review.dataset.intent.replaceAll("_"," ")+". No booking has been made.");
      await refreshGuestRelations();
    }catch(error){showToast("Guest response could not be reviewed: "+error.message);}
    finally{review.disabled=false;}
    return;
  }
  const record=event.target.closest(".record-guest-time");
  if(record){
    const input=document.querySelector('.guest-available-time[data-id="'+CSS.escape(record.dataset.id)+'"]');
    if(!input || !input.value){showToast("Enter the exact date and time offered by the guest.");return;}
    const recordedBy=window.prompt("Enter the editor's name recording the guest's exact availability:");
    if(!recordedBy || !recordedBy.trim())return;
    record.disabled=true;
    try{
      const result=await guestApi("/responses/"+encodeURIComponent(record.dataset.id)+"/time-options",{
        method:"POST",body:JSON.stringify({
          interview_id:record.dataset.interview,
          available_starts:[input.value+":00+01:00"],
          recorded_by:recordedBy.trim()
        })
      });
      showToast("Exact guest availability recorded. The appointment is still not confirmed.");
      await refreshGuestRelations();
    }catch(error){showToast("Availability could not be recorded: "+error.message);}
    finally{record.disabled=false;}
    return;
  }
  const confirm=event.target.closest(".confirm-guest-booking");
  if(confirm){
    const select=document.querySelector('.guest-accepted-time[data-id="'+CSS.escape(confirm.dataset.id)+'"]');
    if(!select || !select.value){showToast("Choose the exact guest-approved time.");return;}
    const editor=window.prompt("Enter the editor's name confirming this appointment:");
    if(!editor || !editor.trim())return;
    if(!window.confirm("Confirm the interview for "+new Date(select.value).toLocaleString("en-NG",{timeZone:"Africa/Lagos"})+" WAT?"))return;
    confirm.disabled=true;
    try{
      const result=await guestApi("/interviews/"+encodeURIComponent(confirm.dataset.interview)+"/confirm",{
        method:"POST",body:JSON.stringify({response_id:confirm.dataset.id,accepted_start_at:select.value})
      });
      showToast("Appointment explicitly confirmed for "+new Date(result.start_at).toLocaleString("en-NG",{timeZone:"Africa/Lagos"})+" WAT.");
      await refreshGuestRelations();
    }catch(error){showToast("Booking could not be confirmed: "+error.message);}
    finally{confirm.disabled=false;}
  }
});
document.addEventListener("click",async event=>{
  const approve=event.target.closest(".approve-interview");
  if(approve){
    const editor=window.prompt("Enter the editor's name to approve this interview:");
    if(!editor || !editor.trim())return;
    approve.disabled=true;
    try{
      await guestApi("/interviews/"+encodeURIComponent(approve.dataset.id)+"/editorial-approval",{
        method:"POST",body:JSON.stringify({approved_by:editor.trim()})
      });
      showToast("Interview approved for meeting-room preparation.");
      await refreshGuestRelations();
    }catch(error){showToast("Interview approval failed: "+error.message);}
    finally{approve.disabled=false;}
    return;
  }
  const create=event.target.closest(".create-meeting-room");
  if(create){
    if(!window.confirm("Create a private LiveKit room and one-time join links for the confirmed guests?"))return;
    create.disabled=true;
    try{
      const result=await guestApi("/interviews/"+encodeURIComponent(create.dataset.id)+"/meeting-room",{
        method:"POST",body:JSON.stringify({max_participants:6})
      });
      $("meeting-room-links").innerHTML='<h4>Private guest links — shown once</h4>'+
        (result.guest_links||[]).map(item=>'<p><strong>'+esc(item.guest_name)+'</strong>: <a href="'+esc(item.join_url)+'" target="_blank" rel="noopener noreferrer">Open secure join page</a> '+
        '<button class="button button-secondary copy-meeting-link" data-link="'+esc(item.join_url)+'" type="button">Copy link</button></p>').join("")+
        '<p class="muted small">Send each link only to its named guest. The link itself is not stored in plain text.</p>';
      showToast("Meeting room created. Guests must be admitted by the producer before receiving room tokens.");
      await refreshGuestRelations();
    }catch(error){showToast("Meeting room could not be created: "+error.message);}
    finally{create.disabled=false;}
    return;
  }
  const admit=event.target.closest(".admit-meeting-guest");
  if(admit){
    const editor=window.prompt("Enter the producer/editor name to admit this guest:");
    if(!editor || !editor.trim())return;
    admit.disabled=true;
    try{
      await guestApi("/meeting-rooms/"+encodeURIComponent(admit.dataset.room)+"/admit/"+encodeURIComponent(admit.dataset.guest),{
        method:"POST",body:JSON.stringify({approved_by:editor.trim()})
      });
      showToast("Guest admitted to the meeting room.");
      await refreshGuestRelations();
    }catch(error){showToast("Guest admission failed: "+error.message);}
    finally{admit.disabled=false;}
    return;
  }
  const producer=event.target.closest(".producer-meeting-link");
  if(producer){
    const editor=window.prompt("Enter the assigned producer's name:");
    if(!editor || !editor.trim())return;
    producer.disabled=true;
    try{
      const result=await guestApi("/meeting-rooms/"+encodeURIComponent(producer.dataset.id)+"/producer-link",{
        method:"POST",body:JSON.stringify({approved_by:editor.trim()})
      });
      window.open(result.producer_url,"_blank","noopener,noreferrer");
      showToast("A 15-minute room-scoped producer link was issued. Keep it private.");
    }catch(error){showToast("Producer link could not be issued: "+error.message);}
    finally{producer.disabled=false;}
    return;
  }
  const end=event.target.closest(".end-meeting-room");
  if(end){
    const editor=window.prompt("Enter the producer/editor name to end the room:");
    if(!editor || !editor.trim())return;
    if(!window.confirm("End the room for everyone and revoke all guest access links?"))return;
    end.disabled=true;
    try{
      await guestApi("/meeting-rooms/"+encodeURIComponent(end.dataset.id)+"/end",{
        method:"POST",body:JSON.stringify({approved_by:editor.trim()})
      });
      showToast("Meeting room ended and guest links revoked.");
      await refreshGuestRelations();
    }catch(error){showToast("Meeting room was not ended: "+error.message);}
    finally{end.disabled=false;}
    return;
  }
  const copy=event.target.closest(".copy-meeting-link");
  if(copy){
    try{await navigator.clipboard.writeText(copy.dataset.link);showToast("Private guest link copied.");}
    catch(error){showToast("Copy failed. Open the link and copy it manually.");}
  }
});
document.addEventListener("click",async event=>{
  const button=event.target.closest(".research-guest-profile");
  if(!button)return;
  button.disabled=true;
  try{
    const result=await guestApi("/guests/"+encodeURIComponent(button.dataset.id)+"/research",{method:"POST"});
    if(result.status==="awaiting_ai_model"){
      showToast("AI profile research is waiting for the private local model host. No biography was invented.");
    }else{
      $("guest-research-preview").textContent=JSON.stringify(result.profile,null,2);
      showToast("Source-cited profile drafted. Every qualification remains unverified until editorial review.");
    }
    await refreshGuestRelations();
  }catch(error){showToast("Guest research failed: "+error.message);}
  finally{button.disabled=false;}
});
$("guest-refresh")?.addEventListener("click",()=>refreshGuestRelations().catch(error=>showToast(error.message)));
document.addEventListener("DOMContentLoaded",()=>{
  if($("guest-relations")) refreshGuestRelations().catch(error=>{
    $("guest-status-note").textContent="Guest Relations API is not available: "+error.message;
  });
});
