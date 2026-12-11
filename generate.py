import asyncio
import math
import os
import re
import shutil
import subprocess
import time

import arabic_reshaper
import edge_tts
import requests
from bidi.algorithm import get_display
from deep_translator import GoogleTranslator
from gradio_client import Client, handle_file
from PIL import Image, ImageDraw, ImageFont

BOT_TOKEN = os.getenv("BOT_TOKEN")
CHAT_ID = os.getenv("CHAT_ID")
HF_TOKEN = os.getenv("HF_TOKEN")
USER_PROMPT = os.getenv("USER_PROMPT") or "A cinematic landscape"
USER_TEXT = (os.getenv("USER_TEXT") or "").strip()
DURATION = float(os.getenv("DURATION") or 10)  # مدة الفيديو المطلوبة بالثواني
MAX_CLIPS = int(os.getenv("MAX_CLIPS") or 4)  # سقف المقاطع (كل مقطع 5 ثوانٍ)
VOICE = os.getenv("VOICE") or ""

WAN_SPACE = "zerogpu-aoti/wan2-2-fp8da-aoti-faster"
FLUX_SPACE = "black-forest-labs/FLUX.1-schnell"
CLIP_SECONDS = 5.0
W, H, FPS = 1080, 1920, 30
FONT_PATH = "font.ttf"
FONT_URL = "https://github.com/google/fonts/raw/main/ofl/cairo/Cairo%5Bslnt%2Cwght%5D.ttf"
HAS_ARABIC = re.compile(r"[\u0600-\u06FF]")

MOTIONS = [
    "slow cinematic camera push-in, subject moves naturally, gentle wind",
    "smooth slow camera pan, natural lifelike motion, soft light changes",
    "camera slowly pulls back revealing the scene, natural movement",
    "slow orbiting camera, subtle natural motion, atmospheric",
]


def run(cmd):
    subprocess.run(cmd, check=True)


def shape(text):
    if HAS_ARABIC.search(text):
        return get_display(arabic_reshaper.reshape(text))
    return text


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


# ---------- Spaces ----------
_clients = {}


def get_client(space):
    if space not in _clients:
        try:
            _clients[space] = Client(space, token=HF_TOKEN)
        except TypeError:
            _clients[space] = Client(space, hf_token=HF_TOKEN)
    return _clients[space]


def _path(result):
    item = result[0] if isinstance(result, (list, tuple)) else result
    if isinstance(item, dict):
        item = item.get("video") or item.get("path") or item.get("image")
        if isinstance(item, dict):
            item = item.get("path")
    return item


# ---------- الصورة المفتاحية (FLUX على GPU مجاني، وCPU احتياطي) ----------
def keyframe_cpu(prompt, out):
    import torch
    from diffusers import AutoencoderKL, LCMScheduler, StableDiffusionPipeline
    torch.set_num_threads(os.cpu_count() or 4)
    print("🖥️ CPU fallback keyframe...", flush=True)
    vae = AutoencoderKL.from_pretrained("stabilityai/sd-vae-ft-mse")
    pipe = StableDiffusionPipeline.from_pretrained(
        "SG161222/Realistic_Vision_V5.1_noVAE", vae=vae,
        torch_dtype=torch.float32, safety_checker=None)
    pipe.scheduler = LCMScheduler.from_config(pipe.scheduler.config)
    pipe.load_lora_weights("latent-consistency/lcm-lora-sdv1-5")
    pipe.fuse_lora()
    pipe = pipe.to("cpu")
    pipe.enable_attention_slicing()
    img = pipe(prompt=prompt, num_inference_steps=6, guidance_scale=1.5,
               height=768, width=432).images[0]
    img.save(out)


def make_keyframe(base_en, out):
    prompt = (f"{base_en}, cinematic lighting, photorealistic, highly detailed, "
              f"sharp focus, vertical composition")
    for attempt in range(2):
        try:
            print(f"🎨 FLUX keyframe (try {attempt + 1})...", flush=True)
            res = get_client(FLUX_SPACE).predict(
                prompt=prompt, seed=0, randomize_seed=True,
                width=576, height=1024, num_inference_steps=4,
                api_name="/infer")
            shutil.copy(_path(res), out)
            return
        except Exception as e:
            print(f"⚠️ FLUX failed: {str(e)[:300]}", flush=True)
            time.sleep(5)
    keyframe_cpu(prompt, out)


