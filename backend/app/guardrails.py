from __future__ import annotations

import re

SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CC_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")

def luhn_valid(digits: str) -> bool:
    digits = re.sub(r"[^\d]", "", digits)
    if len(digits) < 13 or len(digits) > 19:
        return False
    total = 0
    for i, ch in enumerate(reversed(digits)):
        d = int(ch)
        if i % 2 == 1:
            d *= 2
            if d > 9:
                d -= 9
        total += d
    return total % 10 == 0

def redact_pii(text: str) -> str:
    text = SSN_RE.sub("[REDACTED]", text)

    def _cc_replace(m: re.Match) -> str:
        return "[REDACTED]" if luhn_valid(m.group(0)) else m.group(0)

    return CC_RE.sub(_cc_replace, text)
