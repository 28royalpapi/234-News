const $=id=>document.getElementById(id);
const esc=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const date=v=>v?new Date(v).toLocaleString("en-NG",{timeZone:"Africa/Lagos",dateStyle:"medium",timeStyle:"short"}):"Not supplied";
const categories=["politics","business","security","sports","technology"];
const pathCategory=decodeURIComponent(location.pathname.split("/").filter(Boolean)[1]||"").toLowerCase();
let selectedCategory=categories.includes(pathCategory)?pathCategory:"";
function score(s){return Number.isFinite(Number(s.priority_score))?Number(s.priority_score):0;}
function render(rows){const el=$("all-news");if(!rows.length){el.innerHTML='<div class="nf-empty-card nf-wide-empty"><span>234 / EDITORIAL STANDARD</span><strong>No approved stories match this view.</strong><p>The public feed excludes unverified reports and stale source material. Check again as the newsroom completes editorial review.</p></div>';return;}
 const ordered=[...rows].sort((a,b)=>score(b)-score(a)||new Date(b.published_at||b.retrieved_at||0)-new Date(a.published_at||a.retrieved_at||0));
 el.innerHTML=ordered.map((s,i)=>{
  const image=typeof s.image_url==="string"&&s.image_url.startsWith("https://")?'<img src="'+esc(s.image_url)+'" alt="" loading="lazy" referrerpolicy="no-referrer">':'<div class="nf-news-art nf-visual-'+(i%4)+'"><span>234</span></div>';
  const priority=score(s)>=90?'<b class="nf-news-priority">PRIORITY</b>':score(s)>=70?'<b class="nf-news-high">HIGH PRIORITY</b>':'';
  return '<article class="nf-news-item"><a class="nf-news-thumb" href="/article/'+encodeURIComponent(s.story_id)+'">'+image+'</a><div class="nf-news-item-copy"><div class="nf-news-meta"><span>'+esc(s.category||"News")+'</span>'+priority+'<span>'+esc(s.publisher||"234 News")+'</span><time>'+esc(date(s.published_at))+'</time></div><h2><a href="/article/'+encodeURIComponent(s.story_id)+'">'+esc(s.headline)+'</a></h2><p>'+esc(s.excerpt||"")+'</p><div class="nf-news-foot"><span>Retrieved '+esc(date(s.retrieved_at))+'</span><a href="/article/'+encodeURIComponent(s.story_id)+'">Read report &amp; sources ↗</a></div></div></article>';
 }).join("");}
async function search(){const p=new URLSearchParams({limit:"60"}),q=$("news-search").value.trim();if(selectedCategory)p.set("category",selectedCategory);if(q)p.set("search",q);const el=$("all-news");el.innerHTML='<div class="nf-empty-card nf-wide-empty"><strong>Loading approved stories…</strong></div>';try{const r=await fetch("/api/public/news?"+p,{cache:"no-store"});if(!r.ok)throw new Error("Approved news feed unavailable");render(await r.json());}catch(e){el.innerHTML='<div class="nf-empty-card nf-wide-empty"><strong>News feed unavailable</strong><p>'+esc(e.message)+'</p></div>';}}
$("news-category-chips").addEventListener("click",e=>{const b=e.target.closest("[data-category]");if(!b)return;selectedCategory=b.dataset.category||"";document.querySelectorAll("#news-category-chips [data-category]").forEach(x=>x.classList.toggle("active",x===b));search();});
$("news-search-button").addEventListener("click",search);$("news-search").addEventListener("keydown",e=>{if(e.key==="Enter")search();});
$("lagos-clock").textContent=new Date().toLocaleString("en-NG",{timeZone:"Africa/Lagos",weekday:"short",day:"2-digit",month:"short",hour:"2-digit",minute:"2-digit",hour12:false})+" WAT";search();
