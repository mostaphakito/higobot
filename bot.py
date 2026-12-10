import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import requests
import os
import time
import json
from threading import Thread

BOT_TOKEN = os.getenv("BOT_TOKEN")
GITHUB_TOKEN = os.getenv("GH_PAT")
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
REPO_NAME = "mostaphakito/higobot"

bot = telebot.TeleBot(BOT_TOKEN)

USERS_FILE = "allowed_users.json"
def load_users():
    if os.path.exists(USERS_FILE):
        with open(USERS_FILE, "r") as f: return json.load(f)
    return []
def save_users(users):
    with open(USERS_FILE, "w") as f: json.dump(users, f)

allowed_users = load_users()
user_choices = {}
user_edit_state = {} 
user_last_request = {}

def is_authorized(user_id):
    return user_id == ADMIN_ID or str(user_id) in allowed_users

@bot.message_handler(commands=['start', 'avatar'])
def show_styles(message):
    user_id = message.from_user.id
    if not is_authorized(user_id):
        markup = InlineKeyboardMarkup().add(InlineKeyboardButton("📩 طلب إذن", callback_data="request_access"))
        bot.send_message(user_id, "⛔ **غير مصرح.**\nاضغط على الزر لطلب الإذن.", reply_markup=markup, parse_mode="Markdown")
        return

    markup = InlineKeyboardMarkup(row_width=2)
    buttons = [
        InlineKeyboardButton("🖼️ تعديل صورة (Img2Img)", callback_data="style_img2img"),
        InlineKeyboardButton("📸 توليد صورة واقعية", callback_data="style_realistic")
    ]
    markup.add(*buttons)
    bot.send_message(user_id, "🎨 **اختر الخدمة:**", reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == "request_access")
def handle_access_request(call):
    user_id = call.from_user.id
    username = call.from_user.username or "لا يوجد"
    name = call.from_user.first_name
    bot.answer_callback_query(call.id, "تم الإرسال للمدير")
    bot.edit_message_text("⏳ تم إرسال طلبك. انتظر الموافقة.", call.message.chat.id, call.message.message_id)
    
    markup = InlineKeyboardMarkup()
    markup.add(InlineKeyboardButton("✅ موافقة", callback_data=f"approve_{user_id}"))
    markup.add(InlineKeyboardButton("❌ رفض", callback_data=f"reject_{user_id}"))
    bot.send_message(ADMIN_ID, f"🔔 طلب جديد:\n👤 {name}\n🔗 @{username}\n🆔 `{user_id}`", reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data.startswith('approve_') or call.data.startswith('reject_'))
def handle_admin_decision(call):
    if call.from_user.id != ADMIN_ID: return
    action, user_id = call.data.split('_')
    if action == "approve":
        if user_id not in allowed_users:
            allowed_users.append(user_id)
            save_users(allowed_users)
        bot.edit_message_text(f"✅ تمت الموافقة على {user_id}", call.message.chat.id, call.message.message_id)
        bot.send_message(user_id, "✅ **تمت الموافقة!**\nأرسل /start للبدء.")
    else:
        bot.edit_message_text(f"❌ تم الرفض", call.message.chat.id, call.message.message_id)

@bot.callback_query_handler(func=lambda call: call.data == "style_img2img")
def ask_for_image(call):
    user_id = call.from_user.id
    if not is_authorized(user_id): return
    user_edit_state[user_id] = True
    bot.edit_message_text("📸 **أرسل لي الصورة التي تريد تعديلها الآن.**", call.message.chat.id, call.message.message_id)

@bot.callback_query_handler(func=lambda call: call.data == "style_realistic")
def ask_for_prompt(call):
    user_id = call.from_user.id
    if not is_authorized(user_id): return
    user_choices[user_id] = "realistic"
    bot.edit_message_text("📝 **أرسل لي وصف الصورة التي تريد توليدها.**", call.message.chat.id, call.message.message_id)

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    user_id = message.from_user.id
    if not is_authorized(user_id) or user_id not in user_edit_state: return
    
    file_info = bot.get_file(message.photo[-1].file_id)
    user_edit_state[user_id] = {"file_path": file_info.file_path}
    bot.reply_to(message, "✅ تم استلام الصورة!\n\nالآن أرسل لي **الوصف** (مثلاً: اجعله في مدينة سايبربانك).")

@bot.message_handler(func=lambda message: message.from_user.id in user_choices or (message.from_user.id in user_edit_state and isinstance(user_edit_state[message.from_user.id], dict)))
def handle_prompt(message):
    user_id = message.from_user.id
    if not is_authorized(user_id): return

    current_time = time.time()
    if user_id in user_last_request and (current_time - user_last_request[user_id]) < 60:
        bot.reply_to(message, "⚠️ انتظر دقيقة واحدة بين كل طلب.")
        return

    prompt = message.text
    user_last_request[user_id] = current_time
    bot.reply_to(message, "⏳ **تم استلام طلبك!**\nجاري المعالجة (قد يستغرق 5-8 دقائق).")
    
    url = f"https://api.github.com/repos/{REPO_NAME}/dispatches"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}

    if user_id in user_edit_state and isinstance(user_edit_state[user_id], dict):
        file_path = user_edit_state[user_id]["file_path"]
        downloaded_file = bot.download_file(file_path)
        with open("temp_image.jpg", 'wb') as new_file:
            new_file.write(downloaded_file)
        
        bot.send_message(user_id, "📤 جاري رفع الصورة للسيرفر...")
        files = {'fileToUpload': open('temp_image.jpg', 'rb')}
        data = {'reqtype': 'fileupload'}
        res = requests.post('https://catbox.moe/user/api.php', data=data, files=files)
        image_url = res.text.strip()
        
        data = {
            "event_type": "edit_avatar",
            "client_payload": {"chat_id": message.chat.id, "prompt": prompt, "image_url": image_url}
        }
        del user_edit_state[user_id]
    
    else:
        style = user_choices.get(user_id, "realistic")
        data = {
            "event_type": "generate_avatar",
            "client_payload": {"chat_id": message.chat.id, "prompt": prompt, "style": style}
        }
        del user_choices[user_id]
        
    requests.post(url, headers=headers, json=data)

def stop_bot():
    time.sleep(19500) 
    os._exit(0)

if __name__ == "__main__":
    print("🚀 Admin Bot Started...")
    Thread(target=stop_bot, daemon=True).start()
    bot.infinity_polling()
