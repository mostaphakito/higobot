import os
import requests
import torch
from diffusers import StableDiffusionPipeline
from PIL import Image, ImageDraw, ImageFont
import subprocess

torch.set_num_threads(4)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT", "A beautiful cinematic landscape")
USER_TEXT = os.getenv("USER_TEXT", "") # النص الذي سيظهر على الفيديو

def main():
    print("⏳ Loading Model...", flush=True)
    pipe = StableDiffusionPipeline.from_pretrained(
        "SG161222/Realistic_Vision_V5.1_noVAE",
        torch_dtype=torch.float32,
        safety_checker=None
    )
    pipe = pipe.to("cpu")
    pipe.enable_attention_slicing()

    print("🎨 Generating Cinematic Image (1080p)...", flush=True)
    # توليد صورة بدقة 512x768 ثم نكبره لاحقاً (لأن 1080 مباشرة سينهار المعالج)
    image = pipe(
        prompt=f"{USER_PROMPT}, cinematic lighting, 8k uhd, photorealistic, dramatic",
        negative_prompt="text, watermark, ugly, blurry, cartoon",
        num_inference_steps=20,
        height=768,
        width=512
    ).images[0]

    # تكبير الصورة إلى 1080x1920 (مقاس التيك توك)
    image = image.resize((1080, 1920), Image.LANCZOS)
    image_path = "bg_image.jpg"
    image.save(image_path)

    # إضافة النص العربي (إذا وجد)
    if USER_TEXT:
        print("✍️ Adding Arabic Text...", flush=True)
        draw = ImageDraw.Draw(image)
        font_url = "https://github.com/google/fonts/raw/main/ofl/cairo/Cairo%5Bslnt%2Cwght%5D.ttf"
        if not os.path.exists("font.ttf"):
            open("font.ttf", "wb").write(requests.get(font_url).content)
        
        font = ImageFont.truetype("font.ttf", 70)
        # حساب مكان النص في المنتصف
        bbox = draw.textbbox((0, 0), USER_TEXT, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        x = (1080 - text_width) / 2
        y = (1920 - text_height) / 2
        
        # رسم النص مع ظل
        draw.text((x+3, y+3), USER_TEXT, font=font, fill=(0,0,0))
        draw.text((x, y), USER_TEXT, font=font, fill=(255,255,255))
        image.save(image_path)

    # 🚀 صناعة الفيديو بالحركة (Ken Burns Effect) باستخدام FFmpeg
    print("🎬 Creating Motion Video (10 seconds)...", flush=True)
    video_path = "output.mp4"
    
    # أمر FFmpeg: يقوم بعمل زوم ناعم للصورة لمدة 10 ثواني بمعدل 30 إطار
    ffmpeg_cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", image_path,
        "-vf", "zoompan=z='min(zoom+0.0015,1.5)':d=300:s=1080x1920",
        "-c:v", "libx264", "-t", "10", "-pix_fmt", "yuv420p",
        video_path
    ]
    subprocess.run(ffmpeg_cmd, check=True)

    print("📤 Sending Video to Telegram...", flush=True)
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo"
    with open(video_path, 'rb') as f:
        response = requests.post(url, data={'chat_id': CHAT_ID, 'caption': '🎬 فيديو سينمائي جاهز!'}, files={'video': f})

if __name__ == "__main__":
    main()
