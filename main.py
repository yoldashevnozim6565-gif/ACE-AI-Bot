
import os
import json
import urllib.request
import telebot
from telebot import types

TOKEN = os.getenv("BOT_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

bot = telebot.TeleBot(TOKEN)

@bot.message_handler(commands=['start'])
def start(message):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("🤖 AI Chat", "🎨 AI Image")
    markup.row("🎬 AI Video", "🎵 AI Music")
    markup.row("🔥 AI Trends", "💎 Balance")

    bot.send_message(
        message.chat.id,
        "✨ Welcome to ACE AI!\n\nYour Personal AI Studio 🚀",
        reply_markup=markup
    )

@bot.message_handler(func=lambda message: True)
def menu(message):
    if message.text == "🤖 AI Chat":
        bot.send_message(message.chat.id, "🤖 Savolingizni yozing!")
        return

    if message.text in ["🎨 AI Image", "🎬 AI Video",
                        "🎵 AI Music", "🔥 AI Trends", "💎 Balance"]:
        bot.send_message(
            message.chat.id,
            "✨ Bu funksiya tez orada ishga tushadi!"
        )
        return

    if not GEMINI_KEY:
        bot.reply_to(message, "Gemini API kaliti sozlanmagan.")
        return

    try:
        url = "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"

        data = {
            "contents": [{
                "parts": [{"text": message.text}]
            }]
        }

        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-goog-api-key": GEMINI_KEY
            }
        )

        with urllib.request.urlopen(req, timeout=60) as response:
            result = json.loads(response.read().decode("utf-8"))

        answer = result["candidates"][0]["content"]["parts"][0]["text"]
        bot.reply_to(message, answer)

    except Exception:
        bot.reply_to(message, "⚠️ Xatolik yuz berdi. Keyinroq urinib ko‘ring.")

bot.infinity_polling()
