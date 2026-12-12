import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const SUPABASE_URL = Deno.env.get("SUPABASE_URL") || "";
const secretKeys = (() => {
  try { return JSON.parse(Deno.env.get("SUPABASE_SECRET_KEYS") || "{}"); } catch { return {}; }
})();
const SERVICE_ROLE_KEY = secretKeys.default || Deno.env.get("SUPABASE_SERVICE_ROLE_KEY") || "";
const supabase = createClient(SUPABASE_URL,SERVICE_ROLE_KEY,{
  auth:{persistSession:false,autoRefreshToken:false},
});

const HTML = "<!doctype html>\n<html lang=\"en\">\n<head>\n  <meta charset=\"utf-8\">\n  <meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n  <meta name=\"referrer\" content=\"no-referrer\">\n  <title>234 News — Operator Console</title>\n  <link rel=\"stylesheet\" href=\"/functions/v1/newsroom-console/styles.css\">\n</head>\n<body>\n  <main id=\"app\"><div class=\"loading\">Opening 234 News operator console…</div></main>\n  <script src=\"/functions/v1/newsroom-console/app.js\" defer></script>\n</body>\n</html>";
const CSS = ":root{color-scheme:dark;--bg:#0b1018;--panel:#111a26;--panel2:#172333;--border:#29384a;--text:#e9f0f7;--muted:#9aabbd;--accent:#70c5b5;--warn:#efc36d;--bad:#ef8b8b;--good:#91d4a5;font-family:Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,\"Segoe UI\",sans-serif}\n*{box-sizing:border-box}body{margin:0;background:radial-gradient(circle at 15% 0%,#16283a 0,#0b1018 42%);color:var(--text);min-height:100vh}\nbutton,input{font:inherit}button{cursor:pointer}.shell{max-width:1500px;margin:auto;padding:26px}.top{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:22px}.brand{display:flex;gap:13px;align-items:center}.mark{width:42px;height:42px;border-radius:13px;display:grid;place-items:center;background:#183b43;color:#9be1d1;font-weight:900;letter-spacing:-1px}.brand h1{font-size:20px;margin:0}.brand p{margin:4px 0 0;color:var(--muted);font-size:12px}.actions{display:flex;gap:9px}.btn{border:1px solid var(--border);background:#1a2939;color:var(--text);padding:9px 13px;border-radius:9px}.btn.primary{background:#22675d;border-color:#327d70}.btn:hover{filter:brightness(1.15)}.nav{display:flex;gap:7px;flex-wrap:wrap;margin:20px 0}.nav button{border:1px solid var(--border);background:var(--panel);color:var(--muted);padding:9px 12px;border-radius:10px}.nav button.active{background:#1f4848;color:#c3f0e5;border-color:#39766f}.section-head{display:flex;justify-content:space-between;align-items:end;gap:14px;margin:24px 0 15px}.section-head h2{margin:0;font-size:22px}.section-head p{margin:5px 0 0;color:var(--muted);font-size:13px}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}.metric,.panel{background:linear-gradient(145deg,var(--panel),#101823);border:1px solid var(--border);border-radius:14px;padding:16px;min-width:0}.metric .k{font-size:12px;color:var(--muted)}.metric .v{font-size:30px;font-weight:750;letter-spacing:-1px;margin-top:8px}.metric .hint{font-size:11px;color:var(--muted);margin-top:5px}.panel{margin-top:14px}.panel h3{margin:0 0 12px;font-size:15px}.split{display:grid;grid-template-columns:1fr 1fr;gap:14px}.table-wrap{overflow:auto;border:1px solid var(--border);border-radius:11px}table{width:100%;border-collapse:collapse;min-width:640px}th,td{text-align:left;padding:11px 12px;border-bottom:1px solid var(--border);font-size:12px;vertical-align:top}th{color:#b7c8d9;background:#162332;font-weight:650;position:sticky;top:0}td{color:#dce7f2}tr:last-child td{border-bottom:0}.muted{color:var(--muted)}.status{display:inline-block;padding:4px 8px;border-radius:99px;background:#2a394a;color:#c8d6e5;font-size:10px;white-space:nowrap}.status.good{background:#193b32;color:#a8e5bd}.status.warn{background:#4b3c20;color:#f0d08a}.status.bad{background:#4b272b;color:#ffb5b5}.note{padding:11px 13px;border-left:3px solid var(--warn);background:#211e18;color:#dcc99e;border-radius:7px;font-size:12px;margin:12px 0}.card-list{display:grid;gap:10px}.story{border:1px solid var(--border);border-radius:11px;padding:13px;background:#101a26}.story h4{margin:0 0 7px;font-size:14px}.story p{margin:5px 0;color:var(--muted);font-size:12px;line-height:1.5}.links a{color:#9bdcd0;text-decoration:none;margin-right:12px}.links a:hover{text-decoration:underline}.login-wrap{min-height:100vh;display:grid;place-items:center;padding:20px}.login{max-width:430px;width:100%;background:var(--panel);border:1px solid var(--border);border-radius:18px;padding:26px;box-shadow:0 20px 80px #0007}.login h1{margin:0 0 8px}.login p{color:var(--muted);font-size:13px;line-height:1.5}.login label{display:block;font-size:12px;color:var(--muted);margin:18px 0 7px}.login input{width:100%;padding:12px;border-radius:9px;border:1px solid var(--border);background:#0b131d;color:var(--text)}.error{color:#ffacac;font-size:12px;margin-top:10px}.loading,.empty{padding:36px;text-align:center;color:var(--muted)}.foot{margin:26px 0 8px;color:var(--muted);font-size:11px;display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px}.pill-row{display:flex;gap:8px;flex-wrap:wrap}.pill{padding:6px 9px;background:#1b2a39;border-radius:7px;color:#c5d4e3;font-size:11px}.schedule-day{margin-bottom:15px}.schedule-day h3{font-size:13px;color:#a6dacd;margin-bottom:9px}.slot{display:flex;justify-content:space-between;gap:14px;padding:9px 11px;border:1px solid var(--border);border-radius:8px;background:#101a26;margin-bottom:6px;font-size:12px}.slot time{color:#9bdcd0;white-space:nowrap}.right{text-align:right}.small{font-size:11px}.nowrap{white-space:nowrap}@media(max-width:760px){.shell{padding:15px}.top{align-items:flex-start}.split{grid-template-columns:1fr}.section-head{align-items:flex-start;flex-direction:column}.metric .v{font-size:25px}.actions{flex-direction:column}}";
const JS = "(() => {\n  const app = document.getElementById(\"app\");\n  const base = location.pathname.replace(/\\/+$/, \"\");\n  const API = base + \"/api\";\n  const KEY_NAME = \"234_news_operator_key\";\n  let key = sessionStorage.getItem(KEY_NAME) || \"\";\n  let current = \"overview\";\n  let cache = {};\n\n  const esc = value => String(value ?? \"\").replace(/[&<>\"']/g, ch => ({\n    \"&\":\"&amp;\",\"<\":\"&lt;\",\">\":\"&gt;\",'\"':\"&quot;\",\"'\":\"&#39;\"\n  }[ch]));\n  const date = value => value ? new Date(value).toLocaleString(\"en-GB\",{timeZone:\"Africa/Lagos\"}) : \"Not recorded\";\n  const num = value => Number(value || 0).toLocaleString(\"en-NG\");\n  const pill = value => {\n    const v = String(value || \"unknown\");\n    const cls = /healthy|success|approved|confirmed|completed|primary|corroborated/i.test(v) ? \"good\" :\n      /failed|blocked|disputed|rejected|stale/i.test(v) ? \"bad\" :\n      /pending|unverified|draft|review|unknown|shortage|awaiting|illustrative/i.test(v) ? \"warn\" : \"\";\n    return '<span class=\"status '+cls+'\">'+esc(v.replaceAll(\"_\",\" \"))+'</span>';\n  };\n  const table = (headers, rows) => {\n    if (!rows || !rows.length) return '<div class=\"empty\">No records to display.</div>';\n    return '<div class=\"table-wrap\"><table><thead><tr>'+headers.map(h=>'<th>'+esc(h)+'</th>').join(\"\")+\n      '</tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(cell=>'<td>'+cell+'</td>').join(\"\")+'</tr>').join(\"\")+\n      '</tbody></table></div>';\n  };\n  async function request(path, options) {\n    const response = await fetch(API+path,{\n      ...(options||{}),\n      headers:{\"Content-Type\":\"application/json\",\"X-Newsroom-Key\":key,...((options||{}).headers||{})}\n    });\n    const payload = await response.json().catch(()=>({error:\"Invalid server response\"}));\n    if (!response.ok) throw new Error(payload.error || (\"Request failed: \"+response.status));\n    return payload;\n  }\n  function loginView(error) {\n    app.innerHTML = '<div class=\"login-wrap\"><section class=\"login\"><div class=\"brand\"><div class=\"mark\">234</div><div><h1>234 News</h1><p>Private operator console</p></div></div>'+\n      '<p>Sign in with the newsroom operator access key. The key is held only for this browser session and is never embedded in the dashboard source.</p>'+\n      '<form id=\"login-form\"><label for=\"operator-key\">Operator access key</label><input id=\"operator-key\" type=\"password\" autocomplete=\"current-password\" required>'+\n      '<button class=\"btn primary\" style=\"width:100%;margin-top:14px\" type=\"submit\">Unlock newsroom</button>'+\n      (error ? '<div class=\"error\">'+esc(error)+'</div>' : '')+\n      '</form><p class=\"small\">This console contains internal newsroom information. Do not share your access key.</p></section></div>';\n    document.getElementById(\"login-form\").addEventListener(\"submit\",async event=>{\n      event.preventDefault();\n      const entered=document.getElementById(\"operator-key\").value.trim();\n      const button=event.currentTarget.querySelector(\"button\");\n      button.disabled=true;button.textContent=\"Checking…\";\n      try {\n        const result=await fetch(API+\"/auth\",{method:\"POST\",headers:{\"Content-Type\":\"application/json\"},body:JSON.stringify({key:entered})});\n        const data=await result.json();\n        if(!result.ok||!data.ok) throw new Error(data.error||\"Access key was not accepted\");\n        key=entered;sessionStorage.setItem(KEY_NAME,key);await load();\n      } catch(error) { loginView(error.message); }\n    });\n  }\n  const sections = [\n    [\"overview\",\"Overview\"],[\"timetable\",\"Weekly timetable\"],[\"research\",\"AI research\"],[\"stories\",\"Story dossiers\"],\n    [\"visuals\",\"Visual research\"],[\"rundowns\",\"Programme rundowns\"],[\"sources\",\"Source health\"]\n  ];\n  function shell(title, subtitle, content) {\n    app.innerHTML='<div class=\"shell\"><header class=\"top\"><div class=\"brand\"><div class=\"mark\">234</div><div><h1>234 Newsroom</h1><p>Autonomous Nigerian newsroom · Africa/Lagos</p></div></div>'+\n      '<div class=\"actions\"><button class=\"btn\" id=\"refresh\">Refresh data</button><button class=\"btn\" id=\"logout\">Sign out</button></div></header>'+\n      '<nav class=\"nav\">'+sections.map(s=>'<button data-section=\"'+s[0]+'\" class=\"'+(current===s[0]?'active':'')+'\">'+s[1]+'</button>').join(\"\")+'</nav>'+\n      '<div class=\"section-head\"><div><h2>'+esc(title)+'</h2><p>'+esc(subtitle)+'</p></div><div class=\"pill-row\"><span class=\"pill\">Read-only operator view</span><span class=\"pill\">WAT · UTC+1</span></div></div>'+\n      content+'<footer class=\"foot\"><span>234 News · Internal operator console</span><span>Automated records do not constitute editorial approval or broadcast confirmation.</span></footer></div>';\n    app.querySelectorAll(\"[data-section]\").forEach(button=>button.addEventListener(\"click\",()=>{current=button.dataset.section;render();}));\n    document.getElementById(\"refresh\").addEventListener(\"click\",()=>{cache={};render();});\n    document.getElementById(\"logout\").addEventListener(\"click\",()=>{key=\"\";sessionStorage.removeItem(KEY_NAME);cache={};loginView();});\n  }\n  async function get(path) {\n    if(!cache[path]) cache[path]=await request(path);\n    return cache[path];\n  }\n  async function overview() {\n    const d=await get(\"/overview\");\n    const m=d.counts;\n    const metric=(name,value,hint)=>'<div class=\"metric\"><div class=\"k\">'+esc(name)+'</div><div class=\"v\">'+num(value)+'</div><div class=\"hint\">'+esc(hint||\"\")+'</div></div>';\n    const last=d.latest_worker;\n    return '<div class=\"grid\">'+\n      metric(\"Registered sources\",m.sources,\"Source registry\")+\n      metric(\"Articles ingested\",m.articles,\"Stored article records\")+\n      metric(\"Story dossiers\",m.stories,\"All verification states\")+\n      metric(\"Evidence records\",m.evidence,\"Source-linked evidence\")+\n      metric(\"Research briefs\",m.research_briefs,\"Including extractive review digests\")+\n      metric(\"Visual candidates\",m.visual_assets,\"Rights status tracked\")+\n      metric(\"Programme rundowns\",m.rundowns,\"Drafts and approved records\")+\n      metric(\"Source observations\",m.source_observations,\"Structured values and periods\")+\n      '</div><div class=\"split\"><section class=\"panel\"><h3>Autonomous worker</h3><div class=\"pill-row\">'+pill(last?.status||\"no run recorded\")+\n      '<span class=\"pill\">Last run: '+esc(date(last?.started_at))+'</span></div><p class=\"muted small\">Latest invocation: '+esc(last?.tasks_completed||0)+' tasks completed, '+esc(last?.tasks_failed||0)+' task errors, '+esc(last?.sources_attempted||0)+' source attempts.</p>'+\n      '<p class=\"muted small\">The worker runs on its stored schedule. A successful worker run does not certify any story as true.</p></section>'+\n      '<section class=\"panel\"><h3>Editorial quality gates</h3>'+table([\"Measure\",\"Current\"],[\n        [\"Unverified stories\",pill(m.unverified_stories)],\n        [\"Corroborated stories\",pill(m.corroborated_stories)],\n        [\"AI briefs awaiting model\",pill(m.awaiting_ai_model)],\n        [\"Extractive briefs requiring review\",pill(m.extractive_review_required)],\n        [\"Visuals with reuse approval\",pill(m.reuse_approved_visuals)],\n        [\"Rundowns with zero shortage\",pill(m.complete_rundowns)]\n      ])+'</section></div>'+\n      '<section class=\"panel\"><h3>Source health</h3>'+table([\"Last status\",\"Sources\"],Object.entries(d.source_status).map(([k,v])=>[pill(k),num(v)]))+'</section>'+\n      '<section class=\"panel\"><h3>Recent worker activity</h3>'+table([\"Started (WAT)\",\"Status\",\"Tasks\",\"Sources\",\"Articles\",\"Findings\",\"Briefs\"],d.recent_worker_runs.map(x=>[\n        esc(date(x.started_at)),pill(x.status),num(x.tasks_completed)+\"/\"+num(x.tasks_claimed),num(x.sources_attempted),\n        num(x.articles_saved),num(x.findings_created),num(x.briefs_written)\n      ]))+'</section>';\n  }\n  async function timetable() {\n    const d=await get(\"/timetable\");\n    const days=[\"Monday\",\"Tuesday\",\"Wednesday\",\"Thursday\",\"Friday\",\"Saturday\",\"Sunday\"];\n    return '<div class=\"note\">These are the newsroom release windows, not a requirement to invent content. Breaking-news overrides may interrupt the scheduled theme.</div>'+\n      '<div class=\"split\">'+days.map((day,index)=>'<section class=\"panel schedule-day\"><h3>'+day+' · '+esc(d.themes[index]||\"\")+'</h3>'+\n        d.slots.filter(x=>x.weekday===index).sort((a,b)=>a.start_time.localeCompare(b.start_time)).map(x=>\n          '<div class=\"slot\"><span><strong>'+esc(x.programme_name)+'</strong><br><span class=\"muted small\">'+num(x.duration_minutes)+' minutes</span></span><time>'+esc(String(x.start_time).slice(0,5))+'</time></div>'\n        ).join(\"\")+'</section>').join(\"\")+'</div>';\n  }\n  async function research() {\n    const d=await get(\"/research\");\n    return '<div class=\"grid\">'+\n      '<div class=\"metric\"><div class=\"k\">Specialist desks</div><div class=\"v\">'+num(d.desks.length)+'</div></div>'+\n      '<div class=\"metric\"><div class=\"k\">Active assignments</div><div class=\"v\">'+num(d.assignment_count)+'</div></div>'+\n      '<div class=\"metric\"><div class=\"k\">AI briefs awaiting model</div><div class=\"v\">'+num(d.brief_status.awaiting_ai_model||0)+'</div></div>'+\n      '<div class=\"metric\"><div class=\"k\">Extractive review digests</div><div class=\"v\">'+num(d.brief_status.extractive_review_required||0)+'</div></div></div>'+\n      '<div class=\"note\">Extractive evidence digests are not generative AI analysis. A brief awaiting a model stays visibly pending until private inference is configured.</div>'+\n      '<section class=\"panel\"><h3>Research desks</h3>'+table([\"Desk\",\"Remit\",\"Assignments\",\"Latest brief status\",\"Active\"],d.desks.map(x=>[\n        '<strong>'+esc(x.name)+'</strong><div class=\"muted small\">'+esc(x.slug)+'</div>',\n        esc(x.remit||x.scope||\"\"),\n        num(x.assignments),\n        pill(x.latest_brief_status||\"no brief\"),\n        pill(x.active?\"active\":\"inactive\")\n      ]))+'</section>';\n  }\n  async function stories() {\n    const d=await get(\"/stories\");\n    return '<div class=\"note\">Only accepted supporting/primary evidence counts toward corroboration. Candidate matches remain separate until a human editor reviews them.</div>'+\n      table([\"Headline\",\"Desk\",\"Verification\",\"Editorial state\",\"Accepted evidence\",\"Candidate links\",\"Updated\"],d.stories.map(x=>[\n        '<strong>'+esc(x.headline)+'</strong><div class=\"muted small\">'+esc(x.location||\"Location not recorded\")+'</div>',\n        esc(x.category),pill(x.verification_status),pill(x.editorial_status),\n        num(x.accepted_evidence_count),num(x.candidate_link_count),esc(date(x.updated_at))\n      ]));\n  }\n  async function visuals() {\n    const d=await get(\"/visuals\");\n    return '<div class=\"note\">Reuse-rights approval and event authenticity are different decisions. Illustrative media must remain clearly labelled and cannot be presented as proof of a current event.</div>'+\n      table([\"Media\",\"Story\",\"Licence\",\"Reuse rights\",\"Illustrative\",\"Latest review\"],d.assets.map(x=>[\n        '<strong>'+esc(x.media_type)+'</strong><div class=\"links small\"><a href=\"'+esc(x.source_page_url||\"#\")+'\" target=\"_blank\" rel=\"noopener noreferrer\">Source page ↗</a> <a href=\"'+esc(x.source_url||\"#\")+'\" target=\"_blank\" rel=\"noopener noreferrer\">Original file ↗</a></div>',\n        esc(x.story_headline||\"Unlinked candidate\"),\n        pill(x.licence_status),\n        pill(x.reuse_approved?\"approved\":\"not approved\"),\n        pill(x.illustrative_only?\"illustrative\":\"event-specific review recorded\"),\n        esc(x.latest_review?.reviewer_name||\"Not reviewed\")+\n          '<div class=\"muted small\">'+esc(x.latest_review?.decision||\"\")+'</div>'+\n          '<div class=\"muted small\">Date: '+esc(x.latest_review?.event_date_confirmed?\"confirmed\":\"not confirmed\")+\n          ' · Location: '+esc(x.latest_review?.event_location_confirmed?\"confirmed\":\"not confirmed\")+\n          ' · Event: '+esc(x.latest_review?.depicts_reported_event?\"confirmed\":\"not confirmed\")+'</div>'\n      ]));\n  }\n  async function rundowns() {\n    const d=await get(\"/rundowns\");\n    return '<div class=\"note\">A timed skeleton is not a complete programme. A rundown with a shortage, empty narration or unapproved segments is not broadcast-ready.</div>'+\n      table([\"Programme\",\"Start (WAT)\",\"Target\",\"Segment total\",\"Shortage\",\"Status\",\"Scripts\"],d.rundowns.map(x=>[\n        '<strong>'+esc(x.programme_name||\"Programme\")+'</strong>',\n        esc(date(x.start_at)),\n        num(x.target_duration_minutes)+\" min\",\n        num(x.segment_total_minutes)+\" min\",\n        pill(x.shortage_minutes+\" min\"),\n        pill(x.status),\n        num(x.narrated_segments)+\"/\"+num(x.segment_count)\n      ]));\n  }\n  async function sources() {\n    const d=await get(\"/sources\");\n    return '<section class=\"panel\"><h3>Registered Nigerian sources</h3>'+table([\"Source\",\"Desk\",\"Authority\",\"Last status\",\"Last checked\",\"Last successful fetch\"],d.sources.map(x=>[\n      '<strong>'+esc(x.name)+'</strong><div class=\"links small\"><a href=\"'+esc(x.url)+'\" target=\"_blank\" rel=\"noopener noreferrer\">Open publisher ↗</a></div>',\n      esc(x.category),esc(x.authority_level),pill(x.last_status),esc(date(x.last_checked_at)),esc(date(x.last_success_at))\n    ]))+'</section><section class=\"panel\"><h3>Structured source observations</h3>'+table([\"Metric\",\"Value\",\"Unit\",\"Reference period\",\"Published\",\"Retrieved\",\"Freshness\"],d.observations.map(x=>[\n      esc(x.metric_name),esc(x.value_text),esc(x.unit),esc(x.reference_period||\"Not extracted\"),esc(date(x.published_at)),\n      esc(date(x.retrieved_at)),pill(x.freshness_classification)\n    ]))+'</section>';\n  }\n  async function render() {\n    if(!key){loginView();return;}\n    try {\n      let title=\"\",subtitle=\"\",content=\"\";\n      if(current===\"overview\"){title=\"Newsroom overview\";subtitle=\"Worker activity, evidence quality and production readiness\";content=await overview();}\n      else if(current===\"timetable\"){title=\"Weekly timetable\";subtitle=\"13 programme formats across 91 weekly windows\";content=await timetable();}\n      else if(current===\"research\"){title=\"AI research department\";subtitle=\"12 specialist desks, assignments and brief status\";content=await research();}\n      else if(current===\"stories\"){title=\"Story dossiers\";subtitle=\"Evidence provenance, verification status and editorial state\";content=await stories();}\n      else if(current===\"visuals\"){title=\"Visual research\";subtitle=\"Image and video candidates, licence details and review status\";content=await visuals();}\n      else if(current===\"rundowns\"){title=\"Programme rundowns\";subtitle=\"Timed segments, narration coverage and shortages\";content=await rundowns();}\n      else {title=\"Source health\";subtitle=\"Publisher retrieval status and structured observations\";content=await sources();}\n      shell(title,subtitle,content);\n    } catch(error) {\n      if(/401|403|access key|operator key/i.test(error.message)){key=\"\";sessionStorage.removeItem(KEY_NAME);loginView(error.message);}\n      else shell(\"Console data unavailable\",\"The server returned an error.\",'<div class=\"panel\"><p class=\"error\">'+esc(error.message)+'</p></div>');\n    }\n  }\n  async function load() { cache={}; await render(); }\n  (async()=>{\n    if(!key){loginView();return;}\n    try{await request(\"/auth\",{method:\"POST\",body:JSON.stringify({key:key})});await load();}\n    catch(error){key=\"\";sessionStorage.removeItem(KEY_NAME);loginView(error.message);}\n  })();\n})();";

