import asyncio
import gc
import math
import os
import re
import shutil
import subprocess
import time

import arabic_reshaper
import edge_tts
import requests
import torch
from bidi.algorithm import get_display
from deep_translator import GoogleTranslator
from diffusers import AutoencoderKL, LCMScheduler, StableDiffusionPipeline
from gradio_client import Client, handle_file
from PIL import Image, ImageDraw, ImageFont

torch.set_num_threads(os.cpu_count() or 4)

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
HF_TOKEN = os.getenv("HF_TOKEN")
USER_PROMPT = os.getenv("USER_PROMPT") or "A cinematic landscape"
USER_TEXT = (os.getenv("USER_TEXT") or "").strip()
MAX_SCENES = int(os.getenv("SCENES") or 3)
VOICE = os.getenv("VOICE") or ""

WAN_SPACE = "zerogpu-aoti/wan2-2-fp8da-aoti-faster"
CLIP_SECONDS = 5.0  # أقصى مدة يقبلها Space لكل مشهد
W, H, FPS = 1080, 1920, 30
FONT_PATH = "font.ttf"
FONT_URL = "https://github.com/google/fonts/raw/main/ofl/cairo/Cairo%5Bslnt%2Cwght%5D.ttf"
HAS_ARABIC = re.compile(r"[\u0600-\u06FF]")

SHOTS = [
    ("wide establishing shot", "slow cinematic camera push-in, gentle natural movement"),
    ("medium shot", "smooth slow camera pan, subtle natural motion, soft wind"),
    ("close-up, shallow depth of field", "slow dolly forward, delicate natural movement"),
    ("low angle shot", "slow camera tilt up, dramatic atmosphere"),
]


def run(cmd):
    subprocess.run(cmd, check=True)


def shape(text):
    if HAS_ARABIC.search(text):
        return get_display(arabic_reshaper.reshape(text))
    return text


# ---------- ترجمة الوصف للإنجليزية (نموذج الصور يفهمها فقط) ----------
def to_english(text):
    if not HAS_ARABIC.search(text):
        return text
    try:
        out = GoogleTranslator(source="ar", target="en").translate(text)
        print(f"🌐 Prompt EN: {out}", flush=True)
        return out or text
    except Exception as e:
        print("⚠️ Translation failed, using original:", e, flush=True)
        return text


# ---------- الصوت ----------
async def _tts(text, out):
    voice = VOICE or ("ar-SA-HamedNeural" if HAS_ARABIC.search(text) else "en-US-GuyNeural")
    print(f"🔊 Voice: {voice}", flush=True)
    await edge_tts.Communicate(text, voice).save(out)


def media_duration(path):
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", path],
        capture_output=True, text=True, check=True).stdout.strip()
    return float(out)


# ---------- الصور المفتاحية ----------
def make_keyframes(base_en, n):
    print("⏳ Loading image model...", flush=True)
    vae = AutoencoderKL.from_pretrained("stabilityai/sd-vae-ft-mse")
    pipe = StableDiffusionPipeline.from_pretrained(
        "SG161222/Realistic_Vision_V5.1_noVAE", vae=vae,
        torch_dtype=torch.float32, safety_checker=None)
    pipe.scheduler = LCMScheduler.from_config(pipe.scheduler.config)
    pipe.load_lora_weights("latent-consistency/lcm-lora-sdv1-5")
    pipe.fuse_lora()
    pipe = pipe.to("cpu")
    pipe.enable_attention_slicing()

    paths = []
    for i in range(n):
        shot = SHOTS[i % len(SHOTS)][0]
        print(f"🎨 Keyframe {i + 1}/{n}...", flush=True)
        img = pipe(
            prompt=f"{base_en}, {shot}, cinematic lighting, photorealistic, highly detailed",
            num_inference_steps=5, guidance_scale=1.5,
            height=768, width=432,
            generator=torch.Generator().manual_seed(1000 + i),
        ).images[0]
        p = f"frame_{i}.png"
        img.save(p)
        paths.append(p)
    del pipe
    gc.collect()
    return paths


# ---------- تحريك الصورة (فيديو حقيقي على GPU مجاني) ----------
_client = None


def get_client():
    global _client
    if _client is None:
        try:
            _client = Client(WAN_SPACE, token=HF_TOKEN)
        except TypeError:
            _client = Client(WAN_SPACE, hf_token=HF_TOKEN)
    return _client


def animate(img_path, base_en, idx, out_path):
    motion = SHOTS[idx % len(SHOTS)][1]
    for attempt in range(2):
        try:
            print(f"🎞️ Animating scene {idx + 1} (try {attempt + 1})...", flush=True)
            result = get_client().predict(
                input_image=handle_file(img_path),
                prompt=f"{base_en}, {motion}",
                steps=6,
                duration_seconds=CLIP_SECONDS,
                randomize_seed=True,
                api_name="/generate_video",
            )
            video = result[0] if isinstance(result, (list, tuple)) else result
            if isinstance(video, dict):
                video = video.get("video") or video.get("path")
            shutil.copy(video, out_path)
            return True
        except Exception as e:
            print(f"⚠️ Wan failed: {str(e)[:300]}", flush=True)
            time.sleep(5)
    return False


