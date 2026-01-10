from __future__ import annotations

import json
from pathlib import Path

import pytest

from app import guardrails
from app.guardrails import (
    apply_guardrails,
    luhn_valid,
    redact_pii,
    validate_citations,
)
from app.schemas import Citation, QueryResponse

@pytest.fixture(autouse=True)
def _vendors(tmp_path, monkeypatch):
    vendors_file = tmp_path / "vendors.json"
    vendors_file.write_text(json.dumps(["Acme Corp", "Globex Inc"]))
    monkeypatch.setattr(guardrails, "VENDORS_PATH", vendors_file)
    guardrails.known_vendors.cache_clear()
    yield
    guardrails.known_vendors.cache_clear()

def chunk(text: str, meta: dict | None = None) -> dict:
    return {"text": text, "metadata": meta or {}}

def test_redact_ssn():
    assert redact_pii("SSN is 123-45-6789 here") == "SSN is [REDACTED] here"

def test_redact_credit_card():

    assert "[REDACTED]" in redact_pii("card 4242 4242 4242 4242")

    out = redact_pii("not a card 1234 5678 9012 3456")
    assert "[REDACTED]" not in out

def test_luhn():
    assert luhn_valid("4242424242424242")
    assert not luhn_valid("1234567890123456")

def test_citation_valid_invoice_and_amount():
    chunks = [chunk("Invoice INV-1003 for $1,234.56 from Acme Corp.", {"vendor": "Acme Corp", "invoice_id": "INV-1003"})]
    valid, bad = validate_citations("INV-1003 totals $1,234.56", chunks)
    assert valid
    assert bad == []

def test_citation_catches_fabricated_invoice():
    chunks = [chunk("Real invoice INV-1003 here.", {})]
    valid, bad = validate_citations("Per INV-9999 the amount is due.", chunks)
    assert not valid
    assert "INV-9999" in bad

def test_citation_catches_fabricated_vendor():
    chunks = [chunk("This is about Acme Corp.", {"vendor": "Acme Corp"})]
    valid, bad = validate_citations("Globex Inc owes us money.", chunks)
    assert not valid
    assert "Globex Inc" in bad

def test_citation_catches_fabricated_amount():
    chunks = [chunk("Total $500.00", {})]
    valid, bad = validate_citations("The amount is $999.99", chunks)
    assert not valid
    assert "$999.99" in bad

def test_apply_guardrails_passes_clean_answer():
    chunks = [chunk("INV-1003 from Acme Corp totals $500.00", {"vendor": "Acme Corp", "invoice_id": "INV-1003"})]
    resp = QueryResponse(
        answer="INV-1003 totals $500.00",
        citations=[Citation(source_file="INV-1003.pdf", invoice_id="INV-1003", snippet="...")],
    )
    out = apply_guardrails(resp, chunks)
    assert not out.fallback_triggered
    assert out.answer == "INV-1003 totals $500.00"

def test_apply_guardrails_blocks_unverifiable():
    chunks = [chunk("INV-1003 from Acme Corp totals $500.00", {"vendor": "Acme Corp"})]
    resp = QueryResponse(answer="Per INV-7777 the total is $500.00")
    out = apply_guardrails(resp, chunks)
    assert out.fallback_triggered
    assert "INV-7777" in (out.fallback_reason or "")

def test_apply_guardrails_preserves_existing_fallback():
    resp = QueryResponse(
        answer="That question is outside the scope of this assistant.",
        fallback_triggered=True,
        fallback_reason="out_of_scope",
    )
    out = apply_guardrails(resp, chunks=[])
    assert out.fallback_triggered
    assert out.fallback_reason == "out_of_scope"
