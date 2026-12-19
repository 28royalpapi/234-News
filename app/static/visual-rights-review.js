async function refreshVisualRightsAudit() {
  const root = document.getElementById("visual-rights-register");
  if (!root) return;
  try {
    const assets = await api("/api/visual-assets");
    root.innerHTML = assets.length ? assets.map(asset => {
      const status = asset.reuse_approved ? "Rights approved for reuse" : "Not cleared for broadcast";
      const use = asset.illustrative_only ? "Illustrative only" : "Potential event-specific media";
      return '<article class="article-row visual-rights-item" data-asset-id="'+esc(asset.id)+'">'+
        '<div class="article-main"><strong>'+esc(asset.story_headline || asset.description || "Unlinked visual candidate")+'</strong>'+
        '<div class="article-meta">'+esc(asset.media_type)+' · '+esc(status)+' · '+esc(use)+'</div>'+
        '<p class="muted small">'+esc(asset.description || "")+'</p>'+
        '<p class="muted small">Creator: '+esc(asset.creator || "Not supplied")+
        ' · Location: '+esc(asset.location || "Not supplied")+
        ' · Event date: '+esc(asset.published_at || "Not supplied")+'</p>'+
        '<p class="muted small">Licence: '+esc(asset.licence_status || "Unknown")+
        ' · Attribution: '+esc(asset.attribution_requirements || "Not supplied")+'</p>'+
        '<p><a href="'+esc(asset.source_page_url || asset.source_url)+'" target="_blank" rel="noopener noreferrer">Inspect original source page</a>'+
        (asset.license_url ? ' · <a href="'+esc(asset.license_url)+'" target="_blank" rel="noopener noreferrer">Licence terms</a>' : '')+'</p>'+
        '<div class="button-row">'+
        (asset.reuse_approved
          ? '<button class="button button-secondary revoke-visual-rights" data-id="'+esc(asset.id)+'" type="button">Revoke clearance</button>'
          : '<button class="button button-primary clear-visual-rights" data-id="'+esc(asset.id)+'" type="button">Review and clear rights</button>')+
        '<button class="button button-secondary visual-rights-history" data-id="'+esc(asset.id)+'" type="button">View rights audit</button>'+
        '</div><div class="visual-rights-history-panel" id="visual-rights-history-'+esc(asset.id)+'"></div></div></article>';
    }).join("") : '<div class="empty-state">No visual candidates are stored. Rights cannot be cleared without a specific file source and licence.</div>';
  } catch(error) {
    root.textContent = "Could not load the visual rights register: " + error.message;
  }
}

document.addEventListener("click", async event => {
  const clear = event.target.closest(".clear-visual-rights");
  const revoke = event.target.closest(".revoke-visual-rights");
  const historyButton = event.target.closest(".visual-rights-history");
  if (clear || revoke) {
    const button = clear || revoke;
    const row = button.closest("[data-asset-id]");
    const assetId = button.dataset.id;
    const reviewer = window.prompt("Enter the responsible editor's name:");
    if (!reviewer || !reviewer.trim()) return;
    const note = window.prompt(
      clear
        ? "Record exactly what you checked: the specific source page, the licence permissions, commercial/derivative restrictions and attribution conditions."
        : "Explain why the previous rights clearance is being revoked."
    );
    if (!note || note.trim().length < 10) {
      showToast("A detailed rights review note is required.");
      return;
    }
    let body;
    if (clear) {
      const allowed = ["permission_granted","public_domain","cc_by","cc_by_sa","licensed"];
      const licence = window.prompt("Enter the verified reuse category: "+allowed.join(", "), "cc_by");
      if (!allowed.includes((licence || "").trim())) {
        showToast("The licence category is not accepted for broadcast clearance. The asset remains uncleared.");
        return;
      }
      const assetList = await api("/api/visual-assets");
      const asset = assetList.find(item => item.id === assetId);
      if (!asset) { showToast("Visual asset not found."); return; }
      const sourcePage = window.prompt("Confirm the exact original file/source page URL:", asset.source_page_url || "");
      if (!sourcePage || !sourcePage.startsWith("https://")) {
        showToast("A public HTTPS source page is required. The asset remains uncleared.");
        return;
      }
      const licenseUrl = licence === "permission_granted"
        ? (asset.license_url || "")
        : window.prompt("Confirm the URL containing the actual licence terms:", asset.license_url || "");
      if (licence !== "permission_granted" && (!licenseUrl || !licenseUrl.startsWith("https://"))) {
        showToast("A public HTTPS licence URL is required. The asset remains uncleared.");
        return;
      }
      const attribution = window.prompt("Enter the exact attribution required by the licence:", asset.attribution_requirements || "");
      if (!attribution || attribution.trim().length < 5) {
        showToast("Attribution requirements must be recorded. The asset remains uncleared.");
        return;
      }
      if (!window.confirm("You have personally checked the actual licence and attribution for this exact file. Clear it for reuse?")) return;
      body = {
        reuse_approved:true, licence_status:licence, source_page_url:sourcePage,
        license_url:licenseUrl, attribution_requirements:attribution.trim(),
        reviewed_by:reviewer.trim(), review_note:note.trim()
      };
    } else {
      if (!window.confirm("Revoke broadcast reuse clearance for this visual asset?")) return;
      body = {reuse_approved:false,reviewed_by:reviewer.trim(),review_note:note.trim()};
    }
    button.disabled = true;
    try {
      const result = await api("/api/visual-assets/"+encodeURIComponent(assetId), {
        method:"PATCH", body:JSON.stringify(body)
      });
      showToast(result.reuse_approved ? "Rights review recorded. Check whether the asset is still marked illustrative-only." : "Rights clearance revoked.");
      await refreshVisualRightsAudit();
    } catch(error) {
      showToast("Rights review was not saved: " + error.message);
    } finally {
      button.disabled = false;
    }
    return;
  }
  if (historyButton) {
    const assetId = historyButton.dataset.id;
    const target = document.getElementById("visual-rights-history-"+assetId);
    if (!target) return;
    historyButton.disabled = true;
    try {
      const rows = await api("/api/visual-assets/"+encodeURIComponent(assetId)+"/rights-history");
      target.innerHTML = rows.length ? rows.map(item =>
        '<div class="notice"><strong>'+esc(item.decision.toUpperCase())+'</strong> · '+esc(item.reviewer)+' · '+esc(item.created_at)+
        '<p>'+esc(item.review_note)+'</p><small>Licence: '+esc(item.licence_status || "Unknown")+
        ' · Illustrative only: '+(item.illustrative_only ? "Yes" : "No")+'</small></div>'
      ).join("") : '<p class="muted small">No rights review has been recorded for this asset.</p>';
    } catch(error) {
      target.textContent = "Could not load rights history: "+error.message;
    } finally {
      historyButton.disabled = false;
    }
  }
});
document.addEventListener("DOMContentLoaded", () => refreshVisualRightsAudit());
