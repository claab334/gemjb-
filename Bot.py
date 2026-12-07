import json
import os
import uuid
from collections import defaultdict
import telebot
from telebot.types import InlineQueryResultArticle, InputTextMessageContent
from google import genai
from google.genai import types

BOT_TOKEN = "9086155950:AAGHDLCyhL5O7k8X8cLF89Xv7BWqbS9WanY"
GEMINI_API_KEY = "AQ.Ab8RN6KyqZ5iZfIGk6oGfjqqEM3B-b6wDUNqS2ZFBvH0iIyWeg"
MY_TELEGRAM_ID = 9086155950

PRIVATE_MAX_MESSAGES = 30
INLINE_MAX_MESSAGES = 20
HISTORY_FILE = "history.json"

bot = telebot.TeleBot(BOT_TOKEN)
client = genai.Client(api_key=GEMINI_API_KEY)


def load_history() -> dict[str, list[dict]]:
    if not os.path.exists(HISTORY_FILE):
        return defaultdict(list)
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        return defaultdict(list, data)
    except Exception:
        return defaultdict(list)


def save_history(data: dict[str, list[dict]]) -> None:
    with open(HISTORY_FILE, "w", encoding="utf-8") as f:
        json.dump(dict(data), f, ensure_ascii=False, indent=2)


raw_history = load_history()


def build_contents(mem_key: str, prompt: str, limit: int) -> list[types.Content]:
    recent = raw_history[mem_key][-limit:]
    contents = [
        types.Content(
            role=item["role"],
            parts=[types.Part.from_text(text=item["text"])],
        )
        for item in recent
    ]
    contents.append(types.Content(role="user", parts=[types.Part.from_text(text=prompt)]))
    return contents


def ask_gemini(mem_key: str, prompt: str, limit: int) -> str:
    contents = build_contents(mem_key, prompt, limit)
    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=contents,
    )
    answer = (response.text or "Пустой ответ от модели.").strip()

    raw_history[mem_key].append({"role": "user", "text": prompt})
    raw_history[mem_key].append({"role": "model", "text": answer})
    save_history(raw_history)
    return answer


@bot.message_handler(func=lambda m: m.from_user and m.from_user.id == MY_TELEGRAM_ID, content_types=["text"])
def handle_private(message):
    text = message.text.strip()
    mem_key = f"private_{message.chat.id}"

    if text.startswith("/start"):
        bot.reply_to(
            message,
            "Бот запущен. Память сохраняется в history.json.\n"
            "Команда /clear — очистить память этого чата.",
        )
        return

    if text.startswith("/clear"):
        raw_history[mem_key] = []
        save_history(raw_history)
        bot.reply_to(message, "Память очищена.")
        return

    bot.send_chat_action(message.chat.id, "typing")
    try:
        answer = ask_gemini(mem_key, text, PRIVATE_MAX_MESSAGES)
        for i in range(0, len(answer), 4000):
            bot.reply_to(message, answer[i : i + 4000])
    except Exception as e:
        bot.reply_to(message, f"Ошибка: {e}")


@bot.inline_handler(func=lambda q: q.from_user and q.from_user.id == MY_TELEGRAM_ID and len(q.query.strip()) > 2)
def handle_inline(query):
    prompt = query.query.strip()
    mem_key = f"inline_{query.from_user.id}"
    try:
        answer = ask_gemini(mem_key, prompt, INLINE_MAX_MESSAGES)
        result = InlineQueryResultArticle(
            id=str(uuid.uuid4()),
            title="Ответ Gemini (нажми, чтобы отправить)",
            description=answer[:100],
            input_message_content=InputTextMessageContent(
                message_text=f"**Вопрос:** {prompt}\n\n{answer[:3900]}",
                parse_mode="Markdown",
            ),
        )
        bot.answer_inline_query(query.id, [result], cache_time=1)
    except Exception:
        pass


if __name__ == "__main__":
    print("Бот запущен...")
    bot.infinity_polling(skip_pending=True)
