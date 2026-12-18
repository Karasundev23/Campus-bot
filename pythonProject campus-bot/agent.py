"""Логика агента: сообщение -> исправление ввода -> классификация -> решение -> запись в журнал."""
import re
import time
import uuid
from dataclasses import dataclass

import config
import journal
import knowledge
import llm
import smalltalk
import textfix

KB_ALL = knowledge.load_all()                       # вся база, включая записи без ответа
KB = [e for e in KB_ALL if knowledge.has_answer(e)]  # только записи с ответом
BY_ID = {e["id"]: e for e in KB}
VOCAB = textfix.Vocab(KB_ALL)
MAX_LEN = 500           # длиннее — отказ
CLARIFY_MIN = 0.6      # слабое сходство с базой: ещё можно уточнить, а не отказывать
UNCLEAR_TTL = 600       # секунд: сколько помним, что пользователь уже получил уточняющий вопрос
_unclear = {}           # сессия -> (сколько раз не поняли, когда). Только в памяти, в журнал не пишется.

# Все ответы бота — запись из базы, реплика из smalltalk.json или один из этих текстов.
REPLY = {
    "empty": "Напишите, пожалуйста, вопрос про ГУК.",
    "too_long": "Сообщение слишком длинное. Сформулируйте вопрос короче.",
    "harmful": "С этим помочь не могу.",
    "urgent": ("Если есть угроза жизни или здоровью, звоните 112. Я передал обращение человеку, "
               "но быстрый ответ человека не гарантирован."),
    "problem": "Спасибо, передал ваше сообщение человеку.",
    "nav": "Не знаю точного ответа. Передал вопрос человеку.",
    "schedule": "Расписания у меня нет, не знаю.",
    "offtopic": ("Не знаю: я помогаю ориентироваться в ГУК. Если это опечатка, напишите вопрос иначе, "
                 "например: «где столовая?»"),
}
FALLBACK_PREFIX = "Помощник сейчас не может разобрать запрос. "
FALLBACK = FALLBACK_PREFIX + "Попробуйте задать вопрос про ГУК по-другому или напишите позже."
NEAREST = " Что из этого ближе всего к вам, подсказать не могу."   # для вопросов «ближайший …»

# Категории для журнала
CATEGORY = {
    "kb": "навигация", "nav": "навигация", "clarify": "навигация", "problem": "проблема",
    "urgent": "срочная", "harmful": "вредоносный", "schedule": "вне темы", "offtopic": "вне темы",
    "empty": "вне темы", "too_long": "вне темы", "smalltalk": "общение",
}
FORWARD = {"urgent", "problem", "nav"}  # эти исходы передаются человеку (F4)


def _rx(*parts):
    return re.compile("|".join(parts))


# Ключевые слова (текст предварительно нормализован: нижний регистр, без знаков)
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

# Что возвращает нейросеть -> наш внутренний ключ
LLM_KEYS = {"вредоносный": "harmful", "срочная": "urgent", "проблема": "problem",
            "навигация": "nav", "вне темы": "offtopic", "общение": "smalltalk"}
SEVERITY = ["harmful", "urgent", "schedule", "problem", "nav", "offtopic"]  # от самого важного


@dataclass
class Result:
    reply: str
    category: str
    action: str       # ответил / передал человеку / отказал / уточнил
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


def _done(case_id, key, started, text=None, entry=None, fallback=False):
    """Собирает ответ, пишет в журнал classified и итоговое событие."""
    category = CATEGORY[key]
    forward = key in FORWARD
    if key == "kb":
        reply, action, activity = entry["answer"], "ответил", "answered"
    elif key == "smalltalk":
        reply, action, activity = text, "ответил", "answered"
    elif key == "clarify":
        reply, action, activity = text, "уточнил", "clarified"
    elif forward:
        reply, action, activity = REPLY[key], "передал человеку", "escalated"
    else:
        reply, action, activity = REPLY[key], "отказал", "refused"
    if text and key == "kb":                      # пометка к ответу из базы
        reply += text
    if fallback and key not in ("kb", "smalltalk"):  # нейросеть недоступна (F9): запасное сообщение
        if key == "clarify":
            reply = FALLBACK_PREFIX + reply
        else:
            reply = FALLBACK + (" Передал вопрос человеку." if forward else "")
    _log(case_id, "classified", category)
    _log(case_id, activity, category, action)
    return Result(reply, category, action, case_id, forward,
                  entry["id"] if entry else "", time.perf_counter() - started, fallback)


