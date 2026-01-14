from __future__ import annotations

import csv
import json
import os
import re
import time
from datetime import date
from pathlib import Path

import chromadb
import httpx
from chromadb.config import Settings
from dotenv import load_dotenv
from langchain_text_splitters import RecursiveCharacterTextSplitter
from pypdf import PdfReader

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

ROOT = Path(__file__).resolve().parents[1] / "data"
INVOICE_DIR = ROOT / "invoices"
CONTRACT_DIR = ROOT / "contracts"
PAYMENTS_CSV = ROOT / "payments.csv"
DISPUTES_CSV = ROOT / "disputes.csv"
CHROMA_DIR = ROOT / "chroma"
VENDORS_JSON = ROOT / "vendors.json"

INGEST_DATE = date.fromisoformat(os.environ.get("INGEST_DATE", "2026-01-14"))
COLLECTION = "collections_corpus"
OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "mxbai-embed-large")

INVOICE_RE = re.compile(r"INV-\d{4,}")
VENDOR_RE = re.compile(r"Vendor:\s*(.+)")
DUE_RE = re.compile(r"Due Date:\s*(\d{4}-\d{2}-\d{2})")
TOTAL_RE = re.compile(r"TOTAL\s*\$?([\d,]+\.\d{2})")

def read_pdf(path: Path) -> str:
    reader = PdfReader(str(path))
    return "\n".join((p.extract_text() or "") for p in reader.pages)

def parse_invoice_meta(text: str, fname: str) -> dict:
    inv_id_match = INVOICE_RE.search(text) or INVOICE_RE.search(fname)
    inv_id = inv_id_match.group(0) if inv_id_match else fname.replace(".pdf", "")
    vendor_match = VENDOR_RE.search(text)
    vendor = vendor_match.group(1).strip() if vendor_match else ""
    due_match = DUE_RE.search(text)
    due_date = due_match.group(1) if due_match else None
    return {"invoice_id": inv_id, "vendor": vendor, "due_date": due_date}

def parse_contract_meta(text: str, fname: str) -> dict:
    vendor_match = VENDOR_RE.search(text)
    vendor = vendor_match.group(1).strip() if vendor_match else ""
    cid = fname.replace(".pdf", "")
    return {"contract_id": cid, "vendor": vendor}

def load_payments() -> dict[str, str | None]:
    payments: dict[str, str | None] = {}
    with PAYMENTS_CSV.open() as f:
        for row in csv.DictReader(f):
            payments[row["invoice_id"]] = row["paid_date"] or None
    return payments

def compute_days_overdue(due_date: str | None, paid_date: str | None) -> tuple[int | None, bool]:
    paid = paid_date is not None
    if paid:
        return None, True
    if not due_date:
        return None, False
    due = date.fromisoformat(due_date)
    delta = (INGEST_DATE - due).days
    return max(delta, 0), False

def get_chroma():
    client = chromadb.PersistentClient(
        path=str(CHROMA_DIR),
        settings=Settings(anonymized_telemetry=False, allow_reset=True),
    )
    try:
        client.delete_collection(COLLECTION)
    except Exception:
        pass
    return client.create_collection(name=COLLECTION, metadata={"hnsw:space": "cosine"})

def embed_texts(texts: list[str]) -> list[list[float]]:
    client = httpx.Client(base_url=OLLAMA_HOST, timeout=180.0)
    out: list[list[float]] = []
    for i, t in enumerate(texts, start=1):
        r = client.post("/api/embeddings", json={"model": EMBED_MODEL, "prompt": t})
        r.raise_for_status()
        out.append(r.json()["embedding"])
        if i % 20 == 0 or i == len(texts):
            print(f"  embedded {i}/{len(texts)}")
    return out

