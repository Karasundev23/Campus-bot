"""Короткие бытовые реплики (приветствие, благодарность, прощание): ответы берутся из smalltalk.json."""
import json
import os
import random

import config

PATH = os.path.join(config.BASE, "smalltalk.json")
try:
    with open(PATH, encoding="utf-8") as f:
        PHRASES = json.load(f)
except (OSError, ValueError):
    PHRASES = {}
DEFAULT = "Спросите что-нибудь про ГУК, например: где столовая?"

# kind: (ключевые слова, слова-добавки). Сообщение считается репликой, если ВСЕ слова из этих наборов
# и есть хотя бы одно ключевое.
KINDS = {
    "greet": ({"привет", "приветствую", "здравствуйте", "здравствуй", "здорово", "hello", "hi", "hey",
               "хай", "хей", "салют", "добрый", "доброе"},
              {"день", "вечер", "утро", "ночи"}),
    "thanks": ({"спасибо", "благодарю", "сенкс", "thanks", "thx", "мерси", "благодарен", "благодарна",
                "отлично", "супер", "круто", "класс", "понятно", "ясно", "понял", "ок", "окей", "хорошо"},
               {"большое", "огромное", "вам", "тебе", "за", "помощь", "ответ"}),
    "bye": ({"пока", "свидания", "увидимся", "bye", "прощай", "удачи", "досвидания"},
            {"до", "всего", "доброго", "хорошего", "дня", "вечера"}),
    "howareyou": ({"дела", "поживаешь", "жизнь", "настроение"},
                  {"как", "ты", "у", "тебя", "твои", "сам", "сама", "а"}),
    "help": ({"умеешь", "можешь", "команды", "пользоваться", "кто"},
             {"что", "ты", "как", "тобой", "бот", "вообще", "все", "всё"}),
}
COMMON = {"бот", "навигатор", "всем", "друг", "пожалуйста", "ну", "же", "и"}
ALL_WORDS = set(COMMON)
for core, extra in KINDS.values():
    ALL_WORDS |= core | extra


def kind(tokens):
    """Возвращает вид реплики по списку слов или None."""
    if not tokens or len(tokens) > 6:
        return None
    for name, (core, extra) in KINDS.items():
        if all(t in core or t in extra or t in COMMON for t in tokens) and any(t in core for t in tokens):
            return name
    return None


def reply(name):
    phrases = PHRASES.get(name) or PHRASES.get("generic") or [DEFAULT]
    return random.choice(phrases)
