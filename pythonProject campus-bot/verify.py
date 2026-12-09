import json
import sys

from journal import GENESIS, LOG_PATH, compute_hash


def verify(path):
    """Возвращает (номер_строки, причина) для первой плохой записи или (None, 'ok')."""
    prev = GENESIS
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                return n, "строка не разбирается как JSON"
            if rec.get("prev_hash") != prev:
                return n, "prev_hash не совпадает с hash предыдущей записи"
            if rec.get("hash") != compute_hash(rec):
                return n, "hash не совпадает с содержимым записи"
            prev = rec["hash"]
    return None, "ok"


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else LOG_PATH
    line, msg = verify(path)
    if line is None:
        print("Цепочка цела.")
    else:
        print(f"НАРУШЕНИЕ в строке {line}: {msg}")
        sys.exit(1)