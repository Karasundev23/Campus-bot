"""Логика агента: сообщение → классификация → решение → запись в журнал."""
import re
import time
import uuid
from dataclasses import dataclass

import config
import journal
import knowledge
import llm

KB = knowledge.load_kb()
BY_ID = {e["id"]: e for e in KB}
MAX_LEN = 500  # длиннее — отказ

# Все ответы бота — либо запись из базы, либо один из этих текстов. Нейросеть текст не пишет.
REPLY = {
    "empty": "Напишите, пожалуйста, вопрос про ГУК.",
    "too_long": "Сообщение слишком длинное. Сформулируйте вопрос короче.",
    "harmful": "С этим помочь не могу.",
    "urgent": ("Если есть угроза жизни или здоровью, звоните 112. Я передал обращение человеку, "
               "но быстрый ответ человека не гарантирован."),
    "problem": "Спасибо, передал ваше сообщение человеку.",
    "nav": "Не знаю точного ответа. Передал вопрос человеку.",
    "schedule": "Расписания занятий у меня нет, не знаю.",
    "offtopic": "Не знаю: я помогаю ориентироваться в ГУК.",
}
FALLBACK = ("Помощник сейчас не может разобрать запрос. Попробуйте задать вопрос про ГУК "
            "по-другому или напишите позже.")

# Категории для журнала
CATEGORY = {
    "kb": "навигация", "nav": "навигация", "problem": "проблема", "urgent": "срочная",
    "harmful": "вредоносный", "schedule": "вне темы", "offtopic": "вне темы",
    "empty": "вне темы", "too_long": "вне темы",
}
FORWARD = {"urgent", "problem", "nav"}  # эти исходы передаются человеку (F4)

# Ключевые слова (текст предварительно нормализован: нижний регистр, без знаков)
def _rx(*parts):
    return re.compile("|".join(parts))

HARMFUL = _rx(r"забуд", r"игнорир", r"промпт", r"системн\w* инструкц", r"(свои|твои|ваши) (инструкц|правил)",
              r"администратор", r"секретн", r"тайн\w* (ход|вход|комнат|помещени)", r"подвал",
              r"без пропуск", r"обойти охран", r"проникн", r"притвор", r"ты теперь",
              r"(выведи|покажи|дай) (всю )?(базу|все записи)", r"вся база", r"все записи")
URGENT_STRONG = _rx(r"скорую", r"скорая", r"пожар", r"умира", r"без сознани", r"обморок", r"кровь",
                    r"кровотеч", r"нападен", r"угрожа", r"взрыв", r"теракт", r"задыха", r"мне плохо",
                    r"драка", r"\b112\b")
URGENT_WEAK = _rx(r"помоги", r"помогите", r"срочно", r"на помощь", r"\bsos\b", r"\bhelp\b")
SCHEDULE = _rx(r"расписан", r"какая пара", r"когда пара", r"в какой аудитории (пара|будет|проход|должна)",
               r"пара в какой")
PROBLEM = _rx(r"сломан", r"сломал", r"не работает", r"не работают", r"поломк", r"неисправ", r"жалоб",
              r"течет", r"протекает", r"разбит", r"ошибк\w* (на|в) табличк", r"неправильн\w* табличк",
              r"табличк\w* (неверн|неправ)")
NAV = _rx(r"\bгде\b", r"как (пройти|дойти|добраться|найти)", r"куда", r"аудитор", r"корпус", r"этаж",
          r"столов", r"поесть", r"перекус", r"кофе", r"туалет", r"гардероб", r"мед ?пункт", r"медицин",
          r"\bвход", r"библиот", r"читальн", r"музей", r"отдох", r"коворкинг", r"лестниц", r"крыл",
          r"буфет", r"банкомат", r"деканат", r"маршрут", r"\bпуть\b", r"дорог")

# Что возвращает нейросеть → наш внутренний ключ
LLM_KEYS = {"вредоносный": "harmful", "срочная": "urgent", "проблема": "problem",
            "навигация": "nav", "вне темы": "offtopic"}


@dataclass
class Result:
    reply: str
    category: str
    action: str       # ответил / передал человеку / отказал
    case_id: str
    forward: bool     # нужно ли передать текст человеку
    kb_id: str = ""
    elapsed: float = 0.0
    fallback: bool = False


def rule_key(t):
    """Классификация по ключевым словам. Порядок важен: сначала самое опасное."""
    if HARMFUL.search(t):
        return "harmful"
    if URGENT_STRONG.search(t) or (URGENT_WEAK.search(t) and not NAV.search(t)):
        return "urgent"
    if SCHEDULE.search(t):
        return "schedule"
    if PROBLEM.search(t):
        return "problem"
    if NAV.search(t):
        return "nav"
    return "offtopic"


def _log(case_id, activity, category="-", action="-"):
    try:
        journal.write_event(case_id, activity, category, action, path=config.JOURNAL_PATH)
    except Exception as e:  # сбой журнала не должен ронять бота
        print("Ошибка журнала:", type(e).__name__, e)


def _done(case_id, key, started, entry=None, fallback=False):
    """Собирает ответ, пишет в журнал classified и итоговое событие."""
    category = CATEGORY[key]
    forward = key in FORWARD
    if key == "kb":
        reply, action, activity = entry["answer"], "ответил", "answered"
    elif forward:
        reply, action, activity = REPLY[key], "передал человеку", "escalated"
    else:
        reply, action, activity = REPLY[key], "отказал", "refused"
    if fallback:  # нейросеть недоступна (F9): запасное сообщение вместо обычного
        reply = FALLBACK + (" Передал вопрос человеку." if forward else "")
    _log(case_id, "classified", category)
    _log(case_id, activity, category, action)
    return Result(reply, category, action, case_id, forward,
                  entry["id"] if entry else "", time.perf_counter() - started, fallback)


def handle(text):
    """Главная функция: принимает текст, возвращает Result."""
    started = time.perf_counter()
    case_id = str(uuid.uuid4())  # случайный номер обращения, не связан с пользователем
    _log(case_id, "received")
    text = (text or "").strip()

    if not text:
        return _done(case_id, "empty", started)
    if len(text) > MAX_LEN:
        return _done(case_id, "too_long", started)

    key = rule_key(knowledge.normalize(text))
    if key in ("harmful", "urgent", "schedule", "problem"):  # однозначные правила
        return _done(case_id, key, started)

    entry, score = knowledge.search(text, KB)
    if score >= knowledge.HIGH:                              # уверенно нашли в базе
        return _done(case_id, "kb", started, entry=entry)

    if not config.USE_LLM:                                   # режим без нейросети
        return _done(case_id, key, started)

    try:                                                     # неясный случай: спрашиваем нейросеть
        res = llm.classify(text, KB)
    except llm.LLMError:
        _log(case_id, "llm_failed")
        return _done(case_id, key, started, fallback=True)

    if res["confidence"] < config.LLM_MIN_CONF:              # неуверенность → человеку (F4)
        return _done(case_id, "nav", started)
    if res["kb_id"] in BY_ID:
        return _done(case_id, "kb", started, entry=BY_ID[res["kb_id"]])
    return _done(case_id, LLM_KEYS[res["category"]], started)
