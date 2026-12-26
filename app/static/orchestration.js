const $ = (id) => document.getElementById(id);
const state = {
  agents: [],
  jobs: [],
  occurrences: [],
  reviewTargets: { stories: [], observations: [] },
  incidents: [],
  workflowId: null,
  workflow: null,
};

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  }[c]));
}

function badge(status) {
  const value = String(status || "unknown");
  const css = /completed|healthy|published|live|approved|resolved/i.test(value)
    ? "good"
    : /blocked|failed|unavailable|error|rejected|critical/i.test(value)
      ? "bad"
      : "warn";
  return '<span class="badge ' + css + '">' +
    esc(value.replaceAll("_", " ")) + "</span>";
}

async function api(path, options = {}) {
  const headers = {
    "Content-Type": "application/json",
    "X-Newsroom-Key": $("operator-key").value.trim(),
    ...(options.headers || {}),
  };
  const response = await fetch(path, { ...options, headers });
  if (!response.ok) {
    const body = await response.text();
    throw new Error(body || "Request failed (" + response.status + ")");
  }
  return response.status === 204 ? null : response.json();
}

function renderMetrics() {
  const working = state.agents.filter((agent) => agent.available).length;
  const queued = state.jobs.filter((job) =>
    ["queued", "retry", "running"].includes(job.status)
  ).length;
  const failed = state.jobs.filter((job) =>
    ["blocked", "failed"].includes(job.status)
  ).length;

  $("metrics").innerHTML = [
    ["Agents registered", state.agents.length],
    ["Agents working", working],
    ["Jobs queued/running", queued],
    ["Jobs blocked/failed", failed],
  ].map(([label, value]) =>
    '<div class="metric"><span>' + esc(label) + "</span><strong>" +
    esc(value) + "</strong></div>"
  ).join("");
}

function departmentGroup(department) {
  const value = String(department || "");
  if (/Newsroom leadership/i.test(value)) return "Newsroom leadership";
  if (/Social intelligence/i.test(value)) return "Social intelligence";
  if (/News gathering|Research|Verification|Data verification|Visual journalism/i.test(value)) {
    return "Editorial & intelligence";
  }
  if (/Programme production|Presenter studio|Broadcast operations/i.test(value)) {
    return "Broadcast & presenter studio";
  }
  if (/Guest Relations|Live interviews/i.test(value)) {
    return "Relations & interviews";
  }
  if (/Digital publishing|Social and video distribution|Social media/i.test(value)) {
    return "Distribution & publishing";
  }
  if (/Audience and analytics|Community/i.test(value)) {
    return "Audience & community";
  }
  if (/Commercial/i.test(value)) return "Commercial";
  if (/Engineering/i.test(value)) return "Engineering & reliability";
  return "Other specialist work";
}

function renderAgents() {
  const groups = new Map();
  state.agents.forEach((agent) => {
    const department = departmentGroup(agent.department);
    if (!groups.has(department)) groups.set(department, []);
    groups.get(department).push(agent);
  });
  const order = [
    "Newsroom leadership",
    "Editorial & intelligence",
    "Social intelligence",
    "Broadcast & presenter studio",
    "Distribution & publishing",
    "Relations & interviews",
    "Audience & community",
    "Commercial",
    "Engineering & reliability",
    "Other specialist work",
  ];
  $("agents").innerHTML = order.filter((name) => groups.has(name)).map((name) => {
    const members = groups.get(name);
    const cards = members.map((agent) =>
      '<article class="agent"><strong>' + esc(agent.display_name) + "</strong>" +
      "<small>" + esc(agent.department) + " · " +
      esc((agent.execution_mode || "").replaceAll("_", " ")) + "</small>" +
      "<small>" + esc(agent.responsibility) + "</small>" +
      "<small><b>Autonomy:</b> " + esc((agent.autonomy_scope || []).join(", ")) + "</small>" +
      "<small><b>Human gates:</b> " + esc((agent.mandatory_human_gates || []).join(", ")) + "</small>" +
      '<div class="agent-foot">' + badge(agent.enabled ? "enabled" : "disabled") +
      " " + badge(agent.available ? "working" : "standby") + "</div></article>"
    ).join("");
    return '<section class="department-group"><div class="department-head"><strong>' +
      esc(name) + '</strong><span>' + members.length + ' specialist agents</span></div>' +
      '<div class="department-agents">' + cards + "</div></section>";
  }).join("");
}

