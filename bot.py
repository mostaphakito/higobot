import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import requests
import os
import time
import json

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
user_edit_state = {} # لتخزين حالة تعديل الصور
user_last_request = {}

def is_authorized(user_id):
    return user_id == ADMIN_ID or str(user_id) in allowed_users

@bot.message_handler(commands=['start', 'avatar'])
def show_styles(message):
    user_id = message.from_user.id
    if not is_authorized(user_id):
        markup = InlineKeyboardMarkup().add(InlineKeyboardButton("📩 طلب إذن", callback_data="request_access"))
        bot.send_message(user_id, "⛔ غير مصرح.", reply_markup=markup)
        return

    markup = InlineKeyboardMarkup(row_width=2)
    buttons = [
        InlineKeyboardButton("🖼️ تعديل صورة (Img2Img)", callback_data="style_img2img"),
        InlineKeyboardButton("📸 توليد صورة واقعية", callback_data="style_realistic")
    ]
    markup.add(*buttons)
    bot.send_message(user_id, "🎨 **اختر الخدمة:**", reply_markup=markup, parse_mode="Markdown")

@bot.callback_query_handler(func=lambda call: call.data == "style_img2img")
def ask_for_image(call):
    bot.edit_message_text("📸 **أرسل لي الصورة التي تريد تعديلها الآن.**", call.message.chat.id, call.message.message_id)

@bot.message_handler(content_types=['photo'])
def handle_photo(message):
    user_id = message.from_user.id
    if not is_authorized(user_id): return
    
    # حفظ مسار الصورة مؤقتاً
    file_info = bot.get_file(message.photo[-1].file_id)
    user_edit_state[user_id] = {"file_path": file_info.file_path}
    
    bot.reply_to(message, "✅ تم استلام الصورة!\n\nالآن أرسل لي **الوصف** (مثلاً: اجعل الشخص يرتدي درع فضاء، أو اجعله في مدينة سايبربانك).")

@bot.message_handler(func=lambda message: message.from_user.id in user_choices or message.from_user.id in user_edit_state)
def handle_prompt(message):
    user_id = message.from_user.id
    if not is_authorized(user_id): return

    current_time = time.time()
    if user_id in user_last_request and (current_time - user_last_request[user_id]) < 120:
        bot.reply_to(message, "⚠️ يرجى الانتظار دقيقتين بين كل طلب.")
        return

    prompt = message.text
    user_last_request[user_id] = current_time
    bot.reply_to(message, "⏳ **تم استلام طلبك!**\nجاري المعالجة (قد يستغرق 5-8 دقائق).")
    
    url = f"https://api.github.com/repos/{REPO_NAME}/dispatches"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}", "Accept": "application/vnd.github+json"}

    # إذا كان المستخدم يعدل صورة
    if user_id in user_edit_state:
        file_path = user_edit_state[user_id]["file_path"]
        downloaded_file = bot.download_file(file_path)
        with open("temp_image.jpg", 'wb') as new_file:
            new_file.write(downloaded_file)
        
        # رفع الصورة إلى Catbox (مجاني ولا يحتاج تسجيل)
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
    
    # توليد عادي من نص
    else:
        style = user_choices.get(user_id, "realistic")
        data = {
            "event_type": "generate_avatar",
            "client_payload": {"chat_id": message.chat.id, "prompt": prompt, "style": style}
        }
        del user_choices[user_id]
        
    requests.post(url, headers=headers, json=data)
