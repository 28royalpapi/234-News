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
    completed:"Completed"
  };
  $("research-pipeline").innerHTML = rows.map(row => {
    const when = dateLabel(row.start_at)+" · "+timeLabel(row.start_at);
    const status = labels[row.research_status] || row.research_status;
    const due = row.next_due_at ? "Next checkpoint "+dateLabel(row.next_due_at)+" · "+timeLabel(row.next_due_at) : "No pending checkpoint";
    return '<article class="pipeline-item">'+
      '<div class="pipeline-main"><strong>'+esc(row.programme)+'</strong><span>'+esc(when)+'</span>'+
      '<small>'+esc(status)+'</small></div>'+
      '<div class="pipeline-meta"><span>'+Number(row.assignments_ready)+'/'+Number(row.assignments_total)+' desk assignments ready</span>'+
      '<span>'+Number(row.findings)+' findings · '+Number(row.briefs)+' briefs</span>'+
      '<span>'+esc(due)+'</span></div>'+
      '<span class="status-pill status-neutral">Not approved</span></article>';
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
    return '<article class="evidence-item"><strong>'+esc(item.claim_text)+'</strong>'+
      '<p>'+esc(item.evidence_excerpt)+'</p>'+
      '<div class="article-meta">'+esc(item.evidence_role)+' · independent group '+esc(item.independent_source_key || "not recorded")+'</div>'+
      '<a href="'+esc(url)+'" target="_blank" rel="noopener noreferrer">Open original source ↗</a></article>';
  }).join("");
  const corrections = (dossier.correction_history || []).map(item =>
    '<div class="article-meta">Correction: '+esc(item.reason)+' · '+esc(item.created_at)+'</div>'
  ).join("");
  const decisions = (dossier.editorial_decisions || []).map(item =>
    '<div class="article-meta">'+esc(item.decision.toUpperCase())+' by '+esc(item.editor_name)+' · '+esc(item.reason)+' · '+esc(item.created_at)+'</div>'
  ).join("");
  const approvalEligible = ["corroborated","confirmed_by_primary_evidence"].includes(story.verification_status);
  $("selected-dossier").innerHTML =
    '<div class="selected-dossier-card" data-story-id="'+esc(story.id)+'"><div class="eyebrow">DOSSIER DETAIL</div>'+
    '<h3>'+esc(story.headline)+'</h3><p>'+esc(story.summary)+'</p>'+
    '<div class="article-meta">'+esc(story.category)+' · '+esc(story.verification_status.replaceAll("_"," "))+' · '+esc(story.editorial_status.replaceAll("_"," "))+'</div>'+
    '<h4>Evidence and original sources</h4>'+(evidence || '<div class="empty-state">No evidence records attached.</div>')+
    '<h4>Editorial decision history</h4>'+(decisions || '<div class="article-meta">No editorial decision recorded.</div>')+
    '<h4>Record editorial decision</h4>'+
    '<label>Editor name<input id="editor-decision-name" type="text" maxlength="180" autocomplete="name" placeholder="Editor name"></label>'+
    '<label>Reason<textarea id="editor-decision-reason" rows="3" maxlength="4000" placeholder="Explain the editorial decision and any caveats."></textarea></label>'+
    '<div class="decision-actions">'+
      '<button class="button button-primary record-editorial-decision" data-decision="approve" type="button" '+(approvalEligible ? "" : "disabled")+' title="'+(approvalEligible ? "Approve this verified dossier" : "Verify the story with independent or primary-source evidence before approval")+'">Approve for editorial use</button>'+
      '<button class="button button-secondary record-editorial-decision" data-decision="hold" type="button">Place on hold</button>'+
      '<button class="button button-secondary record-editorial-decision" data-decision="reject" type="button">Reject</button>'+
    '</div>'+
    '<h4>Correction history</h4>'+(corrections || '<div class="article-meta">No corrections recorded.</div>')+'</div>';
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
  $("source-health-summary").textContent = data.success+" successful · "+data.failed+" failed · "+data.not_checked+" not checked";
  $("source-health").innerHTML = data.sources.slice(0,9).map(row =>
    '<div class="source-row"><span class="source-name">'+esc(row.name)+'</span><span class="source-status"><i class="source-dot '+
    (row.status === "success" ? "success" : row.status === "no_items" ? "" : row.status === "failed" ? "failed" : "")+
    '"></i>'+esc((row.status || "not_checked").replaceAll("_"," "))+'</span>'+
    '<span class="source-time">'+(row.last_checked_at ? "Checked "+timeLabel(row.last_checked_at)+" WAT" : "Not checked yet")+'</span>'+
    (row.error ? '<small class="source-error">'+esc(row.error)+'</small>' : '')+'</div>'
  ).join("");
}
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

