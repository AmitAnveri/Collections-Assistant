from __future__ import annotations

import json
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2] / ".env")

OLLAMA_HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
GEN_MODEL = os.environ.get("OLLAMA_GEN_MODEL", "qwen2.5:7b-instruct-q4_K_M")
EMBED_MODEL = os.environ.get("OLLAMA_EMBED_MODEL", "mxbai-embed-large")

_client = httpx.Client(base_url=OLLAMA_HOST, timeout=180.0)

def embed_query(text: str) -> list[float]:
    r = _client.post("/api/embeddings", json={"model": EMBED_MODEL, "prompt": text})
    r.raise_for_status()
    return r.json()["embedding"]

def generate_json(system_prompt: str, user_prompt: str, schema: dict) -> dict:
    r = _client.post(
        "/api/chat",
        json={
            "model": GEN_MODEL,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "format": schema,
            "stream": False,
            "options": {
                "temperature": 0.1,
                "num_ctx": 16384,
                "num_predict": 4096,
            },
        },
    )
    r.raise_for_status()
    return json.loads(r.json()["message"]["content"])
