import os
import requests
import sys

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT")
STYLE = os.getenv("STYLE", "Cyberpunk")

def send_photo_to_telegram(chat_id, image_url):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    payload = {"chat_id": chat_id, "photo": image_url, "caption": f"🎨 تم إنشاء صورتك بنمط {STYLE}!"}
    requests.post(url, json=payload)

def main():
    print(f"🎨 Generating image in {STYLE} style...", flush=True)
    
    # تجهيز البرومبت بناءً على النمط
    if STYLE == "Cyberpunk":
        prompt = f"Cyberpunk style portrait of {USER_PROMPT}, neon lights, futuristic, highly detailed, 8k"
    elif STYLE == "Renaissance":
        prompt = f"Renaissance oil painting portrait of {USER_PROMPT}, classical art, masterpiece, highly detailed"
    elif STYLE == "70s":
        prompt = f"1970s vintage photo portrait of {USER_PROMPT}, retro aesthetic, film grain, vintage colors"
    else:
        prompt = USER_PROMPT

    # استخدام API مجاني لتوليد الصور
    api_url = f"https://image.pollinations.ai/prompt/{requests.utils.quote(prompt)}?width=1024&height=1024&nologo=true"
    
    print(f"🔗 Image URL: {api_url}", flush=True)
    
    # إرسال الصورة إلى تليجرام
    send_photo_to_telegram(CHAT_ID, api_url)
    print("✅ Sent to Telegram successfully!", flush=True)

if __name__ == "__main__":
    main()