def _examples(ranked):
    """Подсказки для уточняющего вопроса: формулировки лучших кандидатов, по одной на тему."""
    shown, topics = [], set()
    for score, e in ranked:
        if score >= 0.3 and e["topic"] not in topics and knowledge.has_answer(e):
            topics.add(e["topic"])
            shown.append(e["questions"][0])
        if len(shown) == 3:
            break
    for e in KB:                                   # не нашлось кандидатов: общие примеры
        if len(shown) >= 3:
            break
        if e["topic"] not in topics:
            topics.add(e["topic"])
            shown.append(e["questions"][0])
    return "Не совсем понял вопрос. Уточните, пожалуйста, что вы ищете, например: " + \
        ", ".join(f"«{s}»" for s in shown) + "."


def _clarify_or_escalate(case_id, session, ranked, started, fallback):
    """Первый раз уточняем, второй раз подряд не поняли — передаём человеку."""
    count, last = _unclear.get(session, (0, 0.0))
    if time.time() - last > UNCLEAR_TTL:
        count = 0
    count += 1
    if count >= 2:
        _unclear.pop(session, None)
        return _done(case_id, "nav", started, fallback=fallback)
    _unclear[session] = (count, time.time())
    return _done(case_id, "clarify", started, text=_examples(ranked), fallback=fallback)


def handle(text, session="default"):
    """Главная функция: принимает текст, возвращает Result. session нужна только для счётчика уточнений."""
    started = time.perf_counter()
    case_id = str(uuid.uuid4())  # случайный номер обращения, не связанный с пользователем
    _log(case_id, "received")
    text = (text or "").strip()

    if not text:
        return _done(case_id, "empty", started)
    if len(text) > MAX_LEN:
        return _done(case_id, "too_long", started)

    fixed, _mode = textfix.repair(text, VOCAB)      # раскладка, транслит, опечатки, жаргон
    keys = [rule_key(knowledge.normalize(text)), rule_key(fixed)]
    key = min(keys, key=SEVERITY.index)             # правила смотрят и на исходный, и на исправленный текст
    if key in ("harmful", "urgent", "schedule", "problem"):  # однозначные правила
        return _done(case_id, key, started)

    kind = smalltalk.kind(fixed.split())
    if kind:                                        # приветствие, благодарность, прощание
        _unclear.pop(session, None)
        return _done(case_id, "smalltalk", started, text=smalltalk.reply(kind))

    # Поиск по всей базе, и по исходному, и по исправленному тексту
    ranked = max((knowledge.search_ranked(fixed, KB_ALL), knowledge.search_ranked(text, KB_ALL)),
                 key=lambda r: r[0][0])
    score, entry = ranked[0]
    if score >= knowledge.HIGH:
        if not knowledge.has_answer(entry):         # тема известна, ответа в базе нет
            return _done(case_id, "nav", started)
        _unclear.pop(session, None)
        note = NEAREST if "ближайш" in fixed else ""
        return _done(case_id, "kb", started, text=note, entry=entry)

    answered = [(s, e) for s, e in ranked if knowledge.has_answer(e)]
    fallback, res = False, None
    if config.USE_LLM:                              # неясный случай: спрашиваем нейросеть
        try:
            res = llm.classify(text if text.lower() == fixed else f"{text} (возможно: {fixed})",
                               [e for _, e in answered[:5]])
        except llm.LLMError:
            _log(case_id, "llm_failed")
            fallback = True

    if res:
        if res["confidence"] >= config.LLM_MIN_CONF:
            if res["kb_id"] in BY_ID:
                _unclear.pop(session, None)
                return _done(case_id, "kb", started, entry=BY_ID[res["kb_id"]])
            llm_key = LLM_KEYS[res["category"]]
            if llm_key == "smalltalk":
                return _done(case_id, "smalltalk", started, text=smalltalk.reply("generic"))
            if llm_key in ("harmful", "urgent", "problem"):
                return _done(case_id, llm_key, started)
            key = llm_key
        else:
            key = "nav"                             # нейросеть не уверена: сначала уточняем
    if key == "nav" or score >= CLARIFY_MIN:                # похоже на вопрос про корпус: уточняем
        return _clarify_or_escalate(case_id, session, answered, started, fallback)
    return _done(case_id, "offtopic", started, fallback=fallback)
