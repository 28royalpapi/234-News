const $ = (id) => document.getElementById(id);
const state = { advertisers: [], packages: [], deals: [] };

function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
function money(value) {
  if (value === null || value === undefined || value === "") return "Quote required";
  return "₦" + Number(value).toLocaleString("en-NG",{minimumFractionDigits:2,maximumFractionDigits:2});
}
function dateLabel(value) {
  return value ? new Date(value).toLocaleDateString("en-NG",{day:"2-digit",month:"short",year:"numeric"}) : "—";
}
function badge(status) {
  const cls = /active|approved|paid|delivered|qualified/i.test(status) ? "good" :
    /rejected|cancelled|do_not_trade|overdue/i.test(status) ? "bad" : "warn";
  return '<span class="badge '+cls+'">'+esc(String(status||"unknown").replaceAll("_"," "))+'</span>';
}
async function api(path,options={}) {
  const headers={"Content-Type":"application/json","X-Newsroom-Key":$("operator-key").value.trim(),...(options.headers||{})};
  const response=await fetch(path,{...options,headers});
  if(!response.ok) {
    const body=await response.text();
    throw new Error(body||"Request failed ("+response.status+")");
  }
  return response.status===204?null:response.json();
}
function formObject(form) { return Object.fromEntries(new FormData(form).entries()); }
function renderMetrics(summary) {
  $("metrics").innerHTML=[
    ["Advertisers",summary.advertisers],
    ["Active packages",summary.active_sponsorship_packages],
    ["Active campaigns",summary.active_campaigns],
    ["Verified deliveries",summary.verified_deliveries],
    ["Outstanding (NGN)",money(summary.outstanding_balance)]
  ].map(([label,value])=>'<div class="metric"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong></div>').join("");
}
function renderAdvertisers() {
  const options=state.advertisers.map(a=>'<option value="'+esc(a.id)+'">'+esc(a.brand_name)+' · '+esc(a.legal_name)+'</option>').join("");
  $("deal-advertiser").innerHTML='<option value="">Choose advertiser</option>'+options;
  $("advertisers").innerHTML='<table><thead><tr><th>Brand</th><th>Legal entity</th><th>Industry</th><th>Status</th><th>Country</th></tr></thead><tbody>'+
    state.advertisers.map(a=>'<tr><td><strong>'+esc(a.brand_name)+'</strong></td><td>'+esc(a.legal_name)+'</td><td>'+esc(a.industry)+'</td><td>'+badge(a.status)+'</td><td>'+esc(a.country)+'</td></tr>').join("")+
    '</tbody></table>';
}
function renderPackages() {
  $("packages").innerHTML='<div class="tablewrap"><table><thead><tr><th>Programme</th><th>Package</th><th>Type</th><th>Deliverables</th><th>Price</th></tr></thead><tbody>'+
    state.packages.map(p=>'<tr><td><strong>'+esc(p.programme)+'</strong></td><td>'+esc(p.name)+'</td><td>'+esc(p.package_type.replaceAll("_"," "))+'</td><td>'+esc((p.deliverables||[]).join(" · "))+'</td><td>'+esc(money(p.base_price))+'</td></tr>').join("")+
    '</tbody></table></div>';
}
function renderDeals() {
  $("deals").innerHTML='<table><thead><tr><th>Reference / campaign</th><th>Advertiser</th><th>Term</th><th>Proposed / agreed</th><th>Status</th><th>Next action</th></tr></thead><tbody>'+
    state.deals.map(d=>{
      let action="";
      if(d.status==="draft") action='<button data-submit="'+esc(d.id)+'">Submit</button>';
      else if(d.status==="proposed") action='<button class="primary" data-review="'+esc(d.id)+'">Approve proposal</button>';
      else if(d.status==="approved") action='<button class="primary" data-activate="'+esc(d.id)+'">Activate with contract</button>';
      else action='<span class="small">No action</span>';
      return '<tr><td><strong>'+esc(d.reference)+'</strong><br>'+esc(d.campaign_name)+'</td><td>'+esc(d.advertiser||"—")+'</td><td>'+esc(dateLabel(d.start_date))+' – '+esc(dateLabel(d.end_date))+'</td><td>'+esc(money(d.proposed_amount))+' / '+esc(money(d.agreed_amount))+'</td><td>'+badge(d.status)+'</td><td>'+action+'</td></tr>';
    }).join("")+'</tbody></table>';
}
async function refreshAll() {
  $("refresh").disabled=true;
  try {
    const [summary,advertisers,packages,deals]=await Promise.all([
      api("/api/commercial/summary"),api("/api/commercial/advertisers"),
      api("/api/commercial/packages"),api("/api/commercial/deals")
    ]);
    state.advertisers=advertisers;state.packages=packages;state.deals=deals;
    renderMetrics(summary);renderAdvertisers();renderPackages();renderDeals();
  } catch(error) {
    $("advertisers").innerHTML='<div class="state error">'+esc(error.message)+'</div>';
    $("packages").innerHTML='<div class="state error">'+esc(error.message)+'</div>';
    $("deals").innerHTML='<div class="state error">'+esc(error.message)+'</div>';
  } finally {$("refresh").disabled=false;}
}
$("advertiser-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const form=event.currentTarget;
  const payload=formObject(form);
  try {
    await api("/api/commercial/advertisers",{method:"POST",body:JSON.stringify(payload)});
    form.reset();
    await refreshAll();
    alert("Advertiser record saved.");
  } catch(error) {alert(error.message);}
});
$("deal-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const form=event.currentTarget;
  const raw=formObject(form);
  const payload={...raw,proposed_amount:raw.proposed_amount?Number(raw.proposed_amount):null,agency_id:raw.agency_id||null};
  try {
    await api("/api/commercial/deals",{method:"POST",body:JSON.stringify(payload)});
    form.reset();
    await refreshAll();
    alert("Draft campaign proposal created.");
  } catch(error) {alert(error.message);}
});
$("deals").addEventListener("click",async event=>{
  const button=event.target.closest("button");
  if(!button)return;
  const submit=button.dataset.submit,review=button.dataset.review,activate=button.dataset.activate;
  button.disabled=true;
  try {
    if(submit) {
      if(!confirm("Submit this campaign proposal for independent approval?"))return;
      await api("/api/commercial/deals/"+encodeURIComponent(submit)+"/submit",{method:"POST"});
    } else if(review) {
      const reviewer=prompt("Name of the commercial/editorial reviewer:");
      if(!reviewer)return;
      const acknowledged=confirm("Confirm that this sponsor cannot direct, suppress or influence editorial coverage.");
      if(!acknowledged)return;
      await api("/api/commercial/deals/"+encodeURIComponent(review)+"/review",{
        method:"POST",body:JSON.stringify({reviewer_name:reviewer,approve:true,editorial_independence_acknowledged:true,review_note:"Independence acknowledged by reviewer."})
      });
    } else if(activate) {
      const amount=prompt("Agreed contract amount (NGN):");
      if(!amount)return;
      const contract=prompt("Private contract document URI or approved internal reference:");
      if(!contract)return;
      const operator=prompt("Name of the person activating this campaign:");
      if(!operator)return;
      await api("/api/commercial/deals/"+encodeURIComponent(activate)+"/activate",{
        method:"POST",body:JSON.stringify({activated_by:operator,agreed_amount:Number(amount),contract_uri:contract,note:"Contract details supplied during activation."})
      });
    }
    await refreshAll();
  } catch(error) {alert(error.message);}
  finally {button.disabled=false;}
});
$("refresh").addEventListener("click",refreshAll);
$("load-advertisers").addEventListener("click",refreshAll);
$("load-deals").addEventListener("click",refreshAll);
refreshAll();