def main() -> None:

    try:
        httpx.get(f"{OLLAMA_HOST}/api/tags", timeout=5.0).raise_for_status()
    except Exception as e:
        raise SystemExit(f"Cannot reach Ollama at {OLLAMA_HOST}: {e}")

    payments = load_payments()

    disputes_by_invoice: dict[str, list[dict]] = {}
    with DISPUTES_CSV.open() as f:
        for row in csv.DictReader(f):
            disputes_by_invoice.setdefault(row["invoice_id"], []).append(row)

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=120,
        separators=["\n\n", "\n", ". ", " ", ""],
    )

    docs: list[str] = []
    metas: list[dict] = []
    ids: list[str] = []
    vendors: set[str] = set()

    for pdf in sorted(INVOICE_DIR.glob("*.pdf")):
        text = read_pdf(pdf)
        meta = parse_invoice_meta(text, pdf.name)
        if meta["vendor"]:
            vendors.add(meta["vendor"])
        paid_date = payments.get(meta["invoice_id"])
        days_overdue, paid = compute_days_overdue(meta["due_date"], paid_date)

        total_match = TOTAL_RE.search(text)
        invoice_total = float(total_match.group(1).replace(",", "")) if total_match else 0.0
        amount_paid = invoice_total if paid else 0.0
        amount_owed = round(invoice_total - amount_paid, 2)

        status_block = (
            f"\n\nStatus: {'PAID' if paid else 'UNPAID'}"
            f"\ndays_overdue: {days_overdue if days_overdue is not None else 'N/A'}"
            f"\npaid_date: {paid_date if paid_date else 'null'}"
            f"\ninvoice_total: ${invoice_total:.2f}"
            f"\namount_paid: ${amount_paid:.2f}"
            f"\namount_owed: ${amount_owed:.2f}"
            f"\nINGEST_DATE: {INGEST_DATE.isoformat()}\n"
        )
        enriched = text + status_block

        for j, chunk in enumerate(splitter.split_text(enriched)):
            docs.append(chunk)
            metas.append({
                "source_file": pdf.name,
                "vendor": meta["vendor"],
                "invoice_id": meta["invoice_id"],
                "doc_type": "invoice",
                "days_overdue": days_overdue if days_overdue is not None else -1,
                "paid": paid,
                "invoice_total": invoice_total,
                "amount_paid": amount_paid,
                "amount_owed": amount_owed,
            })
            ids.append(f"{meta['invoice_id']}__c{j}")

    for pdf in sorted(CONTRACT_DIR.glob("*.pdf")):
        text = read_pdf(pdf)
        meta = parse_contract_meta(text, pdf.name)
        if meta["vendor"]:
            vendors.add(meta["vendor"])
        for j, chunk in enumerate(splitter.split_text(text)):
            docs.append(chunk)
            metas.append({
                "source_file": pdf.name,
                "vendor": meta["vendor"],
                "invoice_id": "",
                "doc_type": "contract",
                "days_overdue": -1,
                "paid": False,
            })
            ids.append(f"{meta['contract_id']}__c{j}")

    for inv_id, rows in disputes_by_invoice.items():
        for k, row in enumerate(rows):
            text = (
                f"Dispute record for invoice {inv_id}.\n"
                f"Reason: {row['dispute_reason']}\n"
                f"Filed on: {row['dispute_date']}\n"
                f"Status: {row['status']}\n"
            )
            docs.append(text)
            metas.append({
                "source_file": "disputes.csv",
                "vendor": "",
                "invoice_id": inv_id,
                "doc_type": "dispute",
                "days_overdue": -1,
                "paid": False,
            })
            ids.append(f"{inv_id}__dispute{k}")

    for inv_id, paid_date in payments.items():
        days_overdue, paid = compute_days_overdue(

            None, paid_date,
        )
        text = (
            f"Payment record for invoice {inv_id}.\n"
            f"paid_date: {paid_date if paid_date else 'null (UNPAID)'}\n"
        )
        docs.append(text)
        metas.append({
            "source_file": "payments.csv",
            "vendor": "",
            "invoice_id": inv_id,
            "doc_type": "payment",
            "days_overdue": -1,
            "paid": paid,
        })
        ids.append(f"{inv_id}__payment")

    print(f"Embedding {len(docs)} chunks...")
    embeddings = embed_texts(docs)

    coll = get_chroma()

    BATCH = 500
    for i in range(0, len(docs), BATCH):
        coll.add(
            ids=ids[i:i + BATCH],
            documents=docs[i:i + BATCH],
            metadatas=metas[i:i + BATCH],
            embeddings=embeddings[i:i + BATCH],
        )

    VENDORS_JSON.write_text(json.dumps(sorted(vendors), indent=2))

    print(f"Upserted {len(docs)} chunks into Chroma collection '{COLLECTION}' at {CHROMA_DIR}")
    print(f"Wrote vendor allowlist ({len(vendors)} vendors) → {VENDORS_JSON}")

if __name__ == "__main__":
    main()
