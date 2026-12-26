(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const esc = (value) => String(value ?? "").replace(/[&<>"']/g, c => ({
    "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"
  }[c]));
  const dateLabel = value => value
    ? new Date(value).toLocaleString("en-NG", {
        timeZone:"Africa/Lagos", day:"2-digit", month:"short", year:"numeric",
        hour:"2-digit", minute:"2-digit", hour12:false
      }) + " WAT"
    : "Time not supplied";
  const safeUrl = value => {
    try { const url = new URL(String(value || "")); return url.protocol === "https:" ? url.href : ""; }
    catch { return ""; }
  };

  let stories = [];
  let activeSlide = 0;
  let slideTimer = null;
  let hls = null;
  let lastStreamUrl = "";

  function urgencyScore(story) {
    if (Number.isFinite(Number(story.priority_score))) return Number(story.priority_score);
    const text = (story.headline + " " + story.category + " " + (story.excerpt || "")).toLowerCase();
    const rules = [
      [100, /\b(kidnap(ped|ping|pers)?|abduct(ed|ion|ors)?)\b/],
      [98, /\b(boko haram|iswap|terror(ism|ist)?|insurgenc(y|ies)|suicide bomb)/],
      [96, /\b(bomb(ing|ed)?|explosion|gunmen|armed attack|bandit(s|ry)?|hostage|ransom)/],
      [92, /\b(building collapse|plane crash|train crash|mass casualty|stampede|bridge collapse)/],
      [88, /\b(national emergency|state of emergency|evacuation|major flood|cholera outbreak|epidemic|pandemic)/],
      [78, /\b(violent unrest|riot|communal clash|ethnic clash|insurrection|curfew|civil unrest)/],
      [72, /\b(security alert|police operation|military operation|school attack|school abduction)/]
    ];
    for (const [score, pattern] of rules) if (pattern.test(text)) return score;
    return /security|crime|emergency|public safety|disaster/.test(String(story.category || "").toLowerCase()) ? 70 : 0;
  }

  function sortedStories(rows) {
    return [...(rows || [])].sort((a,b) =>
      urgencyScore(b) - urgencyScore(a) ||
      new Date(b.published_at || b.retrieved_at || 0) - new Date(a.published_at || a.retrieved_at || 0)
    );
  }

  async function getJson(url) {
    const response = await fetch(url, {cache:"no-store", headers:{"Accept":"application/json"}});
    if (!response.ok) throw new Error("Request unavailable (" + response.status + ")");
    return response.json();
  }

  function storyVisual(story) {
    const url = safeUrl(story.image_url);
    if (url) return '<img class="nf-slide-image" src="' + esc(url) + '" alt="" loading="lazy" referrerpolicy="no-referrer">';
    return '<div class="nf-slide-art" aria-hidden="true"><span>234</span><i></i><b></b></div>';
  }

  function storyCard(story, index) {
    const score = urgencyScore(story);
    const priority = score >= 90 ? '<span class="nf-story-priority">PRIORITY</span>' :
      score >= 70 ? '<span class="nf-story-high">HIGH PRIORITY</span>' : "";
    const url = "/article/" + encodeURIComponent(story.story_id);
    return '<a class="nf-slide" href="' + esc(url) + '" data-slide="' + index + '" aria-label="Read ' + esc(story.headline) + '">' +
      '<div class="nf-slide-visual nf-visual-' + (index % 4) + '">' + storyVisual(story) +
        '<span class="nf-slide-overline">234 NEWS <i>/</i> ' + esc(story.category || "News") + '</span>' +
        '<span class="nf-slide-number">0' + String(index + 1).padStart(2,"0") + '</span>' +
      '</div>' +
      '<div class="nf-slide-copy"><div class="nf-slide-meta">' + priority + '<span>' + esc(story.publisher || "234 News") + '</span><span>·</span><time>' + esc(dateLabel(story.published_at)) + '</time></div>' +
      '<h3>' + esc(story.headline) + '</h3><p>' + esc(story.excerpt || "Read the verified report and follow the source evidence.") + '</p>' +
      '<span class="nf-read-link">READ THE REPORT <b>↗</b></span></div></a>';
  }

  function renderCarousel() {
    const stage = $("nf-carousel-stage");
    const dots = $("nf-carousel-dots");
    if (!stage || !dots) return;
    if (!stories.length) {
      stage.innerHTML = '<div class="nf-radar-empty"><div class="nf-radar-orbit nf-orbit-one"></div><div class="nf-radar-orbit nf-orbit-two"></div><div class="nf-radar-core">234</div><span class="nf-radar-label">THE LIVE NEWS DESK</span><h3>No approved lead<br><em>at this moment.</em></h3><p>The newsroom feed is restricted to recent stories with supporting evidence, independent corroboration or primary confirmation, and editorial approval. We will not manufacture a headline to fill this space.</p><a href="/news">See the publication standard ↗</a></div>';
      dots.innerHTML = "";
      $("nf-slide-count").textContent = "AWAITING APPROVED REPORTS";
      return;
    }
    stage.innerHTML = stories.slice(0,8).map(storyCard).join("");
    dots.innerHTML = stories.slice(0,8).map((_,i) =>
      '<button type="button" data-slide-to="' + i + '" aria-label="Show story ' + (i+1) + '" class="' + (i===0?"active":"") + '"></button>'
    ).join("");
    activeSlide = 0;
    updateCarouselPosition();
    $("nf-slide-count").textContent = "01 / " + String(Math.min(stories.length,8)).padStart(2,"0");
  }

  function updateCarouselPosition() {
    const cards = [...document.querySelectorAll("#nf-carousel-stage .nf-slide")];
    if (!cards.length) return;
    const length = cards.length;
    cards.forEach((card,index) => {
      const delta = (index - activeSlide + length) % length;
      const state = delta === 0 ? "active" : delta === 1 ? "next" : delta === length-1 ? "prev" : "hidden";
      card.classList.remove("nf-active","nf-next","nf-prev","nf-hidden");
      card.classList.add("nf-" + state);
      card.setAttribute("aria-hidden", state === "active" ? "false" : "true");
      card.tabIndex = state === "active" ? 0 : -1;
    });
    document.querySelectorAll("#nf-carousel-dots button").forEach((dot,index) => {
      dot.classList.toggle("active", index === activeSlide);
      dot.setAttribute("aria-current", index === activeSlide ? "true" : "false");
    });
    $("nf-slide-count").textContent = String(activeSlide+1).padStart(2,"0") + " / " + String(length).padStart(2,"0");
  }

  function goToSlide(next) {
    const length = Math.min(stories.length,8);
    if (length < 2) return;
    activeSlide = (next + length) % length;
    updateCarouselPosition();
  }

  function startCarousel() {
    stopCarousel();
    if (stories.length > 1 && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      slideTimer = window.setInterval(() => {
        if (!document.hidden && !$("nf-carousel").matches(":hover")) goToSlide(activeSlide+1);
      }, 7600);
    }
  }
  function stopCarousel() { if (slideTimer) window.clearInterval(slideTimer); slideTimer = null; }

  function renderBreaking() {
    const top = stories.find(row => urgencyScore(row) >= 90);
    const wrap = $("nf-breaking-wrap");
    if (!wrap) return;
    if (!top) { wrap.hidden = true; return; }
    wrap.hidden = false;
    $("nf-breaking-headline").textContent = top.headline;
    $("nf-breaking-link").href = "/article/" + encodeURIComponent(top.story_id);
  }

  function renderTicker() {
    const label = $("nf-ticker-label");
    const track = $("nf-ticker-track");
    if (!track) return;
    if (!stories.length) {
      label.textContent = "NEWS DESK";
      track.innerHTML = '<span>No story has passed the public verification and editorial gate yet. The feed updates as approved reports become available.</span>';
      return;
    }
    const items = stories.slice(0,8);
    label.textContent = items.some(s=>urgencyScore(s)>=90) ? "PRIORITY" : "LATEST";
    track.innerHTML = items.map(s =>
      '<a href="/article/' + encodeURIComponent(s.story_id) + '">' +
      (urgencyScore(s)>=90 ? '<b>PRIORITY</b> ' : '') + esc(s.headline) + '</a><i>◆</i>'
    ).join("");
  }

  function renderLatest() {
    const target = $("nf-latest-grid");
    if (!target) return;
    if (!stories.length) {
      target.innerHTML = '<div class="nf-empty-card nf-wide-empty"><span>234 / EDITORIAL STANDARD</span><strong>No recent story has cleared publication.</strong><p>Research leads and unverified reports remain inside the newsroom. Only evidence-backed, editor-approved stories are shown to the public.</p><a href="/news">View the news desk ↗</a></div>';
      return;
    }
    target.innerHTML = stories.slice(0,6).map((story,index) => {
      const priority = urgencyScore(story);
      const image = safeUrl(story.image_url);
      const art = image
        ? '<div class="nf-latest-image"><img src="' + esc(image) + '" alt="" loading="lazy" referrerpolicy="no-referrer"></div>'
        : '<div class="nf-latest-image nf-latest-art nf-visual-' + (index%4) + '"><span>234</span></div>';
      return '<article class="nf-latest-card"><a href="/article/' + encodeURIComponent(story.story_id) + '">' +
        art + '<div class="nf-latest-copy"><div class="nf-latest-meta"><span>' + esc(story.category || "News") + '</span>' +
        (priority>=90 ? '<b>PRIORITY</b>' : priority>=70 ? '<b class="high">HIGH</b>' : '') +
        '</div><h3>' + esc(story.headline) + '</h3><p>' + esc(story.excerpt || "") + '</p>' +
        '<div class="nf-latest-foot"><span>' + esc(story.publisher || "234 News") + '</span><time>' + esc(dateLabel(story.published_at)) + '</time></div></div></a></article>';
    }).join("");
  }

  function updateClock() {
    const clock = $("nf-clock");
    if (clock) clock.textContent = new Date().toLocaleString("en-NG", {
      timeZone:"Africa/Lagos", weekday:"short", day:"2-digit", month:"short",
      hour:"2-digit", minute:"2-digit", hour12:false
    }) + " · WAT";
  }

  async function loadStories() {
    try {
      const rows = await getJson("/api/public/news?limit=60");
      stories = sortedStories(rows);
      renderCarousel(); renderLatest(); renderTicker(); renderBreaking(); startCarousel();
    } catch (error) {
      $("nf-carousel-stage").innerHTML = '<div class="nf-radar-empty"><span class="nf-radar-label">NEWS FEED UNAVAILABLE</span><h3>The public news feed<br>could not be reached.</h3><p>' + esc(error.message) + '</p><a href="/news">Open latest news ↗</a></div>';
      $("nf-latest-grid").innerHTML = '<div class="nf-empty-card nf-wide-empty"><strong>News feed temporarily unavailable.</strong><p>Try the latest news page again shortly.</p></div>';
    }
  }

  function stopPlayer() {
    if (hls) { hls.destroy(); hls = null; }
    const video = $("nf-live-video");
    if (!video) return;
    video.pause(); video.removeAttribute("src"); video.load();
    lastStreamUrl = "";
  }

  function playStream(url) {
    const video = $("nf-live-video");
    if (!video || !safeUrl(url)) return;
    if (video.canPlayType("application/vnd.apple.mpegurl")) {
      video.src = url; video.play().catch(() => {});
      lastStreamUrl = url; return;
    }
    if (window.Hls && Hls.isSupported()) {
      if (hls) hls.destroy();
      hls = new Hls({enableWorker:true,lowLatencyMode:true,backBufferLength:30});
      hls.loadSource(url); hls.attachMedia(video);
      hls.on(Hls.Events.MANIFEST_PARSED, () => video.play().catch(()=>{}));
      hls.on(Hls.Events.ERROR, (_event,data) => {
        if (data.fatal) {
          $("nf-live-state").textContent = "SIGNAL INTERRUPTED";
          $("nf-live-message").textContent = "The player lost its authorised stream.";
        }
      });
      lastStreamUrl = url;
    }
  }

  async function loadLive() {
    try {
      const live = await getJson("/api/broadcast/public/live");
      $("nf-live-title").textContent = live.title || "234 News Live";
      if (live.live && live.web_hls_url) {
        $("nf-live-overlay").classList.add("hidden");
        $("nf-live-state").textContent = "LIVE NOW";
        $("nf-live-description").textContent = "An authorised 234 News programme is on air.";
        $("nf-live-detail").textContent = live.youtube_watch_url ? "Website and YouTube link available" : "Website stream active";
        if (lastStreamUrl !== live.web_hls_url) playStream(live.web_hls_url);
      } else {
        $("nf-live-overlay").classList.remove("hidden");
        $("nf-live-state").textContent = live.status === "starting" ? "CONNECTING" : "OFF AIR";
        $("nf-live-message").textContent = live.status === "starting"
          ? "The authorised encoder is starting. It is not confirmed live yet."
          : "There is no authorised 234 News live programme at this moment.";
        $("nf-live-description").textContent = "When a broadcast is authorised and confirmed on air, the live player appears here.";
        $("nf-live-detail").textContent = live.status === "starting" ? "Broadcast starting" : "No live stream connected";
        if (live.status !== "starting") stopPlayer();
        else if (live.web_hls_url && lastStreamUrl !== live.web_hls_url) playStream(live.web_hls_url);
      }
    } catch (error) {
      $("nf-live-state").textContent = "STATUS UNAVAILABLE";
      $("nf-live-message").textContent = "The live broadcast status service could not be reached.";
      $("nf-live-overlay").classList.remove("hidden");
    }
  }

  async function loadVideos() {
    const target = $("nf-video-grid");
    try {
      const releases = await getJson("/api/broadcast/public/releases?limit=6");
      if (!releases.length) {
        target.innerHTML = '<div class="nf-empty-card nf-wide-empty"><span>234 / VIDEO LIBRARY</span><strong>No programme editions have been released yet.</strong><p>Approved recordings will appear here after production and editorial review.</p></div>';
        return;
      }
      target.innerHTML = releases.map((release,index) => {
        const destinations = release.destinations || [];
        const website = destinations.find(d=>d.destination==="website");
        const youtube = destinations.find(d=>d.destination==="youtube");
        return '<article class="nf-video-card"><div class="nf-video-art nf-visual-' + (index%4) + '"><span>234</span><i>▶</i><b>FULL EDITION</b></div><div class="nf-video-copy"><h3>' + esc(release.title) + '</h3><time>' + esc(dateLabel(release.published_at)) + '</time><div>' +
          (website && safeUrl(website.url) ? '<a href="' + esc(website.url) + '" target="_blank" rel="noopener">Watch on 234 ↗</a>' : '') +
          (youtube && safeUrl(youtube.url) ? '<a href="' + esc(youtube.url) + '" target="_blank" rel="noopener">YouTube ↗</a>' : '') +
          '</div></div></article>';
      }).join("");
    } catch (error) {
      target.innerHTML = '<div class="nf-empty-card nf-wide-empty"><strong>Programme library unavailable.</strong><p>' + esc(error.message) + '</p></div>';
    }
  }

  async function loadSchedule() {
    const target = $("nf-schedule-grid");
    try {
      const days = await getJson("/api/public/schedule");
      const today = new Date().toLocaleString("en-US",{timeZone:"Africa/Lagos",weekday:"long"});
      target.innerHTML = days.map(day => {
        const first = (day.slots || [])[0];
        const next = (day.slots || [])[1];
        return '<article class="nf-day-card ' + (day.day===today ? "today" : "") + '"><div><span>' + esc(day.day.slice(0,3).toUpperCase()) + '</span><b>' + String((day.slots||[]).length).padStart(2,"0") + '</b></div>' +
          (first ? '<strong>' + esc(first.programme) + '</strong><small>' + esc(first.start_time) + ' WAT · ' + esc(first.presenter || "Presenter pending") + '</small>' : '<strong>No published slot</strong><small>Schedule not available</small>') +
          (next ? '<p>Next: ' + esc(next.start_time) + ' · ' + esc(next.programme) + '</p>' : '') + '</article>';
      }).join("");
    } catch (error) {
      target.innerHTML = '<div class="nf-schedule-empty">The programme guide is unavailable: ' + esc(error.message) + '</div>';
    }
  }

  async function loadWhatsAppStatus() {
    try {
      const status = await getJson("/api/broadcast/whatsapp/channel-status");
      const target = $("nf-whatsapp-channel");
      const url = safeUrl(status.channel_url);
      if (url) {
        target.innerHTML = '<b>WA</b><a href="' + esc(url) + '" target="_blank" rel="noopener">WhatsApp Channel ↗</a><i>Channel link added · admin posting manual</i>';
      } else {
        target.innerHTML = '<b>WA</b>WhatsApp Channel <i>Not connected</i>';
      }
    } catch {
      $("nf-whatsapp-channel").innerHTML = '<b>WA</b>WhatsApp Channel <i>Not connected</i>';
    }
  }

  $("nf-prev").addEventListener("click",()=>{goToSlide(activeSlide-1);startCarousel();});
  $("nf-next").addEventListener("click",()=>{goToSlide(activeSlide+1);startCarousel();});
  $("nf-carousel-dots").addEventListener("click",event=>{
    const button=event.target.closest("[data-slide-to]");
    if(button){goToSlide(Number(button.dataset.slideTo));startCarousel();}
  });
  $("nf-carousel").addEventListener("mouseenter",stopCarousel);
  $("nf-carousel").addEventListener("mouseleave",startCarousel);
  $("nf-menu").addEventListener("click",()=>{
    const nav=$("nf-mobile-nav");
    const opened=nav.classList.toggle("open");
    $("nf-menu").setAttribute("aria-expanded",String(opened));
  });

  updateClock();
  window.setInterval(updateClock,30000);
  Promise.all([loadStories(),loadLive(),loadVideos(),loadSchedule(),loadWhatsAppStatus()]);
  window.setInterval(loadLive,15000);
  document.addEventListener("visibilitychange",()=>{ if(!document.hidden){loadLive();loadStories();} });
})();