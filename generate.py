import os
import requests
import torch
from diffusers import StableDiffusionPipeline, DPMSolverMultistepScheduler

# استخدام كامل أنوية المعالج لتسريع التوليد
torch.set_num_threads(4)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT")
STYLE = os.getenv("STYLE", "")

def upload_to_gofile(file_path):
    print("⏳ Telegram rejected the image. Uploading to GoFile...", flush=True)
    try:
        with open(file_path, 'rb') as f:
            files = {'file': f}
            response = requests.post('https://upload.gofile.io/uploadFile', files=files)
            data = response.json()
            if data['status'] == 'ok':
                return data['data']['downloadPage']
            else:
                print(f"GoFile Error: {data}", flush=True)
    except Exception as e:
        print(f"GoFile Exception: {e}", flush=True)
    return None

def main():
    print("⏳ Loading Stable Diffusion Model (from Cache)...", flush=True)
    
    # استخدام نموذج SD 1.5 مع تعطيل فلتر الأمان
    model_id = "runwayml/stable-diffusion-v1-5"
    pipe = StableDiffusionPipeline.from_pretrained(
        model_id, 
        torch_dtype=torch.float32, 
        safety_checker=None 
    )
    
    # استخدام مجدول سريع لتقليل الخطوات إلى 8
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(pipe.scheduler.config)
    pipe = pipe.to("cpu")
    pipe.enable_attention_slicing()
    
    print("✅ Model loaded successfully!", flush=True)
    
    # تجهيز البرومبت
    if STYLE and STYLE.lower() not in ["custom", ""]:
        prompt = f"{USER_PROMPT}, {STYLE} style, masterpiece, best quality, highly detailed, vivid colors"
    else:
        prompt = f"{USER_PROMPT}, masterpiece, best quality, highly detailed, vivid colors"

    negative_prompt = "text, watermark, signature, logo, ugly, blurry, low quality, deformed, bad anatomy"
    
    print(f"🎨 Generating image for: {prompt}", flush=True)
    
    # توليد الصورة
    image = pipe(
        prompt, 
        negative_prompt=negative_prompt, 
        num_inference_steps=8, 
        guidance_scale=7.5,
        width=512,
        height=512
    ).images[0]
    
    # حفظ الصورة في السيرفر (ليتم رفعها كـ Artifact)
    image_path = "output.png"
    image.save(image_path)
    
    # محاولة إرسال الصورة إلى تليجرام
    print("📤 Attempting to send to Telegram...", flush=True)
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    
    with open(image_path, 'rb') as f:
        response = requests.post(
            url, 
            data={'chat_id': CHAT_ID, 'caption': f"🎨 النمط: {STYLE}"}, 
            files={'photo': f}
        )
    
    # التحقق من رد تليجرام
    if response.status_code == 200:
        print("✅ Sent to Telegram successfully!", flush=True)
    else:
        print(f"⚠️ Telegram rejected the image! Code: {response.status_code}", flush=True)
        # رفض تليجرام الصورة، نرفعها على GoFile
        link = upload_to_gofile(image_path)
        
        if link:
            text_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
            msg = f"⚠️ تليجرام رفض إرسال الصورة مباشرة (محتوى غير مسموح).\n\n🔗 **رابط تحميل الصورة:**\n{link}"
            requests.post(text_url, json={"chat_id": CHAT_ID, "text": msg})
            print("✅ Sent GoFile link to Telegram!", flush=True)
        else:
            print("❌ Failed to upload to GoFile as well.", flush=True)

if __name__ == "__main__":
    main()