# ---------- تحريك الصورة (Wan 2.2) ----------
def animate(img_path, base_en, idx, out_path):
    motion = MOTIONS[idx % len(MOTIONS)]
    for attempt in range(2):
        try:
            print(f"🎞️ Animating clip {idx + 1} (try {attempt + 1})...", flush=True)
            res = get_client(WAN_SPACE).predict(
                input_image=handle_file(img_path),
                prompt=f"{base_en}, {motion}",
                steps=8,
                duration_seconds=CLIP_SECONDS,
                randomize_seed=True,
                api_name="/generate_video")
            shutil.copy(_path(res), out_path)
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


def last_frame(video, out_png):
    run(["ffmpeg", "-y", "-sseof", "-0.15", "-i", video,
         "-frames:v", "1", "-update", "1", out_png])


def normalize(src, dst):
    vf = (f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={W}:{H},unsharp=5:5:0.7:5:5:0.0,fps={FPS},format=yuv420p")
    run(["ffmpeg", "-y", "-i", src, "-vf", vf, "-an", "-c:v", "libx264",
         "-preset", "veryfast", "-crf", "18", dst])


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
    bottom = H - 320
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
    speech = (media_duration(audio)) if audio else total
    cmd = ["ffmpeg", "-y", "-stream_loop", "-1", "-i", video, "-i", audio]
    parts, prev, t = [], "0:v", 0.0
    for i, c in enumerate(chunks):
        png = f"sub_{i}.png"
        subtitle_png(c, png)
        dur = (len(c) / total_chars) * speech
        s, e = t, t + dur
        t = e
        cmd += ["-loop", "1", "-framerate", str(FPS), "-i", png]
        out = f"v{i + 1}"
        parts.append(f"[{prev}][{i + 2}:v]overlay=0:0:"
                     f"enable='between(t,{s:.2f},{e:.2f})'[{out}]")
        prev = out
    cmd += ["-filter_complex", ";".join(parts), "-map", f"[{prev}]", "-map", "1:a",
            "-t", f"{total:.2f}", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", out_path]
    run(cmd)


# ---------- تيليجرام ----------
def tg(method, **kwargs):
    return requests.post(f"https://api.telegram.org/bot{BOT_TOKEN}/{method}",
                         timeout=300, **kwargs)


def send_video(path, caption):
    print("📤 Sending to Telegram...", flush=True)
    with open(path, "rb") as f:
        r = tg("sendVideo", data={"chat_id": CHAT_ID, "caption": caption[:1000],
                                  "supports_streaming": "true"},
               files={"video": f})
    print("Telegram:", r.status_code, r.text[:200], flush=True)
    r.raise_for_status()


def main():
    audio_path, audio_len = None, 0.0
    if USER_TEXT:
        print("🔊 Voiceover...", flush=True)
        audio_path = "voice.mp3"
        asyncio.run(_tts(USER_TEXT, audio_path))
        audio_len = media_duration(audio_path)

    # المدة النهائية = الأكبر بين المطلوب وطول الصوت
    total = max(DURATION, audio_len + 0.6 if audio_len else 0)
    n = min(MAX_CLIPS, max(1, math.ceil(total / CLIP_SECONDS)))
    print(f"🎬 Target {total:.1f}s -> {n} clip(s)", flush=True)

    base_en = to_english(USER_PROMPT)

    frame = "frame_0.png"
    make_keyframe(base_en, frame)

    clips, current = [], frame
    for i in range(n):
        raw, norm = f"raw_{i}.mp4", f"clip_{i}.mp4"
        if not animate(current, base_en, i, raw):
            print("↩️ Fallback: camera-move clip", flush=True)
            ken_burns(current, raw, CLIP_SECONDS)
        normalize(raw, norm)
        clips.append(norm)
        if i < n - 1:  # المشهد التالي يكمل من آخر لقطة (استمرارية القصة)
            current = f"last_{i}.png"
            last_frame(raw, current)

    merged = "merged.mp4"
    concat(clips, merged)

    final = "output.mp4"
    if audio_path:
        burn_subtitles(merged, audio_path, USER_TEXT, total, final)
    else:
        run(["ffmpeg", "-y", "-i", merged, "-t", f"{total:.2f}", "-c", "copy", final])
    send_video(final, f"🎬 {base_en}")


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("❌ Error:", e, flush=True)
        try:
            tg("sendMessage", data={"chat_id": CHAT_ID,
                                    "text": f"❌ فشل التوليد: {str(e)[:300]}"})
        except Exception:
            pass
        raise
