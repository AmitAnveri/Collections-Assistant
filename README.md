# Invoice-to-Collections RAG Agent

Web-based assistant for collections analysts. Answers natural-language questions over a synthetic corpus of invoice / contract / dispute / payment data, with grounded citations and hallucination guardrails. Includes a "Draft Email" mode for dunning emails.

**Stack:** Local LLMs via Ollama (Qwen2.5-7B-Instruct for generation, mxbai-embed-large for embeddings) · ChromaDB · FastAPI · React + TypeScript (Vite + Tailwind). No API keys, no rate limits, runs entirely on-device.

## Quick start

### 1. Install and start Ollama
```bash
brew install ollama
brew services start ollama        # daemon listens on http://localhost:11434
ollama pull mxbai-embed-large
ollama pull qwen2.5:7b-instruct-q4_K_M
```

### 2. Configure
```bash
cd "/Users/amitanveri/AI Project"
cp .env.example .env              # defaults are fine; edit only if you change models or host
```

### 3. Backend
```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Generate synthetic corpus (80 invoices, 10 contracts, payments.csv, disputes.csv)
python scripts/generate_synthetic_data.py

# Build the Chroma index (extracts → enriches with days_overdue → embeds → upserts)
python scripts/ingest.py

# Run the API
uvicorn app.main:app --reload --port 8000
```

Sanity checks:
```bash
curl http://localhost:8000/health
curl -X POST http://localhost:8000/query \
  -H "Content-Type: application/json" \
  -d '{"question":"Which invoices are more than 30 days overdue?"}'
```

### 4. Frontend
```bash
cd frontend
npm install
npm run dev
# open http://localhost:5173
```

### 5. Tests
```bash
cd backend
pytest
```

## Architecture

| Concern | Where |
|---|---|
| Synthetic data + `days_overdue` precompute | [backend/scripts/generate_synthetic_data.py](backend/scripts/generate_synthetic_data.py), [backend/scripts/ingest.py](backend/scripts/ingest.py) |
| Single LLM call (scope + answer) | [backend/app/rag.py](backend/app/rag.py), [backend/app/prompts/system.py](backend/app/prompts/system.py) |
| Flat `LLMOutput` → rich `QueryResponse` mapping | [backend/app/rag.py](backend/app/rag.py), [backend/app/schemas.py](backend/app/schemas.py) |
| Citation validation + vendor allowlist + PII redaction | [backend/app/guardrails.py](backend/app/guardrails.py), `data/vendors.json` (built at ingest) |
| Email drafting | [backend/app/email_drafter.py](backend/app/email_drafter.py) |
| API | [backend/app/main.py](backend/app/main.py) |
| UI | [frontend/src/App.tsx](frontend/src/App.tsx) |

## Key design choices

**`days_overdue` is computed at ingest, not at answer time.** For each unpaid invoice, ingestion appends a `days_overdue: N` line directly into the chunk text and stores the same value as numeric Chroma metadata. The LLM reads the number off the page instead of doing date arithmetic — this kills the most common hallucination class on this corpus.

**Scope filter is folded into the single LLM call**, not a second classifier hop. The system prompt instructs the model to emit the literal `SCOPE_VIOLATION` token for off-topic questions; `rag.py` branches on the token. One API call per query.

**Flat LLM output schema, rich Pydantic in code.** The model emits `{answer: str, source_files: list[str]}` only (enforced by Ollama's grammar-constrained `format` field). Python looks each filename up against the retrieved chunks and reconstructs full `Citation` objects. The model never has to emit nested objects.

**Vendor-name guardrail uses a master allowlist** (`data/vendors.json`) built at ingest. The validator iterates the allowlist and checks each vendor's substring presence in both the answer and the retrieved blob — no LLM call for vendor extraction.

## What's deliberately deferred

- **RAGAS evaluation harness (FR-5).** First we'll exercise the system end-to-end and find real failure modes. Cosmetic before/after (e.g., chunk_size 1500→0 overlap → 800/120) is not informative; meaningful axes (hybrid retrieval, per-doc-type chunking, structured-CSV tool use, guardrail strictness) will be measured once we've seen the system fail on real questions.
- Java Spring Boot wrapper (FR-6.2).
- Auth, deployment, Docker.
