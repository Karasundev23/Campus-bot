"""База знаний: загрузка kb.json и поиск ответа по сходству с вариантами вопросов."""
import json
import re
from difflib import SequenceMatcher

import config

HIGH = 0.75  # порог уверенности: выше — отвечаем сразу из базы

# Слова, которые не несут смысла для сравнения
STOP = {"где", "как", "что", "это", "в", "на", "и", "или", "к", "до", "мне", "можно",
        "есть", "ли", "у", "по", "от", "а", "я", "ты", "мы", "нужно", "подскажи", "пожалуйста"}


def load_all(path=None):
    """Читает kb.json целиком, вместе с записями без ответа (ЗАПОЛНИТЬ)."""
    with open(path or config.KB_PATH, encoding="utf-8") as f:
        return json.load(f)


def has_answer(entry):
    return bool(entry["answer"].strip()) and entry["answer"].strip() != "ЗАПОЛНИТЬ"


def load_kb(path=None):
    """Записи с ответом. Записи с ответом ЗАПОЛНИТЬ пропускаются: ответа на них пока нет."""
    return [e for e in load_all(path) if has_answer(e)]


def normalize(text):
    """Нижний регистр, ё→е, без знаков препинания, один пробел между словами."""
    text = text.lower().replace("ё", "е")
    text = re.sub(r"[^a-zа-я0-9\s]", " ", text)
    return " ".join(text.split())


# Слова, которые сами по себе не говорят, о чём вопрос
GENERIC = {"куда", "идти", "иду", "пройти", "дойти", "найти", "находится", "находиться", "скажи", "подскажи"}


def stems(text):
    """Значимые слова, обрезанные до 5 букв, чтобы «столовая» и «столовой» совпадали."""
    return {w[:5] for w in normalize(text).split() if w not in STOP}


def score(query, variant):
    """Уверенность 0..1 в том, что запрос — это формулировка variant."""
    q, v = normalize(query), normalize(variant)
    ratio = SequenceMatcher(None, q, v).ratio()          # общее сходство строк
    qs, vs = stems(q), stems(v)
    cover = 0.0
    meaningful = vs - {w[:5] for w in GENERIC}           # есть хотя бы одно содержательное слово
    if meaningful and vs <= qs:                          # все значимые слова варианта есть в запросе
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


def search_ranked(query, kb):
    """Список (уверенность, запись) по убыванию уверенности, по одной строке на запись."""
    ranked = []
    for entry in kb:
        best = max((score(query, v) for v in entry["questions"]), default=0.0)
        ranked.append((best, entry))
    ranked.sort(key=lambda pair: -pair[0])      # сортировка устойчивая: при равенстве раньше идёт запись выше в базе
    return ranked
