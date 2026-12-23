const $ = (id) => document.getElementById(id);
const dayNames = ["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"];
let toastTimer;

function showToast(message) {
  const el = $("toast");
  el.textContent = message;
  el.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => el.classList.remove("show"), 4200);
}
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
function dateLabel(iso) {
  return new Intl.DateTimeFormat("en-NG",{weekday:"long",day:"numeric",month:"long",year:"numeric",timeZone:"Africa/Lagos"}).format(new Date(iso));
}
function timeLabel(iso) {
  return new Intl.DateTimeFormat("en-NG",{hour:"2-digit",minute:"2-digit",hour12:false,timeZone:"Africa/Lagos"}).format(new Date(iso));
}
async function api(path, options={}) {
  const response = await fetch(path,{headers:{"Content-Type":"application/json","X-Newsroom-Key":($("operator-key")?.value || "" ),...(options.headers||{})},...options});
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || ("Request failed ("+response.status+")"));
  }
  return response.json();
}
function renderSchedule(rows) {
  $("today-schedule").innerHTML = rows.map(row =>
    '<div class="schedule-row"><div class="schedule-time">'+timeLabel(row.start)+'–'+timeLabel(row.end)+'</div>'+
    '<div><div class="schedule-name">'+esc(row.name)+'</div><div class="schedule-meta">'+row.duration_minutes+' min'+
    (row.theme ? ' · '+esc(row.theme) : '')+(row.format_notes ? ' · Weekend format' : '')+'</div></div>'+
    '<span class="schedule-status '+row.status+'">'+(row.status === "upcoming" ? "UPCOMING" : "PAST")+'</span></div>'
  ).join("");
}
function renderWeeklyTimetable(rows, catalog) {
  const todayIndex = (new Date().getDay()+6)%7;
  const programmeOptions = (catalog || []).map(item =>
    '<option value="'+esc(item.id)+'">'+esc(item.name)+'</option>'
  ).join("");
  const weekdayOptions = dayNames.map((day,index) =>
    '<option value="'+index+'">'+day+'</option>'
  ).join("");
  const groups = dayNames.map((day, weekday) => ({
    day, weekday, slots: rows.filter(row => row.weekday === weekday)
  }));
  $("weekly-calendar").innerHTML = groups.map(group =>
    '<details class="week-day" '+(group.weekday === todayIndex ? "open" : "")+'>'+
      '<summary><strong>'+group.day+'</strong><span>'+group.slots.length+' programme windows</span></summary>'+
      '<div class="week-slots">'+group.slots.map(row =>
        '<div class="week-slot" data-slot-id="'+esc(row.slot_id)+'">'+
          '<div class="week-slot-heading"><strong>'+esc(row.programme)+'</strong><small>'+esc(row.theme || row.format_notes || "")+'</small></div>'+
          '<label>Programme<select class="slot-programme">'+programmeOptions+'</select></label>'+
          '<label>Day<select class="slot-weekday">'+weekdayOptions+'</select></label>'+
          '<label>Start<input class="slot-start" type="time" value="'+esc(row.start_time)+'"></label>'+
          '<label>Minutes<input class="slot-duration" type="number" min="1" max="240" value="'+Number(row.duration_minutes)+'"></label>'+
          '<label>Presenter<input class="slot-presenter" type="text" maxlength="120" value="'+esc(row.presenter || "")+'" placeholder="Unassigned"></label>'+
          '<button class="button button-secondary save-slot" type="button">Save slot</button>'+
        '</div>'
      ).join("")+'</div></details>'
  ).join("");
  document.querySelectorAll(".week-slot").forEach(el => {
    const row = rows.find(item => item.slot_id === el.dataset.slotId);
    if (!row) return;
    el.querySelector(".slot-programme").value = row.programme_id;
    el.querySelector(".slot-weekday").value = String(row.weekday);
  });
}


document.addEventListener("click", async (event) => {
  const button = event.target.closest(".save-source");
  if (!button) return;
  const row = button.closest(".source-registry-item");
  const sourceId = row.dataset.sourceId;
  const feedUrl = row.querySelector(".source-feed-input").value.trim();
  const interval = Number(row.querySelector(".source-interval-input").value);
  const active = row.querySelector(".source-active-input").checked;
  if (feedUrl && !/^https?:\/\//i.test(feedUrl)) {
    showToast("Feed URL must begin with http:// or https://.");
    return;
  }
  if (!Number.isInteger(interval) || interval < 5 || interval > 10080) {
    showToast("Crawl interval must be between 5 minutes and 7 days.");
    return;
  }
  button.disabled = true;
  try {
    await api("/api/sources/"+encodeURIComponent(sourceId),{
      method:"PATCH",
      body:JSON.stringify({feed_url:feedUrl || null,crawl_interval_minutes:interval,active})
    });
    showToast("Source registry settings saved.");
    await refresh();
  } catch(error) {
    showToast("Source settings could not be saved: "+error.message);
  } finally {
    button.disabled = false;
  }
});

