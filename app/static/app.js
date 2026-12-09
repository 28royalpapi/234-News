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
  const response = await fetch(path,{headers:{"Content-Type":"application/json",...(options.headers||{})},...options});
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
      api("/api/source-health"),api("/api/research-readiness")
    ]);
    const data=results[0], themes=results[1], desks=results[2], articles=results[3], sources=results[4], readiness=results[5];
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
updateClock();
setInterval(updateClock,1000);
refresh();
setInterval(refresh,60000);
