from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import chromadb
from chromadb.config import Settings

from app.llm import embed_query, generate_json
from app.logger import log_event, new_request_id
from app.prompts.system import QA_SYSTEM_PROMPT
from app.schemas import (
    NO_DATA_MESSAGE,
    SCOPE_VIOLATION_TOKEN,
    Citation,
    LLMOutput,
    QueryResponse,
)

CHROMA_DIR = Path(__file__).resolve().parents[1] / "data" / "chroma"
COLLECTION = "collections_corpus"
TOP_K = 5

LLM_OUTPUT_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "answer": {"type": "string"},
        "source_files": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["answer", "source_files"],
}

def get_collection():
    client = chromadb.PersistentClient(
        path=str(CHROMA_DIR),
        settings=Settings(anonymized_telemetry=False),
    )
    return client.get_collection(COLLECTION)

def retrieve_top_k(
    question: str,
    k: int = TOP_K,
    where: dict | None = None,
    request_id: str | None = None,
) -> list[dict]:
    rid = request_id or new_request_id()
    coll = get_collection()
    log_event(rid, "embed_query.start", question_chars=len(question))
    qvec = embed_query(question)
    log_event(rid, "embed_query.done", embedding_dim=len(qvec))
    log_event(rid, "chroma_query.start", k=k, where=where, total_docs_in_collection=coll.count())
    res = coll.query(
        query_embeddings=[qvec],
        n_results=k,
        where=where,
    )
    chunks: list[dict] = []
    for i in range(len(res["ids"][0])):
        chunks.append({
            "id": res["ids"][0][i],
            "text": res["documents"][0][i],
            "metadata": res["metadatas"][0][i],
            "distance": res["distances"][0][i] if res.get("distances") else None,
        })
    log_event(
        rid,
        "chroma_query.done",
        retrieved_count=len(chunks),
        summary=[
            {
                "id": c["id"],
                "distance": round(c["distance"], 4) if c["distance"] is not None else None,
                "doc_type": c["metadata"].get("doc_type"),
                "invoice_id": c["metadata"].get("invoice_id"),
                "vendor": c["metadata"].get("vendor"),
                "paid": c["metadata"].get("paid"),
                "days_overdue": c["metadata"].get("days_overdue"),
                "source_file": c["metadata"].get("source_file"),
            }
            for c in chunks
        ],
    )
    log_event(
        rid,
        "diag.retrieve.chunks_detail",
        chunks=[
            {
                "rank": i,
                "id": c["id"],
                "distance": round(c["distance"], 4) if c["distance"] is not None else None,
                "doc_type": c["metadata"].get("doc_type"),
                "invoice_id": c["metadata"].get("invoice_id"),
                "vendor": c["metadata"].get("vendor"),
                "paid": c["metadata"].get("paid"),
                "days_overdue": c["metadata"].get("days_overdue"),
                "source_file": c["metadata"].get("source_file"),
                "text_preview": c["text"][:200].replace("\n", " "),
            }
            for i, c in enumerate(chunks)
        ],
    )
    return chunks

def _format_context(chunks: list[dict]) -> str:
    blocks = []
    for c in chunks:
        meta = c["metadata"]
        blocks.append(
            f"Source: {meta.get('source_file')}\n"
            f"doc_type: {meta.get('doc_type')} | invoice_id: {meta.get('invoice_id') or 'N/A'} | vendor: {meta.get('vendor') or 'N/A'}\n"
            f"---\n{c['text']}\n"
        )
    return "\n\n".join(blocks)

def _confidence(chunks: list[dict], request_id: str | None = None) -> float:
    if not chunks or chunks[0].get("distance") is None:
        if request_id:
            log_event(request_id, "diag.confidence.computed", top_distance=None, confidence=0.0)
        return 0.0
    top = chunks[0]["distance"]
    val = max(0.0, min(1.0, 1.0 - top))
    if request_id:
        distances = [c.get("distance") for c in chunks if c.get("distance") is not None]
        log_event(
            request_id,
            "diag.confidence.computed",
            top_distance=round(top, 4),
            confidence=round(val, 4),
            all_distances=[round(d, 4) for d in distances],
            distance_spread=round(max(distances) - min(distances), 4) if distances else 0.0,
            note="confidence = 1 - top_distance; not calibrated against answer quality",
        )
    return val

