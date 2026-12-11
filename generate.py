import asyncio
import os
import re
import subprocess

import arabic_reshaper
import edge_tts
import requests
import torch
from bidi.algorithm import get_display
from diffusers import AutoencoderKL, LCMScheduler, StableDiffusionPipeline
from PIL import Image, ImageDraw, ImageFont

torch.set_num_threads(os.cpu_count() or 4)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
USER_PROMPT = os.getenv("USER_PROMPT") or "A cinematic landscape"
USER_TEXT = (os.getenv("USER_TEXT") or "").strip()

FONT_PATH = "font.ttf"  # ضع ملف الخط (Cairo) في المستودع بهذا الاسم
FONT_URL = "https://github.com/google/fonts/raw/main/ofl/cairo/Cairo%5Bslnt%2Cwght%5D.ttf"
W, H = 1080, 1920
FPS = 30
DEFAULT_SECONDS = 10

HAS_ARABIC = re.compile(r"[\u0600-\u06FF]")


def shape(text):
    """تشكيل العربية (ربط الحروف + اتجاه من اليمين لليسار)."""
    if HAS_ARABIC.search(text):
        return get_display(arabic_reshaper.reshape(text))
    return text


# ---------- 1) الصورة ----------
def make_image():
    print("⏳ Loading model...", flush=True)
    vae = AutoencoderKL.from_pretrained("stabilityai/sd-vae-ft-mse")
    pipe = StableDiffusionPipeline.from_pretrained(
        "SG161222/Realistic_Vision_V5.1_noVAE",
        vae=vae,
        torch_dtype=torch.float32,
        safety_checker=None,
    )
    pipe.scheduler = LCMScheduler.from_config(pipe.scheduler.config)
    pipe.load_lora_weights("latent-consistency/lcm-lora-sdv1-5")
    pipe.fuse_lora()
    pipe = pipe.to("cpu")
    pipe.enable_attention_slicing()

    print("🎨 Generating image...", flush=True)
    # 432x768 = نسبة 9:16 بالضبط (بدون تشويه عند التكبير)
    image = pipe(
        prompt=f"{USER_PROMPT}, cinematic lighting, photorealistic, dramatic, highly detailed",
        num_inference_steps=5,
        guidance_scale=1.5,
        height=768,
        width=432,
    ).images[0]
    return image.resize((W, H), Image.LANCZOS)


# ---------- 2) النص على الصورة ----------
def get_font(size):
    if not os.path.exists(FONT_PATH):
        print("⬇️ Downloading font...", flush=True)
        with open(FONT_PATH, "wb") as f:
            f.write(requests.get(FONT_URL, timeout=60).content)
    return ImageFont.truetype(FONT_PATH, size)


def wrap(draw, text, font, max_width):
    lines, current = [], ""
    for word in text.split():
        candidate = (current + " " + word).strip()
        if draw.textlength(shape(candidate), font=font) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def add_text(image, text):
    print("✍️ Adding text...", flush=True)
    image = image.convert("RGBA")
    draw = ImageDraw.Draw(image)
    font = get_font(64)
    lines = wrap(draw, text, font, max_width=W - 160)

    line_h = 90
    block_h = line_h * len(lines)
    top = (H - block_h) // 2

    # شريط شبه شفاف لتحسين قراءة النص
    overlay = Image.new("RGBA", image.size, (0, 0, 0, 0))
    ImageDraw.Draw(overlay).rectangle(
        [0, top - 40, W, top + block_h + 20], fill=(0, 0, 0, 120)
    )
    image = Image.alpha_composite(image, overlay)
    draw = ImageDraw.Draw(image)

    y = top
    for line in lines:
        visual = shape(line)
        width = draw.textlength(visual, font=font)
        x = (W - width) / 2
        draw.text((x + 3, y + 3), visual, font=font, fill=(0, 0, 0, 255))
        draw.text((x, y), visual, font=font, fill=(255, 255, 255, 255))
        y += line_h
    return image.convert("RGB")


# ---------- 3) الصوت ----------
async def _tts(text, out):
    voice = "ar-EG-ShakirNeural" if HAS_ARABIC.search(text) else "en-US-GuyNeural"
    print(f"🔊 Voice: {voice}", flush=True)
    await edge_tts.Communicate(text, voice).save(out)


def audio_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True,
    ).stdout.strip()
    return float(out)


# ---------- 4) الفيديو ----------
def make_video(image_path, audio_path, seconds, video_path):
    print(f"🎬 Creating video ({seconds:.1f}s)...", flush=True)
    frames = int(seconds * FPS)
    step = 0.5 / frames  # زوم من 1.0 إلى 1.5 على طول الفيديو
    vf = (
        f"scale=1620:2880,"
        f"zoompan=z='min(zoom+{step:.6f},1.5)':"
        f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS}"
    )
    cmd = ["ffmpeg", "-y", "-loop", "1", "-framerate", str(FPS), "-i", image_path]
    if audio_path:
        cmd += ["-i", audio_path]
    cmd += ["-vf", vf, "-t", f"{seconds:.2f}", "-c:v", "libx264",
            "-preset", "veryfast", "-pix_fmt", "yuv420p"]
    if audio_path:
        cmd += ["-c:a", "aac"]
    cmd += [video_path]
    subprocess.run(cmd, check=True)


# ---------- 5) تيليجرام ----------
def send(video_path, caption):
    print("📤 Sending to Telegram...", flush=True)
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo"
    with open(video_path, "rb") as f:
        r = requests.post(
            url,
            data={"chat_id": CHAT_ID, "caption": caption},
            files={"video": f},
            timeout=300,
        )
    print("Telegram:", r.status_code, flush=True)
    r.raise_for_status()


def main():
    image = make_image()
    if USER_TEXT:
        image = add_text(image, USER_TEXT)
    image_path = "bg_image.jpg"
    image.save(image_path, quality=95)

    audio_path, seconds = None, DEFAULT_SECONDS
    if USER_TEXT:
        print("🔊 Generating voiceover...", flush=True)
        audio_path = "voice.mp3"
        asyncio.run(_tts(USER_TEXT, audio_path))
        seconds = audio_duration(audio_path) + 0.7

    video_path = "output.mp4"
    make_video(image_path, audio_path, seconds, video_path)
    send(video_path, "🎬 فيديو سينمائي جاهز!")


if __name__ == "__main__":
    main()
