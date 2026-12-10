import os
import requests
import torch
from diffusers import StableDiffusionPipeline, StableDiffusionImg2ImgPipeline
import PIL.Image
import io

torch.set_num_threads(4)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT")
STYLE = os.getenv("STYLE", "")
IMAGE_URL = os.getenv("IMAGE_URL") # رابط الصورة إذا كان تعديل

def upload_to_gofile(file_path):
    try:
        with open(file_path, 'rb') as f:
            files = {'file': f}
            response = requests.post('https://upload.gofile.io/uploadFile', files=files)
            data = response.json()
            if data['status'] == 'ok': return data['data']['downloadPage']
    except: pass
    return None

def main():
    model_id = "SG161222/Realistic_Vision_V5.1_noVAE"
    
    if IMAGE_URL and IMAGE_URL.startswith("http"):
        print("⏳ Loading Img2Img Pipeline...", flush=True)
        pipe = StableDiffusionImg2ImgPipeline.from_pretrained(
            model_id, torch_dtype=torch.float32, safety_checker=None
        )
        pipe = pipe.to("cpu")
        pipe.enable_attention_slicing()
        
        # تحميل الصورة الأصلية
        print("📥 Downloading input image...", flush=True)
        img_data = requests.get(IMAGE_URL).content
        init_image = PIL.Image.open(io.BytesIO(img_data)).convert("RGB")
        init_image.thumbnail((512, 512)) # تصغيرها لتناسب المعالج
        
        print("🎨 Editing image...", flush=True)
        image = pipe(
            prompt=USER_PROMPT, 
            image=init_image, 
            strength=0.65, # 0.65 يعني تغيير 65% من الصورة الأصلية
            num_inference_steps=20
        ).images[0]
        
    else:
        print("⏳ Loading Text2Img Pipeline...", flush=True)
        pipe = StableDiffusionPipeline.from_pretrained(
            model_id, torch_dtype=torch.float32, safety_checker=None
        )
        pipe = pipe.to("cpu")
        pipe.enable_attention_slicing()
        
        print("🎨 Generating image...", flush=True)
        image = pipe(
            prompt=f"{USER_PROMPT}, RAW photo, 8k uhd, dslr, highly detailed", 
            negative_prompt="illustration, 3d, anime, worst quality, low quality",
            num_inference_steps=20
        ).images[0]

    image_path = "output.png"
    image.save(image_path)
    
    # الإرسال
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"
    with open(image_path, 'rb') as f:
        response = requests.post(url, data={'chat_id': CHAT_ID}, files={'photo': f})
        
    if response.status_code != 200:
        link = upload_to_gofile(image_path)
        if link:
            requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage", json={"chat_id": CHAT_ID, "text": f"رابط الصورة: {link}"})

if __name__ == "__main__":
    main()
