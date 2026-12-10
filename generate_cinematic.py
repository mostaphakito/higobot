import os
import requests
import torch
import subprocess
import asyncio
import edge_tts
import re
from diffusers import StableDiffusionPipeline
from PIL import Image, ImageDraw, ImageFont

torch.set_num_threads(4)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT", "A cinematic landscape")
USER_TEXT = os.getenv("USER_TEXT", "")

async def generate_audio(text, output_file):
    if re.search(r'[\u0600-\u06FF]', text):
        voice = "ar-EG-ShakirNeural" 
        print("🔊 Language detected: Arabic", flush=True)
    else:
        voice = "en-US-GuyNeural"
        print("🔊 Language detected: English", flush=True)
        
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

    image = image.resize((1080, 1920), Image.LANCZOS)
    
    if USER_TEXT:
        print("✍️ Adding Text to Image...", flush=True)
        draw = ImageDraw.Draw(image)
        font_url = "https://github.com/google/fonts/raw/main/ofl/cairo/Cairo%5Bslnt%2Cwght%5D.ttf"
        if not os.path.exists("font.ttf"):
            open("font.ttf", "wb").write(requests.get(font_url).content)
        
        font = ImageFont.truetype("font.ttf", 60)
        
        words = USER_TEXT.split()
        lines = []
        current_line = ""
        for word in words:
            if len(current_line + word) < 25:
                current_line += word + " "
            else:
                lines.append(current_line.strip())
                current_line = word + " "
        lines.append(current_line.strip())

        y_offset = 800
        for line in lines:
            bbox = draw.textbbox((0, 0), line, font=font)
            text_width = bbox[2] - bbox[0]
            x = (1080 - text_width) / 2
            draw.text((x+3, y_offset+3), line, font=font, fill=(0,0,0))
            draw.text((x, y_offset), line, font=font, fill=(255,255,255))
            y_offset += 80
    
    image_path = "bg_image.jpg"
    image.save(image_path)

    audio_path = "voice.mp3"
    if USER_TEXT:
        print("🔊 Generating Audio Voiceover...", flush=True)
        asyncio.run(generate_audio(USER_TEXT, audio_path))

    print("🎬 Creating Motion Video...", flush=True)
    video_path = "output.mp4"
    
    if os.path.exists(audio_path):
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", image_path,
            "-i", audio_path,
            "-vf", "zoompan=z='min(zoom+0.0015,1.5)':d=300:s=1080x1920",
            "-c:v", "libx264", "-c:a", "aac", "-shortest",
            "-pix_fmt", "yuv420p", video_path
        ]
    else:
        ffmpeg_cmd = [
            "ffmpeg", "-y",
            "-loop", "1", "-i", image_path,
            "-vf", "zoompan=z='min(zoom+0.0015,1.5)':d=300:s=1080x1920",
            "-c:v", "libx264", "-t", "10",
            "-pix_fmt", "yuv420p", video_path
        ]
        
    subprocess.run(ffmpeg_cmd, check=True)

    print("📤 Sending to Telegram...", flush=True)
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo"
    with open(video_path, 'rb') as f:
        response = requests.post(url, data={'chat_id': CHAT_ID, 'caption': '🎬 فيديو سينمائي مع صوت!'}, files={'video': f})

if __name__ == "__main__":
    main()