def ken_burns(img_path, out_path, seconds):
    frames = int(seconds * FPS)
    vf = (f"scale=1620:2880,zoompan=z='min(1+0.35*on/{frames},1.35)':"
          f"x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={frames}:s={W}x{H}:fps={FPS}")
    run(["ffmpeg", "-y", "-i", img_path, "-vf", vf, "-t", f"{seconds:.2f}",
         "-c:v", "libx264", "-preset", "veryfast", "-pix_fmt", "yuv420p", out_path])


def normalize(src, dst):
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={W}:{H},fps={FPS},format=yuv420p")
    run(["ffmpeg", "-y", "-i", src, "-vf", vf, "-an", "-c:v", "libx264",
         "-preset", "veryfast", dst])


def concat(clips, out_path):
    with open("list.txt", "w") as f:
        for c in clips:
            f.write(f"file '{os.path.abspath(c)}'\n")
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", "list.txt",
         "-c", "copy", out_path])


# ---------- الترجمة النصية في أسفل الشاشة ----------
def get_font(size):
    if not os.path.exists(FONT_PATH):
        with open(FONT_PATH, "wb") as f:
            f.write(requests.get(FONT_URL, timeout=60).content)
    return ImageFont.truetype(FONT_PATH, size)


def wrap(draw, text, font, max_width):
    lines, cur = [], ""
    for word in text.split():
        cand = (cur + " " + word).strip()
        if draw.textlength(shape(cand), font=font) <= max_width:
            cur = cand
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def subtitle_png(text, path):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    font = get_font(58)
    lines = wrap(draw, text, font, W - 200)
    line_h = 84
    bottom = H - 320  # فوق منطقة واجهة تيليجرام/تيك توك
    top = bottom - line_h * len(lines)
    draw.rounded_rectangle([60, top - 30, W - 60, bottom + 20], radius=30,
                           fill=(0, 0, 0, 150))
    y = top
    for line in lines:
        v = shape(line)
        x = (W - draw.textlength(v, font=font)) / 2
        draw.text((x + 3, y + 3), v, font=font, fill=(0, 0, 0, 255))
        draw.text((x, y), v, font=font, fill=(255, 255, 255, 255))
        y += line_h
    img.save(path)


def burn_subtitles(video, audio, text, total, out_path):
    words = text.split()
    chunks = [" ".join(words[i:i + 6]) for i in range(0, len(words), 6)]
    total_chars = sum(len(c) for c in chunks) or 1
    cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", video, "-i", audio]
    parts, prev, t = [], "0:v", 0.0
    for i, c in enumerate(chunks):
        png = f"sub_{i}.png"
        subtitle_png(c, png)
        dur = (len(c) / total_chars) * (total - 0.4)
        s, e = t, t + dur
        t = e
        cmd += ["-loop", "1", "-framerate", str(FPS), "-i", png]
        out = f"v{i + 1}"
        parts.append(f"[{prev}][{i + 2}:v]overlay=0:0:"
                     f"enable='between(t,{s:.2f},{e:.2f})'[{out}]")
        prev = out
    cmd += ["-filter_complex", ";".join(parts), "-map", f"[{prev}]", "-map", "1:a",
            "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast",
            "-pix_fmt", "yuv420p", "-c:a", "aac", out_path]
    run(cmd)


# ---------- تيليجرام ----------
def send(video_path):
    print("📤 Sending to Telegram...", flush=True)
    with open(video_path, "rb") as f:
        r = requests.post(
            f"https://api.telegram.org/bot{BOT_TOKEN}/sendVideo",
            data={"chat_id": CHAT_ID, "caption": "🎬 فيديو جاهز!",
                  "supports_streaming": "true"},
            files={"video": f}, timeout=300)
    print("Telegram:", r.status_code, r.text[:200], flush=True)
    r.raise_for_status()


def main():
    audio_path, audio_len = None, 0.0
    if USER_TEXT:
        print("🔊 Voiceover...", flush=True)
        audio_path = "voice.mp3"
        asyncio.run(_tts(USER_TEXT, audio_path))
        audio_len = media_duration(audio_path)

    # عدد المشاهد حسب طول الصوت (يوفّر حصة GPU)
    n = MAX_SCENES if not audio_len else max(1, min(MAX_SCENES, math.ceil(audio_len / CLIP_SECONDS)))
    print(f"🎬 Scenes: {n}", flush=True)

    base_en = to_english(USER_PROMPT)
    frames = make_keyframes(base_en, n)

    clips = []
    for i, fr in enumerate(frames):
        raw, norm = f"raw_{i}.mp4", f"scene_{i}.mp4"
        if not animate(fr, base_en, i, raw):
            print("↩️ Fallback: camera-move clip for this scene", flush=True)
            ken_burns(fr, raw, CLIP_SECONDS)
        normalize(raw, norm)
        clips.append(norm)

    merged = "merged.mp4"
    concat(clips, merged)

    final = "output.mp4"
    if audio_path:
        burn_subtitles(merged, audio_path, USER_TEXT, audio_len + 0.6, final)
    else:
        shutil.copy(merged, final)
    send(final)


if __name__ == "__main__":
    main()
