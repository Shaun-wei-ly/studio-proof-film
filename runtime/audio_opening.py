# -*- coding: utf-8 -*-
"""audio_opening.py — 开场 v0.3（95s）配乐：弦乐/大提琴/稀疏钢琴 + 打字机；无打击乐。

用法:
    python runtime/audio_opening.py
输出:
    proof/opening-v0.3/audio/mix.wav
    proof/opening-v0.3/audio/metrics.json
"""
import io
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(HERE)
OPEN = os.path.join(STUDIO, "proof", "opening-v0.3")
SR = 44100


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def lowpass(x, cutoff, sr=SR):
    a = np.exp(-2 * np.pi * cutoff / sr)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc = (1 - a) * x[i] + a * acc
        y[i] = acc
    return y


def env(n, attack, release, sr=SR):
    a = int(attack * sr)
    r = int(release * sr)
    e = np.ones(n)
    if a > 0:
        e[:min(a, n)] = np.linspace(0, 1, min(a, n))
    if r > 0:
        e[-min(r, n):] = np.linspace(1, 0, min(r, n))
    return e


def chord(midis, dur, gain, attack=1.2, release=1.5, detune=0.15):
    n = int(dur * SR)
    t = np.arange(n) / SR
    y = np.zeros(n)
    for m in midis:
        for dt in (-detune, 0.0, detune):
            f = midi_hz(m) * (1 + dt / 100.0)
            y += np.sin(2 * np.pi * f * t + np.random.RandomState(int(f)).rand() * 0.5)
    y /= (len(midis) * 3)
    return (y * env(n, attack, release) * gain).astype(np.float32)


def pluck(m, dur, gain):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = midi_hz(m)
    y = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(2 * np.pi * f * 2 * t)
    return (y * np.exp(-5.0 * t) * gain).astype(np.float32)


