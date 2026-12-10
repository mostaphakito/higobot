import os
import requests
import torch
from diffusers import StableDiffusionPipeline
from PIL import Image, ImageDraw, ImageFont
import time

torch.set_num_threads(4)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT")
STYLE = os.getenv("STYLE", "")

def upload_to_gofile(file_path):
    try:
        with open(file_path, 'rb') as f:
            files = {'file': f}
            response = requests.post('https://upload.gofile.io/uploadFile', files=files)
            data = response.json()
            if data['status'] == 'ok':
                return data['data']['downloadPage']
    except Exception as e:
        print(f"GoFile Error: {e}", flush=True)
    return None

def main():
    print("⏳ Loading Model (from Cache)...", flush=True)
    
    try:
        pipe = StableDiffusionPipeline.from_pretrained(
            "SG161222/Realistic_Vision_V5.1_noVAE",
            torch_dtype=torch.float32,
            safety_checker=None
        )
        pipe = pipe.to("cpu")
        pipe.enable_attention_slicing()
        print("✅ Model loaded!", flush=True)
    except Exception as e:
        print(f"❌ Error loading model: {e}", flush=True)
        return

    # نطلب من الذكاء الاصطناعي رسم الخلفية والزخارف فقط (بدون نص)
    prompt = "Islamic geometric patterns background, soft cream and sage green, subtle gold accents, glowing crescent moon, clean modern aesthetic, high quality, no text"
    negative_prompt = "text, watermark, ugly, blurry, low quality, people, faces, complex objects"

    print(f"🎨 Generating background image...", flush=True)
    
    try:
        # تقليل الخطوات لتسريع العملية
        image = pipe(
            prompt=prompt, 
            negative_prompt=negative_prompt, 
            num_inference_steps=15, 
            guidance_scale=7.0,
            width=512,
            height=768
        ).images[0]
        
        # 🔥 سر الكتابة العربية: تحميل خط عربي وكتابة الكلمة فوق الصورة
        print("✍️ Adding Arabic Text overlay...", flush=True)
        
        # تحميل خط عربي (خط أميري أو كايرو)
        font_url = "https://github.com/google/fonts/raw/main/ofl/cairo/Cairo%5Bslnt%2Cwght%5D.ttf"
        font_path = "arabic_font.ttf"
        if not os.path.exists(font_path):
            font_data = requests.get(font_url).content
            with open(font_path, 'wb') as f:
                f.write(font_data)
        
        # فتح الصورة للكتابة عليها
        draw = ImageDraw.Draw(image)
        # استخدام خط بحجم كبير
        font = ImageFont.truetype(font_path, 100)
        
        # حساب مكان النص ليكون في المنتصف بالأعلى
        text = "إسلامي"
        bbox = draw.textbbox((0, 0), text, font=font)
        text_width = bbox[2] - bbox[0]
        x = (512 - text_width) / 2
        y = 50 # المسافة من الأعلى
        
        # كتابة النص باللون الذهبي مع ظل خفيف
        draw.text((x+2, y+2), text, font=font, fill=(0, 0, 0)) # ظل
        draw.text((x, y), text, font=font, fill=(218, 165, 32)) # اللون الذهبي

        image_path = "output.png"
        image.save(image_path)
        print("✅ Image generated with Arabic text!", flush=True)
        
    except Exception as e:
        print(f"❌ Error during generation: {e}", flush=True)
        return
    
    # إرسال الصورة
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    with open(image_path, 'rb') as f:
        response = requests.post(url, data={'chat_id': CHAT_ID}, files={'photo': f})
    
    if response.status_code != 200:
        link = upload_to_gofile(image_path)
        if link:
            requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": CHAT_ID, "text": f"رابط الصورة: {link}"})
        print("✅ Process finished!", flush=True)

if __name__ == "__main__":
    main()
