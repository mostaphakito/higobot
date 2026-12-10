import os
import requests
import torch
import subprocess
import asyncio
import edge_tts
from diffusers import StableDiffusionPipeline
from PIL import Image, ImageDraw, ImageFont

torch.set_num_threads(4)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT", "A cinematic landscape")
USER_TEXT = os.getenv("USER_TEXT", "")

async def generate_audio(text, output_file):
    # استخدام صوت عربي احترافي من مايكروسوفت
    voice = "ar-EG-ShakirNeural" 
    communicate = edge_tts.Communicate(text, voice)
    await communicate.save(output_file)

def main():
    print("⏳ Loading Model...", flush=True)
    pipe = StableDiffusionPipeline.from_pretrained(
        "SG161222/Realistic_Vision_V5.1_noVAE",
        torch_dtype=torch.float32,
        safety_checker=None
    )
    pipe = pipe.to("cpu")
    pipe.enable_attention_slicing()

    print("🎨 Generating Image...", flush=True)
    image = pipe(
        prompt=f"{USER_PROMPT}, cinematic lighting, 8k uhd, photorealistic",
        negative_prompt="text, watermark, ugly, blurry, cartoon",
        num_inference_steps=20,
        height=768,
        width=512
    ).images[0]

    # تكبير الصورة لمقاس الشاشات (1080x1920)
    image = image.resize((1080, 1920), Image.LANCZOS)
    
    # إضافة النص على الصورة
    if USER_TEXT:
        print("✍️ Adding Text to Image...", flush=True)
        draw = ImageDraw.Draw(image)
        font_url = "https://github.com/google/fonts/raw/main/ofl/cairo/Cairo%5Bslnt%2Cwght%5D.ttf"
        if not os.path.exists("font.ttf"):
            open("font.ttf", "wb").write(requests.get(font_url).content)
        font = ImageFont.truetype("font.ttf", 70)
        bbox = draw.textbbox((0, 0), USER_TEXT, font=font)
        text_width = bbox[2] - bbox[0]
        text_height = bbox[3] - bbox[1]
        x = (1080 - text_width) / 2
        y = (1920 - text_height) / 2
        draw.text((x+3, y+3), USER_TEXT, font=font, fill=(0,0,0))
        draw.text((x, y), USER_TEXT, font=font, fill=(255,255,255))
    
    image_path = "bg_image.jpg"
    image.save(image_path)

    # توليد الصوت
    audio_path = "voice.mp3"
    if USER_TEXT:
        print("🔊 Generating Audio Voiceover...", flush=True)
        asyncio.run(generate_audio(USER_TEXT, audio_path))

    # صناعة الفيديو
    print("🎬 Creating Motion Video...", flush=True)
    video_path = "output.mp4"
    
    if os.path.exists(audio_path):
        # دمج الصورة مع الصوت (وتكرار الصورة حتى ينتهي الصوت)
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", image_path,
            "-i", audio_path,
            "-vf", "zoompan=z='min(zoom+0.0015,1.5)':d=300:s=1080x1920",
            "-c:v", "libx264", "-c:a", "aac", "-shortest",
            "-pix_fmt", "yuv420p", video_path
        ]
    else:
        # فيديو صامت إذا لم يوجد نص
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", image_path,
            "-vf", "zoompan=z='min(zoom+0.0015,1.5)':d=300:s=1080x1920",
            "-c:v", "libx264", "-t", "10",
            "-pix_fmt", "yuv420p", video_path
        ]
        
    subprocess.run(ffmpeg_cmd, check=True)

    # الإرسال لتليجرام
    print("📤 Sending to Telegram...", flush=True)
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo"
    with open(video_path, 'rb') as f:
        response = requests.post(url, data={'chat_id': CHAT_ID, 'caption': '🎬 فيديو سينمائي مع صوت!'}, files={'video': f})

if __name__ == "__main__":
    main()
