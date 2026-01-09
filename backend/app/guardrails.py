from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

from app.logger import log_event, new_request_id
from app.schemas import Citation, QueryResponse

VENDORS_PATH = Path(__file__).resolve().parents[1] / "data" / "vendors.json"

INVOICE_RE = re.compile(r"\bINV-\d{4,}\b")
MONEY_RE = re.compile(r"\$[\d,]+(?:\.\d{2})?")
SSN_RE = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")
CC_RE = re.compile(r"\b(?:\d[ -]?){13,19}\b")

UNVERIFIABLE_ANSWER = (
    "I cannot answer this confidently — one or more facts in my draft response could not be verified "
    "against the source documents."
)

@lru_cache(maxsize=1)
def known_vendors() -> list[str]:
    if not VENDORS_PATH.exists():
        return []
    return json.loads(VENDORS_PATH.read_text())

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

def _retrieved_blob(chunks: list[dict]) -> str:
    parts: list[str] = []
    for c in chunks:
        parts.append(c.get("text", ""))
        meta = c.get("metadata", {}) or {}
        parts.append(meta.get("vendor", "") or "")
        parts.append(meta.get("invoice_id", "") or "")
    return " ||| ".join(parts)

def validate_citations(answer: str, chunks: list[dict]) -> tuple[bool, list[str]]:
    blob = _retrieved_blob(chunks)
    unverifiable: list[str] = []

    for inv in INVOICE_RE.findall(answer):
        if inv not in blob:
            unverifiable.append(inv)

    for amt in MONEY_RE.findall(answer):
        normalized = amt.replace(",", "")
        if amt not in blob and normalized not in blob.replace(",", ""):
            unverifiable.append(amt)

    for vendor in known_vendors():
        if vendor and vendor in answer and vendor not in blob:
            unverifiable.append(vendor)

    return len(unverifiable) == 0, unverifiable

def apply_guardrails(
    response: QueryResponse,
    chunks: list[dict],
    request_id: str | None = None,
) -> QueryResponse:
    rid = request_id or new_request_id()

    if response.fallback_triggered:
        log_event(rid, "guardrails.skip", reason="fallback_already_triggered", existing_reason=response.fallback_reason)
        response.answer = redact_pii(response.answer)
        return response

    extracted_invoices = INVOICE_RE.findall(response.answer)
    extracted_amounts = MONEY_RE.findall(response.answer)
    extracted_vendors = [v for v in known_vendors() if v and v in response.answer]

    valid, unverifiable = validate_citations(response.answer, chunks)
    log_event(
        rid,
        "guardrails.citation_validation",
        extracted_invoice_ids=extracted_invoices,
        extracted_dollar_amounts=extracted_amounts,
        extracted_vendor_names=extracted_vendors,
        unverifiable_spans=unverifiable,
        passed=valid,
    )

    if not valid:
        log_event(rid, "guardrails.fallback", reason="unverifiable_claim", spans=unverifiable)
        return QueryResponse(
            answer=UNVERIFIABLE_ANSWER,
            citations=[],
            confidence=response.confidence,
            fallback_triggered=True,
            fallback_reason=f"unverifiable_claim: {', '.join(unverifiable[:5])}",
        )

    redacted_answer = redact_pii(response.answer)
    if redacted_answer != response.answer:
        log_event(rid, "guardrails.pii_redacted", chars_before=len(response.answer), chars_after=len(redacted_answer))
    response.answer = redacted_answer
    response.citations = [
        Citation(
            source_file=c.source_file,
            invoice_id=c.invoice_id,
            snippet=redact_pii(c.snippet),
        )
        for c in response.citations
    ]
    log_event(rid, "guardrails.pass", citations_returned=len(response.citations))
    return response
