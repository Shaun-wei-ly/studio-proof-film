# -*- coding: utf-8 -*-
"""参考片镜头运动量化：光流强度/发散（推拉代理）、场景事件、与音频 onset 的同步。"""
import json
import os
import subprocess
import wave

import cv2
import numpy as np

FF = r"C:\Users\bx\AppData\Roaming\Seewo\EasiNote5\Dependencies\FFmpeg\FFmpeg_2\ffmpeg.exe"
SRC = r"C:\Users\bx\Videos\屏幕录制"
OUT = r"F:\HuaweiMoveData\Users\bx\Desktop\0\studio\catalog\refs"

VIDEOS = [
    ("math1", "屏幕录制 2026-12-09 212936.mp4"),
    ("math2", "屏幕录制 2026-12-09 213240.mp4"),
    ("math3", "屏幕录制 2026-12-09 213500.mp4"),
    ("stock1", "屏幕录制 2026-12-09 213725.mp4"),
    ("stock2", "屏幕录制 2026-12-09 215136.mp4"),
]
FPS = 4


def onsets_from_wav(path):
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if w.getnchannels() > 1:
            x = x.reshape(-1, w.getnchannels()).mean(axis=1)
    hop, win = 256, 1024
    n = max(0, 1 + (len(x) - win) // hop)
    flux = np.zeros(n, dtype=np.float32)
    prev = None
    for i in range(n):
        seg = x[i * hop:i * hop + win]
        if len(seg) < win:
            break
        mag = np.abs(np.fft.rfft(seg * np.hanning(win)))
        if prev is not None:
            flux[i] = np.maximum(0, mag - prev).sum()
        prev = mag
    flux /= (flux.max() + 1e-9)
    thr = np.percentile(flux, 98)
    times = []
    for i in range(1, len(flux) - 1):
        if flux[i] >= thr and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]:
            t = i * hop / sr
            if not times or t - times[-1] > 0.05:
                times.append(t)
    rms = np.sqrt(np.convolve(x ** 2, np.ones(hop) / hop, mode="same"))[::hop]
    return times, rms, sr


def scene_events(name, thr=0.08):
    r = subprocess.run([FF, "-hide_banner", "-i", os.path.join(SRC, name),
                        "-filter:v", "select='gt(scene,%s)',showinfo" % thr, "-f", "null", "-"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    ev = []
    for line in (r.stderr or "").splitlines():
        if "pts_time:" in line:
            try:
                ev.append(round(float(line.split("pts_time:")[1].split()[0]), 2))
            except Exception:
                pass
    return ev


RESULT = {}
for vid, name in VIDEOS:
    tmp = os.path.join(OUT, vid, "fps4")
    os.makedirs(tmp, exist_ok=True)
    subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error",
                    "-i", os.path.join(SRC, name), "-vf", "fps=%d,scale=480:270" % FPS,
                    "-q:v", "4", os.path.join(tmp, "%05d.jpg")],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    files = sorted(f for f in os.listdir(tmp) if f.endswith(".jpg"))
    prev = None
    mags, divs = [], []
    for f in files:
        im = cv2.imread(os.path.join(tmp, f), cv2.IMREAD_GRAYSCALE)
        if im is None:
            continue
        if prev is not None:
            flow = cv2.calcOpticalFlowFarneback(prev, im, None, 0.5, 3, 15, 3, 5, 1.2, 0)
            fx, fy = flow[..., 0], flow[..., 1]
            mags.append(float(np.mean(np.hypot(fx, fy))))
            # 发散：以此帧中心为原点的径向流分量（>0 推近，<0 拉远）
            h, w = im.shape
            yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
            rx, ry = xx - w / 2, yy - h / 2
            rn = np.sqrt(rx ** 2 + ry ** 2) + 1e-6
            radial = (fx * rx + fy * ry) / rn
            divs.append(float(np.mean(radial)))
        prev = im
    mags = np.array(mags)
    divs = np.array(divs)
    # 每秒聚合（4 帧/秒）
    def per_second(a):
        n = len(a) // FPS
        return a[:n * FPS].reshape(n, FPS).mean(axis=1) if n else np.array([])
    ms, ds = per_second(mags), per_second(divs)
    onsets, rms, sr = onsets_from_wav(os.path.join(OUT, vid, "audio.wav"))
    rms_1s = rms[:len(ms)] if len(rms) >= len(ms) else np.interp(np.arange(len(ms)),
                                                                 np.linspace(0, len(ms), len(rms)), rms)
    corr = float(np.corrcoef(ms, rms_1s)[0, 1]) if len(ms) > 5 else None
    events = scene_events(name)

    # 事件与最近 onset 的间隔
    gaps = []
    for e in events:
        if onsets:
            gaps.append(min(abs(e - o) for o in onsets))
    def deciles(a):
        return [round(float(a[int(len(a) * k / 10):int(len(a) * (k + 1) / 10)].mean()), 3)
                for k in range(10)] if len(a) >= 10 else []
    RESULT[vid] = {
        "flow_mag_mean": round(float(mags.mean()), 3),
        "flow_mag_p95": round(float(np.percentile(mags, 95)), 3),
        "divergence_mean": round(float(divs.mean()), 4),
        "zoom_in_ratio": round(float((divs > 0.02).mean()), 2),
        "zoom_out_ratio": round(float((divs < -0.02).mean()), 2),
        "flow_by_decile": deciles(ms),
        "div_by_decile": deciles(ds),
        "rms_by_decile": [round(float(np.mean(rms_1s[int(len(rms_1s) * k / 10):int(len(rms_1s) * (k + 1) / 10)])), 4) for k in range(10)] if len(rms_1s) >= 10 else [],
        "corr_motion_vs_rms": round(corr, 2) if corr is not None else None,
        "scene_events": len(events),
        "event_times_head": events[:15],
        "event_onset_gap_median_s": round(float(np.median(gaps)), 2) if gaps else None,
        "event_onset_gap_lt_0_3_ratio": round(float(np.mean([g < 0.3 for g in gaps])), 2) if gaps else None,
    }
    print(vid, "flow", RESULT[vid]["flow_mag_mean"], "zoom-in", RESULT[vid]["zoom_in_ratio"],
          "events", len(events), "gap", RESULT[vid]["event_onset_gap_median_s"],
          "corr", RESULT[vid]["corr_motion_vs_rms"])

with open(os.path.join(OUT, "camera_analysis.json"), "w", encoding="utf-8") as f:
    json.dump(RESULT, f, ensure_ascii=False, indent=2)
print("saved")
