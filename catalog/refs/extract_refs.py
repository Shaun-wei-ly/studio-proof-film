# -*- coding: utf-8 -*-
"""提取 5 个参考片的代表帧、总览图、音频，并做切点检测（ffmpeg scene）。"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw

FF = r"C:\Users\bx\AppData\Roaming\Seewo\EasiNote5\Dependencies\FFmpeg\FFmpeg_2\ffmpeg.exe"
SRC = r"C:\Users\bx\Videos\屏幕录制"
OUT = r"F:\HuaweiMoveData\Users\bx\Desktop\0\studio\catalog\refs"

VIDEOS = [
    ("math1", "屏幕录制 2026-12-09 212936.mp4", 104.64),
    ("math2", "屏幕录制 2026-12-09 213240.mp4", 133.40),
    ("math3", "屏幕录制 2026-12-09 213500.mp4", 105.77),
    ("stock1", "屏幕录制 2026-12-09 213725.mp4", 96.57),
    ("stock2", "屏幕录制 2026-12-09 215136.mp4", 429.17),
]

os.makedirs(OUT, exist_ok=True)
report = {}
for vid, name, dur in VIDEOS:
    d = os.path.join(OUT, vid)
    os.makedirs(d, exist_ok=True)
    # 12 帧
    picks = [dur * (i + 0.5) / 12 for i in range(12)]
    frames = []
    for i, t in enumerate(picks):
        fp = os.path.join(d, "f%02d.jpg" % i)
        subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error",
                        "-ss", "%.2f" % t, "-i", os.path.join(SRC, name),
                        "-frames:v", "1", "-q:v", "3", fp],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if os.path.exists(fp) and os.path.getsize(fp) > 1000:
            frames.append((t, fp))
    # 总览图 4x3
    tw, th = 480, 270
    sheet = Image.new("RGB", (4 * tw, 3 * (th + 18)), (12, 12, 14))
    dr = ImageDraw.Draw(sheet)
    for i, (t, fp) in enumerate(frames):
        im = Image.open(fp).convert("RGB").resize((tw, th))
        x = (i % 4) * tw
        y = (i // 4) * (th + 18)
        sheet.paste(im, (x, y + 18))
        dr.text((x + 5, y + 4), "%s  t=%.1fs" % (vid, t), fill=(230, 230, 230))
    sheet.save(os.path.join(d, "sheet.jpg"), quality=90)
    # 音频
    wav = os.path.join(d, "audio.wav")
    subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error",
                    "-i", os.path.join(SRC, name), "-ac", "1", "-ar", "22050", wav],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    # 切点检测
    r = subprocess.run([FF, "-hide_banner", "-i", os.path.join(SRC, name),
                        "-filter:v", "select='gt(scene,0.25)',showinfo",
                        "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    cuts = []
    for line in (r.stderr or "").splitlines():
        if "pts_time:" in line:
            try:
                cuts.append(round(float(line.split("pts_time:")[1].split()[0]), 2))
            except Exception:
                pass
    report[vid] = {"name": name, "duration": dur, "frames": len(frames),
                   "sheet": os.path.join(d, "sheet.jpg"),
                   "audio": wav if os.path.exists(wav) else None,
                   "cuts": cuts}
    print(vid, "frames", len(frames), "cuts", len(cuts), "audio", os.path.getsize(wav) if os.path.exists(wav) else 0)

with open(os.path.join(OUT, "refs_index.json"), "w", encoding="utf-8") as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print("done")
