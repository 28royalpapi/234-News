const $ = (id) => document.getElementById(id);
const state = { advertisers: [], packages: [], deals: [], occurrences: [], placements: [], invoices: [] };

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
    ["Outstanding (NGN)",money((summary.financial_totals||[]).find(x=>x.currency==="NGN")?.outstanding ?? "0")]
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
    const [summary,advertisers,packages,deals,occurrences,placements,invoices]=await Promise.all([
      api("/api/commercial/summary"),api("/api/commercial/advertisers"),
      api("/api/commercial/packages"),api("/api/commercial/deals"),
      api("/api/commercial/occurrences?days=45"),api("/api/commercial/placements"),
      api("/api/commercial/invoices")
    ]);
    state.advertisers=advertisers;state.packages=packages;state.deals=deals;
    state.occurrences=occurrences;state.placements=placements;state.invoices=invoices;
    renderMetrics(summary);renderAdvertisers();renderPackages();renderDeals();
    renderPlacementOptions();renderPlacements();renderInvoiceOptions();renderInvoices();
  } catch(error) {
    $("advertisers").innerHTML='<div class="state error">'+esc(error.message)+'</div>';
    $("packages").innerHTML='<div class="state error">'+esc(error.message)+'</div>';
    $("deals").innerHTML='<div class="state error">'+esc(error.message)+'</div>';
    $("placements").innerHTML='<div class="state error">'+esc(error.message)+'</div>';
    $("invoices").innerHTML='<div class="state error">'+esc(error.message)+'</div>';
  } finally {$("refresh").disabled=false;}
}
$("advertiser-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const form=event.currentTarget;
  const payload=formObject(form);
  try {
    await api("/api/commercial/advertisers",{method:"POST",body:JSON.stringify(payload)});
    form.reset();
    await 

function renderPlacementOptions() {
  const activeDeals=state.deals.filter(d=>d.status==="active");
  $("placement-deal").innerHTML='<option value="">Choose active campaign</option>'+activeDeals.map(d=>'<option value="'+esc(d.id)+'">'+esc(d.reference+' · '+d.campaign_name)+'</option>').join("");
  $("invoice-deal").innerHTML='<option value="">Choose active campaign</option>'+state.deals.filter(d=>["active","completed"].includes(d.status)).map(d=>'<option value="'+esc(d.id)+'">'+esc(d.reference+' · '+d.campaign_name)+'</option>').join("");
  $("placement-package").innerHTML='<option value="">Choose programme package</option>'+state.packages.map(p=>'<option value="'+esc(p.id)+'" data-programme="'+esc(p.programme_id)+'">'+esc(p.programme+' · '+p.package_type.replaceAll("_"," "))+'</option>').join("");
  $("placement-occurrence").innerHTML='<option value="">Choose upcoming programme occurrence</option>'+state.occurrences.map(o=>{
    const when=new Date(o.start_at).toLocaleString("en-NG",{weekday:"short",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit"});
    return '<option value="'+esc(o.id)+'" data-start="'+esc(o.start_at)+'" data-end="'+esc(o.end_at)+'" data-programme="'+esc(o.programme_id)+'">'+esc(o.programme+' · '+when+' WAT')+'</option>';
  }).join("");
}
function renderPlacements() {
  $("placements").innerHTML='<table><thead><tr><th>Position / sponsor</th><th>Programme / scheduled</th><th>Duration</th><th>Creative rights</th><th>Status</th><th>Action</th></tr></thead><tbody>'+
    state.placements.map(p=>{
      const action=p.status==="creative_review"||p.status==="reserved"?
        '<button class="primary" data-placement-review="'+esc(p.id)+'">Review creative</button>':
        p.status==="approved"?'<button data-placement-deliver="'+esc(p.id)+'">Record delivery</button>':'—';
      return '<tr><td><strong>'+esc(p.placement_key)+'</strong><br>'+esc(p.sponsor_label)+'</td><td>'+esc(p.programme_id)+'<br>'+esc(dateLabel(p.scheduled_at))+'</td><td>'+esc(p.duration_seconds)+'s</td><td>'+badge(p.creative_rights_status)+'</td><td>'+badge(p.status)+'</td><td>'+action+'</td></tr>';
    }).join("")+'</tbody></table>';
}
function renderInvoiceOptions() {
  $("invoice-deal").value=$("invoice-deal").value||"";
}
function renderInvoices() {
  $("invoices").innerHTML='<table><thead><tr><th>Invoice</th><th>Campaign</th><th>Dates</th><th>Amount</th><th>Status</th><th>Payment</th></tr></thead><tbody>'+
    state.invoices.map(i=>'<tr><td><strong>'+esc(i.invoice_number)+'</strong></td><td>'+esc(i.deal_id)+'</td><td>'+esc(dateLabel(i.issue_date))+' – '+esc(dateLabel(i.due_date))+'</td><td>'+esc(money(i.total_amount))+'</td><td>'+badge(i.status)+'</td><td><button data-invoice-payment="'+esc(i.id)+'">Reconcile payment</button></td></tr>').join("")+
    '</tbody></table>';
}
$("placement-occurrence").addEventListener("change",()=>{
  const option=$("placement-occurrence").selectedOptions[0];
  if(!option || !option.dataset.start)return;
  const start=new Date(option.dataset.start);
  const local=new Date(start.getTime()-start.getTimezoneOffset()*60000);
  $("placement-form").elements.scheduled_at.value=local.toISOString().slice(0,16);
});
$("placement-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const raw=formObject(event.currentTarget);
  const occurrence=state.occurrences.find(o=>o.id===raw.programme_occurrence_id);
  if(!occurrence){alert("Choose an upcoming programme occurrence.");return;}
  const start=new Date(raw.scheduled_at);
  const payload={...raw,duration_seconds:Number(raw.duration_seconds),scheduled_at:start.toISOString()};
  try{
    await api("/api/commercial/placements",{method:"POST",body:JSON.stringify(payload)});
    event.currentTarget.reset();await refreshAll();alert("Placement reserved. It still needs creative-rights and sponsorship-label review.");
  }catch(error){alert(error.message);}
});
$("placement-package").addEventListener("change",()=>{
  const pack=$("placement-package").selectedOptions[0];
  const occ=$("placement-occurrence").selectedOptions[0];
  if(pack?.dataset.programme && occ?.dataset.programme && pack.dataset.programme!==occ.dataset.programme){
    $("placement-package").setCustomValidity("This sponsorship package belongs to a different programme.");
  }else $("placement-package").setCustomValidity("");
});
$("placement-occurrence").addEventListener("change",()=>{
  const pack=$("placement-package").selectedOptions[0];
  const occ=$("placement-occurrence").selectedOptions[0];
  if(pack?.dataset.programme && occ?.dataset.programme && pack.dataset.programme!==occ.dataset.programme){
    $("placement-occurrence").setCustomValidity("Choose an occurrence of the package's programme.");
  }else $("placement-occurrence").setCustomValidity("");
});
$("placements").addEventListener("click",async event=>{
  const button=event.target.closest("button");if(!button)return;
  try{
    if(button.dataset.placementReview){
      const reviewer=prompt("Reviewer name:");
      if(!reviewer)return;
      if(!confirm("Confirm the creative licence, sponsor label and brand-safety checks have all been completed?"))return;
      await api("/api/commercial/placements/"+encodeURIComponent(button.dataset.placementReview)+"/review",{
        method:"POST",body:JSON.stringify({reviewer_name:reviewer,decision:"approve",creative_rights_checked:true,sponsor_label_checked:true,brand_safety_checked:true,review_note:"All mandatory commercial creative checks recorded."})
      });
    } else if(button.dataset.placementDeliver){
      const proof=prompt("Private proof URI (playout log, broadcast record or authorised campaign evidence):");
      if(!proof)return;
      const verifier=prompt("Name of delivery verifier:");
      if(!verifier)return;
      const seconds=Number(prompt("Actual delivered duration in seconds:","15"));
      if(!Number.isFinite(seconds)||seconds<0){alert("Enter a valid actual duration.");return;}
      await api("/api/commercial/placements/"+encodeURIComponent(button.dataset.placementDeliver)+"/delivery",{
        method:"POST",body:JSON.stringify({delivered_at:new Date().toISOString(),actual_duration_seconds:seconds,proof_uri:proof,verified_by:verifier,measurement_source:"",measurement_method:"",notes:"Audience numbers are intentionally left blank until measured."})
      });
    }
    await refreshAll();
  }catch(error){alert(error.message);}
});
$("invoice-form").addEventListener("submit",async event=>{
  event.preventDefault();
  const raw=formObject(event.currentTarget);
  const payload={...raw,net_amount:Number(raw.net_amount),tax_amount:Number(raw.tax_amount||0)};
  try{
    await api("/api/commercial/invoices",{method:"POST",body:JSON.stringify(payload)});
    event.currentTarget.reset();await refreshAll();alert("Invoice created.");
  }catch(error){alert(error.message);}
});
$("invoices").addEventListener("click",async event=>{
  const button=event.target.closest("[data-invoice-payment]");if(!button)return;
  const reference=prompt("Bank/payment transaction reference:");
  if(!reference)return;
  const amount=prompt("Amount received (NGN):");
  if(!amount)return;
  const method=prompt("Payment method (bank transfer, etc.):","bank transfer");
  if(!method)return;
  const verifier=prompt("Name of staff reconciling the payment:");
  if(!verifier)return;
  const proof=prompt("Private payment evidence URI (optional):")||"";
  try{
    await api("/api/commercial/invoices/"+encodeURIComponent(button.dataset.invoicePayment)+"/payments",{
      method:"POST",body:JSON.stringify({payment_reference:reference,amount:Number(amount),currency:"NGN",paid_at:new Date().toISOString(),payment_method:method,proof_uri:proof,reconciled_by:verifier})
    });
    await refreshAll();alert("Payment reconciliation recorded.");
  }catch(error){alert(error.message);}
});
$("load-invoices").addEventListener("click",refreshAll);

refreshAll();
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
