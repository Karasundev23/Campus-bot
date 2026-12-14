"""Замер времени ответа нейросети (для отчёта): первый запрос холодный, остальные тёплые."""
import time

import config
import knowledge
import llm

kb = knowledge.load_kb()
print("Модель:", config.LLM_MODEL)
for i, text in enumerate(["где можно перекусить недорого", "как найти читальный зал", "что тут вообще есть"], 1):
    start = time.perf_counter()
    try:
        res = llm.classify(text, kb)
        print(f"{i}. {time.perf_counter() - start:.1f} с  {res}")
    except llm.LLMError as e:
        print(f"{i}. ошибка за {time.perf_counter() - start:.1f} с: {e}")
