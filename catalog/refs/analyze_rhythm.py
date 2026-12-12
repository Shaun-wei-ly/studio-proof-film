# -*- coding: utf-8 -*-
"""参考片节奏/配乐/音画同步量化：RMS、onset、BPM、频带、与帧差的相关。"""
import json
import os
import subprocess
import wave

import numpy as np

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

RESULT = {}


def read_wav(path):
    with wave.open(path, "rb") as w:
        sr = w.getframerate()
        n = w.getnframes()
        ch = w.getnchannels()
        raw = w.readframes(n)
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return sr, x


def analyze_audio(sr, x):
    hop = 512
    win = 1024
    n = len(x)
    frames = max(0, 1 + (n - win) // hop)
    rms = np.zeros(frames, dtype=np.float32)
    flux = np.zeros(frames, dtype=np.float32)
    centroid = np.zeros(frames, dtype=np.float32)
    bands = np.zeros((frames, 4), dtype=np.float32)
    winf = np.hanning(win).astype(np.float32)
    freqs = np.fft.rfftfreq(win, 1.0 / sr)
    edges = np.array([0, 200, 1500, 6000, sr / 2])
    prev_mag = None
    for i in range(frames):
        seg = x[i * hop:i * hop + win]
        if len(seg) < win:
            break
        rms[i] = np.sqrt(np.mean(seg ** 2) + 1e-12)
        mag = np.abs(np.fft.rfft(seg * winf))
        pw = mag ** 2
        tot = pw.sum() + 1e-12
        centroid[i] = float((freqs * pw).sum() / tot)
        for b in range(4):
            m = (freqs >= edges[b]) & (freqs < edges[b + 1])
            bands[i, b] = pw[m].sum() / tot
        if prev_mag is not None:
            flux[i] = np.maximum(0, mag - prev_mag).sum()
        prev_mag = mag
    # 归一化
    flux = flux / (flux.max() + 1e-9)
    rms_db = 20 * np.log10(rms + 1e-9)
    # onset 峰值
    thr = np.percentile(flux, 98)
    peaks = [i for i in range(1, len(flux) - 1)
             if flux[i] >= thr and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]]
    # 去重（相邻帧合并）
    onset_times = []
    for p in peaks:
        t = p * hop / sr
        if not onset_times or t - onset_times[-1] > 0.06:
            onset_times.append(t)
    # BPM：onset 包络自相关
    env = flux - flux.mean()
    ac = np.correlate(env, env, mode="full")[len(env) - 1:]
    ac[:1] = 0
    bpm = 0.0
    if len(ac) > 10:
        lo, hi = int(sr / hop * 60 / 180), int(sr / hop * 60 / 45)  # 45–180 BPM
        hi = min(hi, len(ac) - 1)
        if hi > lo:
            lag = lo + int(np.argmax(ac[lo:hi]))
            bpm = 60.0 * sr / hop / lag
    return {
        "rms_db_mean": round(float(rms_db.mean()), 1),
        "rms_db_max": round(float(rms_db.max()), 1),
        "rms_db_min": round(float(rms_db.min()), 1),
        "centroid_hz_mean": round(float(centroid.mean()), 0),
        "bands_mean": {"low<200": round(float(bands[:, 0].mean()), 3),
                       "mid200_1500": round(float(bands[:, 1].mean()), 3),
                       "high1500_6000": round(float(bands[:, 2].mean()), 3),
                       "veryhigh>6000": round(float(bands[:, 3].mean()), 3)},
        "bpm_est": round(bpm, 1),
        "onset_count": len(onset_times),
        "onset_per_s": round(len(onset_times) / (len(x) / sr), 2) if len(x) else 0,
        "onset_times_head": [round(t, 2) for t in onset_times[:20]],
    }, rms, flux


def analyze_visual(vid, name, dur):
    tmp = os.path.join(OUT, vid, "fps1")
    os.makedirs(tmp, exist_ok=True)
    subprocess.run([FF, "-y", "-hide_banner", "-loglevel", "error",
                    "-i", os.path.join(SRC, name), "-vf", "fps=1,scale=320:180",
                    "-q:v", "4", os.path.join(tmp, "%04d.jpg")],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    import cv2
    files = sorted(f for f in os.listdir(tmp) if f.endswith(".jpg"))
    prev = None
    diffs = []
    lumas = []
    for f in files:
        im = cv2.imread(os.path.join(tmp, f), cv2.IMREAD_GRAYSCALE)
        if im is None:
            continue
        lumas.append(float(im.mean()))
        if prev is not None:
            diffs.append(float(np.abs(im.astype(np.float32) - prev.astype(np.float32)).mean()))
        prev = im
    diffs = np.array(diffs)
    drift = float(diffs.mean()) if len(diffs) else 0.0
    return {"fps1_frames": len(files),
            "frame_diff_1fps_mean": round(drift, 2),
            "frame_diff_1fps_max": round(float(diffs.max()), 2) if len(diffs) else 0,
            "luma_mean": round(float(np.mean(lumas)), 1) if lumas else 0,
            "diffs": diffs}, diffs


for vid, name, dur in VIDEOS:
    wav = os.path.join(OUT, vid, "audio.wav")
    sr, x = read_wav(wav)
    a, rms, flux = analyze_audio(sr, x)
    v, diffs = analyze_visual(vid, name, dur)

    # 1s 对齐：rms 到秒，frame_diff 到秒（前者多一帧）
    hop = 512
    sec = np.arange(len(rms)) * hop / sr
    rms_1s = np.interp(np.arange(1, len(diffs) + 1), sec, rms)
    onset_1s = np.interp(np.arange(1, len(diffs) + 1), sec, flux)
    if len(rms_1s) > 5 and len(diffs) == len(rms_1s):
        corr_rms = float(np.corrcoef(rms_1s, diffs)[0, 1])
        corr_onset = float(np.corrcoef(onset_1s, diffs)[0, 1])
    else:
        corr_rms = corr_onset = None

    # 每 10% 时长的平均 RMS（看能量结构）
    q = []
    for k in range(10):
        i0 = int(len(rms) * k / 10)
        i1 = int(len(rms) * (k + 1) / 10)
        q.append(round(float(20 * np.log10(np.sqrt(np.mean(rms[i0:i1] ** 2)) + 1e-9)), 1))
    RESULT[vid] = {
        "name": name, "duration_s": dur,
        "audio": a,
        "visual": {k: v[k] for k in ("fps1_frames", "frame_diff_1fps_mean",
                                     "frame_diff_1fps_max", "luma_mean")},
        "sync": {"corr_rms_vs_framediff": round(corr_rms, 2) if corr_rms is not None else None,
                 "corr_onset_vs_framediff": round(corr_onset, 2) if corr_onset is not None else None},
        "rms_db_by_decile": q,
        "frame_diff_by_decile": [round(float(diffs[int(len(diffs) * k / 10):int(len(diffs) * (k + 1) / 10)].mean()), 2)
                                 for k in range(10)],
    }
    print(vid, "bpm", a["bpm_est"], "onset/s", a["onset_per_s"],
          "rms", a["rms_db_mean"], "corr", RESULT[vid]["sync"])

with open(os.path.join(OUT, "rhythm_analysis.json"), "w", encoding="utf-8") as f:
    json.dump(RESULT, f, ensure_ascii=False, indent=2)
print("saved")
