"""Команда /report: сводка по журналу."""
import json
import os
from collections import Counter

import config

FINAL = {"answered", "escalated", "refused", "clarified"}


def summarize(path=None):
    path = path or config.JOURNAL_PATH
    if not os.path.exists(path):
        return "Журнал пока пуст."
    cases, by_category, by_action = set(), Counter(), Counter()
    llm_failed = 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            rec = json.loads(line)
            cases.add(rec["case_id"])
            if rec["activity"] in FINAL:
                by_category[rec["category"]] += 1
                by_action[rec["action"]] += 1
            elif rec["activity"] == "llm_failed":
                llm_failed += 1
    done = sum(by_action.values())
    lines = [f"Обращений: {len(cases)}, завершено: {done}", "По категориям:"]
    lines += [f"  {c}: {n}" for c, n in by_category.most_common()]
    lines.append("По действиям:")
    lines += [f"  {a}: {n}" for a, n in by_action.most_common()]
    lines.append(f"Передано человеку: {by_action.get('передал человеку', 0)}")
    lines.append(f"Уточняющих вопросов: {by_action.get('уточнил', 0)}")
    lines.append(f"Сбоев нейросети: {llm_failed}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summarize())
