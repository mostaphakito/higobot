import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import requests
import os
import time
import json

BOT_TOKEN = os.getenv("BOT_TOKEN")
GITHUB_TOKEN = os.getenv("GH_PAT")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0")) # ⚠️ يجب وضع رقمك هنا في إعدادات المستودع
REPO_NAME = "mostaphakito/higobot"

bot = telebot.TeleBot(BOT_TOKEN)

# ملف لحفظ المستخدمين المصرح لهم
USERS_FILE = "allowed_users.json"

def load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, "r") as f:
            return json.load(f)
    return []

def save_users(users):
    with open(USERS_FILE, "w") as f:
        json.dump(users, f)

allowed_users = load_users()

STYLES = {
    "cyberpunk": "🌆 سايبربانك",
    "renaissance": "🖼️ عصر النهضة",
    "70s": "📻 السبعينيات",
    "realistic": "📸 واقعي",
    "custom": "✍️ وصف حر (مخصص)"
}

user_choices = {}
user_last_request = {}

# دالة التحقق من الصلاحية
def is_authorized(user_id):
    if user_id == ADMIN_ID:
        return True
    return str(user_id) in allowed_users

@bot.message_handler(commands=['start', 'avatar'])
def show_styles(message):
    user_id = message.from_user.id
    
    if not is_authorized(user_id):
        markup = InlineKeyboardMarkup()
        markup.add(InlineKeyboardButton("📩 طلب إذن الاستخدام", callback_data="request_access"))
        bot.send_message(user_id, "⛔ **عذراً، أنت غير مصرح لك باستخدام هذا البوت.**\n\nإذا كنت تعتقد أن هذا خطأ، يمكنك طلب الإذن من المدير.", reply_markup=markup, parse_mode="Markdown")
        return

    # إذا كان مصرحاً له
    markup = InlineKeyboardMarkup(row_width=2)
    buttons = [InlineKeyboardButton(name, callback_data=f"style_{key}") for key, name in STYLES.items()]
    markup.add(*buttons)
    bot.send_message(user_id, "🎨 **مرحباً بك!**\nاختر النمط:", reply_markup=markup, parse_mode="Markdown")

# معالج طلب الانضمام
@bot.callback_query_handler(func=lambda call: call.data == "request_access")
def handle_access_request(call):
    user_id = call.from_user.id
    username = call.from_user.username or "لا يوجد معرف"
    name = call.from_user.first_name
    
    bot.answer_callback_query(call.id, "تم إرسال طلبك للمدير.")
    bot.edit_message_text("⏳ تم إرسال طلبك. يرجى الانتظار حتى يوافق المدير.", call.message.chat.id, call.message.message_id)
    
    # إرسال الطلب للمدير
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("✅ موافقة", callback_data=f"approve_{user_id}"))
    markup.add(InlineKeyboardButton("❌ رفض", callback_data=f"reject_{user_id}"))
    
    msg = f"🔔 **طلب إذن جديد:**\n\n👤 الاسم: {name}\n🔗 المعرف: @{username}\n🆔 الآيدي: `{user_id}`"
    bot.send_message(ADMIN_ID, msg, reply_markup=markup, parse_mode="Markdown")

# معالج أزرار الموافقة والرفض (للمدير فقط)
@bot.callback_query_handler(func=lambda call: call.data.startswith('approve_') or call.data.startswith('reject_'))
def handle_admin_decision(call):
    if call.from_user.id != ADMIN_ID:
        return # فقط المدير يمكنه الضغط
    
    action, user_id = call.data.split('_')
    user_id = str(user_id)
    
    if action == "approve":
        if user_id not in allowed_users:
            allowed_users.append(user_id)
            save_users(allowed_users)
        bot.edit_message_text(f"✅ تمت الموافقة على المستخدم {user_id}، وتم إضافته للقائمة.", call.message.chat.id, call.message.message_id)
        bot.send_message(user_id, "✅ **تمت الموافقة!**\nأرسل /start لبدء استخدام البوت.")
    else:
        bot.edit_message_text(f"❌ تم رفض المستخدم {user_id}.", call.message.chat.id, call.message.message_id)
        bot.send_message(user_id, "❌ عذراً، تم رفض طلبك من قبل المدير.")

# أوامر إدارية إضافية
@bot.message_handler(commands=['list_users'])
def list_users(message):
    if message.from_user.id != ADMIN_ID: return
    if not allowed_users:
        bot.reply_to(message, "لا يوجد مستخدمون مصرح لهم غيرك.")
    else:
        users_str = "\n".join(allowed_users)
        bot.reply_to(message, f"👥 المستخدمون المصرح لهم:\n{users_str}")

@bot.message_handler(commands=['remove'])
def remove_user(message):
    if message.from_user.id != ADMIN_ID: return
    try:
        user_id = message.text.split()[1]
        if user_id in allowed_users:
            allowed_users.remove(user_id)
            save_users(allowed_users)
            bot.reply_to(message, f"✅ تم حذف المستخدم {user_id}.")
        else:
            bot.reply_to(message, "المستخدم غير موجود في القائمة.")
    except:
        bot.reply_to(message, "الاستخدام: /remove 123456789")

@bot.callback_query_handler(func=lambda call: call.data.startswith('style_'))
def handle_style(call):
    user_id = call.from_user.id
    if not is_authorized(user_id): return

    user_choices[user_id] = call.data.split('_')[1]
    bot.edit_message_text("✅ أرسل الآن وصف الصورة:", call.message.chat.id, call.message.message_id)

@bot.message_handler(func=lambda message: message.from_user.id in user_choices)
def handle_prompt(message):
    user_id = message.from_user.id
    if not is_authorized(user_id): return

    current_time = time.time()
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

def stop_bot():
    time.sleep(19500) 
    os._exit(0)

if __name__ == "__main__":
    print("🚀 Admin Bot Started...")
    from threading import Thread
    Thread(target=stop_bot, daemon=True).start()
    bot.infinity_polling()
