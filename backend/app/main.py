from __future__ import annotations

import time
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.logger import log_event, new_request_id
from app.rag import answer_question, get_collection
from app.schemas import QueryRequest, QueryResponse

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
    try:
        response, _chunks, _ = answer_question(req.question, request_id=rid)
        log_event(
            rid,
            "api.query.response",
            elapsed_ms=int((time.time() - t0) * 1000),
            answer_chars=len(response.answer),
            citation_count=len(response.citations),
            confidence=round(response.confidence, 4),
        )
        return response
    except Exception as e:
        log_event(rid, "api.query.error", error=str(e))
        raise HTTPException(status_code=500, detail=f"RAG pipeline failure: {e}") from e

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