def _diag_counterfactual(question: str, request_id: str) -> None:
    coll = get_collection()
    q_lower = question.lower()

    if re.search(r"\b(all|every|list|how many)\b", q_lower) and (
        "unpaid" in q_lower or "haven't paid" in q_lower or "havent paid" in q_lower or "not paid" in q_lower
    ):
        res = coll.get(where={"$and": [{"paid": False}, {"doc_type": "invoice"}]})
        invoice_ids = sorted({m.get("invoice_id") for m in res["metadatas"] if m.get("invoice_id")})
        vendors = sorted({m.get("vendor") for m in res["metadatas"] if m.get("vendor")})
        log_event(
            request_id,
            "diag.counterfactual.unpaid_invoices",
            total_chunks_matching=len(res["ids"]),
            distinct_invoice_count=len(invoice_ids),
            distinct_vendor_count=len(vendors),
            invoice_ids=invoice_ids,
            vendors=vendors,
            note="metadata-only fetch via coll.get(where={paid:False, doc_type:invoice}); shows what dense retrieval missed due to TOP_K=5",
        )

    ids_raw = re.findall(r"INV[\s-]?(\d{4,})", question)
    if ids_raw:
        canonical = [f"INV-{i}" for i in ids_raw]
        res = coll.get(where={"invoice_id": {"$in": canonical}})
        found = sorted({m.get("invoice_id") for m in res["metadatas"]})
        missing = [c for c in canonical if c not in found]
        log_event(
            request_id,
            "diag.counterfactual.multi_entity",
            requested_count=len(canonical),
            requested=canonical,
            found_in_db=found,
            missing_in_db=missing,
            chunks_available_via_metadata=len(res["ids"]),
            note=(
                "user requested N invoices; metadata fetch finds all M of them in DB regardless of count, "
                "but dense retrieval still capped at TOP_K=5 chunks"
            ),
        )

    month_match = re.search(
        r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\b",
        q_lower,
    )
    year_match = re.search(r"\b(202\d)\b", question)
    if month_match and year_match:
        log_event(
            request_id,
            "diag.counterfactual.date_query",
            month_token=month_match.group(1),
            year_token=year_match.group(1),
            note=(
                "no paid_month / paid_year metadata field exists at ingest (see scripts/ingest.py:143-157); "
                "only `paid: bool` is indexed. date-range queries must rely on embedding similarity, which is weak for dates."
            ),
        )

INVOICE_ID_RE = re.compile(r"INV[\s-]?(\d{4,})", re.IGNORECASE)
AGGREGATION_CUE_RE = re.compile(r"\b(all|every|list|how many|which)\b", re.IGNORECASE)
UNPAID_INTENT_RES = [
    re.compile(p, re.IGNORECASE) for p in [
        r"\bunpaid\b", r"\boverdue\b", r"\bnot paid\b", r"haven'?t paid",
        r"\boutstanding\b", r"\bdue\b",
    ]
]
MONTH_NAMES = {
    "january": 1, "february": 2, "march": 3, "april": 4, "may": 5, "june": 6,
    "july": 7, "august": 8, "september": 9, "october": 10, "november": 11, "december": 12,
}
MONTH_YEAR_RE = re.compile(
    r"\b(january|february|march|april|may|june|july|august|september|october|november|december)\b.*?\b(20\d{2})\b"
    r"|\b(20\d{2})\b.*?\b(january|february|march|april|may|june|july|august|september|october|november|december)\b",
    re.IGNORECASE,
)

_DOC_TYPE_PRIORITY = {"invoice": 0, "contract": 1, "dispute": 2, "payment": 3}

def _extract_invoice_ids(question: str) -> list[str]:
    seen: dict[str, None] = {}
    for num in INVOICE_ID_RE.findall(question):
        seen[f"INV-{num}"] = None
    return list(seen.keys())

def _has_aggregation_cue(q: str) -> bool:
    return bool(AGGREGATION_CUE_RE.search(q))

def _has_unpaid_intent(q: str) -> bool:
    return any(r.search(q) for r in UNPAID_INTENT_RES)

def _extract_month_year(q: str) -> tuple[int | None, int | None]:
    m = MONTH_YEAR_RE.search(q)
    if not m:
        return None, None
    month_token = (m.group(1) or m.group(4) or "").lower()
    year_token = m.group(2) or m.group(3)
    if not month_token or not year_token:
        return None, None
    return MONTH_NAMES.get(month_token), int(year_token)

