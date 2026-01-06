from __future__ import annotations

import json
import time
import uuid
from pathlib import Path
from typing import Any

LOG_DIR = Path(__file__).resolve().parents[1] / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
LOG_FILE = LOG_DIR / "agent.log"

def new_request_id() -> str:
    return uuid.uuid4().hex[:12]

def log_event(request_id: str, event: str, **fields: Any) -> None:
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "request_id": request_id,
        "event": event,
        **fields,
    }
    line = json.dumps(record, default=str, ensure_ascii=False)
    try:
        with LOG_FILE.open("a") as f:
            f.write(line + "\n")
    except Exception:
        pass
    short = json.dumps(fields, default=str, ensure_ascii=False)
    if len(short) > 220:
        short = short[:217] + "..."
    print(f"[{request_id}] {event:24s} {short}", flush=True)
