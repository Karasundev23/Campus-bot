"""Анализ журнала: выгрузка в CSV и поиск самого долгого перехода между шагами."""
import csv
import json
import os
import sys
from collections import defaultdict
from datetime import datetime

import config

OUT_DIR = os.path.join(config.BASE, "..", "docs", "analysis")


def load(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def export_csv(records, out_path):
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["case_id", "activity", "timestamp", "category", "action"])
        for r in records:
            w.writerow([r["case_id"], r["activity"], r["timestamp"], r["category"], r["action"]])


def transitions(records):
    """Для каждой пары соседних шагов одного обращения собирает длительности в секундах."""
    by_case = defaultdict(list)
    for r in records:
        by_case[r["case_id"]].append(r)
    durations = defaultdict(list)
    for steps in by_case.values():
        for a, b in zip(steps, steps[1:]):
            t1 = datetime.fromisoformat(a["timestamp"])
            t2 = datetime.fromisoformat(b["timestamp"])
            durations[(a["activity"], b["activity"])].append((t2 - t1).total_seconds())
    return durations


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else config.JOURNAL_PATH
    records = load(path)
    out = os.path.join(OUT_DIR, "journal_events.csv")
    export_csv(records, out)
    print(f"Записей: {len(records)}. CSV: {os.path.abspath(out)}")

    stats = []
    for (a, b), ds in transitions(records).items():
        stats.append((a, b, len(ds), sum(ds) / len(ds) * 1000, max(ds) * 1000))
    stats.sort(key=lambda s: s[3], reverse=True)
    print(f"{'переход':<32}{'раз':>5}{'среднее, мс':>14}{'макс, мс':>12}")
    for a, b, n, avg, mx in stats:
        print(f"{a + ' -> ' + b:<32}{n:>5}{avg:>14.1f}{mx:>12.1f}")
    if stats:
        a, b, n, avg, mx = stats[0]
        print(f"\nСамый долгий переход (по среднему): {a} -> {b}, {avg:.1f} мс")


if __name__ == "__main__":
    main()