def _chunks_from_get_result(res: dict, distance: float = 0.0) -> list[dict]:
    chunks: list[dict] = []
    for i, doc in enumerate(res["documents"]):
        chunks.append({
            "id": res["ids"][i],
            "text": doc,
            "metadata": res["metadatas"][i],
            "distance": distance,
        })
    return chunks

def _fetch_chunks_by_invoice_ids(invoice_ids: list[str], request_id: str) -> list[dict]:
    coll = get_collection()
    res = coll.get(where={"invoice_id": {"$in": invoice_ids}})
    chunks = _chunks_from_get_result(res, distance=0.0)
    chunks.sort(key=lambda c: (
        _DOC_TYPE_PRIORITY.get(c["metadata"].get("doc_type"), 99),
        c["metadata"].get("invoice_id") or "",
    ))
    found = sorted({c["metadata"].get("invoice_id") for c in chunks})
    missing = [i for i in invoice_ids if i not in found]
    log_event(
        request_id,
        "router.invoice_lookup.hit",
        requested=invoice_ids,
        found_in_db=found,
        missing_in_db=missing,
        chunks_fetched=len(chunks),
    )
    return chunks

def _fetch_unpaid_invoice_chunks(request_id: str) -> list[dict]:
    coll = get_collection()
    res = coll.get(where={"$and": [{"paid": False}, {"doc_type": "invoice"}]})
    chunks = _chunks_from_get_result(res, distance=0.0)
    chunks.sort(key=lambda c: (
        -(c["metadata"].get("days_overdue") if c["metadata"].get("days_overdue") is not None else -1),
        c["metadata"].get("invoice_id") or "",
    ))
    log_event(
        request_id,
        "router.unpaid.hit",
        chunks_fetched=len(chunks),
        distinct_invoices=len({c["metadata"].get("invoice_id") for c in chunks if c["metadata"].get("invoice_id")}),
        distinct_vendors=len({c["metadata"].get("vendor") for c in chunks if c["metadata"].get("vendor")}),
    )
    return chunks

def _fetch_all_contract_chunks(request_id: str) -> list[dict]:
    coll = get_collection()
    res = coll.get(where={"doc_type": "contract"})
    chunks = _chunks_from_get_result(res, distance=0.0)
    chunks.sort(key=lambda c: c["metadata"].get("source_file") or "")
    log_event(
        request_id,
        "router.contracts.hit",
        chunks_fetched=len(chunks),
        distinct_vendors=len({c["metadata"].get("vendor") for c in chunks if c["metadata"].get("vendor")}),
    )
    return chunks

def _fetch_payments_in_month(year: int, month: int, request_id: str) -> list[dict]:
    coll = get_collection()
    res = coll.get(where={"doc_type": "payment"})
    prefix = f"{year:04d}-{month:02d}-"
    chunks: list[dict] = []
    for i, doc in enumerate(res["documents"]):
        if f"paid_date: {prefix}" in doc:
            chunks.append({
                "id": res["ids"][i],
                "text": doc,
                "metadata": res["metadatas"][i],
                "distance": 0.0,
            })
    log_event(
        request_id,
        "router.date_range.hit",
        year=year,
        month=month,
        chunks_fetched=len(chunks),
    )
    return chunks

def route_question(question: str, request_id: str) -> tuple[list[dict], str]:
    ids = _extract_invoice_ids(question)
    if ids:
        log_event(request_id, "router.invoice_lookup.match", invoice_ids=ids)
        chunks = _fetch_chunks_by_invoice_ids(ids, request_id)
        if chunks:
            return chunks, "invoice_id"
        log_event(
            request_id,
            "router.invoice_lookup.miss",
            note="user named specific INV IDs but none exist in DB; falling through to other routers",
        )

    q = question.lower()

    if "vendor" in q and _has_unpaid_intent(q):
        return _fetch_unpaid_invoice_chunks(request_id), "vendors_unpaid"

    if _has_aggregation_cue(q) and _has_unpaid_intent(q):
        return _fetch_unpaid_invoice_chunks(request_id), "unpaid"

    month, year = _extract_month_year(q)
    if month and year:
        chunks = _fetch_payments_in_month(year, month, request_id)
        if chunks:
            return chunks, "date_range"

    if "contract" in q and (_has_aggregation_cue(q) or "vendor" in q):
        return _fetch_all_contract_chunks(request_id), "contracts"

    return retrieve_top_k(question, request_id=request_id), "dense"

