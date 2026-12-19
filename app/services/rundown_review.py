from __future__ import annotations


def assess_rundown_readiness(rundown, segments: list, *, verified_article_ids: set[str],
                             full_text_article_ids: set[str], cleared_visual_ids: set[str],
                             interview_ready: bool) -> dict:
    """Strict segment-level preflight; never infers or records approval."""
    blockers: list[str] = []
    segment_results: list[dict] = []
    target = int(getattr(rundown, "target_duration_minutes", 0) or 0)
    total = sum(int(getattr(s, "duration_minutes", 0) or 0) for s in segments)
    if not segments:
        blockers.append("The rundown has no segments.")
    if target <= 0:
        blockers.append("The target programme duration is missing or invalid.")
    elif total != target:
        blockers.append(f"Segment timing totals {total} minutes, not the {target}-minute programme target.")
    shortage = max(target-total, 0)
    for segment in segments:
        issues: list[str] = []
        words = len((getattr(segment, "narration", "") or "").split())
        required_words = int(getattr(segment, "target_narration_words", 0) or 0)
        if required_words <= 0 or words < required_words:
            issues.append(f"Presenter narration is {words} words; at least {max(required_words, 1)} are required.")
        if not (getattr(segment, "transition_instructions", "") or "").strip():
            issues.append("Transition and production instructions are missing.")
        refs = {str(v) for v in (getattr(segment, "evidence_refs", None) or []) if v}
        if not refs:
            issues.append("No source-linked article evidence is attached.")
        else:
            missing = refs - verified_article_ids
            if missing:
                issues.append(f"{len(missing)} article reference(s) are not part of a verified story (corroborated or confirmed by primary evidence).")
            missing = refs - full_text_article_ids
            if missing:
                issues.append(f"{len(missing)} article reference(s) are feed summaries, too short, or unavailable as full text.")
        cues = getattr(segment, "visual_cues", None) or []
        if not cues:
            issues.append("No visual cue is specified.")
        for cue in cues:
            asset_id = cue.get("asset_id") if isinstance(cue, dict) else None
            if not asset_id:
                issues.append("A visual research gap remains; no actual cleared media asset is attached.")
            elif str(asset_id) not in cleared_visual_ids:
                issues.append("A visual asset is not event-specific, rights-cleared and approved for reuse.")
        title = (getattr(segment, "title", "") or "").casefold()
        if ("interview" in title or "discussion" in title) and not interview_ready:
            issues.append("This segment promises an interview/discussion but no confirmed, consented and technically ready guest is booked for this programme occurrence.")
        if issues:
            shortage += int(getattr(segment, "duration_minutes", 0) or 0)
        segment_results.append({"segment_id":getattr(segment,"id",None),"position":getattr(segment,"position",None),
            "title":getattr(segment,"title",""),"ready":not issues,"narration_words":words,
            "target_narration_words":required_words,"blockers":issues})
        blockers.extend(f"Segment {getattr(segment,'position','?')} — {getattr(segment,'title','Untitled')}: {issue}" for issue in issues)
    shortage = min(target, shortage) if target > 0 else shortage
    return {"ready":not blockers,"editorially_complete":not blockers,"broadcast_ready":False,
        "target_duration_minutes":target,"segment_total_minutes":total,"shortage_minutes":shortage,
        "blockers":blockers,"segments":segment_results}
