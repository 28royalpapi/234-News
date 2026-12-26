"""Conservative, explainable newsroom priority scoring.

This ranks research leads; it never verifies a claim or grants publication approval.
"""
from __future__ import annotations

import re
from typing import Any

_RULES = (
    (100, "Kidnapping or abduction", re.compile(r"\b(kidnap(?:ped|ping|pers)?|abduct(?:ed|ion|ors)?)\b", re.I)),
    (98, "Terrorism or insurgency", re.compile(r"\b(boko\s+haram|iswap|terror(?:ist|ism)?|insurgenc(?:y|ies)|suicide\s+bomb(?:er|ing)?)\b", re.I)),
    (96, "Armed attack or bombing", re.compile(r"\b(bomb(?:ing|ed)?|explosion|gunmen|armed\s+attack|mass\s+shooting|bandit(?:s|ry)?|hostage(?:s)?|ransom)\b", re.I)),
    (92, "Major public-safety incident", re.compile(r"\b(building\s+collapse|plane\s+crash|train\s+crash|multiple\s+fatalit(?:y|ies)|mass\s+casualt(?:y|ies)|stampede|bridge\s+collapse)\b", re.I)),
    (88, "National emergency or disaster", re.compile(r"\b(national\s+emergency|state\s+of\s+emergency|evacuation|major\s+flood|cholera\s+outbreak|epidemic|pandemic|disease\s+outbreak)\b", re.I)),
    (78, "Violent unrest or serious conflict", re.compile(r"\b(violent\s+unrest|riot(?:s|ing)?|communal\s+clash(?:es)?|ethnic\s+clash(?:es)?|insurrection|curfew|civil\s+unrest)\b", re.I)),
    (72, "Security or public-safety desk priority", re.compile(r"\b(security\s+alert|police\s+operation|military\s+operation|missing\s+children|school\s+attack|school\s+abduction)\b", re.I)),
)

def score_news_urgency(headline: str, body: str = "", category: str = "") -> dict[str, Any]:
    """Score a lead for newsroom attention, not truth or broadcast readiness."""
    text = " ".join((str(headline or ""), str(body or "")[:6000], str(category or "")))
    matches = [(score, label) for score, label, pattern in _RULES if pattern.search(text)]
    score = max((item[0] for item in matches), default=0)
    reasons = list(dict.fromkeys(label for _, label in sorted(matches, reverse=True)))
    category_text = str(category or "").lower()
    if score < 70 and re.search(r"\b(security|crime|emergency|public safety|disaster)\b", category_text):
        score = 70
        reasons = ["Security and public-safety desk priority"]
    tier = "critical" if score >= 90 else "high" if score >= 70 else "standard"
    return {
        "score": score,
        "tier": tier,
        "reason": "; ".join(reasons) if reasons else "No emergency-language trigger",
        "matched_terms": reasons,
    }
