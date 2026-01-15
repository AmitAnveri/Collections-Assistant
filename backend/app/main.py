from __future__ import annotations

import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.email_drafter import draft_email
from app.guardrails import apply_guardrails
from app.logger import log_event, new_request_id
from app.rag import answer_question, get_collection
from app.schemas import (
    DraftEmailRequest,
    EmailResponse,
    QueryRequest,
    QueryResponse,
)

DATA_ROOT = Path(__file__).resolve().parents[1] / "data"
PDF_SUBDIRS = ("invoices", "contracts")

app = FastAPI(title="Invoice-to-Collections RAG Agent")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health() -> dict:
    try:
        coll = get_collection()
        count = coll.count()
    except Exception as e:
        return {"status": "degraded", "error": str(e), "chroma_docs": 0}
    return {"status": "ok", "chroma_docs": count}

@app.post("/query", response_model=QueryResponse)
def query(req: QueryRequest) -> QueryResponse:
    rid = new_request_id()
    t0 = time.time()
    log_event(rid, "api.query.request", question=req.question)
    log_event(
        rid,
        "diag.api.request_payload",
        body_keys=sorted(req.model_dump().keys()),
        question_chars=len(req.question),
        note="if body_keys == ['question'] only, the frontend sent no conversation history",
    )
    try:
        response, chunks, _ = answer_question(req.question, request_id=rid)
        final = apply_guardrails(response, chunks, request_id=rid)
        log_event(
            rid,
            "api.query.response",
            elapsed_ms=int((time.time() - t0) * 1000),
            fallback_triggered=final.fallback_triggered,
            fallback_reason=final.fallback_reason,
            answer_chars=len(final.answer),
            citation_count=len(final.citations),
            confidence=round(final.confidence, 4),
        )
        return final
    except Exception as e:
        log_event(rid, "api.query.error", error=str(e))
        raise HTTPException(status_code=500, detail=f"RAG pipeline failure: {e}") from e

@app.post("/draft-email", response_model=EmailResponse)
def draft(req: DraftEmailRequest) -> EmailResponse:
    rid = new_request_id()
    t0 = time.time()
    log_event(rid, "api.draft_email.request", invoice_id=req.invoice_id)
    try:
        result = draft_email(req.invoice_id, request_id=rid)
        log_event(
            rid,
            "api.draft_email.response",
            elapsed_ms=int((time.time() - t0) * 1000),
            fallback_triggered=result.fallback_triggered,
            fallback_reason=result.fallback_reason,
            subject_chars=len(result.subject),
            body_chars=len(result.body),
        )
        return result
    except Exception as e:
        log_event(rid, "api.draft_email.error", error=str(e))
        raise HTTPException(status_code=500, detail=f"Email drafter failure: {e}") from e

@app.get("/files/{filename}")
def get_file(filename: str):
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=404, detail="Only PDF files are downloadable")
    if "/" in filename or "\\" in filename or ".." in filename:
        raise HTTPException(status_code=400, detail="Invalid filename")
    for sub in PDF_SUBDIRS:
        path = DATA_ROOT / sub / filename
        if path.is_file():
            return FileResponse(
                path,
                media_type="application/pdf",
                filename=filename,
            )
    raise HTTPException(status_code=404, detail="File not found")
