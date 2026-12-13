import os
from journal import write_event

P = "docs/demo/journal_ok.jsonl"
os.makedirs("docs/demo", exist_ok=True)
open(P, "w").close()  # очистить, чтобы повторный запуск не дописывал в старый файл

write_event("c1", "received", "навигация", "-", path=P)
write_event("c1", "answered", "навигация", "ответил", path=P)
write_event("c2", "escalated", "проблема", "передал человеку", path=P)
print("готово:", P)