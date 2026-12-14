"""Настройки проекта. Секреты (токен) берутся из файла .env, которого нет в репозитории."""
import os

try:
    from dotenv import load_dotenv
    load_dotenv()  # читает .env рядом с проектом, если он есть
except ImportError:
    pass

BASE = os.path.dirname(os.path.abspath(__file__))

JOURNAL_PATH = os.getenv("JOURNAL_PATH", os.path.join(BASE, "logs", "journal.jsonl"))
KB_PATH = os.getenv("KB_PATH", os.path.join(BASE, "kb.json"))

# Нейросеть (Ollama). USE_LLM=0 отключает её полностью: останутся поиск по базе и ключевые слова.
USE_LLM = os.getenv("USE_LLM", "1") == "1"
OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen3.5:4b")
LLM_TIMEOUT = float(os.getenv("LLM_TIMEOUT", "15"))      # секунд
LLM_MIN_CONF = float(os.getenv("LLM_MIN_CONF", "0.6"))   # ниже этого порога обращение уходит человеку

# Telegram
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID", "")           # куда передавать обращения
