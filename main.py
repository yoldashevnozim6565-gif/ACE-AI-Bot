import os
import telebot
from telebot import types

TOKEN = os.getenv("BOT_TOKEN")
bot = telebot.TeleBot(TOKEN)

@bot.message_handler(commands=['start'])
def start(message):
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    markup.row("🎨 AI Image", "🎬 AI Video")
    markup.row("🤖 AI Chat", "🎵 AI Music")
    markup.row("🔥 AI Trends", "💎 Balance")

    bot.send_message(
        message.chat.id,
        "✨ Welcome to ACE AI!\n\nYour Personal AI Studio 🚀",
        reply_markup=markup
    )

@bot.message_handler(func=lambda message: True)
def menu(message):
    bot.reply_to(
        message,
        "✨ ACE AI is getting ready!\nThis feature will be available soon."
    )

bot.infinity_polling()