function renderOccurrences() {
  $("occurrence").innerHTML =
    '<option value="">Choose a programme occurrence</option>' +
    state.occurrences.map((occurrence) => {
      const date = new Date(occurrence.start_at).toLocaleString("en-NG", {
        weekday: "short", day: "2-digit", month: "short",
        hour: "2-digit", minute: "2-digit",
      });
      return '<option value="' + esc(occurrence.id) + '">' +
        esc(occurrence.programme + " · " + date + " WAT") + "</option>";
    }).join("");
}

function renderJobs() {
  $("jobs").innerHTML =
    "<table><thead><tr><th>Agent</th><th>Job</th><th>Target</th><th>Status</th><th>Attempt</th><th>Created</th><th>Action</th></tr></thead><tbody>" +
    state.jobs.map((job) =>
      "<tr><td>" + esc(job.agent_slug) + "</td><td><strong>" +
      esc(job.job_type) + "</strong></td><td>" +
      esc((job.target_type || "") + " " + (job.target_id || "")) +
      "</td><td>" + badge(job.status) +
      '<br><small class="error">' + esc(job.last_error || "") + "</small></td><td>" +
      esc(job.attempts) + " / " + esc(job.max_attempts) + "</td><td>" +
      esc(new Date(job.created_at).toLocaleString("en-NG")) + "</td><td>" +
      (["blocked", "failed"].includes(job.status)
        ? '<button data-retry="' + esc(job.id) + '">Retry</button>'
        : "—") + "</td></tr>"
    ).join("") + "</tbody></table>";
}

function renderWorkflow() {
  if (!state.workflow) {
    $("workflow-steps").innerHTML =
      '<div class="empty">Start a workflow to view its steps.</div>';
    return;
  }

  const workflow = state.workflow;
  $("workflow-result").innerHTML =
    "<strong>" + esc(workflow.workflow_slug) + "</strong><br>" +
    badge(workflow.status) + "<br><small>Run ID: " +
    esc(workflow.id) + "</small>";

  $("workflow-steps").innerHTML = (workflow.steps || []).map((step) =>
    '<div class="step"><div class="num">' + esc(step.sequence) + "</div><div>" +
    "<strong>" + esc(step.step_key.replaceAll("_", " ")) + " · " +
    esc(step.agent_slug) + "</strong><small>" +
    esc(step.blocker || "No blocker recorded.") + "</small></div><div>" +
    badge(step.status) + "</div></div>"
  ).join("");
}

function renderReviewTargets() {
  $("review-story").innerHTML =
    '<option value="">Select story</option>' +
    (state.reviewTargets.stories || []).map((story) =>
      '<option value="' + esc(story.id) + '">' +
      esc(story.headline + " · " + story.verification_status) + "</option>"
    ).join("");

  $("review-observation").innerHTML =
    '<option value="">Select observation</option>' +
    (state.reviewTargets.observations || []).map((observation) =>
      '<option value="' + esc(observation.id) + '">' +
      esc(observation.metric_name + " · " + observation.value + " " +
        (observation.unit || "") + " · " +
        (observation.reference_period || "period unknown")) + "</option>"
    ).join("");
}

function renderIncidents() {
  const items = state.incidents || [];
  $("incidents").innerHTML = items.length
    ? "<table><thead><tr><th>Service</th><th>Severity</th><th>Incident</th><th>Recovery action</th><th>Restarts</th><th>Observed</th><th>Action</th></tr></thead><tbody>" +
      items.map((incident) =>
        "<tr><td>" + esc(incident.service) + "</td><td>" +
        badge(incident.severity) + "</td><td><strong>" +
        esc(incident.incident_type) + "</strong><br>" +
        esc(incident.message) + "</td><td>" +
        esc(incident.recovery_action) + "</td><td>" +
        esc(incident.restart_count) + "</td><td>" +
        esc(new Date(incident.observed_at).toLocaleString("en-NG")) +
        "</td><td>" +
        (incident.status === "resolved" ? "—" :
          '<button data-resolve-incident="' + esc(incident.id) + '">Resolve</button>') +
        "</td></tr>"
      ).join("") + "</tbody></table>"
    : '<div class="empty">No open operations incidents.</div>';
}

