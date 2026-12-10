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
function renderThemes(rows,today) {
  $("theme-grid").innerHTML = rows.map(row =>
    '<div class="theme-card '+(row.weekday === today ? "today" : "")+'"><div class="theme-day">'+dayNames[row.weekday]+
    '</div><div class="theme-name">'+esc(row.name)+'</div></div>'
  ).join("");
}
function renderDesks(rows) {
  $("desk-count").textContent = rows.length+" desks";
  $("desk-list").innerHTML = rows.map(row =>
    '<div class="desk-item"><strong>'+esc(row.name)+'</strong><p>'+esc(row.remit)+'</p></div>'
  ).join("");
}
function renderAssignments(rows) {
  if (!rows.length) {
    $("assignment-list").innerHTML = '<div class="empty-state">No upcoming research assignments are queued yet.</div>';
    return;
  }
  $("assignment-list").innerHTML = rows.slice(0,30).map(row =>
    '<div class="article-item"><div class="panel-heading"><strong>'+esc(row.desk)+'</strong>'+
    '<span class="status-pill '+(row.status === "ready_for_review" ? "status-good" : "status-neutral")+'">'+
    esc(row.status.replaceAll("_"," "))+'</span></div>'+
    '<div class="article-meta">'+esc(row.programme)+' · due '+timeLabel(row.due_at)+' WAT · '+
    row.finding_count+' candidates</div>'+
    '<div class="search-line"><button class="button button-secondary" data-view-assignment="'+esc(row.id)+'">View candidates</button>'+
    '<button class="button button-primary" data-refresh-assignment="'+esc(row.id)+'">Refresh triage</button></div></div>'
  ).join("");
}
function renderAssignmentFindings(data) {
  if (!data.candidates.length) {
    $("assignment-findings").innerHTML = '<div class="empty-state compact">No keyword-matched articles yet. Run source ingestion, then refresh this assignment.</div>';
    return;
  }
  $("assignment-findings").innerHTML = data.candidates.map(row =>
    '<div class="article-item"><a href="'+esc(row.url)+'" target="_blank" rel="noopener noreferrer">'+esc(row.title)+'</a>'+
    '<div class="article-meta">'+esc(row.source_name)+' · '+esc(row.publisher || "publisher unknown")+
    ' · relevance '+row.relevance_score+'/100'+(row.feed_summary ? ' · feed summary only' : '')+
    '</div><div class="article-meta">Matched: '+esc((row.matched_terms || []).join(", "))+
    ' · '+esc(row.extraction_method)+' · candidate only</div></div>'
  ).join("");
}
function renderStories(rows) {
  if (!rows.length) {
    $("story-list").innerHTML = '<div class="empty-state">No story dossiers have been created. Retrieved articles remain source material until an editor creates a dossier.</div>';
    return;
  }
  $("story-list").innerHTML = rows.map(row =>
    '<div class="article-item"><button class="button button-secondary" data-view-story="'+esc(row.id)+'">'+
    esc(row.headline)+'</button><div class="article-meta">'+esc(row.category)+' · '+
    esc(row.verification_status.replaceAll("_"," "))+' · '+row.evidence_count+' evidence records</div>'+
    '<div class="article-meta">'+esc(row.editorial_status.replaceAll("_"," "))+'</div></div>'
  ).join("");
}
function renderDossier(data) {
  const story = data.story;
  const evidence = data.evidence.length ? data.evidence.map(row =>
    '<div class="article-item"><strong>'+esc(row.claim_text)+'</strong><p>'+esc(row.evidence_excerpt)+'</p>'+
    '<div class="article-meta"><a href="'+esc(row.source_url)+'" target="_blank" rel="noopener noreferrer">Open source ↗</a>'+
    ' · '+esc(row.evidence_role)+' · independent group '+esc(row.independent_source_key)+'</div></div>'
  ).join("") : '<div class="empty-state compact">No claim-level evidence attached yet.</div>';
  const corrections = data.correction_history.length ? data.correction_history.map(row =>
    '<div class="article-item"><strong>Correction: '+esc(row.revised_headline)+'</strong>'+
    '<p>'+esc(row.reason)+'</p><div class="article-meta">'+esc(row.created_at)+' · '+esc(row.corrected_by)+'</div></div>'
  ).join("") : '<div class="article-meta">No corrections recorded.</div>';
  $("story-dossier").innerHTML = '<div class="article-item"><strong>'+esc(story.headline)+'</strong>'+
    '<p>'+esc(story.summary || "No summary supplied.")+'</p><div class="article-meta">'+
    esc(story.category)+' · '+esc(story.verification_status.replaceAll("_"," "))+' · '+
    esc(story.editorial_status.replaceAll("_"," "))+'</div></div><div class="eyebrow">EVIDENCE RECORDS</div>'+
    evidence+'<div class="eyebrow">CORRECTION HISTORY</div>'+corrections;
}
async function loadAssignmentFindings(id) {
  const data = await api("/api/assignments/"+encodeURIComponent(id)+"/findings");
  renderAssignmentFindings(data);
}
async function loadStoryDossier(id) {
  const data = await api("/api/dossiers/"+encodeURIComponent(id));
  renderDossier(data);
}

