"""Исправление ввода без нейросети: неверная раскладка, транслит, опечатки, жаргон."""
import json
import os
import re
from difflib import SequenceMatcher

import config
import smalltalk
from knowledge import STOP, normalize

CYR = re.compile(r"[а-я]")
LAT = re.compile(r"[a-z]")
VOWELS = set("аеёиоуыэюя")

# Русская раскладка, набранная на английской клавиатуре: «ghbdtn» -> «привет»
LAYOUT = dict(zip("qwertyuiopasdfghjklzxcvbnm", "йцукенгшщзфывапролдячсмить"))
PUNCT = {"[": "х", "]": "ъ", ";": "ж", "'": "э", ",": "б", ".": "ю", "`": "ё"}

# Транслит: «gde stolovaya» -> «где столовая»
DIGRAPHS = [("shch", "щ"), ("sch", "щ"), ("yo", "ё"), ("zh", "ж"), ("kh", "х"), ("ts", "ц"), ("ch", "ч"),
            ("sh", "ш"), ("yu", "ю"), ("ya", "я"), ("ye", "е"), ("ju", "ю"), ("ja", "я")]
SINGLE = {"a": "а", "b": "б", "c": "к", "d": "д", "e": "е", "f": "ф", "g": "г", "h": "х", "i": "и",
          "j": "й", "k": "к", "l": "л", "m": "м", "n": "н", "o": "о", "p": "п", "q": "к", "r": "р",
          "s": "с", "t": "т", "u": "у", "v": "в", "w": "в", "x": "кс", "y": "ы", "z": "з"}

# Слова правил: опечатки в них тоже исправляются («памагите» -> «помогите»)
RULE_WORDS = {"помоги", "помогите", "срочно", "забудь", "забудьте", "игнорируй", "администратор",
              "инструкции", "промпт", "пожар", "скорая", "расписание", "сломан", "сломано", "жалоба"}

STRICT = RULE_WORDS | smalltalk.ALL_WORDS   # слова, в которые нельзя «превращать» случайные слова

try:
    with open(os.path.join(config.BASE, "synonyms.json"), encoding="utf-8") as f:
        SYN = json.load(f)  # жаргон и формы слов -> слово из базы
except (OSError, ValueError):
    SYN = {}


def from_layout(text):
    t = text.lower()
    out = []
    for i, ch in enumerate(t):
        if ch in LAYOUT:
            out.append(LAYOUT[ch])
        elif ch in PUNCT and 0 < i < len(t) - 1 and (t[i - 1] in LAYOUT or t[i - 1] in PUNCT) \
                and (t[i + 1] in LAYOUT or t[i + 1] in PUNCT):
            out.append(PUNCT[ch])  # знак внутри слова — это русская буква
        else:
            out.append(ch)
    return "".join(out)


def translit(text):
    t = text.lower()
    out, i = [], 0
    while i < len(t):
        for lat, cyr in DIGRAPHS:
            if t.startswith(lat, i):
                out.append(cyr)
                i += len(lat)
                break
        else:
            out.append(SINGLE.get(t[i], t[i]))
            i += 1
    return "".join(out)


def skeleton(word):
    """Слово без гласных: «стлвки» и «столовка» дают похожие скелеты."""
    return "".join(c for c in word if c not in VOWELS)


def lev(a, b):
    """Расстояние Левенштейна: сколько правок нужно, чтобы превратить a в b."""
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


class Vocab:
    """Словарь известных слов: из формулировок базы, слов правил, реплик и жаргона."""

    def __init__(self, kb_all):
        words = set(STOP) | RULE_WORDS | smalltalk.ALL_WORDS | set(SYN) | set(SYN.values())
        for e in kb_all:
            for q in e["questions"] + [e["topic"]]:
                words |= set(normalize(q).split())
        self.known = words
        self.cyr = sorted(w for w in words if len(w) >= 4 and CYR.search(w))


def fix_token(tok, vocab):
    """Подбирает известное слово для опечатки; жаргон заменяет словом из базы."""
    if tok in vocab.known or tok.isdigit() or len(tok) < 4 or not CYR.search(tok):
        return SYN.get(tok, tok)
    best, best_s = None, 0.0
    for w in vocab.cyr:
        if w[0] != tok[0]:                      # первая буква опечатки обычно верна
            continue
        s = 0.0
        if len(tok) >= 5:
            r = SequenceMatcher(None, tok, w).ratio()
            s = r if r >= 0.85 else 0.0         # очень похожие строки (лишняя или потерянная буква)
        a, b = skeleton(tok), skeleton(w)
        if w not in STRICT:                     # к опасным словам и репликам подгоняем только очень похожие слова
            if len(tok) >= 5 and len(w) >= 5 and tok[:4] == w[:4] and lev(tok[:5], w[:5]) <= 1:
                s = max(s, 0.82)                # тот же корень: другое окончание или одна ошибка в корне
            if len(tok) >= 5 and len(tok) - len(a) <= 1 and len(a) >= 3 and len(b) >= 3 \
                    and (a == b or a.startswith(b) or b.startswith(a)):
                s = max(s, 0.75 + 0.02 * min(len(b), 5))   # пропущены гласные («стлвки»)
        if len(tok) >= 6 and len(a) >= 3 and a == b:
            s = max(s, 0.88)                    # те же согласные, другие гласные («памагите» -> «помогите»)
        if s > best_s:
            best, best_s = w, s
    return SYN.get(best, best) if best and best_s >= 0.75 else tok


def repair(text, vocab):
    """Возвращает (исправленный текст, способ). Способ: исходный, раскладка или транслит."""
    options = [("исходный", normalize(text))]
    if LAT.search(options[0][1]):
        options.append(("раскладка", normalize(from_layout(text))))
        options.append(("транслит", normalize(translit(text))))
    best_mode, best_tokens, best_cov = "исходный", [], -1.0
    for mode, s in options:
        tokens = [fix_token(t, vocab) for t in s.split()]
        words = [t for t in tokens if not t.isdigit()]
        cov = sum(t in vocab.known for t in words) / len(words) if words else 0.0
        if cov > best_cov:                      # при равенстве остаётся более ранний (исходный) вариант
            best_mode, best_tokens, best_cov = mode, tokens, cov
    return " ".join(best_tokens), best_mode
