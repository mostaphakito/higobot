import os
import requests
import torch
from diffusers import StableDiffusionPipeline, DPMSolverMultistepScheduler
import io
import time

# إجبار بايثون على استخدام أنوية المعالج الأربعة (لتسريع العملية)
torch.set_num_threads(4)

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
    print("⏳ Loading Stable Diffusion Model (from Cache)...", flush=True)
    start_time = time.time()
    
    model_id = "runwayml/stable-diffusion-v1-5"
    
    pipe = StableDiffusionPipeline.from_pretrained(
        model_id, 
        torch_dtype=torch.float32, 
        safety_checker=None 
    )
    
    # 🔥 السر هنا: استخدام مجدول سريع يختصر الخطوات من 20 إلى 8
    pipe.scheduler = DPMSolverMultistepScheduler.from_config(pipe.scheduler.config)
    
    pipe = pipe.to("cpu")
    pipe.enable_attention_slicing() # توفير الذاكرة
    
    print(f"✅ Model loaded in {time.time() - start_time:.2f} seconds!", flush=True)
    
    if STYLE and STYLE.lower() not in ["custom", ""]:
        prompt = f"{USER_PROMPT}, {STYLE} style, masterpiece, best quality, highly detailed, vivid colors"
    else:
        prompt = f"{USER_PROMPT}, masterpiece, best quality, highly detailed, vivid colors"

    negative_prompt = (
        "text, watermark, signature, logo, proxy, server, computer, screen, UI, frame, "
        "ugly, blurry, low quality, deformed, bad anatomy, worst quality, extra limbs"
    )
    
    print(f"🎨 Generating image for: {prompt}", flush=True)
    
    # تقليل عدد الخطوات إلى 8 (لأن المجدول الجديد لا يحتاج 20)
    image = pipe(
        prompt, 
        negative_prompt=negative_prompt, 
        num_inference_steps=8, 
        guidance_scale=7.5,
        width=512,
        height=512
    ).images[0]
    
    img_byte_arr = io.BytesIO()
    image.save(img_byte_arr, format='PNG')
    img_byte_arr = img_byte_arr.getvalue()
    
    send_photo_to_telegram(img_byte_arr, f"🎨 النمط: {STYLE}\n✅ تم التوليد بنجاح!")
    print("✅ Sent to Telegram successfully!", flush=True)

if __name__ == "__main__":
    main()
