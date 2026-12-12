# -*- coding: utf-8 -*-
"""
measure.py — studio 帧指标 / 镜头聚合 / 总览图（v0.1）

用法:
    python runtime/measure.py --frames demo/out/camera-test/frames \
        --episode demo/camera-test/episode.json \
        --out demo/out/camera-test/qc.json \
        --sheet demo/out/camera-test/contact-sheet.jpg

指标分四组：
  A 运动   frame_diff / moving_ratio / longest_still / global_shift / cuts
  B 影调   luma / saturation / hue
  C 镜头   每镜运动量、切点数、位移（用于判断运镜是否真的发生）
  D 探针   底部字幕带 / 顶中亮度 / 左右重量  —— 反默认脸的雏形，只报告不裁决
"""
import argparse
import json
import os

import cv2
import numpy as np
from PIL import Image, ImageDraw

PROBE_W, PROBE_H = 480, 270


def phase_shift(prev, cur):
    """返回相邻帧全局位移 (dx, dy)，单位：480×270 像素。"""
    h, w = prev.shape
    win = np.outer(np.hanning(h), np.hanning(w)).astype(np.float32)
    f1 = np.fft.fft2((prev - prev.mean()) * win)
    f2 = np.fft.fft2((cur - cur.mean()) * win)
    r = f1 * np.conj(f2)
    r /= (np.abs(r) + 1e-9)
    c = np.fft.ifft2(r).real
    idx = np.unravel_index(np.argmax(c), c.shape)
    dy = idx[0] if idx[0] <= h // 2 else idx[0] - h
    dx = idx[1] if idx[1] <= w // 2 else idx[1] - w
    return int(dx), int(dy)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--frames", required=True)
    ap.add_argument("--episode", default=None)
    ap.add_argument("--out", default=None)
    ap.add_argument("--sheet", default=None)
    ap.add_argument("--fps", type=int, default=None)
    a = ap.parse_args()

    frames_dir = os.path.abspath(a.frames)
    files = sorted(f for f in os.listdir(frames_dir) if f.lower().endswith(".jpg"))
    if not files:
        raise SystemExit("没有帧: " + frames_dir)

    ep = {}
    if a.episode:
        with open(os.path.abspath(a.episode), encoding="utf-8") as f:
            ep = json.load(f)
    fps = a.fps or int(ep.get("canvas", {}).get("fps", 30))
    shots = ep.get("shots", [])

    out_dir = os.path.dirname(os.path.abspath(a.out)) if a.out else frames_dir
    os.makedirs(out_dir, exist_ok=True)

    grays, diffs, shifts, lumas, sats, hues = [], [], [], [], [], []
    probes = {"bottom_contrast": [], "top_center_luma": [], "left_right_mass": []}
    prev = None
    for name in files:
        p = os.path.join(frames_dir, name)
        im = cv2.imdecode(np.fromfile(p, np.uint8), cv2.IMREAD_COLOR)
        if im is None:
            continue
        g = cv2.resize(im, (PROBE_W, PROBE_H))
        gray = cv2.cvtColor(g, cv2.COLOR_BGR2GRAY).astype(np.float32)
        lumas.append(float(gray.mean()))
        hsv = cv2.cvtColor(g, cv2.COLOR_BGR2HSV)
        sats.append(float(hsv[..., 1].mean() / 255.0))
        m = hsv[..., 1] > 60
        hues.append(float(np.median(hsv[..., 0][m])) * 2 if int(m.sum()) > 100 else 0.0)
        # 探针
        bottom = gray[int(PROBE_H * 0.86):, :]
        probes["bottom_contrast"].append(float(bottom.std()))
        probes["top_center_luma"].append(float(gray[:int(PROBE_H * 0.18), int(PROBE_W * 0.25):int(PROBE_W * 0.75)].mean()))
        left, right = gray[:, :PROBE_W // 2].mean(), gray[:, PROBE_W // 2:].mean()
        probes["left_right_mass"].append(float((right - left) / (right + left + 1e-6)))
        if prev is not None:
            diffs.append(float(np.abs(gray - prev).mean()))
            dx, dy = phase_shift(prev, gray)
            shifts.append((dx * (ep.get("canvas", {}).get("w", 1280) / PROBE_W),
                           dy * (ep.get("canvas", {}).get("h", 720) / PROBE_H)))
        else:
            diffs.append(0.0)
            shifts.append((0.0, 0.0))
        grays.append(gray)
        prev = gray

    diffs = np.array(diffs, dtype=np.float32)
    luma = np.array(lumas)
    mag = np.array([np.hypot(x, y) for x, y in shifts])

    # 切点：局部峰 + 超阈值
    thr = max(6.0, float(np.percentile(diffs, 95)))
    cuts = []
    for i in range(1, len(diffs) - 1):
        if diffs[i] >= thr and diffs[i] >= diffs[i - 1] and diffs[i] >= diffs[i + 1]:
            cuts.append(round(i / fps, 2))

    # 长静止
    run = best = 0
    for v in diffs:
        run = run + 1 if v < 0.1 else 0
        best = max(best, run)

    qc = {
        "frames": len(files),
        "duration_s": round(len(files) / fps, 2),
        "fps": fps,
        "frame_diff_mean": round(float(diffs.mean()), 2),
        "frame_diff_median": round(float(np.median(diffs)), 2),
        "moving_ratio": round(float((diffs > 0.4).mean()), 3),
        "longest_still_frames": int(best),
        "longest_still_s": round(best / fps, 2),
        "luma_mean": round(float(luma.mean()), 1),
        "luma_min": round(float(luma.min()), 1),
        "luma_max": round(float(luma.max()), 1),
        "sat_mean": round(float(np.mean(sats)), 2),
        "hue_median": round(float(np.median([h for h in hues if h])), 0),
        "global_shift_px_mean": round(float(mag.mean()), 2),
        "global_shift_px_max": round(float(mag.max()), 2),
        "cuts_detected": len(cuts),
        "cuts_times_s": cuts[:40],
        "cuts_per_min": round(len(cuts) / (len(files) / fps) * 60, 1) if len(files) > 1 else 0,
        "probes": {
            "bottom_contrast_mean": round(float(np.mean(probes["bottom_contrast"])), 1),
            "top_center_luma_mean": round(float(np.mean(probes["top_center_luma"])), 1),
            "left_right_mass_mean": round(float(np.mean(probes["left_right_mass"])), 3),
            "note": "探针只报告，不做审美裁决；反默认脸规则见 library/library.json"
        },
    }

    # 每镜聚合
    per_shot = []
    for s in shots:
        i0 = int(round(s.get("t0", 0) * fps))
        i1 = int(round(s.get("t1", 0) * fps))
        i0 = max(0, min(i0, len(diffs) - 1))
        i1 = max(i0 + 1, min(i1, len(diffs)))
        seg = diffs[i0:i1]
        smag = mag[i0:i1]
        per_shot.append({
            "id": s.get("id"),
            "name": s.get("name"),
            "t": [s.get("t0"), s.get("t1")],
            "move": s.get("camera", {}).get("move"),
            "frame_diff_mean": round(float(seg.mean()), 2) if len(seg) else 0,
            "global_shift_mean": round(float(smag.mean()), 2) if len(smag) else 0,
            "global_shift_max": round(float(smag.max()), 2) if len(smag) else 0,
            "cuts": sum(1 for c in cuts if s.get("t0", 0) <= c < s.get("t1", 0)),
        })
    qc["per_shot"] = per_shot

    print(json.dumps(qc, ensure_ascii=False, indent=2))
    if a.out:
        with open(os.path.abspath(a.out), "w", encoding="utf-8") as f:
            json.dump(qc, f, ensure_ascii=False, indent=2)
        print("qc ->", os.path.abspath(a.out))

    # 总览图：等间隔抽 12 帧
    if a.sheet and files:
        picks = [files[int(round(i * (len(files) - 1) / 11))] for i in range(12)]
        cols, tw, th, gap = 4, 320, 180, 18
        rows = 3
        sheet = Image.new("RGB", (cols * tw, rows * (th + gap)), (10, 10, 12))
        d = ImageDraw.Draw(sheet)
        for i, name in enumerate(picks):
            im = Image.open(os.path.join(frames_dir, name)).convert("RGB").resize((tw, th))
            x = (i % cols) * tw
            y = (i // cols) * (th + gap)
            sheet.paste(im, (x, y + gap))
            t = int(round(int(name.split(".")[0]) / fps * 10)) / 10.0
            d.text((x + 4, y + 3), "t=%.1fs %s" % (t, name), fill=(220, 220, 220))
        sheet.save(a.sheet, quality=90)
        print("sheet ->", os.path.abspath(a.sheet), sheet.size)


if __name__ == "__main__":
    main()
