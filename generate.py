import os
import requests
import torch
from diffusers import StableDiffusionPipeline
from PIL import Image
import io
import time

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT")
STYLE = os.getenv("STYLE", "")

def send_photo_to_telegram(image_bytes, caption):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    files = {'photo': ('image.png', image_bytes, 'image/png')}
    data = {'chat_id': CHAT_ID, 'caption': caption}
    requests.post(url, files=files, data=data)

def main():
    print("⏳ Loading Stable Diffusion Model...", flush=True)
    start_time = time.time()
    
    # استخدام نموذج SD 1.5 القياسي
    model_id = "runwayml/stable-diffusion-v1-5"
    
    # تحميل النموذج (سيأخذه من الكاش بسرعة إذا كان محفوظاً)
    pipe = StableDiffusionPipeline.from_pretrained(
        model_id, 
        torch_dtype=torch.float32, # لأننا لا نملك كرت شاشة
        safety_checker=None # تعطيل فلتر الأمان تماماً!
    )
    pipe = pipe.to("cpu")
    
    print(f"✅ Model loaded in {time.time() - start_time:.2f} seconds!", flush=True)
    
    # تجهيز البرومبت
    prompt = f"{USER_PROMPT}, {STYLE} style, masterpiece, best quality, highly detailed"
    negative_prompt = "ugly, blurry, low quality, watermark, text, bad anatomy"
    
    print(f"🎨 Generating image for: {prompt}", flush=True)
    
    # توليد الصورة (سيستغرق من دقيقة إلى 3 دقائق)
    image = pipe(
        prompt, 
        negative_prompt=negative_prompt, 
        num_inference_steps=20, # 20 خطوة كافية للجودة
        guidance_scale=7.5
    ).images[0]
    
    # تحويل الصورة إلى ذاكرة مؤقتة وإرسالها
    img_byte_arr = io.BytesIO()
    image.save(img_byte_arr, format='PNG')
    img_byte_arr = img_byte_arr.getvalue()
    
    send_photo_to_telegram(img_byte_arr, f"🎨 تم التوليد محلياً بنجاح!")
    print("✅ Sent to Telegram successfully!", flush=True)

if __name__ == "__main__":
    main()