function response(status:number,body:unknown):Response {
  return new Response(JSON.stringify(body),{
    status,
    headers:{"Content-Type":"application/json; charset=utf-8","Cache-Control":"no-store"},
  });
}
function constantTimeEqual(a:string,b:string):boolean {
  if(a.length!==b.length) return false;
  let diff=0;
  for(let i=0;i<a.length;i++) diff |= a.charCodeAt(i)^b.charCodeAt(i);
  return diff===0;
}
async function sha256(value:string):Promise<string> {
  const bytes=new TextEncoder().encode(value);
  const digest=await crypto.subtle.digest("SHA-256",bytes);
  return [...new Uint8Array(digest)].map(v=>v.toString(16).padStart(2,"0")).join("");
}
async function validKey(candidate:string):Promise<boolean> {
  if(!candidate || candidate.length<32 || !SUPABASE_URL || !SERVICE_ROLE_KEY) return false;
  const hash=await sha256(candidate);
  const {data,error}=await supabase.from("dashboard_operator_keys")
    .select("id,key_hash").eq("active",true).limit(10);
  if(error || !data?.length) return false;
  for(const row of data) {
    if(constantTimeEqual(String(row.key_hash||"").trim(),hash)) {
      await supabase.from("dashboard_operator_keys")
        .update({last_used_at:new Date().toISOString()}).eq("id",row.id);
      return true;
    }
  }
  return false;
}
async function authorised(request:Request):Promise<boolean> {
  return await validKey(request.headers.get("x-newsroom-key")||"");
}
async function countRows(table:string,filter?:{column:string;value:unknown}):Promise<number> {
  let query=supabase.from(table).select("id",{count:"exact",head:true});
  if(filter) query=query.eq(filter.column,filter.value);
  const {count,error}=await query;
  if(error) throw error;
  return count||0;
}
async function fetchRows(table:string,columns:string,order:string,limit=100):Promise<any[]> {
  const {data,error}=await supabase.from(table).select(columns).order(order,{ascending:false}).limit(limit);
  if(error) throw error;
  return data||[];
}
async function overview():Promise<any> {
  const tables=["sources","articles","stories","evidence","research_briefs","visual_assets","rundowns","source_observations"];
  const counts:any={};
  const pairs=await Promise.all(tables.map(async name=>[name,await countRows(name)] as const));
  for(const [name,value] of pairs) counts[name]=value;
  const [unverified,corroborated,awaiting,extractive,approvedVisuals,completeRundowns] = await Promise.all([
    countRows("stories",{column:"verification_status",value:"unverified"}),
    countRows("stories",{column:"verification_status",value:"corroborated"}),
    countRows("research_briefs",{column:"status",value:"awaiting_ai_model"}),
    countRows("research_briefs",{column:"status",value:"extractive_review_required"}),
    countRows("visual_assets",{column:"reuse_approved",value:true}),
    countRows("rundowns",{column:"shortage_minutes",value:0}),
  ]);
  counts.unverified_stories=unverified;
  counts.corroborated_stories=corroborated;
  counts.awaiting_ai_model=awaiting;
  counts.extractive_review_required=extractive;
  counts.reuse_approved_visuals=approvedVisuals;
  counts.complete_rundowns=completeRundowns;
  const sources=await supabase.from("sources").select("last_status").eq("active",true);
  if(sources.error) throw sources.error;
  const sourceStatus:any={};
  for(const row of sources.data||[]) sourceStatus[row.last_status||"not_checked"]=(sourceStatus[row.last_status||"not_checked"]||0)+1;
  const recent=await fetchRows("newsroom_worker_runs","id,started_at,completed_at,status,tasks_claimed,tasks_completed,tasks_failed,sources_attempted,articles_saved,findings_created,briefs_written","started_at",10);
  return {
    counts,
    source_status:sourceStatus,
    latest_worker:recent[0]||null,
    recent_worker_runs:recent,
  };
}
async function timetable():Promise<any> {
  const [programmes,slots]=await Promise.all([
    supabase.from("programmes").select("id,slug,name,description,active").eq("active",true),
    supabase.from("programme_slots").select("id,programme_id,weekday,start_time,duration_minutes,active").eq("active",true).order("weekday").order("start_time"),
  ]);
  if(programmes.error) throw programmes.error;
  if(slots.error) throw slots.error;
  const names=new Map((programmes.data||[]).map((row:any)=>[row.id,row.name]));
  const themes=["Energy Africa","Nigeria Politics & Governance","Business, Economy & Markets","Technology & Innovation","Africa & Global Affairs","People & Communities","The Week in Review"];
  return {themes,slots:(slots.data||[]).map((row:any)=>({...row,programme_name:names.get(row.programme_id)||"Programme"}))};
}
async function research():Promise<any> {
  const [desks,assignments,briefs]=await Promise.all([
    supabase.from("research_desks").select("slug,name,remit,scope,active").order("name"),
    supabase.from("research_assignments").select("id,desk_slug,status").limit(1000),
    supabase.from("research_briefs").select("desk_slug,status,generated_at").order("generated_at",{ascending:false}).limit(1000),
  ]);
  if(desks.error) throw desks.error;if(assignments.error) throw assignments.error;if(briefs.error) throw briefs.error;
  const assignmentCounts:any={},briefStatus:any={},latest:any={};
  for(const row of assignments.data||[]) assignmentCounts[row.desk_slug]=(assignmentCounts[row.desk_slug]||0)+1;
  for(const row of briefs.data||[]){
    briefStatus[row.status]=(briefStatus[row.status]||0)+1;
    if(!latest[row.desk_slug]) latest[row.desk_slug]=row.status;
  }
  return {assignment_count:(assignments.data||[]).length,brief_status:briefStatus,
    desks:(desks.data||[]).map((row:any)=>({...row,assignments:assignmentCounts[row.slug]||0,latest_brief_status:latest[row.slug]||null}))};
}
async function stories():Promise<any> {
  const [rows,evidence]=await Promise.all([
    supabase.from("stories").select("id,headline,summary,category,location,event_at,verification_status,editorial_status,updated_at").order("updated_at",{ascending:false}).limit(100),
    supabase.from("evidence").select("story_id,evidence_role").limit(5000),
  ]);
  if(rows.error) throw rows.error;if(evidence.error) throw evidence.error;
  const acceptedCounts:any={},candidateCounts:any={};
  for(const row of evidence.data||[]){
    if(["supporting","primary"].includes(row.evidence_role)) {
      acceptedCounts[row.story_id]=(acceptedCounts[row.story_id]||0)+1;
    } else if(row.evidence_role==="candidate_link") {
      candidateCounts[row.story_id]=(candidateCounts[row.story_id]||0)+1;
    }
  }
  return {stories:(rows.data||[]).map((row:any)=>({...row,
    accepted_evidence_count:acceptedCounts[row.id]||0,
    candidate_link_count:candidateCounts[row.id]||0
  }))};
}
async function visuals():Promise<any> {
  const [rows,reviews,storiesRows]=await Promise.all([
    supabase.from("visual_assets").select("id,story_id,media_type,source_url,source_page_url,license_url,creator,published_at,uploaded_at,location,description,licence_status,attribution_requirements,reuse_approved,illustrative_only").order("created_at",{ascending:false}).limit(100),
    supabase.from("visual_asset_reviews").select("visual_asset_id,reviewer_name,decision,created_at,notes,event_date_confirmed,event_location_confirmed,depicts_reported_event").order("created_at",{ascending:false}).limit(500),
    supabase.from("stories").select("id,headline").limit(1000),
  ]);
  if(rows.error) throw rows.error;if(reviews.error) throw reviews.error;if(storiesRows.error) throw storiesRows.error;
  const latest:any={},heads:any={};
  for(const row of reviews.data||[]) if(!latest[row.visual_asset_id]) latest[row.visual_asset_id]=row;
  for(const row of storiesRows.data||[]) heads[row.id]=row.headline;
  return {assets:(rows.data||[]).map((row:any)=>({...row,story_headline:heads[row.story_id]||null,latest_review:latest[row.id]||null}))};
}
async function rundowns():Promise<any> {
  const [rows,segments,occurrences,slots,programmes]=await Promise.all([
    supabase.from("rundowns").select("id,occurrence_id,target_duration_minutes,shortage_minutes,status,generated_at").order("generated_at",{ascending:false}).limit(50),
    supabase.from("rundown_segments").select("id,rundown_id,position,duration_minutes,narration,editorial_status").limit(3000),
    supabase.from("programme_occurrences").select("id,slot_id,start_at").limit(1000),
    supabase.from("programme_slots").select("id,programme_id").limit(1000),
    supabase.from("programmes").select("id,name").limit(100),
  ]);
  if(rows.error) throw rows.error;if(segments.error) throw segments.error;if(occurrences.error) throw occurrences.error;if(slots.error) throw slots.error;if(programmes.error) throw programmes.error;
  const occurrenceById=new Map((occurrences.data||[]).map((row:any)=>[row.id,row]));
  const slotById=new Map((slots.data||[]).map((row:any)=>[row.id,row]));
  const programmeById=new Map((programmes.data||[]).map((row:any)=>[row.id,row.name]));
  const segs:any={};for(const row of segments.data||[]){if(!segs[row.rundown_id])segs[row.rundown_id]=[];segs[row.rundown_id].push(row);}
  return {rundowns:(rows.data||[]).map((row:any)=>{
    const occ:any=occurrenceById.get(row.occurrence_id);
    const slot:any=occ?slotById.get(occ.slot_id):null;
    const list=segs[row.id]||[];
    const words=list.filter((segment:any)=>String(segment.narration||"").trim()).length;
    return {...row,start_at:occ?.start_at||null,programme_name:programmeById.get(slot?.programme_id)||"Programme",
      segment_count:list.length,segment_total_minutes:list.reduce((n:number,x:any)=>n+Number(x.duration_minutes||0),0),
      narrated_segments:words};
  })};
}
async function sources():Promise<any> {
  const [rows,observations]=await Promise.all([
    supabase.from("sources").select("id,name,url,source_type,category,authority_level,active,last_checked_at,last_success_at,last_status,last_error").order("name"),
    supabase.from("source_observations").select("id,metric_name,value_text,unit,reference_period,source_url,published_at,retrieved_at,freshness_classification,source_id").order("retrieved_at",{ascending:false}).limit(100),
  ]);
  if(rows.error) throw rows.error;if(observations.error) throw observations.error;
  return {sources:rows.data||[],observations:observations.data||[]};
}
Deno.serve(async (request:Request)=>{
  const url=new URL(request.url);
  const marker="/newsroom-console";
  const index=url.pathname.indexOf(marker);
  const path=index>=0?(url.pathname.slice(index+marker.length)||"/"):"/";
  if(request.method==="OPTIONS") return new Response("ok",{headers:{"Access-Control-Allow-Origin":url.origin,"Access-Control-Allow-Headers":"content-type,x-newsroom-key","Access-Control-Allow-Methods":"GET,POST,OPTIONS"}});
  if(!SUPABASE_URL||!SERVICE_ROLE_KEY) return response(503,{error:"Dashboard backend is not configured"});
  if(request.method==="GET"&&path==="/") return new Response(HTML,{headers:{"Content-Type":"text/html; charset=utf-8","Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer"}});
  if(request.method==="GET"&&path==="/app.js") return new Response(JS,{headers:{"Content-Type":"application/javascript; charset=utf-8","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}});
  if(request.method==="GET"&&path==="/styles.css") return new Response(CSS,{headers:{"Content-Type":"text/css; charset=utf-8","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}});
  if(request.method==="POST"&&path==="/api/auth"){
    let payload:any={};try{payload=await request.json();}catch{return response(400,{error:"JSON body required"});}
    if(!await validKey(String(payload.key||""))) return response(401,{ok:false,error:"Operator access key is not valid"});
    return response(200,{ok:true});
  }
  if(!await authorised(request)) return response(401,{error:"Valid newsroom operator key required"});
  try {
    if(request.method==="GET"&&path==="/api/overview") return response(200,await overview());
    if(request.method==="GET"&&path==="/api/timetable") return response(200,await timetable());
    if(request.method==="GET"&&path==="/api/research") return response(200,await research());
    if(request.method==="GET"&&path==="/api/stories") return response(200,await stories());
    if(request.method==="GET"&&path==="/api/visuals") return response(200,await visuals());
    if(request.method==="GET"&&path==="/api/rundowns") return response(200,await rundowns());
    if(request.method==="GET"&&path==="/api/sources") return response(200,await sources());
    return response(404,{error:"Dashboard endpoint not found"});
  } catch(error) {
    return response(500,{error:String(error).slice(0,1000)});
  }
});
