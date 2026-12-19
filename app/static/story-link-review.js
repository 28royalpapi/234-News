async function refreshStoryLinkCandidates() {
  const root = document.getElementById("story-link-review-list");
  if (!root) return;
  try {
    const rows = await api("/api/story-link-candidates?status=pending_review&limit=100");
    root.innerHTML = rows.length ? rows.map(row => {
      const existing = Array.isArray(row.existing_reporting) ? row.existing_reporting : [];
      const existingHtml = existing.length
        ? '<ul class="candidate-existing-reports">'+existing.map(report => {
            const relation = report.same_reporting_group
              ? '<strong>Same publisher / syndication group</strong>'
              : 'Different known publisher group; original reporting still needs editor review';
            return '<li><strong>'+esc(report.source_name)+'</strong> · '+esc(report.title)+
              '<div class="muted small">'+esc(report.evidence_role)+' · '+
              esc(report.publisher_host || 'publisher host unknown')+' · '+relation+'</div>'+
              (report.original_url
                ? '<a href="'+esc(report.original_url)+'" target="_blank" rel="noopener noreferrer">Open attached report</a>'
                : '')+'</li>';
          }).join("")+'</ul>'
        : '<p class="muted small">No supporting or primary article is attached to this dossier yet.</p>';
      const candidateOrigin = row.candidate_original_publisher_host
        ? ' · Original publisher: '+esc(row.candidate_original_publisher_host)
        : '';
      const candidateHost = row.candidate_publisher_host
        ? esc(row.candidate_publisher_host)
        : 'publisher host unknown';
      const fullTextNotice = row.candidate_is_full_text
        ? 'Full article text is available for editorial review.'
        : 'This is a feed summary or incomplete article and cannot corroborate a story.';
      return '<article class="article-row" data-candidate-id="'+esc(row.id)+'"><div class="article-main">'+
        '<strong>'+esc(row.candidate_story_headline)+'</strong>'+
        '<div class="article-meta">Possible additional report · '+esc(row.source_name)+' · match '+Number(row.match_score)+'/100</div>'+
        '<p><strong>Other source headline:</strong> '+esc(row.candidate_article_title)+'</p>'+
        '<p class="muted small">'+esc(row.match_reason)+'</p>'+
        '<section class="candidate-source-comparison"><strong>Reports already attached to this story</strong>'+
        existingHtml+'</section>'+
        '<p><strong>Candidate publisher:</strong> '+esc(row.publisher || row.source_name)+' · '+candidateHost+candidateOrigin+'</p>'+
        '<p class="muted small">'+fullTextNotice+'</p>'+
        '<p class="muted small">A different website is not proof of independent reporting. Check the full original article for copied or syndicated material before treating it as corroboration.</p>'+
        '<p><a href="'+esc(row.original_url)+'" target="_blank" rel="noopener noreferrer">Open original candidate article</a> · Published '+esc(row.published_at || "date not supplied")+'</p>'+
        '<label>Evidence role<select class="story-link-role"><option value="supporting">Supporting evidence</option><option value="primary">Primary evidence (registered regulator/institution only)</option><option value="contradictory">Contradictory evidence</option><option value="context">Context only</option></select></label>'+
        '<label>Editorial review note<textarea class="story-link-note" rows="2" minlength="10" placeholder="Explain why this is or is not the same event"></textarea></label>'+
        '<label class="candidate-independence-check"><input type="checkbox" class="story-link-independence-confirmed"> I opened the original article and checked that supporting/primary reporting is not copied or syndicated from another report.</label>'+
        '<div class="button-row"><button class="button button-primary accept-story-link" type="button">Link as evidence</button><button class="button button-secondary reject-story-link" type="button">Reject match</button></div>'+
        '</div></article>';
    }).join("") : '<div class="empty-state">There are no pending cross-source story-link suggestions. A match suggestion is never automatic corroboration.</div>';
  } catch (error) {
    root.textContent = "Could not load story-link candidates: " + error.message;
  }
}
document.addEventListener("click", async event => {
  const accept = event.target.closest(".accept-story-link");
  const reject = event.target.closest(".reject-story-link");
  const button = accept || reject;
  if (!button) return;
  const row = button.closest("[data-candidate-id]");
  const note = row.querySelector(".story-link-note").value.trim();
  const editor = window.prompt("Enter the editor's name reviewing this source link:");
  if (!editor || !editor.trim()) return;
  if (note.length < 10) {
    showToast("Add an editorial note explaining the evidence decision.");
    return;
  }
  const decision = accept ? "accept" : "reject";
  const evidenceRole = row.querySelector(".story-link-role").value;
  const independenceConfirmed = row.querySelector(".story-link-independence-confirmed").checked;
  if (accept && ["supporting", "primary"].includes(evidenceRole) && !independenceConfirmed) {
    showToast("Confirm that you checked the original article is not copied or syndicated before linking supporting or primary evidence.");
    return;
  }
  if (accept && !window.confirm("Link this article to the story dossier? Confirm that it reports the same event and that its reporting origin has been checked.")) return;
  button.disabled = true;
  try {
    const result = await api("/api/story-link-candidates/"+encodeURIComponent(row.dataset.candidateId)+"/review", {
      method:"POST",
      body:JSON.stringify({
        decision,
        reviewed_by:editor.trim(),
        review_note:note,
        evidence_role:evidenceRole,
        publisher_independence_confirmed:independenceConfirmed
      })
    });
    showToast(decision === "accept"
      ? "Evidence linked. Current status: "+result.verification_status+" ("+result.independent_source_groups+" independent source groups). Editorial approval remains required."
      : "Suggested match rejected. Existing verification status was left unchanged.");
    await refreshStoryLinkCandidates();
    if (typeof refresh === "function") await refresh();
  } catch (error) {
    showToast("Evidence review failed: "+error.message);
  } finally {
    button.disabled = false;
  }
});
document.addEventListener("DOMContentLoaded", () => refreshStoryLinkCandidates());