function renderArticles(rows) {
  if (!rows.length) {
    $("recent-articles").innerHTML = '<div class="empty-state">No articles retrieved yet. Run source ingestion to begin collecting public material.</div>';
    return;
  }
  $("recent-articles").innerHTML = rows.map(row =>
    '<div class="article-item"><a href="'+esc(row.url)+'" target="_blank" rel="noopener noreferrer">'+esc(row.title)+'</a>'+
    '<div class="article-meta">'+esc(row.publisher || "Unknown publisher")+' · retrieved '+timeLabel(row.retrieved_at)+
    ' WAT'+(row.feed_summary ? ' · feed summary only' : '')+'</div></div>'
  ).join("");
}
function renderSources(data) {
  $("source-health-summary").textContent = data.success+" successful · "+data.failed+" failed";
  $("source-health").innerHTML = data.sources.slice(0,9).map(row =>
    '<div class="source-row"><span class="source-name">'+esc(row.name)+'</span><span class="source-status"><i class="source-dot '+
    (row.status === "success" || row.status === "no_items" ? "success" : row.status === "failed" ? "failed" : "")+
    '"></i>'+esc(row.status.replaceAll("_"," "))+'</span></div>'
  ).join("");
}
async function refresh() {
  try {
    const results = await Promise.all([
      api("/api/dashboard"),api("/api/themes"),api("/api/desks"),api("/api/articles?limit=8"),
      api("/api/source-health"),api("/api/research-readiness"),
      api("/api/assignments?limit=30"),api("/api/stories")
    ]);
    const data=results[0], themes=results[1], desks=results[2], articles=results[3],
      sources=results[4], readiness=results[5], assignments=results[6], stories=results[7];
    $("date-line").textContent = dateLabel(data.local_time)+" · "+data.timezone;
    $("today-theme").textContent = data.theme;
    $("stat-desks").textContent = data.counts.desks;
    $("stat-sources").textContent = data.counts.sources;
    $("stat-articles").textContent = data.counts.articles;
    $("stat-tasks").textContent = data.counts.queued_tasks;
    renderSchedule(data.today_schedule);
    const d = new Date(data.local_time);
    renderThemes(themes,(d.getDay()+6)%7);
    renderDesks(desks);
    renderArticles(articles);
    renderSources(sources);
    renderAssignments(assignments);
    renderStories(stories);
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
      '<div class="media-meta">'+esc(row.licence_name || "Licence unknown")+' · NOT CLEARED</div>'+
      '<p><a href="'+esc(row.license_url || safePage)+'" target="_blank" rel="noopener noreferrer">Licence / file details ↗</a></p></div></article>';
  }).join("");
}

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

$("assignment-list").addEventListener("click", async (event) => {
  const view = event.target.closest("[data-view-assignment]");
  const refreshButton = event.target.closest("[data-refresh-assignment]");
  try {
    if (view) {
      await loadAssignmentFindings(view.dataset.viewAssignment);
    } else if (refreshButton) {
      refreshButton.disabled = true;
      const result = await api("/api/assignments/"+encodeURIComponent(refreshButton.dataset.refreshAssignment)+"/refresh",{method:"POST"});
      showToast("Desk triage refreshed: "+result.candidates_added+" new candidate(s) from "+result.articles_considered+" articles.");
      await refresh();
      await loadAssignmentFindings(refreshButton.dataset.refreshAssignment);
    }
  } catch (error) {
    showToast("Research queue action failed: "+error.message);
  }
});
$("story-list").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-view-story]");
  if (!button) return;
  try {
    await loadStoryDossier(button.dataset.viewStory);
  } catch (error) {
    showToast("Could not load story dossier: "+error.message);
  }
});

updateClock();
setInterval(updateClock,1000);
refresh();
setInterval(refresh,60000);