async function refreshWorkflow() {
  if (!state.workflowId) return;
  try {
    state.workflow = await api(
      "/api/orchestration/workflows/" + encodeURIComponent(state.workflowId)
    );
    renderWorkflow();
  } catch (error) {
    $("workflow-steps").innerHTML =
      '<div class="empty error">' + esc(error.message) + "</div>";
  }
}

async function refreshAll() {
  $("refresh").disabled = true;
  try {
    const [agents, jobs, occurrences, reviewTargets, incidents] = await Promise.all([
      api("/api/orchestration/agents"),
      api("/api/orchestration/jobs?limit=100"),
      api("/api/commercial/occurrences?days=7"),
      api("/api/orchestration/review-targets"),
      api("/api/orchestration/operations/incidents?status=open"),
    ]);
    state.agents = agents;
    state.jobs = jobs;
    state.occurrences = occurrences;
    state.reviewTargets = reviewTargets;
    state.incidents = incidents;
    renderAgents();
    renderOccurrences();
    renderJobs();
    renderReviewTargets();
    renderIncidents();
    renderMetrics();
    await refreshSocialStatus();
    await refreshWorkflow();
  } catch (error) {
    $("agents").innerHTML =
      '<div class="empty error">' + esc(error.message) + "</div>";
  } finally {
    $("refresh").disabled = false;
  }
}


async function refreshSocialStatus() {
  try {
    const status = await api("/api/orchestration/social-intelligence/status");
    if (status.available) {
      $("social-status").innerHTML =
        "<strong>Agent Reach available</strong> " + badge("installed") +
        "<br><small>Read-only channels: " + esc((status.allowed_channels || []).join(", ")) +
        ". Publishing and private messages are disabled.</small>";
    } else {
      $("social-status").innerHTML =
        "<strong>Agent Reach not ready</strong> " + badge("not installed") +
        "<br><small>" + esc(status.error || "The CLI is not configured on the worker.") +
        "</small>";
    }
  } catch (error) {
    $("social-status").innerHTML =
      '<span class="error">' + esc(error.message) + "</span>";
  }
}

async function reloadJobs() {
  state.jobs = await api("/api/orchestration/jobs?limit=100");
  renderJobs();
  renderMetrics();
}

async function reloadReviewTargets() {
  const [targets, incidents] = await Promise.all([
    api("/api/orchestration/review-targets"),
    api("/api/orchestration/operations/incidents?status=open"),
  ]);
  state.reviewTargets = targets;
  state.incidents = incidents;
  renderReviewTargets();
  renderIncidents();
}


$("social-status-refresh").addEventListener("click", refreshSocialStatus);

$("social-scan").addEventListener("click", async () => {
  const query = $("social-query").value.trim();
  const requestedBy = $("social-requester").value.trim();
  const channels = Array.from($("social-channels").selectedOptions).map((option) => option.value);
  if (query.length < 3) {
    alert("Enter a topic or question of at least three characters.");
    return;
  }
  if (!requestedBy) {
    alert("Enter the editor or producer requesting this scan.");
    return;
  }
  if (!channels.length) {
    alert("Select at least one public research channel.");
    return;
  }
  $("social-scan").disabled = true;
  try {
    const result = await api("/api/orchestration/social-intelligence/scans", {
      method: "POST",
      body: JSON.stringify({ query, channels, requested_by: requestedBy }),
    });
    $("social-scan-result").textContent =
      "Scan queued as " + result.job_id + " · " + result.agent +
      " · " + result.editorial_status + ".";
    await reloadJobs();
  } catch (error) {
    $("social-scan-result").innerHTML =
      '<span class="error">' + esc(error.message) + "</span>";
  } finally {
    $("social-scan").disabled = false;
  }
});

