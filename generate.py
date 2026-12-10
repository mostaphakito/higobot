import os
import requests
import torch
from diffusers import StableDiffusionPipeline
import time

torch.set_num_threads(4)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT")
STYLE = os.getenv("STYLE", "")

def upload_to_gofile(file_path):
    print("⏳ Uploading to GoFile...", flush=True)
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
    print("⏳ Loading Civitai Model (Realistic Vision)...", flush=True)
    
    try:
        # تحميل النموذج من الملف الذي قمنا بتنزيله
        pipe = StableDiffusionPipeline.from_single_file(
            "./models/model.safetensors",
            torch_dtype=torch.float32,
            safety_checker=None # تعطيل الفلتر تماماً
        )
        
        pipe = pipe.to("cpu")
        pipe.enable_attention_slicing()
        
        print("✅ Model loaded successfully!", flush=True)
    except Exception as e:
        print(f"❌ Error loading model: {e}", flush=True)
        return

    # أوامر لجعل الصورة واقعية جداً (محاكاة كاميرا DSLR)
    realistic_prompt = "RAW photo, 8k uhd, dslr, soft lighting, high quality, film grain, Fujifilm XT3, incredibly detailed, intricate details"
    
    if STYLE and STYLE.lower() not in ["custom", ""]:
        prompt = f"{USER_PROMPT}, {STYLE} style, {realistic_prompt}"
    else:
        prompt = f"{USER_PROMPT}, {realistic_prompt}"

    # منع أي طابع رسومي أو نصوص
    negative_prompt = (
        "illustration, 3d, cgi, render, sketch, painting, drawing, anime, cartoon, "
        "graphic, digital art, text, watermark, signature, ugly, blurry, deformed, "
        "bad anatomy, extra limbs, disfigured"
    )
    
    print(f"🎨 Generating realistic image...", flush=True)
    
    try:
        # 25 خطوة تعطي تفاصيل أفضل
        image = pipe(
            prompt=prompt, 
            negative_prompt=negative_prompt, 
            num_inference_steps=25, 
            guidance_scale=7.0,
            width=512,
            height=768
        ).images[0]
        
        image_path = "output.png"
        image.save(image_path)
        print("✅ Image generated!", flush=True)
        
    except Exception as e:
        print(f"❌ Error during generation: {e}", flush=True)
        return
    
    print("📤 Attempting to send to Telegram...", flush=True)
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    
    with open(image_path, 'rb') as f:
        response = requests.post(
            url, 
            data={'chat_id': CHAT_ID, 'caption': f"📸 Civitai Realistic: {STYLE}"}, 
            files={'photo': f}
        )
    
    if response.status_code == 200:
        print("✅ Sent to Telegram successfully!", flush=True)
    else:
        print(f"⚠️ Telegram rejected the image (NSFW). Uploading to GoFile...", flush=True)
        link = upload_to_gofile(image_path)
        if link:
            text_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
            msg = f"⚠️ تليجرام رفض إرسال الصورة مباشرة.\n\n🔗 **رابط تحميل الصورة:**\n{link}"
            requests.post(text_url, json={"chat_id": CHAT_ID, "text": msg})
            print("✅ Sent GoFile link to Telegram!", flush=True)

if __name__ == "__main__":
    main()