def _build_citations(source_files: list[str], chunks: list[dict]) -> list[Citation]:
    by_file: dict[str, list[dict]] = {}
    for c in chunks:
        by_file.setdefault(c["metadata"]["source_file"], []).append(c)
    out: list[Citation] = []
    seen: set[str] = set()
    for sf in source_files:
        if sf in seen:
            continue
        seen.add(sf)
        if sf not in by_file:
            continue
        ch = by_file[sf][0]
        snippet = ch["text"].strip().replace("\n", " ")
        if len(snippet) > 240:
            snippet = snippet[:237] + "..."
        out.append(Citation(
            source_file=sf,
            invoice_id=ch["metadata"].get("invoice_id") or None,
            snippet=snippet,
        ))
    return out

def answer_question(
    question: str,
    request_id: str | None = None,
) -> tuple[QueryResponse, list[dict], str]:
    rid = request_id or new_request_id()
    log_event(rid, "answer_question.start", question=question)
    try:
        _diag_counterfactual(question, rid)
    except Exception as e:
        log_event(rid, "diag.counterfactual.error", error=str(e))

    chunks, route_name = route_question(question, rid)
    log_event(rid, "router.decision", route=route_name, chunks_fetched=len(chunks))

    if not chunks:
        log_event(rid, "answer_question.no_chunks_retrieved")
        return QueryResponse(
            answer=NO_DATA_MESSAGE,
            citations=[],
            confidence=0.0,
            fallback_triggered=False,
        ), chunks, rid

    context = _format_context(chunks)
    user_prompt = f"CONTEXT:\n\n{context}\n\nQUESTION: {question}"
    log_event(
        rid,
        "llm.prompt_built",
        system_prompt_chars=len(QA_SYSTEM_PROMPT),
        context_chars=len(context),
        user_prompt_chars=len(user_prompt),
        chunks_in_context=len(chunks),
    )
    from app.llm import GEN_MODEL
    log_event(rid, "llm.call.start", model=GEN_MODEL)
    raw = generate_json(QA_SYSTEM_PROMPT, user_prompt, LLM_OUTPUT_SCHEMA)
    log_event(rid, "llm.call.done", raw_output=raw)
    llm_out = LLMOutput.model_validate(raw)

    answer_text = (llm_out.answer or "").strip()
    if not answer_text:
        log_event(
            rid,
            "decision_branch",
            branch="empty_answer_caught",
            note="LLM returned blank answer; treating as no-data",
        )
        return QueryResponse(
            answer=NO_DATA_MESSAGE,
            citations=[],
            confidence=_confidence(chunks, request_id=rid),
            fallback_triggered=False,
        ), chunks, rid

    if llm_out.answer.strip() == SCOPE_VIOLATION_TOKEN:
        log_event(rid, "decision_branch", branch="scope_violation")
        return QueryResponse(
            answer="That question is outside the scope of this assistant. I can only answer questions about invoices, contracts, payments, disputes, and vendor collections.",
            citations=[],
            confidence=_confidence(chunks, request_id=rid),
            fallback_triggered=True,
            fallback_reason="out_of_scope",
        ), chunks, rid

    if llm_out.answer.strip() == NO_DATA_MESSAGE:
        log_event(
            rid,
            "decision_branch",
            branch="no_data",
            note="LLM emitted no-data sentinel; given the retrieved chunks above, it determined the answer is not present",
        )
        return QueryResponse(
            answer=NO_DATA_MESSAGE,
            citations=[],
            confidence=_confidence(chunks, request_id=rid),
            fallback_triggered=False,
        ), chunks, rid

    citations = _build_citations(llm_out.source_files, chunks)
    log_event(
        rid,
        "decision_branch",
        branch="normal_answer",
        citations_built=len(citations),
        source_files_from_llm=llm_out.source_files,
    )
    return QueryResponse(
        answer=llm_out.answer,
        citations=citations,
        confidence=_confidence(chunks, request_id=rid),
        fallback_triggered=False,
    ), chunks, rid
