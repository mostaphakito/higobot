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
    print("⏳ Loading Custom Civitai Model...", flush=True)
    
    # تحميل النموذج المخصص من الملف
    pipe = StableDiffusionPipeline.from_single_file(
        "./models/model.safetensors",
        torch_dtype=torch.float32,
        safety_checker=None
    )
    
    # ميزات تقليل استهلاك الذاكرة (ضرورية جداً للمعالج)
    pipe = pipe.to("cpu")
    pipe.enable_attention_slicing()
    pipe.enable_vae_slicing()
    
    print("✅ Model loaded successfully!", flush=True)
    
    if STYLE and STYLE.lower() not in ["custom", ""]:
        prompt = f"{USER_PROMPT}, {STYLE} style, RAW photo, realistic, masterpiece, best quality, ultra detailed, 8k uhd, dslr"
    else:
        prompt = f"{USER_PROMPT}, RAW photo, realistic, masterpiece, best quality, ultra detailed, 8k uhd, dslr"

    # برومبت سلبي قوي لضمان الواقعية
    negative_prompt = "(deformed iris, deformed pupils, semi-realistic, cgi, 3d, render, sketch, cartoon, drawing, anime:1.4), text, close up, cropped, out of frame, worst quality, low quality, jpeg artifacts, ugly, duplicate, morbid, mutilated, extra fingers, mutated hands, poorly drawn hands, poorly drawn face, mutation, deformed, blurry, dehydrated, bad anatomy, bad proportions, extra limbs, cloned face, disfigured, gross proportions, malformed limbs, missing arms, missing legs, extra arms, extra legs, fused fingers, too many fingers, long neck"
    
    print(f"🎨 Generating image for: {prompt[:50]}...", flush=True)
    
    # توليد الصورة (سنستخدم 20 خطوة لأن النماذج الواقعية تحتاج خطوات أكثر)
    image = pipe(
        prompt=prompt, 
        negative_prompt=negative_prompt, 
        num_inference_steps=20, 
        guidance_scale=7.0,
        width=512,
        height=768 # أبعاد أفضل للصور الواقعية
    ).images[0]
    
    image_path = "output.png"
    image.save(image_path)
    
    print("📤 Attempting to send to Telegram...", flush=True)
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    
    with open(image_path, 'rb') as f:
        response = requests.post(
            url, 
            data={'chat_id': CHAT_ID, 'caption': f"🎨 النمط: {STYLE}"}, 
            files={'photo': f}
        )
    
    if response.status_code == 200:
        print("✅ Sent to Telegram successfully!", flush=True)
    else:
        print(f"⚠️ Telegram rejected the image!", flush=True)
        link = upload_to_gofile(image_path)
        if link:
            text_url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
            msg = f"⚠️ تليجرام رفض إرسال الصورة مباشرة.\n\n🔗 **رابط تحميل الصورة:**\n{link}"
            requests.post(text_url, json={"chat_id": CHAT_ID, "text": msg})
            print("✅ Sent GoFile link to Telegram!", flush=True)

if __name__ == "__main__":
    main()