def main():
    comp = json.load(io.open(os.path.join(OPEN, "opening.json"), encoding="utf-8"))
    dur = float(comp["meta"]["duration_s"])
    N = int(dur * SR)
    mix = np.zeros(N, dtype=np.float32)
    stems = {k: np.zeros(N, dtype=np.float32) for k in ["strings", "cello", "piano", "sfx", "room"]}

    # 1) 房间底噪
    rng = np.random.RandomState(3)
    room = lowpass(rng.randn(N).astype(np.float32) * 0.02, 320)
    stems["room"] += room

    # 2) 弦乐和弦：慢速和声进行（D 小调）
    prog = [
        ([38, 41, 45], 8.0),   # Dm
        ([34, 38, 41], 8.0),   # Bb
        ([31, 34, 38], 8.0),   # Gm
        ([33, 37, 40], 8.0),   # A
        ([38, 41, 45], 8.0),
        ([34, 38, 41], 8.0),
        ([31, 34, 38], 8.0),
        ([33, 37, 40], 6.0),
        ([38, 41, 45], 4.0),
        ([38, 41, 46], 4.0),   # Dm with 9th
        ([38, 41, 46], 4.0),
        ([38, 41, 46], 3.2)    # 悬置（到 74.2 附近）
    ]
    pos = 0.0
    for midis, d in prog:
        if pos >= 74.2:
            break
        take = min(d, 74.2 - pos)
        c = chord(midis, take + 1.2, 0.16, attack=1.4, release=2.0)
        i0 = int(pos * SR)
        n = min(len(c), N - i0)
        stems["strings"][i0:i0 + n] += c[:n]
        pos += d
    # 悬置后：75.2 起一个极低弦乐长音（D2）
    d2 = chord([38], 4.0, 0.10, attack=1.0, release=2.0)
    i0 = int(75.4 * SR)
    n = min(len(d2), N - i0)
    stems["strings"][i0:i0 + n] += d2[:n]

    # 3) 大提琴旋律：慢速、D 小调
    melody = [(62, 3.0), (65, 2.5), (69, 3.0), (67, 2.5), (65, 3.0), (62, 3.0),
              (60, 2.5), (58, 3.0), (57, 3.5), (62, 2.5), (65, 2.5), (69, 2.5),
              (67, 2.5), (65, 3.0), (62, 4.0)]
    tcur = 6.0
    for m, d in melody:
        if tcur > 70.0:
            break
        n = int(d * SR)
        t = np.arange(n) / SR
        f = midi_hz(m)
        y = (np.sin(2 * np.pi * f * t) + 0.28 * np.sin(2 * np.pi * f * 2 * t) + 0.12 * np.sin(2 * np.pi * f * 3 * t))
        y *= env(n, 0.35, 0.9) * (0.12 + 0.03 * np.sin(tcur))
        i0 = int(tcur * SR)
        nn = min(n, N - i0)
        stems["cello"][i0:i0 + nn] += (y[:nn] * 0.9).astype(np.float32)
        tcur += d + 0.6

    # 4) 钢琴点：每个段落交界处
    for tt, m in [(8.0, 74), (16.0, 69), (24.0, 65), (32.2, 62), (46.2, 65),
                  (53.0, 69), (60.0, 62), (68.8, 74), (72.5, 70), (78.0, 62), (84.0, 65)]:
        p = pluck(m, 2.2, 0.07)
        i0 = int(tt * SR)
        n = min(len(p), N - i0)
        stems["piano"][i0:i0 + n] += p[:n]

    # 5) 打字机：P 段逐字敲击（与 renderer 同网格 1/6 s）
    click = lowpass(np.random.RandomState(7).randn(int(0.02 * SR)).astype(np.float32), 5200) * np.linspace(1, 0, int(0.02 * SR)) ** 2
    click = click / (np.max(np.abs(click)) + 1e-9) * 0.05
    for u in comp["units"]:
        acc = 0.0
        for ln in u["lines"]:
            step = {"1/12": 1 / 6.0, "1/8": 0.25, "1/16": 0.125}[ln["grid"]]
            for k in range(len(ln["text"])):
                ct = u["t0"] + acc + k * step
                i0 = int(ct * SR)
                n = min(len(click), N - i0)
                stems["sfx"][i0:i0 + n] += click[:n]
            acc += len(ln["text"]) * step + ln["hold_s"]
    # 翻纸声（每张照片落下时）
    for ph in comp["photos"]:
        n = int(0.45 * SR)
        t = np.arange(n) / SR
        paper = lowpass(np.random.RandomState(int(ph["t0"] * 10)).randn(n).astype(np.float32), 2400) * np.exp(-6 * t) * 0.05
        i0 = int((ph["t0"] + 0.4) * SR)
        nn = min(n, N - i0)
        stems["sfx"][i0:i0 + nn] += paper[:nn]

    # 6) 混音：弦乐/大提琴为主，音乐在悬置处淡出
    music = stems["strings"] * 1.0 + stems["cello"] * 0.9 + stems["piano"] * 0.9
    # 悬置淡出（74.2–75.2），之后 75.4 恢复低音
    tt = np.arange(N) / SR
    duck = np.ones(N)
    m1 = (tt >= 74.2) & (tt < 75.2)
    duck[m1] = np.linspace(1.0, 0.0, int(np.sum(m1)))
    m2 = (tt >= 75.2) & (tt < 75.6)
    duck[m2] = 0.0
    music *= duck
    sfx = stems["sfx"] + stems["room"] * 0.8
    mix = music + sfx
    # 段落音量微调：I1 低、I2 稍起、I3 略高、P 回落
    for a, b, g in [(0, 8, 0.85), (8, 32, 1.0), (32, 68, 1.05), (68, 75, 1.1), (75, dur, 0.9)]:
        mix[int(a * SR):int(b * SR)] *= g
    # 简单限幅
    peak = np.max(np.abs(mix)) + 1e-9
    mix = mix / peak * 0.72
    os.makedirs(os.path.join(OPEN, "audio"), exist_ok=True)
    from scipy.io import wavfile
    wavfile.write(os.path.join(OPEN, "audio", "mix.wav"), SR, (mix * 32767).astype(np.int16))

    # 7) 指标
    def rms_db(x):
        return 20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12)
    def band_ratio(x, lo, hi):
        X = np.fft.rfft(x)
        f = np.fft.rfftfreq(len(x), 1 / SR)
        m = (f >= lo) & (f < hi)
        return float(np.sum(np.abs(X[m]) ** 2) / (np.sum(np.abs(X) ** 2) + 1e-12))
    # 打字机 vs 音乐
    music_rms = rms_db(music[int(76 * SR):int(94 * SR)])
    sfx_rms = rms_db(stems["sfx"][int(76 * SR):int(94 * SR)])
    metrics = {
        "duration_s": dur,
        "mix_rms_db": round(float(rms_db(mix)), 2),
        "music_rms_db": round(float(music_rms), 2),
        "typewriter_below_music_db": round(float(sfx_rms - music_rms), 2),
        "low_band_ratio": round(band_ratio(mix[: int(75 * SR)], 30, 220), 3),
        "mid_band_ratio": round(band_ratio(mix[: int(75 * SR)], 220, 2000), 3),
        "high_8k_ratio": round(band_ratio(mix, 8000, 16000), 4),
        "suspension_rms_db": round(float(rms_db(mix[int(74.4 * SR):int(75.0 * SR)])), 2),
        "before_suspension_rms_db": round(float(rms_db(mix[int(72 * SR):int(74 * SR)])), 2),
    }
    json.dump(metrics, io.open(os.path.join(OPEN, "audio", "metrics.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=2)
    print(json.dumps(metrics, ensure_ascii=False, indent=2))
    print("mix ->", os.path.join(OPEN, "audio", "mix.wav"))


if __name__ == "__main__":
    main()