$("workflow-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const occurrenceId = $("occurrence").value;
  const requestedBy = event.currentTarget.elements.requested_by.value.trim();
  if (!occurrenceId || !requestedBy) return;
  try {
    const result = await api(
      "/api/orchestration/workflows/occurrences/" + encodeURIComponent(occurrenceId),
      { method: "POST", body: JSON.stringify({ requested_by: requestedBy }) }
    );
    state.workflowId = result.workflow_run_id;
    await refreshAll();
  } catch (error) {
    alert(error.message);
  }
});

$("queue-story-review").addEventListener("click", async () => {
  const storyId = $("review-story").value;
  if (!storyId) {
    alert("Choose a story first.");
    return;
  }
  const requestedBy = prompt("Name of editor/operator requesting the verification packet:");
  if (!requestedBy) return;
  try {
    const result = await api(
      "/api/orchestration/stories/" + encodeURIComponent(storyId) +
      "/verification-packet?requested_by=" + encodeURIComponent(requestedBy),
      { method: "POST" }
    );
    $("review-packet-note").textContent =
      "Story verification packet queued: " + result.job_id;
    await refreshAll();
  } catch (error) {
    alert(error.message);
  }
});

$("queue-data-review").addEventListener("click", async () => {
  const observationId = $("review-observation").value;
  if (!observationId) {
    alert("Choose an observation first.");
    return;
  }
  const requestedBy = prompt("Name of editor/operator requesting the numeric data review packet:");
  if (!requestedBy) return;
  try {
    const result = await api(
      "/api/orchestration/observations/" + encodeURIComponent(observationId) +
      "/review-packet?requested_by=" + encodeURIComponent(requestedBy),
      { method: "POST" }
    );
    $("review-packet-note").textContent =
      "Source-data review packet queued: " + result.job_id;
    await refreshAll();
  } catch (error) {
    alert(error.message);
  }
});

$("reload-review-targets").addEventListener("click", reloadReviewTargets);
$("reload-incidents").addEventListener("click", reloadReviewTargets);

$("incidents").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-resolve-incident]");
  if (!button) return;
  const reviewer = prompt("Name of the operator resolving this incident:");
  if (!reviewer) return;
  const note = prompt("Resolution note:");
  if (!note) return;
  try {
    await api(
      "/api/orchestration/operations/incidents/" +
      encodeURIComponent(button.dataset.resolveIncident) + "/resolve",
      {
        method: "POST",
        body: JSON.stringify({ resolved_by: reviewer, resolution_note: note }),
      }
    );
    await reloadReviewTargets();
  } catch (error) {
    alert(error.message);
  }
});

$("jobs").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-retry]");
  if (!button) return;
  if (!confirm("Requeue this blocked/failed job?")) return;
  const requestedBy = prompt("Operator name for this retry:");
  if (!requestedBy) return;
  button.disabled = true;
  try {
    await api(
      "/api/orchestration/jobs/" + encodeURIComponent(button.dataset.retry) +
      "/retry?requested_by=" + encodeURIComponent(requestedBy),
      { method: "POST" }
    );
    await reloadJobs();
  } catch (error) {
    alert(error.message);
  } finally {
    button.disabled = false;
  }
});

$("reload-workflow").addEventListener("click", refreshWorkflow);
$("reload-jobs").addEventListener("click", reloadJobs);
$("refresh").addEventListener("click", refreshAll);

$("ops-check").addEventListener("click", async () => {
  const requestedBy = prompt("Name of the operator requesting the health check:");
  if (!requestedBy) return;
  try {
    const result = await api(
      "/api/orchestration/operations/health-check?requested_by=" +
      encodeURIComponent(requestedBy),
      { method: "POST" }
    );
    alert("Health check queued: " + result.job_id);
    await reloadJobs();
  } catch (error) {
    alert(error.message);
  }
});

refreshAll();
