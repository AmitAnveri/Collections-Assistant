from __future__ import annotations

import csv
import json
import re
from datetime import date
from pathlib import Path
from typing import Any

from app.guardrails import redact_pii, validate_citations
from app.llm import generate_json
from app.logger import log_event, new_request_id
from app.prompts.system import EMAIL_SYSTEM_PROMPT
from app.rag import get_collection
from app.schemas import EmailResponse

DATA = Path(__file__).resolve().parents[1] / "data"
PAYMENTS_CSV = DATA / "payments.csv"
DISPUTES_CSV = DATA / "disputes.csv"

DUE_RE = re.compile(r"Due Date:\s*(\d{4}-\d{2}-\d{2})")
TOTAL_RE = re.compile(r"TOTAL\s*\$?([\d,]+\.\d{2})")
TERMS_RE = re.compile(r"Payment Terms:\s*(Net-\d+)")

EMAIL_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "subject": {"type": "string"},
        "body": {"type": "string"},
        "grounded_facts": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["subject", "body", "grounded_facts"],
}

INGEST_DATE = date(2026, 1, 14)

def _gather_invoice_chunks(invoice_id: str) -> list[dict]:
    coll = get_collection()
    res = coll.get(where={"invoice_id": invoice_id})
    out: list[dict] = []
    for i, doc in enumerate(res["documents"]):
        out.append({
            "text": doc,
            "metadata": res["metadatas"][i],
            "id": res["ids"][i],
        })
    return out

def _payment_status(invoice_id: str) -> str | None:
    if not PAYMENTS_CSV.exists():
        return None
    with PAYMENTS_CSV.open() as f:
        for row in csv.DictReader(f):
            if row["invoice_id"] == invoice_id:
                return row["paid_date"] or None
    return None

def _disputes_for(invoice_id: str) -> list[dict]:
    if not DISPUTES_CSV.exists():
        return []
    out = []
    with DISPUTES_CSV.open() as f:
        for row in csv.DictReader(f):
            if row["invoice_id"] == invoice_id:
                out.append(row)
    return out

def build_facts(invoice_id: str) -> dict | None:
    chunks = _gather_invoice_chunks(invoice_id)
    invoice_chunks = [c for c in chunks if c["metadata"].get("doc_type") == "invoice"]
    if not invoice_chunks:
        return None

    full_text = "\n".join(c["text"] for c in invoice_chunks)
    vendor = invoice_chunks[0]["metadata"].get("vendor", "")
    days_overdue = invoice_chunks[0]["metadata"].get("days_overdue", -1)
    paid = invoice_chunks[0]["metadata"].get("paid", False)

    due_match = DUE_RE.search(full_text)
    total_match = TOTAL_RE.search(full_text)
    terms_match = TERMS_RE.search(full_text)

    paid_date = _payment_status(invoice_id)
    disputes = _disputes_for(invoice_id)

    facts = {
        "invoice_id": invoice_id,
        "vendor": vendor,
        "due_date": due_match.group(1) if due_match else None,
        "total_amount": f"${total_match.group(1)}" if total_match else None,
        "payment_terms": terms_match.group(1) if terms_match else None,
        "days_overdue": days_overdue if days_overdue >= 0 else None,
        "paid": paid,
        "paid_date": paid_date,
        "open_disputes": [
            {"reason": d["dispute_reason"], "status": d["status"], "filed": d["dispute_date"]}
            for d in disputes if d["status"] in ("open", "under_review")
        ],
        "today": INGEST_DATE.isoformat(),
    }
    return facts

def draft_email(invoice_id: str, request_id: str | None = None) -> EmailResponse:
    facts = build_facts(invoice_id)
    if facts is None:
        return EmailResponse(
            subject=f"Re: {invoice_id}",
            body="",
            grounded_facts=[],
            fallback_triggered=True,
            fallback_reason=f"invoice_not_found: {invoice_id}",
        )

    user_prompt = (
        "Draft a polite collections email using ONLY these facts:\n\n"
        + json.dumps(facts, indent=2, default=str)
    )
    raw = generate_json(EMAIL_SYSTEM_PROMPT, user_prompt, EMAIL_SCHEMA)

    fact_blob = json.dumps(facts, default=str)
    fake_chunks = [{"text": fact_blob, "metadata": {"vendor": facts["vendor"], "invoice_id": invoice_id}}]
    full_email = (raw.get("subject") or "") + "\n" + (raw.get("body") or "")
    valid, unverifiable = validate_citations(full_email, fake_chunks)

    if not valid:
        return EmailResponse(
            subject=f"Re: {invoice_id}",
            body="",
            grounded_facts=[],
            fallback_triggered=True,
            fallback_reason=f"unverifiable_claim: {', '.join(unverifiable[:5])}",
        )

    return EmailResponse(
        subject=redact_pii(raw.get("subject", "")),
        body=redact_pii(raw.get("body", "")),
        grounded_facts=raw.get("grounded_facts", []),
        fallback_triggered=False,
    )
