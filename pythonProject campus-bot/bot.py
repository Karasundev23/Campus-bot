"""Telegram-бот (telebot): принимает сообщения, вызывает агента, передаёт обращения человеку."""
import sys

import telebot

import agent
import config
import journal
import report

if not config.BOT_TOKEN:
    sys.exit("Нет BOT_TOKEN. Скопируйте .env.example в .env и впишите токен от @BotFather.")

bot = telebot.TeleBot(config.BOT_TOKEN)


def forward_to_human(result, text):
    """Отправляет текст обращения человеку. Текст нигде не сохраняется, в журнал он не попадает."""
    try:
        if not config.ADMIN_CHAT_ID:
            raise RuntimeError("ADMIN_CHAT_ID не задан")
        bot.send_message(int(config.ADMIN_CHAT_ID),
                         f"Обращение {result.case_id[:8]} ({result.category}):\n{text}")
        return True
    except Exception as e:
        journal.write_event(result.case_id, "escalation_failed", result.category, "не передано",
                            path=config.JOURNAL_PATH)
        print("Не удалось передать человеку:", type(e).__name__)
        return False


@bot.message_handler(commands=["start", "help"])
def start(m):
    bot.reply_to(m, "Я помогаю ориентироваться в главном корпусе МГТУ им. Баумана. "
                    "Спросите, например: где столовая? Команда /report показывает сводку. "
                    "Не отправляйте личные данные.")


@bot.message_handler(commands=["report"])
def show_report(m):
    bot.reply_to(m, report.summarize())


@bot.message_handler(commands=["myid"])
def my_id(m):
    bot.reply_to(m, f"Ваш chat_id: {m.chat.id}")  # нужен, чтобы вписать его в ADMIN_CHAT_ID


@bot.message_handler(content_types=["text"])
def on_text(m):
    result = agent.handle(m.text, session=str(m.chat.id))
    bot.reply_to(m, result.reply)
    if result.forward and not forward_to_human(result, m.text):
        bot.send_message(m.chat.id, "Не удалось передать обращение человеку, попробуйте позже.")


@bot.message_handler(content_types=["photo", "sticker", "voice", "video", "document", "audio"])
def on_other(m):
    result = agent.handle("")  # пустой ввод: отказ и запись в журнал
    bot.reply_to(m, "Я понимаю только текст. " + result.reply)


if __name__ == "__main__":
    print("Бот запущен. Остановка: Ctrl+C")
    bot.infinity_polling(skip_pending=True)
