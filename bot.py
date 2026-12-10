import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import requests
import os
import time
from threading import Thread

BOT_TOKEN = os.getenv("BOT_TOKEN")
GITHUB_TOKEN = os.getenv("GH_PAT") # توكن جيت هاب الخاص بك
REPO_NAME = "mostaphakito/higobot"

bot = telebot.TeleBot(BOT_TOKEN)

STYLES = {
    "cyberpunk": "🌆 سايبربانك",
    "renaissance": "🖼️ عصر النهضة",
    "70s": "📻 السبعينيات",
    "realistic": "📸 واقعي",
    "custom": "✍️ وصف حر (مخصص)"
}

user_choices = {}
user_last_request = {}

@bot.message_handler(commands=['start', 'avatar'])
def show_styles(message):
    markup = InlineKeyboardMarkup(row_width=2)
    buttons = [InlineKeyboardButton(name, callback_data=f"style_{key}") for key, name in STYLES.items()]
    markup.add(*buttons)
    bot.send_message(message.chat.id, "🎨 **مرحباً بك!**\nاختر النمط:", reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('style_'))
def handle_style(call):
    user_id = call.from_user.id
    user_choices[user_id] = call.data.split('_')[1]
    bot.edit_message_text("✅ أرسل الآن وصف الصورة:", call.message.chat.id, call.message.message_id)

@bot.message_handler(func=lambda message: message.from_user.id in user_choices)
def handle_prompt(message):
    user_id = message.from_user.id
    current_time = time.time()
    
    # منع السبام (دقيقتان)
    if user_id in user_last_request and (current_time - user_last_request[user_id]) < 120:
        bot.reply_to(message, "⚠️ يرجى الانتظار دقيقتين بين كل طلب.")
        return

    style = user_choices[user_id]
    prompt = message.text
    user_last_request[user_id] = current_time
    
    bot.reply_to(message, "⏳ **تم استلام طلبك!**\nسيستغرق التوليد من 3 إلى 5 دقائق.")
    
    url = f"https://api.github.com/repos/{REPO_NAME}/dispatches"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}
    data = {
        "event_type": "generate_avatar",
        "client_payload": {"chat_id": message.chat.id, "prompt": prompt, "style": style}
    }
    requests.post(url, headers=headers, json=data)
    del user_choices[user_id]

# دالة لإغلاق البوت تلقائياً بعد 5 ساعات و25 دقيقة
def stop_bot():
    time.sleep(19500) 
    print("Time limit reached, stopping bot...")
    os._exit(0)

if __name__ == "__main__":
    print("🚀 Bot Started...")
    # تشغيل مؤقت الإغلاق في الخلفية
    Thread(target=stop_bot, daemon=True).start()
    # تشغيل البوت
    bot.infinity_polling()