function populateNewSlotOptions(catalogue) {
  $("new-slot-programme").innerHTML = catalogue.map(item =>
    '<option value="'+esc(item.id)+'">'+esc(item.name)+'</option>'
  ).join("");
  $("new-slot-weekday").innerHTML = dayNames.map((day,index) =>
    '<option value="'+index+'">'+day+'</option>'
  ).join("");
}
function renderThemes(rows,today) {
  $("theme-grid").innerHTML = rows.map(row =>
    '<details class="theme-card '+(row.weekday === today ? "today" : "")+'" data-weekday="'+Number(row.weekday)+'">'+
      '<summary><div class="theme-day">'+dayNames[row.weekday]+'</div><div class="theme-name">'+esc(row.name)+'</div></summary>'+
      '<div class="theme-editor">'+
      '<label>Name<input class="theme-name-input" type="text" maxlength="180" value="'+esc(row.name)+'"></label>'+
      '<label>Description<textarea class="theme-description-input" rows="2">'+esc(row.description || "")+'</textarea></label>'+
      '<label>Topics (comma-separated)<textarea class="theme-topics-input" rows="2">'+esc((row.topics || []).join(", "))+'</textarea></label>'+
      '<button class="button button-secondary save-theme" type="button">Save weekly theme</button></div>'+
    '</details>'
  ).join("");
}
function renderDesks(rows) {
  $("desk-count").textContent = rows.length+" desks";
  $("desk-list").innerHTML = rows.map(row =>
    '<details class="desk-item" data-desk-slug="'+esc(row.slug)+'">'+
      '<summary><strong>'+esc(row.name)+'</strong><span>'+Number(row.assignments_ready)+'/'+Number(row.assignments)+' ready · '+Number(row.findings)+' leads</span></summary>'+
      '<div class="desk-editor">'+
      '<label>Desk remit<textarea class="desk-remit-input" rows="3">'+esc(row.remit)+'</textarea></label>'+
      '<label>Keywords (comma-separated)<textarea class="desk-keywords-input" rows="2">'+esc((row.keywords || []).join(", "))+'</textarea></label>'+
      '<label>Geographic / subject scope (comma-separated)<textarea class="desk-scope-input" rows="2">'+esc((row.scope || []).join(", "))+'</textarea></label>'+
      '<label class="desk-active-label"><input class="desk-active-input" type="checkbox" '+(row.active ? "checked" : "")+'> Active desk</label>'+
      '<button class="button button-secondary save-desk" type="button">Save desk configuration</button></div></details>'
  ).join("");
}
function renderArticles(rows) {
  if (!rows.length) {
    $("recent-articles").innerHTML = '<div class="empty-state">No articles retrieved yet. Run source ingestion to begin collecting public material.</div>';
    return;
  }
  $("recent-articles").innerHTML = rows.map(row =>
    '<article class="article-item"><a href="'+esc(row.url)+'" target="_blank" rel="noopener noreferrer">'+esc(row.title)+'</a>'+
    '<div class="article-meta">'+esc(row.publisher || "Unknown publisher")+' · retrieved '+timeLabel(row.retrieved_at)+' WAT'+
    (row.feed_summary ? ' · feed summary only' : '')+'</div>'+
    (row.story_id ? '<button class="button button-secondary open-dossier" type="button" data-story-id="'+esc(row.story_id)+'">Open dossier</button>' :
      '<button class="button button-secondary create-dossier" type="button" data-article-id="'+esc(row.id)+'">Create unverified dossier</button>')+
    '</article>'
  ).join("");
}
function renderFindings(rows) {
  if (!rows.length) {
    $("research-findings").innerHTML = '<div class="empty-state">No desk findings yet. Research findings appear after ingestion and a scheduled research checkpoint.</div>';
    return;
  }
  $("research-findings").innerHTML = rows.map(row => {
    const sourceUrl = /^https?:\/\//i.test(row.url || "") ? row.url : "#";
    const matched = (row.matched_terms || []).map(esc).join(" · ");
    return '<article class="article-item">'+
      '<div class="article-meta">'+esc(row.desk)+' · relevance '+Number(row.relevance_score)+'/100 · '+esc((row.disposition || "").replaceAll("_"," "))+'</div>'+
      '<a href="'+esc(sourceUrl)+'" target="_blank" rel="noopener noreferrer">'+esc(row.title)+'</a>'+
      '<p>'+esc(row.excerpt || "")+'</p>'+
      '<div class="article-meta">'+esc(row.publisher || "Unknown publisher")+' · matched: '+matched+
      (row.feed_summary ? ' · feed summary only' : '')+'</div>'+
      '<button class="button button-secondary create-dossier" type="button" data-article-id="'+esc(row.article_id)+'">Create unverified dossier</button></article>';
  }).join("");
}
function renderRundowns(rows) {
  if (!rows.length) {
    $("rundown-list").innerHTML = '<div class="empty-state">No programme rundown has been generated yet. Timed drafts appear here after the T-2h preparation checkpoint or an operator generation action.</div>';
    return;
  }
  $("rundown-list").innerHTML = rows.map(row => {
    const segments = (row.segments || []).map(segment => {
      const facts = (segment.facts || []).map(fact => {
        const url = /^https?:\/\//i.test(fact.url || "") ? fact.url : "";
        return '<div class="article-meta">'+
          (url ? '<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+esc(fact.title || fact.kind || "Source lead")+'</a>' : esc(fact.title || fact.note || fact.kind || "Research note"))+
          (fact.publisher ? ' · '+esc(fact.publisher) : '')+
          (fact.editorial_status ? ' · '+esc(fact.editorial_status.replaceAll("_"," ")) : '')+
          (fact.feed_summary_only ? ' · feed summary only' : '')+
          '</div>';
      }).join("");
      const visuals = (segment.visual_cues || []).map(cue =>
        '<div class="article-meta">Visual: '+esc(cue.description || cue.note || cue.kind || "Visual cue")+
        (cue.licence_status ? ' · '+esc(cue.licence_status) : '')+
        (cue.reuse_approved ? ' · RIGHTS CLEARED' : ' · RIGHTS HOLD')+
        (cue.source_page_url && /^https?:\/\//i.test(cue.source_page_url) ? ' · <a href="'+esc(cue.source_page_url)+'" target="_blank" rel="noopener noreferrer">file page</a>' : '')+
        '</div>'
      ).join("");
      return '<details class="rundown-segment">'+
        '<summary><strong>'+Number(segment.position)+'. '+esc(segment.title)+'</strong><span>'+Number(segment.duration_minutes)+' min · '+esc((segment.editorial_status || "").replaceAll("_"," "))+'</span></summary>'+
        '<div class="rundown-segment-body">'+
        '<label>Presenter narration<textarea class="segment-narration" rows="5" maxlength="16000">'+esc(segment.narration || "")+'</textarea></label>'+
        '<label>Transition / production instructions<textarea class="segment-transition" rows="2" maxlength="4000">'+esc(segment.transition_instructions || "")+'</textarea></label>'+
        '<button class="button button-secondary save-rundown-segment" type="button" data-segment-id="'+esc(segment.id)+'">Save segment draft</button>'+
        '<div class="article-meta">Target narration: '+Number(segment.target_narration_words || 0)+' words at '+Number(segment.speaking_rate_wpm || 0)+' words/min · manual edits remain editorial drafts</div>'+
        (facts || '<div class="article-meta">No source-linked facts assigned.</div>')+
        (visuals || '<div class="article-meta">No visual cue records attached.</div>')+
        (segment.transition_instructions ? '<div class="article-meta">Transition: '+esc(segment.transition_instructions)+'</div>' : '')+
        '<div class="article-meta">'+Number((segment.evidence_refs || []).length)+' article evidence references</div>'+
        '</div></details>';
    }).join("");
    const start = row.start_at ? dateLabel(row.start_at)+' · '+timeLabel(row.start_at)+' WAT' : "Scheduled programme";
    return '<article class="article-item rundown-card">'+
      '<div class="article-meta">'+esc(row.programme)+' · '+esc(start)+' · '+Number(row.target_duration_minutes)+' minutes</div>'+
      '<div class="article-meta">Rundown status: '+esc((row.status || "").replaceAll("_"," "))+
      ' · segment total: '+Number(row.segment_total_minutes)+' min'+
      ' · content shortage: '+Number(row.shortage_minutes)+' min</div>'+
      '<div class="rundown-actions">'+
        '<button class="button button-secondary regenerate-rundown" type="button" data-occurrence-id="'+esc(row.occurrence_id)+'">Refresh timed rundown</button>'+
        '<button class="button button-secondary generate-rundown-scripts" type="button" data-occurrence-id="'+esc(row.occurrence_id)+'">Generate narration with local AI</button>'+
        '<button class="button button-secondary check-rundown-readiness" type="button" data-rundown-id="'+esc(row.id)+'">Check editorial readiness</button>'+
      '</div>'+
      '<div class="rundown-readiness-panel" data-rundown-readiness="'+esc(row.id)+'"></div>'+
      '<div class="rundown-segments">'+segments+'</div></article>';
  }).join("");
}

function renderRundownReadiness(rundownId, payload) {
  const target = document.querySelector('[data-rundown-readiness="'+CSS.escape(rundownId)+'"]');
  if (!target) return;
  const readiness = payload.readiness || {};
  const blockers = readiness.blockers || [];
  const segments = readiness.segments || [];
  const latest = payload.latest_review;
  const blockerHtml = blockers.length
    ? '<ul class="rundown-blockers">'+blockers.map(item=>'<li>'+esc(item)+'</li>').join("")+'</ul>'
    : '<div class="status-pill status-good">Automated preflight passed. Human editorial sign-off is still required.</div>';
  const segmentHtml = segments.map(segment =>
    '<div class="article-meta">'+(segment.ready ? 'READY' : 'BLOCKED')+
    ' · '+Number(segment.position||0)+'. '+esc(segment.title)+
    ' · '+Number(segment.narration_words)+'/'+Number(segment.target_narration_words)+' narration words'+
    (segment.blockers?.length ? ' · '+esc(segment.blockers.join(" | ")) : '')+'</div>'
  ).join("");
  target.innerHTML =
    '<div class="rundown-readiness-summary">'+
    '<strong>'+(readiness.ready ? 'PREFLIGHT PASSED' : 'APPROVAL BLOCKED')+'</strong>'+
    '<span>'+Number(readiness.segment_total_minutes||0)+'/'+Number(readiness.target_duration_minutes||0)+' programme minutes · content gap '+Number(readiness.shortage_minutes||0)+' min</span>'+
    '</div>'+blockerHtml+segmentHtml+
    (latest ? '<div class="article-meta">Last decision: '+esc(latest.decision)+' · '+esc(latest.reviewer_name)+' · '+esc(latest.review_note||"")+'</div>' : '')+
    '<details class="rundown-editor-review"><summary>Record editorial sign-off</summary>'+
    '<label>Reviewing editor<input class="rundown-reviewer" type="text" maxlength="180" placeholder="Editor name"></label>'+
    '<div class="rundown-review-checks">'+
    '<label><input class="rundown-check-timing" type="checkbox"> I checked that segment durations add up to the programme slot.</label>'+
    '<label><input class="rundown-check-script" type="checkbox"> I reviewed every narration script, presenter name and transition.</label>'+
    '<label><input class="rundown-check-evidence" type="checkbox"> I opened the original sources and checked the claims, dates and evidence references.</label>'+
    '<label><input class="rundown-check-visuals" type="checkbox"> I checked all media rights, attribution and event-specific relevance.</label>'+
    '<label><input class="rundown-check-guests" type="checkbox"> I checked guest booking, confirmation, consent and technical readiness, or marked it not applicable.</label>'+
    '</div>'+
    '<label>Editorial review note<textarea class="rundown-review-note" rows="2" maxlength="2000" placeholder="Record what you checked and any remaining conditions."></textarea></label>'+
    '<div class="rundown-review-actions">'+
    '<button class="button button-primary review-rundown" data-decision="approve" data-rundown-id="'+esc(rundownId)+'" '+(readiness.ready ? '' : 'disabled')+'>Approve editorial rundown</button>'+
    '<button class="button button-secondary review-rundown" data-decision="hold" data-rundown-id="'+esc(rundownId)+'">Place on hold</button>'+
    '<button class="button button-secondary review-rundown" data-decision="reject" data-rundown-id="'+esc(rundownId)+'">Reject draft</button>'+
    '</div></details>'+
    '<button class="button button-secondary load-rundown-review-history" data-rundown-id="'+esc(rundownId)+'" type="button">View review history</button>'+
    '<div class="rundown-review-history"></div>'+
    '<div class="article-meta">Editorial approval is not a broadcast-start command. Studio connection and final on-air checks remain separate.</div>';
}

document.addEventListener("click", async (event) => {
  const readinessButton = event.target.closest(".check-rundown-readiness");
  if (readinessButton) {
    const id = readinessButton.dataset.rundownId;
    readinessButton.disabled = true;
    try {
      const payload = await api("/api/rundowns/"+encodeURIComponent(id)+"/readiness");
      renderRundownReadiness(id,payload);
    } catch(error) {
      showToast("Rundown preflight failed: "+error.message);
    } finally {
      readinessButton.disabled = false;
    }
    return;
  }

  const reviewButton = event.target.closest(".review-rundown");
  if (reviewButton) {
    const card = reviewButton.closest(".rundown-card");
    const reviewerName = card?.querySelector(".rundown-reviewer")?.value.trim() || "";
    const reviewNote = card?.querySelector(".rundown-review-note")?.value.trim() || "";
    const decision = reviewButton.dataset.decision;
    if (reviewerName.length < 2 || reviewNote.length < 10) {
      showToast("Enter the reviewing editor and a meaningful review note.");
      return;
    }
    const payload = {
      decision,
      reviewer_name:reviewerName,
      review_note:reviewNote,
      timing_checked:Boolean(card?.querySelector(".rundown-check-timing")?.checked),
      script_checked:Boolean(card?.querySelector(".rundown-check-script")?.checked),
      source_evidence_checked:Boolean(card?.querySelector(".rundown-check-evidence")?.checked),
      visual_rights_checked:Boolean(card?.querySelector(".rundown-check-visuals")?.checked),
      guest_booking_checked:Boolean(card?.querySelector(".rundown-check-guests")?.checked)
    };
    if (decision === "approve" && [
      payload.timing_checked,payload.script_checked,payload.source_evidence_checked,
      payload.visual_rights_checked,payload.guest_booking_checked
    ].some(value=>!value)) {
      showToast("Complete all five editorial checklist items before approval.");
      return;
    }
    reviewButton.disabled = true;
    try {
      const result = await api("/api/rundowns/"+encodeURIComponent(reviewButton.dataset.rundownId)+"/review",{
        method:"POST",body:JSON.stringify(payload)
      });
      showToast(result.editorially_approved
        ? "Editorial rundown approval recorded. Studio checks are still required."
        : "Rundown review recorded.");
      await refresh();
    } catch(error) {
      let message = error.message;
      try {
        const parsed = JSON.parse(message);
        const detail = parsed.detail;
        message = (detail && typeof detail === "object" ? detail.message : detail) || message;
        if (detail && typeof detail === "object" && Array.isArray(detail.blockers)) {
          message += " "+detail.blockers.join(" | ");
        }
      } catch {}
      showToast("Rundown approval was not accepted: "+message);
      reviewButton.disabled = false;
    }
    return;
  }

  const historyButton = event.target.closest(".load-rundown-review-history");
  if (historyButton) {
    const card = historyButton.closest(".rundown-card");
    const output = card?.querySelector(".rundown-review-history");
    if (!output) return;
    historyButton.disabled = true;
    try {
      const rows = await api("/api/rundowns/"+encodeURIComponent(historyButton.dataset.rundownId)+"/review-history");
      output.innerHTML = rows.length ? rows.map(row =>
        '<div class="article-meta">'+esc(row.decision.toUpperCase())+' · '+esc(row.reviewer_name)+
        ' · '+esc(row.created_at)+' · '+esc(row.review_note)+
        (row.blockers?.length ? '<br>Blockers: '+esc(row.blockers.join(" | ")) : '')+'</div>'
      ).join("") : '<div class="article-meta">No review history recorded.</div>';
    } catch(error) {
      output.textContent = "Review history unavailable: "+error.message;
    } finally {
      historyButton.disabled = false;
    }
  }
});

function renderArchives(rows) {
  if (!rows.length) {
    $("archive-list").innerHTML = '<div class="empty-state">No broadcast has been archived yet. An archive can be created only after the after-broadcast checkpoint and editorial confirmation.</div>';
    return;
  }
  $("archive-list").innerHTML = rows.map(row => {
    const counts = row.snapshot_counts || {};
    return '<article class="article-item archive-card">'+
      '<div class="article-meta">'+esc(row.programme)+' · '+esc(row.start_at ? dateLabel(row.start_at)+' '+timeLabel(row.start_at) : "Programme date unavailable")+'</div>'+
      '<div class="article-meta">Archived '+esc(dateLabel(row.archived_at))+' · by '+esc(row.archived_by)+'</div>'+
      '<p>'+esc(row.notes || "No archive notes.")+'</p>'+
      '<div class="article-meta">'+Number(counts.articles || 0)+' articles · '+Number(counts.stories || 0)+' stories · '+Number(counts.evidence || 0)+' evidence records · '+Number(counts.visual_assets || 0)+' media assets · '+Number(counts.rundown_segments || 0)+' rundown segments</div>'+
      '<button class="button button-secondary open-archive" type="button" data-archive-id="'+esc(row.id)+'">Open preserved programme record</button></article>';
  }).join("");
}
function renderSelectedArchive(archive) {
  const snapshot = archive.snapshot || {};
  const programme = snapshot.programme || {};
  const articles = (snapshot.articles || []).map(item =>
    '<article class="article-item"><a href="'+esc(item.original_url || "#")+'" target="_blank" rel="noopener noreferrer">'+esc(item.title)+'</a>'+
    '<div class="article-meta">'+esc(item.publisher || "Unknown publisher")+' · retrieved '+esc(item.retrieved_at || "timestamp unavailable")+
    (item.feed_summary_only ? ' · feed summary only' : ' · full-text retrieval')+'</div></article>'
  ).join("");
  const segments = ((snapshot.rundown || {}).segments || []).map(item =>
    '<article class="article-item"><strong>'+Number(item.position)+'. '+esc(item.title)+'</strong>'+
    '<div class="article-meta">'+Number(item.duration_minutes)+' minutes · '+esc((item.editorial_status || "").replaceAll("_"," "))+'</div>'+
    '<p>'+esc(item.narration || "No narration archived.")+'</p></article>'
  ).join("");
  const corrections = (snapshot.corrections || []).map(item =>
    '<div class="article-meta">'+esc(item.previous_headline)+' → '+esc(item.revised_headline)+' · '+esc(item.reason)+'</div>'
  ).join("");
  const media = (snapshot.visual_assets || []).map(item =>
    '<div class="article-meta">'+esc(item.description || item.source_url)+' · '+esc(item.licence_status || "unknown")+
    (item.reuse_approved ? ' · approved' : ' · not cleared')+'</div>'
  ).join("");
  $("selected-archive").innerHTML =
    '<div class="selected-dossier-card"><div class="eyebrow">IMMUTABLE ARCHIVE SNAPSHOT</div>'+
    '<h3>'+esc(programme.name || "Archived programme")+'</h3>'+
    '<div class="article-meta">'+esc(programme.start_at || "")+' – '+esc(programme.end_at || "")+' · '+esc(programme.timezone || "Africa/Lagos")+'</div>'+
    '<h4>Preserved source articles</h4>'+(articles || '<div class="empty-state">No source articles in this archive.</div>')+
    '<h4>Timed rundown and scripts</h4>'+(segments || '<div class="empty-state">No rundown in this archive.</div>')+
    '<h4>Correction history</h4>'+(corrections || '<div class="article-meta">No corrections archived.</div>')+
    '<h4>Visual media rights</h4>'+(media || '<div class="article-meta">No visual assets archived.</div>')+
    '<details><summary>Show full archive JSON</summary><pre class="archive-json">'+esc(JSON.stringify(snapshot,null,2))+'</pre></details></div>';
}
function visualRightsReviewForm(assetId) {
  return '<details class="visual-rights-review"><summary>Record broadcast-use review</summary>'+
    '<label>Reviewing editor<input class="visual-reviewer" type="text" maxlength="180" placeholder="Editor name"></label>'+
    '<label><input class="visual-check-source" type="checkbox"> I opened and checked the original source page.</label>'+
    '<label><input class="visual-check-licence" type="checkbox"> I checked the applicable licence and its reuse conditions.</label>'+
    '<label><input class="visual-check-attribution" type="checkbox"> I checked creator credit and attribution requirements.</label>'+
    '<label><input class="visual-check-relevance" type="checkbox"> I checked that the media is relevant to this story and programme.</label>'+
    '<label><input class="visual-check-date" type="checkbox"> I checked the media/event date, or confirmed it is unavailable and must remain illustrative.</label>'+
    '<label>Review notes<textarea class="visual-review-notes" rows="2" maxlength="3000" placeholder="State the licence conditions and any use restrictions."></textarea></label>'+
    '<button class="button button-secondary review-visual" data-decision="approve" data-asset-id="'+esc(assetId)+'" type="button">Approve reuse with attribution</button>'+
    '<button class="button button-secondary review-visual" data-decision="reject" data-asset-id="'+esc(assetId)+'" type="button">Reject reuse</button></details>';
}

function canRightsReview(row) {
  const page = String(row.source_page_url || "");
  const licenceUrl = String(row.license_url || "");
  const reusable = ["public_domain","cc_by","cc_by_sa","licensed","permission_granted"].includes(row.licence_status);
  let commonsPublicDomain = false;
  try {
    const parsed = new URL(page);
    commonsPublicDomain = row.licence_status === "public_domain" &&
      parsed.protocol === "https:" &&
      parsed.hostname === "commons.wikimedia.org" &&
      parsed.pathname.startsWith("/wiki/File:");
  } catch {}
  return reusable && page.startsWith("https://") &&
    (Boolean(licenceUrl) || row.licence_status === "permission_granted" || commonsPublicDomain) &&
    Boolean(String(row.attribution_requirements || "").trim());
}

function renderSavedVisualAssets(rows) {
  if (!rows.length) {
    $("saved-visual-assets").innerHTML = '<div class="empty-state compact">No saved media candidates yet.</div>';
    return;
  }
  $("saved-visual-assets").innerHTML = rows.map(row => {
    const page = /^https?:\/\//i.test(row.source_page_url || "") ? row.source_page_url : "#";
    const file = /^https?:\/\//i.test(row.source_url || "") ? row.source_url : "#";
    const isStill = ["bitmap","drawing","image"].includes((row.media_type || "").toLowerCase());
    const preview = isStill && file.startsWith("https://upload.wikimedia.org/")
      ? '<img loading="lazy" src="'+esc(file)+'" alt="'+esc(row.description || "Media candidate")+'">'
      : '<div class="media-type-label">'+esc(row.media_type || "media")+'</div>';
    return '<article class="media-candidate">'+preview+
      '<div class="media-candidate-body">'+
      '<a href="'+esc(page)+'" target="_blank" rel="noopener noreferrer">'+esc(row.story_headline || row.description || "Visual candidate")+'</a>'+
      '<p>'+esc(row.creator || "Creator not supplied")+' · '+esc(row.media_type || "media")+
      (row.uploaded_at ? ' · file uploaded '+esc(dateLabel(row.uploaded_at)) : '')+'</p>'+
      '<div class="media-meta">'+esc(row.licence_status || "licence unknown")+
      ' · '+(row.reuse_approved ? "RIGHTS CLEARED" : "NOT CLEARED")+
      (row.illustrative_only ? " · ILLUSTRATIVE" : " · event authenticity unconfirmed")+'</div>'+
      '<p>'+esc(row.relevance || "")+'</p>'+
      '<p><a href="'+esc(file)+'" target="_blank" rel="noopener noreferrer">Original media file</a> · <a href="'+esc(row.license_url || page)+'" target="_blank" rel="noopener noreferrer">Licence details</a></p>'+
      (row.reuse_approved ? '<span class="status-pill status-good">Rights reviewed</span>' :
        (canRightsReview(row) ? visualRightsReviewForm(row.id) :
          '<small class="muted">Insufficient licence or attribution metadata for clearance.</small>'))+
      '</div></article>';
  }).join("");
}

function renderResearchPipeline(rows) {
  if (!rows.length) {
    $("research-pipeline").innerHTML = '<div class="empty-state">No upcoming programme occurrences are scheduled.</div>';
    return;
  }
  const labels = {
    not_started:"Not started",
    research_scheduled:"Research scheduled",
    discovering_stories:"Discovering stories",
    gathering_evidence:"Gathering evidence",
    verification_in_progress:"Verification in progress",
    visual_research_in_progress:"Visual research in progress",
    script_preparation:"Script preparation",
    ready_for_editorial_review:"Ready for editorial review",
    monitoring_breaking_developments:"Monitoring during broadcast",
    approved:"Approved",
    broadcast_ready:"Broadcast ready",
    completed:"Completed",
    awaiting_archive_confirmation:"Broadcast ended · archive confirmation required"
  };
  $("research-pipeline").innerHTML = rows.map(row => {
    const when = dateLabel(row.start_at)+" · "+timeLabel(row.start_at);
    const status = labels[row.research_status] || row.research_status;
    const due = row.next_due_at ? "Next checkpoint "+dateLabel(row.next_due_at)+" · "+timeLabel(row.next_due_at) : "No pending checkpoint";
    return '<article class="pipeline-item">'+
      '<div class="pipeline-main"><strong>'+esc(row.programme)+'</strong><span>'+esc(when)+'</span>'+
      '<small>'+esc(status)+'</small></div>'+
      (row.breaking_news_override ? '<span class="status-pill status-warn">BREAKING PRIORITY</span><strong>'+esc(row.breaking_news_headline || "Breaking news")+'</strong>' : '')+
      '<details class="breaking-override-form"><summary>Override weekly theme with breaking news</summary>'+
      '<label>Breaking headline<input class="breaking-headline" type="text" maxlength="1000" placeholder="What has happened?"></label>'+
      '<label>Why this takes priority<textarea class="breaking-reason" rows="2" maxlength="4000" placeholder="Explain public-interest urgency and current evidence."></textarea></label>'+
      '<label>Editor name<input class="breaking-editor" type="text" maxlength="180" placeholder="Editor name"></label>'+
      '<button class="button button-secondary activate-breaking" type="button" data-occurrence-id="'+esc(row.occurrence_id)+'">Assign all 12 desks</button></details>'+
      '<div class="pipeline-meta"><span>'+Number(row.assignments_ready)+'/'+Number(row.assignments_total)+' desk assignments ready</span>'+
      '<span>'+Number(row.findings)+' findings · '+Number(row.briefs)+' briefs</span>'+
      '<span>'+esc(due)+'</span></div>'+
      (row.archive_ready ?
        '<div class="archive-confirm-form"><label>Archived by<input class="archive-editor-name" type="text" maxlength="180" placeholder="Editor name"></label>'+
        '<label>Archive notes<textarea class="archive-editor-notes" rows="2" maxlength="4000" placeholder="Broadcast outcome, corrections or archive notes"></textarea></label>'+
        '<button class="button button-primary archive-programme" type="button" data-occurrence-id="'+esc(row.occurrence_id)+'">Confirm archive snapshot</button></div>' :
        '<span class="status-pill status-neutral">'+(row.programme_status === "completed" ? "Archived" : "Not approved")+'</span>')+'</article>';
  }).join("");
}
function renderStoryDossiers(rows) {
  if (!rows.length) {
    $("story-list").innerHTML = '<div class="empty-state">No structured dossiers have been created yet. Promote a retrieved source article to create one.</div>';
    return;
  }
  $("story-list").innerHTML = rows.map(row =>
    '<article class="article-item"><strong>'+esc(row.headline)+'</strong>'+
    '<div class="article-meta">'+esc(row.category)+' · '+esc((row.verification_status || "unverified").replaceAll("_"," "))+
    ' · '+Number(row.evidence_count)+' evidence records · '+(row.requires_editorial_review ? "editorial review required" : "review not required")+'</div>'+
    '<button class="button button-secondary open-dossier" type="button" data-story-id="'+esc(row.id)+'">Inspect dossier and evidence</button></article>'
  ).join("");
}
function renderSelectedDossier(dossier) {
  const story = dossier.story;
  const evidence = (dossier.evidence || []).map(item => {
    const url = /^https?:\/\//i.test(item.source_url || "") ? item.source_url : "#";
    const metadata = [
      item.publisher || "Unknown publisher",
      item.author ? "By "+item.author : "",
      item.source_authority || "",
      item.published_at ? "Published "+dateLabel(item.published_at) : "Publication date not supplied",
      item.updated_at ? "Updated "+dateLabel(item.updated_at) : "",
      item.retrieved_at ? "Retrieved "+dateLabel(item.retrieved_at)+" "+timeLabel(item.retrieved_at)+" WAT" : "",
      item.feed_summary_only ? "Feed summary only" : (item.extraction_method || "retrieved article text")
    ].filter(Boolean).map(esc).join(" · ");
    return '<article class="evidence-item"><strong>'+esc(item.claim_text)+'</strong>'+
      '<p>'+esc(item.evidence_excerpt)+'</p>'+
      '<div class="article-meta">'+metadata+'</div>'+
      '<div class="article-meta">'+esc(item.evidence_role)+' · independent group '+esc(item.independent_source_key || "not recorded")+'</div>'+
      '<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">Open original source ↗</a></article>';
  }).join("");
  const corrections = (dossier.correction_history || []).map(item =>
    '<div class="article-meta">Correction: '+esc(item.previous_headline)+' → '+esc(item.revised_headline)+' · '+esc(item.reason)+' · '+esc(item.created_at)+'</div>'
  ).join("");
  const decisions = (dossier.editorial_decisions || []).map(item =>
    '<div class="article-meta">'+esc(item.decision.toUpperCase())+' by '+esc(item.editor_name)+' · '+esc(item.reason)+' · '+esc(item.created_at)+'</div>'
  ).join("");
  const verificationOptions = [
    ["unverified","Unverified"],
    ["developing","Developing"],
    ["corroborated","Corroborated — requires two independent full articles"],
    ["confirmed_by_primary_evidence","Confirmed by primary evidence"],
    ["disputed","Disputed"]
  ].map(([value,label]) => '<option value="'+value+'" '+(story.verification_status===value?"selected":"")+'>'+label+'</option>').join("");
  const approvalEligible = ["corroborated","confirmed_by_primary_evidence"].includes(story.verification_status);
  $("selected-dossier").innerHTML =
    '<div class="selected-dossier-card" data-story-id="'+esc(story.id)+'"><div class="eyebrow">DOSSIER DETAIL</div>'+
    '<h3>'+esc(story.headline)+'</h3><p>'+esc(story.summary)+'</p>'+
    '<div class="article-meta">'+esc(story.category)+' · '+esc(story.verification_status.replaceAll("_"," "))+' · '+esc(story.editorial_status.replaceAll("_"," "))+'</div>'+
    '<div class="article-meta">Recommended programme: '+esc(story.recommended_programme || "Not assigned")+' · presenter: '+esc(story.recommended_presenter || "Not assigned")+' · duration: '+(story.recommended_duration_minutes ? Number(story.recommended_duration_minutes)+" min" : "not set")+' · event date: '+esc(story.event_at ? dateLabel(story.event_at) : "not known")+'</div>'+
    '<h4>Evidence and original sources</h4>'+(evidence || '<div class="empty-state">No evidence records attached.</div>')+
    '<h4>Update verification status</h4>'+
    '<label>Verification status<select class="story-verification-select">'+verificationOptions+'</select></label>'+
    '<button class="button button-secondary update-story-verification" type="button">Save verification status</button>'+
    '<div class="article-meta">Corroboration requires at least two independent full-article source groups. Primary confirmation requires full-article evidence from a registered primary source. Feed summaries and syndicated copies do not count.</div>'+
    '<h4>Correction history</h4>'+(corrections || '<div class="article-meta">No corrections recorded.</div>')+
    '<details class="correction-editor"><summary>Record a correction (preserves the previous version)</summary>'+
      '<label>Revised headline<input class="correction-headline" type="text" maxlength="1000" value="'+esc(story.headline)+'"></label>'+
      '<label>Revised summary<textarea class="correction-summary" rows="3">'+esc(story.summary || "")+'</textarea></label>'+
      '<label>Reason for correction<textarea class="correction-reason" rows="2" maxlength="4000" placeholder="Explain what was wrong and what changed."></textarea></label>'+
      '<label>Editor name<input class="correction-editor-name" type="text" maxlength="180" placeholder="Editor name"></label>'+
      '<button class="button button-secondary record-story-correction" type="button">Save correction history</button>'+
    '</details>'+
    '<h4>Editorial decision history</h4>'+(decisions || '<div class="article-meta">No editorial decision recorded.</div>')+
    '<h4>Record editorial decision</h4>'+
    '<label>Editor name<input class="editor-decision-name" type="text" maxlength="180" autocomplete="name" placeholder="Editor name"></label>'+
    '<label>Reason<textarea class="editor-decision-reason" rows="3" maxlength="4000" placeholder="Explain the editorial decision and any caveats."></textarea></label>'+
    '<div class="decision-actions">'+
      '<button class="button button-primary record-editorial-decision" data-decision="approve" type="button" '+(approvalEligible ? "" : "disabled")+' title="'+(approvalEligible ? "Approve this verified dossier" : "Verify the story with independent or primary-source evidence before approval")+'">Approve for editorial use</button>'+
      '<button class="button button-secondary record-editorial-decision" data-decision="hold" type="button">Place on hold</button>'+
      '<button class="button button-secondary record-editorial-decision" data-decision="reject" type="button">Reject</button>'+
    '</div></div>';
}
function renderBriefs(rows) {
  if (!rows.length) {
    $("research-briefs").innerHTML = '<div class="empty-state">No generated briefs yet. Evidence-cited drafts appear after the local model processes source-linked findings.</div>';
    return;
  }
  $("research-briefs").innerHTML = rows.map(row => {
    const points = (row.key_points || []).slice(0,5).map(point =>
      '<li>'+esc(point.text)+' <span class="article-meta">[sources: '+esc((point.source_ids || []).join(", "))+']</span></li>'
    ).join("");
    const sources = (row.sources || []).map(source => {
    const url = /^https?:\/\//i.test(source.url || "") ? source.url : "#";
      return '<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">'+
        esc(source.title)+' · '+esc(source.publisher)+'</a>';
    }).join(" · ");
    const questions = (row.open_questions || []).slice(0,4).map(esc).join(" · ");
    const conflicts = (row.conflicts || []).slice(0,3).map(item => esc(item.issue)).join(" · ");
    return '<article class="article-item">'+
      '<div class="article-meta">'+esc(row.desk)+' · '+esc(row.status.replaceAll("_"," "))+' · '+esc(row.model_name || "Local model")+'</div>'+
      '<p>'+esc(row.summary || row.error || "No summary returned for this desk.")+'</p>'+
      (points ? '<ul>'+points+'</ul>' : '')+
      (questions ? '<div class="article-meta">Open questions: '+questions+'</div>' : '')+
      (conflicts ? '<div class="article-meta">Reported conflicts: '+conflicts+'</div>' : '')+
      '<div class="article-meta">Evidence sources: '+(sources || "No source records found")+' · editorial review required</div></article>';
  }).join("");
}
function renderSources(data) {
  $("source-health-summary").textContent = data.success+" successful · "+data.no_items+" no items · "+data.failed+" failed · "+data.blocked+" blocked · "+data.outdated+" outdated · "+data.due+" due · "+data.not_checked+" not checked";
  $("source-health").innerHTML = data.sources.slice(0,9).map(row =>
    '<div class="source-row"><span class="source-name">'+esc(row.name)+'</span><span class="source-status"><i class="source-dot '+
    (row.status === "success" ? "success" : row.status === "no_items" ? "" : row.status === "failed" ? "failed" : row.status === "blocked" ? "blocked" : "")+
    '"></i>'+esc((row.status || "not_checked").replaceAll("_"," "))+'</span>'+
    '<span class="source-time">'+esc(row.freshness || "not_checked")+' · '+(row.last_success_at ? "Last success "+dateLabel(row.last_success_at)+" "+timeLabel(row.last_success_at)+" WAT" : "No successful retrieval yet")+
    ' · every '+Number(row.crawl_interval_minutes || 60)+' min</span>'+
    (row.error ? '<small class="source-error">'+esc(row.error)+'</small>' : '')+'</div>'
  ).join("");
}
function renderObservations(rows) {
  if (!rows.length) {
    $("data-observations").innerHTML = '<div class="empty-state compact">No structured observations yet. Recorded figures will show their source time, freshness and editorial verification status here.</div>';
    return;
  }
  const normalizeValue = value => {
    const raw = String(value ?? "").replace(/,/g,"").replace(/[₦$]/g,"").replace(/\s/g,"").replace(/%$/,"");
    const number = Number(raw);
    return Number.isFinite(number) ? number : null;
  };
  $("data-observations").innerHTML = rows.map(row => {
    const freshness = row.freshness || {};
    const label = row.freshness_classification || freshness.classification || "timestamp_unknown";
    const warning = ["stale","delayed","timestamp_unknown","future_timestamp_review"].includes(label);
    const source = /^https?:\/\//i.test(row.source_url || "") ? row.source_url : "#";
    const value = normalizeValue(row.value);
    const corroborators = row.is_primary_source ? [] : rows.filter(candidate =>
      candidate.id !== row.id &&
      candidate.source_id !== row.source_id &&
      candidate.publisher_host !== row.publisher_host &&
      candidate.metric_name === row.metric_name &&
      String(candidate.unit || "").trim().toLowerCase() === String(row.unit || "").trim().toLowerCase() &&
      String(candidate.reference_period || "").trim().toLowerCase() === String(row.reference_period || "").trim().toLowerCase() &&
      value !== null && normalizeValue(candidate.value) === value &&
      candidate.source_url_matches_registered_source
    );
    const sourceReady = row.source_url_matches_registered_source && value !== null &&
      Boolean(String(row.unit || "").trim()) && Boolean(String(row.reference_period || "").trim());
    const canVerify = sourceReady && (row.is_primary_source || corroborators.length > 0);
    const decisionLabel = row.review_status === "verified" ? "VERIFIED BY EDITOR" :
      row.review_status === "review_recorded_not_verified" ? "REVIEW RECORDED · NOT VERIFIED" :
      "AWAITING EDITORIAL VERIFICATION";
    const corroboratorSelect = row.is_primary_source ? '' :
      '<label>Matching independent observation<select class="observation-corroborator" data-observation-id="'+esc(row.id)+'"><option value="">Select another publisher report</option>'+
      corroborators.map(candidate=>'<option value="'+esc(candidate.id)+'">'+esc(candidate.source)+' — '+esc(candidate.value)+' '+esc(candidate.unit||"")+' · '+esc(candidate.reference_period||"")+'</option>').join("")+
      '</select></label><label><input class="observation-check-corroborator" data-observation-id="'+esc(row.id)+'" type="checkbox"> I checked the second publisher page and confirmed the same value, unit and reference period.</label>';
    return '<article class="article-item observation-card" data-observation-id="'+esc(row.id)+'" data-primary-source="'+(row.is_primary_source ? "true" : "false")+'">'+
      '<div class="article-meta">'+esc(row.source)+' · '+esc(label.replaceAll("_"," "))+' · '+(row.is_primary_source ? "registered primary source" : "secondary source")+'</div>'+
      '<strong>'+esc(row.metric_name)+': '+esc(row.value)+' '+esc(row.unit || "")+'</strong>'+
      (row.reference_period ? '<div class="article-meta">Reference period: '+esc(row.reference_period)+'</div>' : '')+
      '<div class="article-meta">Published: '+esc(row.publication_timestamp ? dateLabel(row.publication_timestamp)+" "+timeLabel(row.publication_timestamp)+" WAT" : "not supplied")+
      ' · Retrieved: '+esc(dateLabel(row.retrieval_timestamp)+" "+timeLabel(row.retrieval_timestamp)+" WAT")+
      (row.verification_timestamp ? ' · Verified: '+esc(dateLabel(row.verification_timestamp)+" "+timeLabel(row.verification_timestamp)+" WAT") : '')+
      '</div>'+
      '<div class="article-meta">'+(warning ? 'Freshness warning · ' : '')+
      'Age: '+(freshness.age_minutes === null || freshness.age_minutes === undefined ? "unknown" : Number(freshness.age_minutes)+" minutes")+
      ' · freshness window '+Number(row.freshness_window_minutes)+' minutes · reported delay '+Number(row.reported_delay_minutes)+' minutes</div>'+
      '<div class="article-meta"><strong>'+decisionLabel+'</strong>'+
      (row.latest_reviewer ? ' · latest reviewer '+esc(row.latest_reviewer) : '')+
      (row.latest_review_timestamp ? ' · '+esc(dateLabel(row.latest_review_timestamp)+" "+timeLabel(row.latest_review_timestamp)+" WAT") : '')+
      ' · '+Number(row.review_history_count||0)+' review(s)</div>'+
      (row.latest_review_note ? '<div class="article-meta">Latest review note: '+esc(row.latest_review_note)+'</div>' : '')+
      '<a href="'+esc(source)+'" target="_blank" rel="noopener noreferrer">Open original data source</a>'+
      '<details class="observation-review"><summary>Review and verify this observation</summary>'+
      '<label>Reviewing editor<input class="observation-reviewer" data-observation-id="'+esc(row.id)+'" type="text" maxlength="180" placeholder="Editor name"></label>'+
      '<label><input class="observation-check-source" data-observation-id="'+esc(row.id)+'" type="checkbox"> I opened the registered source page and checked the reported value.</label>'+
      '<label><input class="observation-check-metric" data-observation-id="'+esc(row.id)+'" type="checkbox"> I checked the metric label and definition.</label>'+
      '<label><input class="observation-check-unit" data-observation-id="'+esc(row.id)+'" type="checkbox"> I checked the unit and scale.</label>'+
      '<label><input class="observation-check-period" data-observation-id="'+esc(row.id)+'" type="checkbox"> I checked the reference period.</label>'+
      corroboratorSelect+
      '<label>Review note<textarea class="observation-review-note" data-observation-id="'+esc(row.id)+'" rows="2" maxlength="3000" placeholder="Record the pages and values compared, any caveats or why the figure was rejected."></textarea></label>'+
      '<button class="button button-secondary review-observation" data-observation-id="'+esc(row.id)+'" data-decision="verify" type="button" '+(canVerify ? "" : "disabled")+' title="'+(canVerify ? "Record a verified observation" : "Registered source, numeric value, unit, period and independent corroboration are required")+'">Verify observation</button>'+
      '<button class="button button-secondary review-observation" data-observation-id="'+esc(row.id)+'" data-decision="reject" type="button">Reject observation</button></details>'+
      '<details class="observation-history"><summary>View audit history</summary><button class="button button-secondary load-observation-history" type="button" data-observation-id="'+esc(row.id)+'">Load review history</button><div class="observation-history-output"></div></details>'+
      '</article>';
  }).join("");
}


document.addEventListener("click", async (event) => {
  const reviewButton = event.target.closest(".review-observation");
  if (reviewButton) {
    const card = reviewButton.closest(".observation-card");
    const observationId = reviewButton.dataset.observationId;
    const reviewerName = card?.querySelector(".observation-reviewer")?.value.trim() || "";
    const reviewNote = card?.querySelector(".observation-review-note")?.value.trim() || "";
    const decision = reviewButton.dataset.decision;
    const corroboratingId = card?.querySelector(".observation-corroborator")?.value || "";
    const payload = {
      decision,
      reviewer_name:reviewerName,
      source_page_checked:Boolean(card?.querySelector(".observation-check-source")?.checked),
      metric_label_checked:Boolean(card?.querySelector(".observation-check-metric")?.checked),
      unit_checked:Boolean(card?.querySelector(".observation-check-unit")?.checked),
      reference_period_checked:Boolean(card?.querySelector(".observation-check-period")?.checked),
      corroborating_source_checked:Boolean(card?.querySelector(".observation-check-corroborator")?.checked),
      corroborating_observation_id:corroboratingId || null,
      review_note:reviewNote
    };
    if (reviewerName.length < 2 || reviewNote.length < 8) {
      showToast("Enter the editor's name and a meaningful review note.");
      return;
    }
    if (decision === "verify" && [
      payload.source_page_checked,payload.metric_label_checked,
      payload.unit_checked,payload.reference_period_checked
    ].some(value=>!value)) {
      showToast("Complete all four source/value checks before verifying.");
      return;
    }
    const isPrimarySource = card?.dataset.primarySource === "true";
    if (decision === "verify" && !isPrimarySource &&
        (!corroboratingId || !payload.corroborating_source_checked)) {
      showToast("Select and check the independent publisher observation before verifying.");
      return;
    }
    reviewButton.disabled = true;
    try {
      const result = await api("/api/observations/"+encodeURIComponent(observationId)+"/review",{
        method:"POST",body:JSON.stringify(payload)
      });
      showToast(result.verified ? "Observation verified and audit recorded." : "Rejection recorded; dependent verifications may have been revoked.");
      await refresh();
    } catch (error) {
      reviewButton.disabled = false;
      showToast("Observation review was not saved: "+error.message);
    }
    return;
  }

  const historyButton = event.target.closest(".load-observation-history");
  if (historyButton) {
    const card = historyButton.closest(".observation-card");
    const output = card?.querySelector(".observation-history-output");
    if (!output) return;
    historyButton.disabled = true;
    try {
      const rows = await api("/api/observations/"+encodeURIComponent(historyButton.dataset.observationId)+"/review-history");
      output.innerHTML = rows.length ? rows.map(row =>
        '<div class="article-meta">'+esc(row.decision.toUpperCase())+' · '+esc(row.reviewer_name)+' · '+esc(row.created_at)+'<br>'+esc(row.review_note)+'</div>'
      ).join("") : '<div class="article-meta">No review history recorded.</div>';
    } catch(error) {
      output.textContent = "Review history unavailable: "+error.message;
    } finally {
      historyButton.disabled = false;
    }
  }
});

function renderSourceRegistry(rows) {
  if (!rows.length) {
    $("source-registry").innerHTML = '<div class="empty-state">No sources are registered.</div>';
    return;
  }
  $("source-registry").innerHTML = rows.map(row =>
    '<details class="source-registry-item" data-source-id="'+esc(row.id)+'">'+
      '<summary><strong>'+esc(row.name)+'</strong><span>'+esc(row.authority_level)+' · '+(row.active ? "active" : "paused")+'</span></summary>'+
      '<div class="source-editor">'+
      '<div class="source-description">'+esc(row.description || "")+'</div>'+
      '<label>RSS / Atom feed URL<input class="source-feed-input" type="url" maxlength="1500" value="'+esc(row.feed_url || "")+'" placeholder="Autodiscovery if blank"></label>'+
      '<label>Crawl interval (minutes)<input class="source-interval-input" type="number" min="5" max="10080" value="'+Number(row.crawl_interval_minutes || 60)+'"></label>'+
      '<label class="source-active-label"><input class="source-active-input" type="checkbox" '+(row.active ? "checked" : "")+'> Source active</label>'+
      '<div class="source-last-check">Last check: '+(row.last_checked_at ? esc(row.last_checked_at) : "Not checked")+' · Last success: '+(row.last_success_at ? esc(row.last_success_at) : "None")+'</div>'+
      (row.last_error ? '<small class="source-error">'+esc(row.last_error)+'</small>' : '')+
      '<button class="button button-secondary save-source" type="button">Save source settings</button></div></details>'
  ).join("");
}


function renderStoryLinkCandidates(payload) {
  const rows = Array.isArray(payload.candidates) ? payload.candidates : [];
  if (!rows.length) {
    $("story-link-candidate-list").innerHTML =
      '<div class="empty-state">No candidates in this queue. A new potential match will appear here after source retrieval and matching.</div>';
    return;
  }
  $("story-link-candidate-list").innerHTML = rows.map(row => {
    const sourceUrl = /^https?:\/\//i.test(row.source_url || "") ? row.source_url : "#";
    const existing = (row.existing_reporting || []).map(item =>
      '<div class="candidate-existing-report"><strong>'+esc(item.title)+'</strong>'+
      '<div class="article-meta">'+esc(item.publisher)+' · '+esc(item.publisher_host || "publisher domain unknown")+
      ' · '+esc(item.evidence_role)+(item.feed_summary ? ' · FEED SUMMARY ONLY' : '')+
      (item.same_reporting_group ? ' · SAME REPORTING GROUP' : ' · separate reporting group')+'</div></div>'
    ).join("");
    const status = String(row.status || "pending_review").replaceAll("_"," ").toUpperCase();
    const acceptedRole = row.status === "accepted";
    const reviewForm = row.status === "pending_review" ?
      '<details class="story-candidate-review"><summary>Review and classify this report</summary>'+
      '<label>Reviewing editor<input class="candidate-reviewer" maxlength="180" placeholder="Editor name"></label>'+
      '<label>Evidence classification<select class="candidate-evidence-role">'+
      '<option value="supporting">Supporting report</option>'+
      '<option value="primary" '+(row.is_primary_source ? '' : 'disabled')+'>Primary confirmation (registered primary/regulator only)</option>'+
      '<option value="context">Context only</option>'+
      '<option value="contradictory">Contradictory evidence</option></select></label>'+
      '<label><input class="candidate-independence-check" type="checkbox"> I inspected the original report and confirm it is independently reported, not copied or syndicated.</label>'+
      '<label>Editorial review note<textarea class="candidate-review-note" rows="2" maxlength="3000" placeholder="Explain what event, claims, timing and source independence you checked."></textarea></label>'+
      '<div class="candidate-review-actions">'+
      '<button class="button button-primary review-story-candidate" data-decision="accept" data-candidate-id="'+esc(row.id)+'" type="button">Accept as evidence</button>'+
      '<button class="button button-secondary review-story-candidate" data-decision="reject" data-candidate-id="'+esc(row.id)+'" type="button">Reject match</button>'+
      '</div></details>' :
      '<div class="article-meta">Reviewed '+esc(row.reviewed_by || "unknown editor")+
      (row.reviewed_at ? ' · '+esc(dateLabel(row.reviewed_at)+" "+timeLabel(row.reviewed_at)+" WAT") : '')+
      (row.review_note ? ' · '+esc(row.review_note) : '')+'</div>';
    return '<article class="article-item story-candidate-card" data-candidate-id="'+esc(row.id)+'">'+
      '<div class="article-meta">'+esc(status)+' · '+Number(row.match_score).toFixed(1)+'% title similarity · candidate only</div>'+
      '<strong>'+esc(row.story_headline)+'</strong>'+
      '<div class="article-meta">Proposed report: '+esc(row.article_title)+'</div>'+
      '<div class="article-meta">'+esc(row.publisher)+' · '+esc(row.publisher_host || "publisher domain unknown")+
      ' · '+(row.is_primary_source ? 'registered primary source' : 'secondary source')+
      ' · '+(row.feed_summary_only ? 'FEED SUMMARY ONLY' : Number(row.full_text_word_count)+' full-text words')+'</div>'+
      '<div class="article-meta">Published: '+esc(row.published_at ? dateLabel(row.published_at)+" "+timeLabel(row.published_at)+" WAT" : "not supplied")+
      ' · Retrieved: '+esc(row.retrieved_at ? dateLabel(row.retrieved_at)+" "+timeLabel(row.retrieved_at)+" WAT" : "not supplied")+'</div>'+
      '<p>'+esc(row.match_reason || "Potentially related report; compare the actual event and claims manually.")+'</p>'+
      '<a href="'+esc(sourceUrl)+'" target="_blank" rel="noopener noreferrer">Open candidate publisher report ↗</a>'+
      '<h4>Evidence already attached to this story</h4>'+
      (existing || '<div class="article-meta">No accepted source evidence is attached yet.</div>')+
      (row.already_linked ? '<div class="article-meta">This article is already linked to this dossier.</div>' : '')+
      reviewForm+
      '</article>';
  }).join("");
}

async function refreshStoryLinkCandidates() {
  const status = $("story-candidate-status")?.value || "pending_review";
  $("story-link-candidate-list").innerHTML = '<div class="empty-state">Loading story-link review queue…</div>';
  try {
    const payload = await api("/api/story-link-candidates?status="+encodeURIComponent(status)+"&limit=100");
    renderStoryLinkCandidates(payload);
  } catch (error) {
    $("story-link-candidate-list").innerHTML =
      '<div class="empty-state">Story-link queue unavailable: '+esc(error.message)+'</div>';
  }
}

document.addEventListener("click", async (event) => {
  const button = event.target.closest(".review-story-candidate");
  if (!button) return;
  const card = button.closest(".story-candidate-card");
  const reviewer = card?.querySelector(".candidate-reviewer")?.value.trim() || "";
  const note = card?.querySelector(".candidate-review-note")?.value.trim() || "";
  const decision = button.dataset.decision;
  const role = card?.querySelector(".candidate-evidence-role")?.value || "supporting";
  const independenceConfirmed = Boolean(card?.querySelector(".candidate-independence-check")?.checked);
  if (reviewer.length < 2 || note.length < 10) {
    showToast("Enter the reviewing editor and a meaningful note.");
    return;
  }
  if (decision === "accept" && ["supporting","primary"].includes(role) && !independenceConfirmed) {
    showToast("Confirm that you checked the original report and publisher independence before accepting supporting evidence.");
    return;
  }
  button.disabled = true;
  try {
    const result = await api("/api/story-link-candidates/"+encodeURIComponent(button.dataset.candidateId)+"/review",{
      method:"POST",
      body:JSON.stringify({
        decision,
        reviewed_by:reviewer,
        review_note:note,
        evidence_role:role,
        publisher_independence_confirmed:independenceConfirmed
      })
    });
    showToast(decision === "accept"
      ? "Evidence linked. The story remains subject to separate editorial approval."
      : "Candidate rejected; its match will not count as corroboration.");
    await refresh();
  } catch (error) {
    button.disabled = false;
    showToast("Candidate review was not saved: "+error.message);
  }
});


async function refresh() {
  try {
    const results = await Promise.all([
      api("/api/dashboard"),api("/api/themes"),api("/api/desks"),api("/api/articles?limit=8"),
      api("/api/source-health"),api("/api/research-readiness"),api("/api/findings?limit=12"),api("/api/briefs?limit=8"),api("/api/programmes"),api("/api/research-pipeline?limit=16"),api("/api/stories"),api("/api/programme-catalog"),api("/api/sources"),
      api("/api/rundowns?limit=12"),api("/api/archives?limit=12"),api("/api/visual-assets"),api("/api/health"),api("/api/observations?limit=12"),api("/api/story-link-candidates?limit=100")
    ]);
    const data=results[0], themes=results[1], desks=results[2], articles=results[3], sources=results[4], readiness=results[5], findings=results[6], briefs=results[7], programmes=results[8], pipeline=results[9], stories=results[10], catalogue=results[11], registry=results[12], rundowns=results[13], archives=results[14], visualAssets=results[15], health=results[16], observations=results[17], storyCandidates=results[18];
    $("date-line").textContent = dateLabel(data.local_time)+" · "+data.timezone;
    $("today-theme").textContent = data.theme;
    $("stat-desks").textContent = data.counts.desks;
    $("stat-sources").textContent = data.counts.sources;
    $("stat-articles").textContent = data.counts.articles;
    $("stat-tasks").textContent = data.counts.queued_tasks;
    $("stat-findings").textContent = data.counts.research_findings;
    $("stat-briefs").textContent = data.counts.briefs_for_editorial_review;
    $("stat-model-briefs").textContent = data.counts.briefs_awaiting_ai_model;
    renderSchedule(data.today_schedule);
    renderWeeklyTimetable(programmes,catalogue);
    populateNewSlotOptions(catalogue);
    renderResearchPipeline(pipeline);
    renderRundowns(rundowns);
    renderArchives(archives);
    renderSavedVisualAssets(visualAssets);
    renderStoryDossiers(stories);
    const d = new Date(data.local_time);
    renderThemes(themes,(d.getDay()+6)%7);
    renderDesks(desks);
    renderArticles(articles);
    renderFindings(findings);
    renderBriefs(briefs);
    renderSources(sources);
    renderObservations(observations);
    renderSourceRegistry(registry);
    renderStoryLinkCandidates(storyCandidates);
    const autonomous = health.autonomous_worker || {};
    const worker = health.worker || {};
    if (autonomous.state === "healthy") {
      $("engine-state").textContent =
        "Cloud autonomous worker healthy · last run "+Number(autonomous.last_run_age_seconds)+"s ago · "+
        Number(autonomous.tasks_completed)+" tasks completed";
      $("readiness-pill").textContent = "Cloud worker active";
      $("readiness-pill").className = "status-pill status-good";
    } else if (autonomous.state === "running") {
      $("engine-state").textContent = "Cloud autonomous worker is processing persisted research tasks.";
      $("readiness-pill").textContent = "Cloud worker processing";
      $("readiness-pill").className = "status-pill status-good";
    } else if (autonomous.scheduled) {
      $("engine-state").textContent = "Cloud worker "+String(autonomous.state || "unknown").replaceAll("_"," ")+
        " · last run "+String(autonomous.last_run_status || "none");
      $("readiness-pill").textContent = "Cloud worker needs attention";
      $("readiness-pill").className = "status-pill status-warn";
    } else if (worker.state === "healthy") {
      $("engine-state").textContent = "Local background worker heartbeat active · "+Number(worker.heartbeat_age_seconds)+"s ago";
      $("readiness-pill").textContent = "Local worker healthy";
      $("readiness-pill").className = "status-pill status-good";
    } else {
      $("engine-state").textContent = "Cloud worker "+String(autonomous.state || "not configured").replaceAll("_"," ")+
        " · local scheduler "+String(worker.state || "unknown").replaceAll("_"," ");
      $("readiness-pill").textContent = "Worker status unavailable";
      $("readiness-pill").className = "status-pill status-warn";
    }
    $("llm-readiness").textContent = readiness.llm.detail;
    $("llm-pill").textContent = readiness.llm.status.replaceAll("_"," ");
  } catch (error) {
    $("engine-state").textContent = "Connection unavailable";
    $("readiness-pill").textContent = "API unavailable";
    $("readiness-pill").className = "status-pill status-warn";
    showToast("Could not load newsroom data: "+error.message);
  }
}
function updateClock() {
  $("local-clock").textContent = new Intl.DateTimeFormat("en-NG",{hour:"2-digit",minute:"2-digit",second:"2-digit",hour12:false,timeZone:"Africa/Lagos"}).format(new Date()) + " WAT";
}
$("ingest-button").addEventListener("click", async () => {
  const button = $("ingest-button");
  button.disabled = true;
  button.textContent = "◌ Retrieving sources…";
  try {
    const result = await api("/api/ingestion/run?limit_sources=6",{method:"POST"});
    showToast("Ingestion finished: "+result.sources_attempted+" sources checked, "+result.articles_saved+" new articles stored.");
    await refresh();
  } catch (error) {
    showToast("Ingestion failed: "+error.message);
  } finally {
    button.disabled = false;
    button.textContent = "↻ Run source ingestion";
  }
});


function renderVisualCandidates(rows) {
  if (!rows.length) {
    $("visual-results").innerHTML = '<div class="empty-state compact">No candidates were returned for this search.</div>';
    return;
  }
  $("visual-results").innerHTML = rows.map(row => {
    const thumb = String(row.thumbnail_url || "");
    const safeThumb = thumb.startsWith("https://upload.wikimedia.org/") ? thumb : "";
    const filePage = String(row.source_page_url || "");
    const safePage = filePage.startsWith("https://commons.wikimedia.org/wiki/") ? filePage : "#";
    return '<article class="media-candidate">'+
      (safeThumb ? '<img loading="lazy" src="'+esc(safeThumb)+'" alt="'+esc(row.title)+'">' : '')+
      '<div class="media-candidate-body"><a href="'+esc(safePage)+'" target="_blank" rel="noopener noreferrer">'+esc(row.title)+'</a>'+
      '<p>'+esc(row.creator || "Creator not supplied")+' · '+esc(row.media_type)+'</p>'+
      '<div class="media-meta">'+esc(row.licence_name || "Licence unknown")+' · '+(row.reuse_approved ? "RIGHTS CLEARED" : "NOT CLEARED")+(row.illustrative_only ? " · ILLUSTRATIVE" : "")+'</div>'+
      '<p><a href="'+esc(row.license_url || safePage)+'" target="_blank" rel="noopener noreferrer">Licence / file details ↗</a></p>'+
      (row.reuse_approved ? '<span class="status-pill status-good">Rights reviewed</span>' :
        (row.source_page_url && row.attribution_requirements && (row.license_url || row.licence_status === "permission_granted") && ["public_domain","cc_by","cc_by_sa","licensed","permission_granted"].includes(row.licence_status) ?
          visualRightsReviewForm(row.asset_id) :
          '<small class="muted">Insufficient licence or attribution metadata for clearance.</small>'))+
      '</div></article>';
  }).join("");
}


document.addEventListener("click", async (event) => {
  const button = event.target.closest(".review-visual");
  if (!button) return;
  const card = button.closest(".media-candidate");
  const reviewerName = card?.querySelector(".visual-reviewer")?.value.trim() || "";
  const notes = card?.querySelector(".visual-review-notes")?.value.trim() || "";
  const payload = {
    decision:button.dataset.decision,
    reviewer_name:reviewerName,
    source_page_checked:Boolean(card?.querySelector(".visual-check-source")?.checked),
    licence_checked:Boolean(card?.querySelector(".visual-check-licence")?.checked),
    attribution_checked:Boolean(card?.querySelector(".visual-check-attribution")?.checked),
    event_relevance_checked:Boolean(card?.querySelector(".visual-check-relevance")?.checked),
    event_date_checked_or_unavailable:Boolean(card?.querySelector(".visual-check-date")?.checked),
    notes
  };
  if (reviewerName.length < 2 || notes.length < 8) {
    showToast("Enter the editor's name and record the reason for this review.");
    return;
  }
  if (payload.decision === "approve" && [
    payload.source_page_checked,payload.licence_checked,payload.attribution_checked,
    payload.event_relevance_checked,payload.event_date_checked_or_unavailable
  ].some(value=>!value)) {
    showToast("Complete all five rights and relevance checks before approving reuse.");
    return;
  }
  button.disabled = true;
  try {
    const result = await api("/api/visual-assets/"+encodeURIComponent(button.dataset.assetId)+"/review",{
      method:"POST",body:JSON.stringify(payload)
    });
    showToast(result.message || "Visual review recorded.");
    await refresh();
  } catch (error) {
    button.disabled = false;
    showToast("Visual review was not saved: "+error.message);
  }
});

$("visual-search-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const query = $("visual-query").value.trim();
  const button = $("visual-search-button");
  if (query.length < 2) return;
  button.disabled = true;
  button.textContent = "Searching…";
  $("visual-results").innerHTML = '<div class="empty-state">Checking the media catalogue…</div>';
  try {
    const result = await api("/api/visual-research/search?query="+encodeURIComponent(query)+"&limit=8",{method:"POST"});
    renderVisualCandidates(result.candidates);
    showToast(result.candidate_count+" media candidates saved. None are cleared for broadcast.");
    renderSavedVisualAssets(await api("/api/visual-assets"));
  } catch (error) {
    $("visual-results").innerHTML = '<div class="empty-state">Visual research failed. '+esc(error.message)+'</div>';
    showToast("Visual research failed: "+error.message);
  } finally {
    button.disabled = false;
    button.textContent = "Search media";
  }
});




document.addEventListener("click", async (event) => {
  const themeButton = event.target.closest(".save-theme");
  const deskButton = event.target.closest(".save-desk");
  if (themeButton) {
    const card = themeButton.closest(".theme-card");
    const weekday = Number(card.dataset.weekday);
    const payload = {
      name:card.querySelector(".theme-name-input").value.trim(),
      description:card.querySelector(".theme-description-input").value.trim(),
      topics:card.querySelector(".theme-topics-input").value.split(",").map(x=>x.trim()).filter(Boolean)
    };
    if (payload.name.length < 2 || payload.topics.length > 80) {
      showToast("Enter a theme name and no more than 80 topics.");
      return;
    }
    themeButton.disabled = true;
    try {
      await api("/api/themes/"+weekday,{method:"PATCH",body:JSON.stringify(payload)});
      showToast("Weekly editorial theme saved.");
      await refresh();
    } catch(error) {
      showToast("Theme could not be saved: "+error.message);
    } finally {
      themeButton.disabled = false;
    }
    return;
  }
  if (deskButton) {
    const card = deskButton.closest(".desk-item");
    const slug = card.dataset.deskSlug;
    const payload = {
      remit:card.querySelector(".desk-remit-input").value.trim(),
      keywords:card.querySelector(".desk-keywords-input").value.split(",").map(x=>x.trim()).filter(Boolean),
      scope:card.querySelector(".desk-scope-input").value.split(",").map(x=>x.trim()).filter(Boolean),
      active:card.querySelector(".desk-active-input").checked
    };
    if (payload.remit.length < 5 || payload.keywords.length > 120 || payload.scope.length > 120) {
      showToast("Check the remit and keep each list to no more than 120 entries.");
      return;
    }
    deskButton.disabled = true;
    try {
      await api("/api/desks/"+encodeURIComponent(slug),{method:"PATCH",body:JSON.stringify(payload)});
      showToast("Research desk configuration saved.");
      await refresh();
    } catch(error) {
      showToast("Desk configuration could not be saved: "+error.message);
    } finally {
      deskButton.disabled = false;
    }
  }
});

document.addEventListener("click", async (event) => {
  if (event.target.id !== "add-slot-button") return;
  const button = event.target;
  const payload = {
    programme_id: $("new-slot-programme").value,
    weekday: Number($("new-slot-weekday").value),
    start_time: $("new-slot-start").value,
    duration_minutes: Number($("new-slot-duration").value),
    presenter: $("new-slot-presenter").value.trim() || null
  };
  if (!payload.programme_id || !Number.isInteger(payload.weekday) ||
      !payload.start_time || !Number.isInteger(payload.duration_minutes) ||
      payload.duration_minutes < 1 || payload.duration_minutes > 240) {
    showToast("Complete programme, day, start time and valid duration.");
    return;
  }
  button.disabled = true;
  try {
    await api("/api/slots", {method:"POST",body:JSON.stringify(payload)});
    showToast("New programme window added.");
    await refresh();
  } catch(error) {
    showToast("Slot could not be added: "+error.message);
  } finally {
    button.disabled = false;
  }
});
document.addEventListener("click", async (event) => {
  const button = event.target.closest(".save-slot");
  if (!button) return;
  const row = button.closest(".week-slot");
  if (!row) return;
  const slotId = row.dataset.slotId;
  const start = row.querySelector(".slot-start").value;
  const duration = Number(row.querySelector(".slot-duration").value);
  const presenter = row.querySelector(".slot-presenter").value.trim();
  const programmeId = row.querySelector(".slot-programme").value;
  const weekday = Number(row.querySelector(".slot-weekday").value);
  if (!programmeId || !Number.isInteger(weekday) || weekday < 0 || weekday > 6 ||
      !start || !Number.isInteger(duration) || duration < 1 || duration > 240) {
    showToast("Enter a valid start time and duration (1–240 minutes).");
    return;
  }
  button.disabled = true;
  try {
    await api("/api/slots/"+encodeURIComponent(slotId), {
      method: "PATCH",
      body: JSON.stringify({programme_id:programmeId,weekday,start_time:start,duration_minutes:duration,presenter:presenter || null})
    });
    showToast("Programme slot saved.");
    const [updatedRows,catalogue] = await Promise.all([
      api("/api/programmes"),api("/api/programme-catalog")
    ]);
    renderWeeklyTimetable(updatedRows,catalogue);
    await refresh();
  } catch (error) {
    showToast("Unable to save slot: "+error.message);
  } finally {
    button.disabled = false;
  }
});


document.addEventListener("click", async (event) => {
  const breakingButton = event.target.closest(".activate-breaking");
  if (!breakingButton) return;
  const card = breakingButton.closest(".pipeline-item");
  const headline = card?.querySelector(".breaking-headline")?.value.trim();
  const reason = card?.querySelector(".breaking-reason")?.value.trim();
  const editorName = card?.querySelector(".breaking-editor")?.value.trim();
  if (!headline || headline.length < 8 || !reason || reason.length < 8 || !editorName || editorName.length < 2) {
    showToast("Enter a breaking headline, reason and editor name.");
    return;
  }
  breakingButton.disabled = true;
  try {
    const result = await api("/api/occurrences/"+encodeURIComponent(breakingButton.dataset.occurrenceId)+"/breaking-news",{
      method:"POST",
      body:JSON.stringify({headline,reason,editor_name:editorName})
    });
    showToast("Breaking override activated. "+Number(result.high_priority_desks)+" specialist desks have high-priority assignments.");
    await refresh();
  } catch(error) {
    showToast("Breaking override was not activated: "+error.message);
    breakingButton.disabled = false;
  }
});


document.addEventListener("click", async (event) => {
  const archiveButton = event.target.closest(".archive-programme");
  const openArchiveButton = event.target.closest(".open-archive");
  const refreshRundownButton = event.target.closest(".regenerate-rundown");
  const scriptRundownButton = event.target.closest(".generate-rundown-scripts");

  if (archiveButton) {
    const card = archiveButton.closest(".pipeline-item");
    const occurrenceId = archiveButton.dataset.occurrenceId;
    const archivedBy = card?.querySelector(".archive-editor-name")?.value.trim();
    const notes = card?.querySelector(".archive-editor-notes")?.value.trim() || "";
    if (!archivedBy || archivedBy.length < 2) {
      showToast("Enter the editor name before archiving.");
      return;
    }
    archiveButton.disabled = true;
    try {
      const result = await api("/api/occurrences/"+encodeURIComponent(occurrenceId)+"/archive",{
        method:"POST",
        body:JSON.stringify({archived_by:archivedBy,notes})
      });
      showToast("Programme archive preserved with "+Number(result.snapshot_counts?.articles || 0)+" source articles.");
      await refresh();
    } catch(error) {
      showToast("Archive not recorded: "+error.message);
      archiveButton.disabled = false;
    }
    return;
  }

  if (openArchiveButton) {
    openArchiveButton.disabled = true;
    try {
      const archive = await api("/api/archives/"+encodeURIComponent(openArchiveButton.dataset.archiveId));
      renderSelectedArchive(archive);
    } catch(error) {
      showToast("Unable to open archive: "+error.message);
    } finally {
      openArchiveButton.disabled = false;
    }
    return;
  }

  if (refreshRundownButton) {
    refreshRundownButton.disabled = true;
    try {
      await api("/api/rundowns/"+encodeURIComponent(refreshRundownButton.dataset.occurrenceId)+"/generate",{method:"POST"});
      showToast("Timed rundown refreshed. Any remaining content shortage is preserved.");
      await refresh();
    } catch(error) {
      showToast("Rundown generation failed: "+error.message);
    } finally {
      refreshRundownButton.disabled = false;
    }
    return;
  }

  if (scriptRundownButton) {
    scriptRundownButton.disabled = true;
    try {
      const result = await api("/api/rundowns/"+encodeURIComponent(scriptRundownButton.dataset.occurrenceId)+"/generate-scripts",{method:"POST"});
      showToast("Local research narration returned status: "+String(result.status || "completed"));
      await refresh();
    } catch(error) {
      showToast("Narration not generated: "+error.message);
    } finally {
      scriptRundownButton.disabled = false;
    }
  }
});


document.addEventListener("click", async (event) => {
  const verifyButton = event.target.closest(".update-story-verification");
  const correctionButton = event.target.closest(".record-story-correction");
  const segmentButton = event.target.closest(".save-rundown-segment");
  const decisionButton = event.target.closest(".record-editorial-decision");
  const createButton = event.target.closest(".create-dossier");
  const openButton = event.target.closest(".open-dossier");

  if (verifyButton) {
    const container = verifyButton.closest(".selected-dossier-card");
    const storyId = container?.dataset.storyId;
    const status = container?.querySelector(".story-verification-select")?.value;
    verifyButton.disabled = true;
    try {
      await api("/api/stories/"+encodeURIComponent(storyId)+"/verify",{
        method:"POST",body:JSON.stringify({status})
      });
      showToast("Verification status updated after the evidence checks passed.");
      renderSelectedDossier(await api("/api/dossiers/"+encodeURIComponent(storyId)));
      await refresh();
    } catch(error) {
      showToast("Verification status was not changed: "+error.message);
      verifyButton.disabled = false;
    }
    return;
  }

  if (correctionButton) {
    const container = correctionButton.closest(".selected-dossier-card");
    const storyId = container?.dataset.storyId;
    const revisedHeadline = container?.querySelector(".correction-headline")?.value.trim();
    const revisedSummary = container?.querySelector(".correction-summary")?.value.trim();
    const reason = container?.querySelector(".correction-reason")?.value.trim();
    const correctedBy = container?.querySelector(".correction-editor-name")?.value.trim();
    if (!revisedHeadline || revisedHeadline.length < 8 || !reason || reason.length < 8 || !correctedBy || correctedBy.length < 2) {
      showToast("Enter a revised headline, correction reason and editor name.");
      return;
    }
    correctionButton.disabled = true;
    try {
      await api("/api/stories/"+encodeURIComponent(storyId)+"/corrections",{
        method:"POST",
        body:JSON.stringify({revised_headline:revisedHeadline,revised_summary:revisedSummary,reason,corrected_by:correctedBy})
      });
      showToast("Correction saved. The previous headline and summary remain in the correction history.");
      renderSelectedDossier(await api("/api/dossiers/"+encodeURIComponent(storyId)));
      await refresh();
    } catch(error) {
      showToast("Correction was not saved: "+error.message);
      correctionButton.disabled = false;
    }
    return;
  }

  if (segmentButton) {
    const container = segmentButton.closest(".rundown-segment-body");
    const segmentId = segmentButton.dataset.segmentId;
    const narration = container?.querySelector(".segment-narration")?.value || "";
    const transitionInstructions = container?.querySelector(".segment-transition")?.value || "";
    segmentButton.disabled = true;
    try {
      await api("/api/rundown-segments/"+encodeURIComponent(segmentId),{
        method:"PATCH",
        body:JSON.stringify({narration,transition_instructions:transitionInstructions})
      });
      showToast("Segment draft saved. It still requires editorial review.");
      await refresh();
    } catch(error) {
      showToast("Segment draft was not saved: "+error.message);
      segmentButton.disabled = false;
    }
    return;
  }

  if (decisionButton) {
    const container = decisionButton.closest(".selected-dossier-card");
    const storyId = container?.dataset.storyId;
    const editorName = container?.querySelector(".editor-decision-name")?.value.trim();
    const reason = container?.querySelector(".editor-decision-reason")?.value.trim();
    if (!editorName || editorName.length < 2 || !reason || reason.length < 8) {
      showToast("Enter the editor name and a reason of at least eight characters.");
      return;
    }
    decisionButton.disabled = true;
    try {
      await api("/api/stories/"+encodeURIComponent(storyId)+"/editorial-decision", {
        method:"POST",
        body:JSON.stringify({decision:decisionButton.dataset.decision,editor_name:editorName,reason})
      });
      showToast("Editorial decision recorded in the permanent dossier history.");
      renderSelectedDossier(await api("/api/dossiers/"+encodeURIComponent(storyId)));
    } catch (error) {
      showToast("Editorial decision was not recorded: "+error.message);
      decisionButton.disabled = false;
    }
    return;
  }
  if (createButton) {
    const articleId = createButton.dataset.articleId;
    createButton.disabled = true;
    try {
      const result = await api("/api/articles/"+encodeURIComponent(articleId)+"/dossier", {
        method:"POST", body:JSON.stringify({})
      });
      showToast(result.existing ? "Existing dossier opened in the list." : "Unverified story dossier created with source evidence.");
      await refresh();
      const dossier = await api("/api/dossiers/"+encodeURIComponent(result.id));
      renderSelectedDossier(dossier);
    } catch (error) {
      showToast("Dossier creation failed: "+error.message);
      createButton.disabled = false;
    }
    return;
  }
  if (openButton) {
    const storyId = openButton.dataset.storyId;
    openButton.disabled = true;
    try {
      renderSelectedDossier(await api("/api/dossiers/"+encodeURIComponent(storyId)));
    } catch (error) {
      showToast("Unable to open dossier: "+error.message);
    } finally {
      openButton.disabled = false;
    }
  }
});

updateClock();
setInterval(updateClock,1000);
refresh();
setInterval(refresh,60000);


$("story-candidate-status")?.addEventListener("change", refreshStoryLinkCandidates);
$("refresh-story-candidates")?.addEventListener("click", refreshStoryLinkCandidates);
