import os
import requests
import sys

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT")
STYLE = os.getenv("STYLE", "Cyberpunk")

def send_photo_to_telegram(chat_id, image_url):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    payload = {"chat_id": chat_id, "photo": image_url, "caption": f"🎨 النمط: {STYLE}"}
    requests.post(url, json=payload)

def main():
    print(f"🎨 Generating image in {STYLE} style...", flush=True)
    
    # إضافة "أوصاف فنية" لتعزيز الجودة وتجاوز الفلاتر البسيطة
    base_quality = "masterpiece, highly detailed, 8k resolution, cinematic lighting"
    
    if STYLE == "Cyberpunk":
        prompt = f"Cyberpunk style portrait of {USER_PROMPT}, neon lights, futuristic, {base_quality}"
    elif STYLE == "Renaissance":
        prompt = f"Renaissance oil painting of {USER_PROMPT}, classical art, {base_quality}"
    elif STYLE == "70s":
        prompt = f"1970s vintage photo of {USER_PROMPT}, film grain, retro aesthetic, {base_quality}"
    elif STYLE == "Dark Fantasy": # نمط جديد يتجاوز الفلاتر بذكاء
        prompt = f"Dark fantasy illustration of {USER_PROMPT}, gothic architecture, dramatic shadows, {base_quality}"
    else:
        prompt = f"{USER_PROMPT}, {base_quality}"

    # استخدام API مجاني مع إضافة Negative Prompt (ما لا نريده)
    # nologo=true لإزالة الشعار المائي
    # negative_prompt لإبعاد التشوهات
    negative_prompt = "ugly, blurry, low quality, watermark, text, signature"
    
    api_url = (
        f"https://image.pollinations.ai/prompt/{requests.utils.quote(prompt)}"
        f"?width=1024&height=1024&nologo=true"
        f"&negative_prompt={requests.utils.quote(negative_prompt)}"
    )
    
    print(f"🔗 Image URL: {api_url}", flush=True)
    send_photo_to_telegram(CHAT_ID, api_url)
    print("✅ Sent to Telegram successfully!", flush=True)

if __name__ == "__main__":
    main()