async function refresh() {
  try {
    const results = await Promise.all([
      api("/api/dashboard"),api("/api/themes"),api("/api/desks"),api("/api/articles?limit=8"),
      api("/api/source-health"),api("/api/research-readiness"),api("/api/findings?limit=12"),api("/api/briefs?limit=8"),api("/api/programmes"),api("/api/research-pipeline?limit=16"),api("/api/stories"),api("/api/programme-catalog"),api("/api/sources")
    ]);
    const data=results[0], themes=results[1], desks=results[2], articles=results[3], sources=results[4], readiness=results[5], findings=results[6], briefs=results[7], programmes=results[8], pipeline=results[9], stories=results[10], catalogue=results[11], registry=results[12];
    $("date-line").textContent = dateLabel(data.local_time)+" · "+data.timezone;
    $("today-theme").textContent = data.theme;
    $("stat-desks").textContent = data.counts.desks;
    $("stat-sources").textContent = data.counts.sources;
    $("stat-articles").textContent = data.counts.articles;
    $("stat-tasks").textContent = data.counts.queued_tasks;
    $("stat-findings").textContent = data.counts.research_findings;
    $("stat-briefs").textContent = data.counts.briefs_for_editorial_review;
    renderSchedule(data.today_schedule);
    renderWeeklyTimetable(programmes,catalogue);
    populateNewSlotOptions(catalogue);
    renderResearchPipeline(pipeline);
    renderStoryDossiers(stories);
    const d = new Date(data.local_time);
    renderThemes(themes,(d.getDay()+6)%7);
    renderDesks(desks);
    renderArticles(articles);
    renderFindings(findings);
    renderBriefs(briefs);
    renderSources(sources);
    renderSourceRegistry(registry);
    $("engine-state").textContent = "API and database reachable";
    $("readiness-pill").textContent = "Operational foundation";
    $("readiness-pill").className = "status-pill status-good";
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
          '<button class="button button-secondary approve-visual" type="button" data-asset-id="'+esc(row.asset_id)+'">I reviewed these rights — clear</button>' :
          '<small class="muted">Insufficient licence or attribution metadata for clearance.</small>'))+
      '</div></article>';
  }).join("");
}


document.addEventListener("click", async (event) => {
  const button = event.target.closest(".approve-visual");
  if (!button) return;
  const assetId = button.dataset.assetId;
  button.disabled = true;
  button.textContent = "Saving review…";
  try {
    const result = await api("/api/visual-assets/"+encodeURIComponent(assetId), {
      method: "PATCH",
      body: JSON.stringify({reuse_approved:true})
    });
    button.textContent = result.reuse_approved ? "Rights cleared" : "Not cleared";
    showToast("Rights review saved. Event authenticity still requires separate editorial confirmation.");
  } catch (error) {
    button.disabled = false;
    button.textContent = "I reviewed these rights — clear";
    showToast("Rights could not be cleared: "+error.message);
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
  const decisionButton = event.target.closest(".record-editorial-decision");
  const createButton = event.target.closest(".create-dossier");
  const openButton = event.target.closest(".open-dossier");
  if (decisionButton) {
    const container = decisionButton.closest(".selected-dossier-card");
    const storyId = container?.dataset.storyId;
    const editorName = container?.querySelector("#editor-decision-name")?.value.trim();
    const reason = container?.querySelector("#editor-decision-reason")?.value.trim();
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
