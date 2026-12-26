from __future__ import annotations

import re
from collections.abc import Iterable, Mapping


def apply_pronunciation_overrides(text: str, rules: Iterable[Mapping[str, str]]) -> str:
    """Apply reviewed readable pronunciation spellings to the spoken text.

    Rules are applied longest-first so a full name or place can be overridden
    before any individual token. Unicode word boundaries prevent substring
    replacements. The caller retains the original editorial script separately.
    """
    spoken = text
    validated = []
    for rule in rules:
        term = str(rule.get("term") or "").strip()
        pronunciation = str(rule.get("pronunciation_text") or "").strip()
        if term and pronunciation:
            validated.append((term, pronunciation))
    for term, pronunciation in sorted(validated, key=lambda item: len(item[0]), reverse=True):
        pattern = r"(?<!\w)" + re.escape(term) + r"(?!\w)"
        spoken = re.sub(
            pattern,
            lambda _match, value=pronunciation: value,
            spoken,
            flags=re.IGNORECASE,
        )
    return spoken
