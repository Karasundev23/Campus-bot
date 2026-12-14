"""База знаний: загрузка kb.json и поиск ответа по сходству с вариантами вопросов."""
import json
import re
from difflib import SequenceMatcher

import config

HIGH = 0.75  # порог уверенности: выше — отвечаем сразу из базы

# Слова, которые не несут смысла для сравнения
STOP = {"где", "как", "что", "это", "в", "на", "и", "или", "к", "до", "мне", "можно",
        "есть", "ли", "у", "по", "от", "а", "я", "ты", "мы", "нужно", "подскажи", "пожалуйста"}


def load_kb(path=None):
    """Читает kb.json. Записи с ответом ЗАПОЛНИТЬ пропускаются: ответа на них пока нет."""
    with open(path or config.KB_PATH, encoding="utf-8") as f:
        data = json.load(f)
    return [e for e in data if e["answer"].strip() and e["answer"].strip() != "ЗАПОЛНИТЬ"]


def normalize(text):
    """Нижний регистр, ё→е, без знаков препинания, один пробел между словами."""
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^a-zа-я0-9\s]", " ", text)
    return " ".join(text.split())


def stems(text):
    """Значимые слова, обрезанные до 5 букв, чтобы «столовая» и «столовой» совпадали."""
    return {w[:5] for w in normalize(text).split() if w not in STOP}


def score(query, variant):
    """Уверенность 0..1 в том, что запрос — это формулировка variant."""
    q, v = normalize(query), normalize(variant)
    ratio = SequenceMatcher(None, q, v).ratio()          # общее сходство строк
    qs, vs = stems(q), stems(v)
    cover = 0.0
    if vs and vs <= qs:                                  # все значимые слова варианта есть в запросе
        cover = 0.8 + 0.05 * min(len(vs), 3)
    return max(ratio, cover)


def search(query, kb):
    """Возвращает (лучшая запись, уверенность). Если записей нет — (None, 0.0)."""
    best, best_score = None, 0.0
    for entry in kb:
        for variant in entry["questions"]:
            s = score(query, variant)
            if s > best_score:
                best, best_score = entry, s
    return best, best_score
