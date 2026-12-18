"""Консольный режим: проверка агента без Telegram."""
import agent
import report


def main():
    print("Бот-навигатор ГУК (консольный режим). Команды: /report, exit.")
    while True:
        try:
            text = input("Вы: ")
        except (EOFError, KeyboardInterrupt):
            break
        if text.strip().lower() in ("exit", "quit", "выход"):
            break
        if text.strip() == "/report":
            print(report.summarize())
            continue
        r = agent.handle(text, session="console")
        print("Бот:", r.reply)
        print(f"  [категория: {r.category}; действие: {r.action}; {r.elapsed:.2f} с]")
        if r.forward:
            print(f"  [передано человеку: {text.strip()}]")


if __name__ == "__main__":
    main()
