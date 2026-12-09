import hashlib
import json
import os
import threading
from datetime import datetime, timezone

LOG_PATH = os.getenv("JOURNAL_PATH", "logs/journal.jsonl")
GENESIS = "0" * 64  # prev_hash первой записи
_lock = threading.Lock()


def compute_hash(record: dict) -> str:
    """SHA-256 от всех полей записи, кроме самого hash (prev_hash входит)."""
    body = {k: v for k, v in record.items() if k != "hash"}
    data = json.dumps(body, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def _last_hash(path: str) -> str:
    if not os.path.exists(path):
        return GENESIS
    last = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                last = line
    return json.loads(last)["hash"] if last else GENESIS


def write_event(case_id, activity, category, action, path=LOG_PATH):
    with _lock:  # бот может обрабатывать сообщения в нескольких потоках
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        record = {
            "case_id": case_id,
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "activity": activity,   # received, classified, answered, escalated, refused, llm_failed
            "category": category,
            "action": action,       # ответил / передал человеку / отказал
            "prev_hash": _last_hash(path),
        }
        record["hash"] = compute_hash(record)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record