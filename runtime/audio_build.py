# -*- coding: utf-8 -*-
"""
audio_build.py — 60 秒验证片的 procedural stems + 混音 + 音频指标

输入：proof/out/compiled.json（beatsheet 编译产物）
输出：proof/out/audio/mix.wav（立体声 44.1k）、metrics.json、stems/*.wav（便于排查）

原则：所有 gain 由 E(t) 驱动（v1.1 §2 的映射），爆点前做真 drop-out；
音符只用 D 小调（D/A/F），保证与后续 licensed stems 同调性可替换。
"""
import json
import os
import wave

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(HERE)
SR = 44100


def load_compiled(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def midi_hz(m):
    return 440.0 * 2 ** ((m - 69) / 12.0)


def env_adsr(n, a=0.02, d=0.1, s=0.7, r=0.2):
    a_n, d_n, r_n = int(a * SR), int(d * SR), int(r * SR)
    a_n = max(1, min(a_n, n))
    d_n = max(1, min(d_n, max(1, n - a_n)))
    r_n = max(1, min(r_n, max(1, n - a_n - d_n)))
    s_n = max(0, n - a_n - d_n - r_n)
    e = np.concatenate([
        np.linspace(0, 1, a_n, endpoint=False),
        np.linspace(1, s, d_n, endpoint=False),
        np.full(s_n, s),
        np.linspace(s, 0, r_n),
    ])
    if len(e) < n:
        e = np.pad(e, (0, n - len(e)))
    return e[:n]


def tone(freq, dur, kind="sine", detune=0.0, vib=0.0):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = freq
    if vib > 0:
        f = freq * (1 + vib * np.sin(2 * np.pi * 5.2 * t))
    ph = 2 * np.pi * (f + detune) * t
    if kind == "sine":
        return np.sin(ph).astype(np.float32)
    if kind == "saw":
        x = (f * t) % 1.0
        return (2 * x - 1).astype(np.float32)
    if kind == "string":
        return (0.6 * np.sin(ph) + 0.25 * np.sin(2 * ph) + 0.12 * np.sin(3 * ph)).astype(np.float32)
    return np.zeros(n, dtype=np.float32)


def lowpass(x, cutoff):
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i in range(len(x)):
        acc = (1 - a) * x[i] + a * acc
        y[i] = acc
    return y


def lowpass_fast(x, cutoff):
    # 一极点的向量化近似（按段滤波，够用）
    a = np.exp(-2 * np.pi * cutoff / SR)
    block = 4096
    y = np.empty_like(x)
    acc = 0.0
    for i in range(0, len(x), block):
        seg = x[i:i + block]
        env = np.empty_like(seg)
        for j in range(len(seg)):
            acc = (1 - a) * seg[j] + a * acc
            env[j] = acc
        y[i:i + block] = env
    return y


def bandnoise(n, lo, hi, seed=0):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(n).astype(np.float32)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1.0 / SR)
    X[(f < lo) | (f > hi)] = 0
    y = np.fft.irfft(X, n).astype(np.float32)
    return y / (np.abs(y).max() + 1e-9)


def main():
    comp_path = os.path.join(STUDIO, "proof", "out", "compiled.json")
    comp = load_compiled(comp_path)
    dur = float(comp["duration_s"])
    N = int(dur * SR)
    t = np.arange(N) / SR

    # E(t)
    anchors = comp["energy_anchors_s"]
    E = np.interp(t, [p[0] for p in anchors], [p[1] for p in anchors]).astype(np.float32)
    peaks = comp["peaks"]

    # 事件时间
    def ev_times(kind):
        return [e["t"] for e in comp["events"]["audio"] if e.get("event") == kind]
    pull_backs = [e["t"] for e in comp["events"]["camera"] if e.get("move") == "pull_back"]
    pushes = [e["t"] for e in comp["events"]["camera"] if e.get("move") == "push_in"]
    chars = []
    for u in comp["units"]:
        for ln in u["lines"]:
            chars += ln["char_times"]
    chars = np.array(sorted(chars))
    piano = ev_times("piano_dot")
    paper = ev_times("paper")
    thuds = ev_times("thud")

    stems = {k: np.zeros(N, dtype=np.float32) for k in [
        "strings_sustain", "strings_melody", "strings_tremolo", "piano_dots",
        "elec_sub", "elec_pad", "elec_hit", "perc", "arp", "sfx"]}

    # 1) strings_sustain：D2/A2/F3 长音
    base = 0.0
    for f in (midi_hz(38), midi_hz(45), midi_hz(53)):
        base += tone(f, dur, "string", detune=0.15)
    stems["strings_sustain"] += base / 3.0 * env_adsr(N, a=3.0, d=1.0, s=0.85, r=3.0)
    stems["strings_sustain"] *= (0.35 + 0.35 * E)

    # 2) strings_melody：D 小调动机
    motif = [(4, 2.0, 62), (8, 2.0, 65), (12, 2.0, 57), (20, 2.0, 62),
             (28, 2.0, 65), (36, 2.0, 69), (42, 2.0, 62), (46, 2.0, 57), (52, 2.0, 62)]
    for tt, dd, m in motif:
        i0 = int(tt * SR)
        n = int(dd * SR)
        x = tone(midi_hz(m), dd, "string", vib=0.004) * env_adsr(n, a=0.4, d=0.6, s=0.6, r=0.8)
        stems["strings_melody"][i0:i0 + n] += x
    stems["strings_melody"] *= (0.30 * E)

    # 3) strings_tremolo：只在爆点前 4 秒渐强
    trem = bandnoise(N, 200, 1400, seed=3) * (0.5 + 0.5 * np.sin(2 * np.pi * 8.0 * t))
    ramp = np.zeros(N, dtype=np.float32)
    for pk in peaks:
        tp = pk["t"]
        i0, i1 = max(0, int((tp - 4.0) * SR)), int(tp * SR)
        ramp[i0:i1] = np.linspace(0, 1, i1 - i0) ** 1.5
    stems["strings_tremolo"] += trem * ramp * 0.32

    # 4) piano_dots：事件处单音
    for tt in piano + [4.0, 12.0, 20.0, 36.0, 42.0, 52.0]:
        i0 = int(tt * SR)
        n = int(2.4 * SR)
        m = [74, 77, 81, 74][int(tt) % 4]
        x = tone(midi_hz(m), 2.4, "sine") * np.exp(-2.2 * np.arange(n) / SR)
        x = x.astype(np.float32) * 0.35
        stems["piano_dots"][i0:i0 + n] += x[:max(0, min(n, N - i0))]

    # 5) elec_sub：D1 正弦 + 8 分音符 gate
    sub = np.sin(2 * np.pi * midi_hz(26) * t).astype(np.float32)
    gate = (np.sin(2 * np.pi * 2.0 * t) > 0).astype(np.float32) * 0.75 + 0.25
    stems["elec_sub"] += sub * gate * np.clip(0.7 * E - 0.25, 0, 1) * 0.9

    # 6) elec_pad：D3/F3/A3 去谐锯齿，低通
    pad = np.zeros(N, dtype=np.float32)
    for m in (50, 53, 57):
        pad += tone(midi_hz(m), dur, "saw", detune=0.8)
    pad = lowpass_fast(pad / 3.0, 700.0)
    stems["elec_pad"] += pad * np.clip(0.5 * E - 0.2, 0, 1) * 0.7

    # 7) elec_hit：爆点冲击
    for pk in peaks:
        i0 = int(pk["t"] * SR)
        n = int(1.6 * SR)
        x = bandnoise(n, 1200, 9000, seed=7) * np.exp(-8.0 * np.arange(n) / SR)
        x += np.sin(2 * np.pi * 55 * np.arange(n) / SR).astype(np.float32) * np.exp(-3.0 * np.arange(n) / SR) * 1.2
        x = (x / (np.abs(x).max() + 1e-9)).astype(np.float32) * 0.95
        stems["elec_hit"][i0:min(N, i0 + n)] += x[:max(0, min(n, N - i0))]

    # 7.5) perc / arp：随 E 递增，制造中后段节奏
    kick = np.sin(2 * np.pi * 55 * np.arange(int(0.22 * SR)) / SR).astype(np.float32) * np.exp(-14.0 * np.arange(int(0.22 * SR)) / SR)
    hat = bandnoise(int(0.05 * SR), 5000, 12000, seed=29) * np.linspace(1, 0, int(0.05 * SR)) ** 2
    for bt in np.arange(0, dur, 0.5):
        e_at = float(np.interp(bt, [q[0] for q in anchors], [q[1] for q in anchors]))
        i0 = int(bt * SR)
        if e_at > 0.42 and i0 + len(kick) < N:
            stems["perc"][i0:i0 + len(kick)] += kick * (0.55 * min(1.0, (e_at - 0.35) * 2.2))
        if e_at > 0.62 and i0 + len(hat) < N:
            stems["perc"][i0:i0 + len(hat)] += hat * 0.10
    # 16 分音符琶音（D 小调）
    arp_notes = [62, 65, 69, 74]
    for k, bt in enumerate(np.arange(0, dur, 0.25)):
        e_at = float(np.interp(bt, [q[0] for q in anchors], [q[1] for q in anchors]))
        if e_at < 0.55:
            continue
        i0 = int(bt * SR); n = int(0.14 * SR)
        if i0 + n >= N:
            continue
        f = midi_hz(arp_notes[k % 4])
        x = (0.6 * np.sin(2 * np.pi * f * np.arange(n) / SR) + 0.4 * np.sin(2 * np.pi * f * 2 * np.arange(n) / SR)).astype(np.float32)
        x *= np.exp(-18.0 * np.arange(n) / SR) * (0.22 * (e_at - 0.5))
        stems["arp"][i0:i0 + n] += x

    # 8) sfx：打字机 / whoosh / thud / paper / 环境
    sfx = np.zeros(N, dtype=np.float32)
    click = bandnoise(int(0.03 * SR), 1800, 5200, seed=11) * np.linspace(1, 0, int(0.03 * SR)) ** 2
    # 打字机音量跟随音乐总线增益，保证稳定约 -8 dB（不因 E 自动化而失控）
    for ct in chars:
        i0 = int(ct * SR)
        if i0 + len(click) < N:
            e_at = float(np.interp(ct, [q[0] for q in anchors], [q[1] for q in anchors]))
            g_at = 10.0 ** ((-30.0 + 30.0 * e_at) / 20.0)
            sfx[i0:i0 + len(click)] += click * (0.24 * g_at)
    # 事件 tick：保证 whoosh / key_change / push_in / shake 附近有可检测 onset（让 event-lock 可测）
    ev_ticks = set()
    for u in comp["units"]:
        for c in u.get("camera", []):
            if c.get("move") in ("pull_back", "push_in"):
                ev_ticks.add(round(float(c["t"]), 3))
        for ev in u.get("audio", []):
            if ev.get("event") in ("whoosh", "key_change", "thud", "elec_hit"):
                ev_ticks.add(round(float(ev["t"]), 3))
    for sh in comp.get("events", {}).get("shake", []):
        ev_ticks.add(round(float(sh["t"]), 3))
    tick = bandnoise(int(0.02 * SR), 1200, 4500, seed=23) * np.linspace(1, 0, int(0.02 * SR)) ** 2
    for tt in ev_ticks:
        i0 = int(tt * SR)
        if i0 + len(tick) < N:
            e_at = float(np.interp(tt, [q[0] for q in anchors], [q[1] for q in anchors]))
            g_at = 10.0 ** ((-30.0 + 30.0 * e_at) / 20.0)
            sfx[i0:i0 + len(tick)] += tick * (1.6 * g_at)
    for tt in pull_backs:
        i0 = int(tt * SR)
        n = int(0.8 * SR)
        w = bandnoise(n, 300, 2400, seed=13) * np.hanning(n)
        sfx[i0:i0 + n] += w * 0.20
    for tt in thuds + [p["t"] for p in peaks]:
        i0 = int(tt * SR)
        n = int(0.5 * SR)
        th = np.sin(2 * np.pi * 62 * np.arange(n) / SR).astype(np.float32) * np.exp(-9.0 * np.arange(n) / SR)
        sfx[i0:i0 + n] += th * 0.42
    for tt in paper:
        i0 = int(tt * SR)
        n = int(0.45 * SR)
        pp = bandnoise(n, 500, 3000, seed=17) * np.hanning(n)
        sfx[i0:i0 + n] += pp * 0.10
    amb = bandnoise(N, 60, 900, seed=19) * 0.02
    sfx += amb
    stems["sfx"] += sfx

    # drop-out：峰前窗口把音乐类 stem 压到接近 0（sfx 保留一点点）
    music_keys = ["strings_sustain", "strings_melody", "strings_tremolo", "piano_dots",
                  "elec_sub", "elec_pad", "perc", "arp"]
    drop_gain = np.ones(N, dtype=np.float32)
    for pk in peaks:
        a, b = pk["drop"]
        i0, i1 = int(a * SR), int(b * SR)
        drop_gain[i0:i1] = 0.02
    for k in music_keys:
        stems[k] *= drop_gain

    # ducking：打字时音乐让出 1–4kHz（用整体 -3dB 近似）
    duck = np.ones(N, dtype=np.float32)
    win = int(0.08 * SR)
    for ct in chars:
        i0 = int(ct * SR)
        duck[max(0, i0 - 2):min(N, i0 + win)] = 0.71
    for k in music_keys:
        stems[k] *= duck

    # 混音：音乐总线加一条 dB 线性能量自动化（让 RMS 曲线真的跟着 E 走）
    music = sum(stems[k] for k in music_keys)
    music *= (10.0 ** ((-30.0 + 30.0 * E) / 20.0)).astype(np.float32)
    mix = music + sum(stems[k] for k in ("elec_hit", "sfx"))
    # 软限幅 + 归一化
    mix = np.tanh(mix * 1.1) / np.tanh(1.1)
    mix = mix / (np.abs(mix).max() + 1e-9) * 0.89

    # 立体声：pad/strings 轻微展宽
    left = mix.copy()
    right = mix.copy()
    dly = int(0.007 * SR)
    padL = lowpass_fast(stems["elec_pad"], 900)
    right[:-dly] += padL[dly:] * 0.10
    left[dly:] += padL[:-dly] * 0.10
    for ch in (left, right):
        ch /= (np.abs(ch).max() + 1e-9)
        ch *= 0.89
    stereo = np.stack([left, right], axis=1)
    pcm = (stereo * 32767.0).astype(np.int16)

    outdir = os.path.join(STUDIO, "proof", "out", "audio")
    os.makedirs(os.path.join(outdir, "stems"), exist_ok=True)
    with wave.open(os.path.join(outdir, "mix.wav"), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())

    # 只存 8 个 stem 的缩混单声道（排查用）
    for k, v in stems.items():
        s = (v / (np.abs(v).max() + 1e-9) * 0.8 * 32767).astype(np.int16)
        with wave.open(os.path.join(outdir, "stems", k + ".wav"), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(s.tobytes())

    # ---------- 指标 ----------
    mono = stereo.mean(axis=1)
    win = int(0.25 * SR)
    nb = len(mono) // win
    rms = np.sqrt((mono[:nb * win].reshape(nb, win) ** 2).mean(axis=1) + 1e-12)
    rms_db = 20 * np.log10(rms + 1e-9)
    lo, hi = np.percentile(rms_db, 5), np.percentile(rms_db, 95)
    E_meas = np.clip((rms_db - lo) / max(1e-6, hi - lo), 0, 1)
    t_meas = (np.arange(nb) * 0.25) + 0.125
    E_target = np.interp(t_meas, [p[0] for p in anchors], [p[1] for p in anchors])
    mae = float(np.mean(np.abs(E_meas - E_target)))

    # 频带
    def band_ratio(x, f0, f1):
        X = np.fft.rfft(x)
        f = np.fft.rfftfreq(len(x), 1.0 / SR)
        m = (f >= f0) & (f < f1)
        return float((np.abs(X[m]) ** 2).sum() / ((np.abs(X) ** 2).sum() + 1e-12))
    s4 = next((s for s in comp["sections"] if s["id"] == "S4"), None)
    seg = mono[int(s4["t0"] * SR):int(s4["t1"] * SR)] if s4 else mono
    low_ratio = band_ratio(seg, 0, 200)
    high_ratio = band_ratio(seg, 8000, SR / 2)
    # 全片低频
    low_all = band_ratio(mono, 0, 200)

    # 打字机 vs 音乐（打字窗口内）
    sfx_stem, music_stem = stems["sfx"], music
    win_chars = []
    for ct in chars:
        i0, i1 = int(ct * SR), int((ct + 0.05) * SR)
        if i1 < N:
            win_chars.append((i0, i1))
    if win_chars:
        sfx_rms = np.sqrt(np.mean([np.mean(sfx_stem[a:b] ** 2) for a, b in win_chars]))
        mus_rms = np.sqrt(np.mean([np.mean(music_stem[a:b] ** 2) for a, b in win_chars]))
        typewriter_below_db = 20 * np.log10((sfx_rms + 1e-9) / (mus_rms + 1e-9))
    else:
        typewriter_below_db = 0.0

    # onset
    hop, fwin = 256, 1024
    nf = max(0, 1 + (len(mono) - fwin) // hop)
    flux = np.zeros(nf, dtype=np.float32)
    prev = None
    for i in range(nf):
        sm = np.abs(np.fft.rfft(mono[i * hop:i * hop + fwin] * np.hanning(fwin)))
        if prev is not None:
            flux[i] = np.maximum(0, sm - prev).sum()
        prev = sm
    flux /= (flux.max() + 1e-9)
    thr = np.percentile(flux, 98)
    onsets = []
    for i in range(1, nf - 1):
        if flux[i] >= thr and flux[i] >= flux[i - 1] and flux[i] >= flux[i + 1]:
            tt = i * hop / SR
            if not onsets or tt - onsets[-1] > 0.05:
                onsets.append(round(float(tt), 3))

    # chroma（首 4s vs 末 4s）
    def chroma(x):
        X = np.abs(np.fft.rfft(x * np.hanning(len(x))))
        f = np.fft.rfftfreq(len(x), 1.0 / SR)
        m = (f >= 55) & (f <= 2000)
        pc = np.zeros(12)
        for fi, xi in zip(f[m], X[m]):
            pc[int(round(12 * np.log2(fi / 55.0))) % 12] += xi
        return pc / (pc.sum() + 1e-9)
    ca = chroma(mono[:int(4 * SR)])
    cb = chroma(mono[-int(4 * SR):])
    chroma_corr = float(np.corrcoef(ca, cb)[0, 1])

    # 爆点 drop 检查（峰前 0.8s vs 峰前 2.5s）
    pk = peaks[0]
    tp = pk["t"]
    def seg_db(a, b):
        i0, i1 = int(a * SR), int(b * SR)
        return 20 * np.log10(np.sqrt(np.mean(mono[i0:i1] ** 2)) + 1e-9)
    drop_db = seg_db(tp - 0.75, tp - 0.1) - seg_db(tp - 2.5, tp - 1.0)

    def curve_mae(x):
        w = int(0.25 * SR)
        nb2 = len(x) // w
        r2 = np.sqrt((x[:nb2 * w].reshape(nb2, w) ** 2).mean(axis=1) + 1e-12)
        db2 = 20 * np.log10(r2 + 1e-9)
        l2, h2 = np.percentile(db2, 5), np.percentile(db2, 95)
        em2 = np.clip((db2 - l2) / max(1e-6, h2 - l2), 0, 1)
        tm2 = (np.arange(nb2) * 0.25) + 0.125
        et2 = np.interp(tm2, [p[0] for p in anchors], [p[1] for p in anchors])
        return float(np.mean(np.abs(em2 - et2)))

    w2 = int(0.5 * SR)
    nb3 = len(music) // w2
    db_c = 20 * np.log10(np.sqrt((music[:nb3 * w2].reshape(nb3, w2) ** 2).mean(axis=1)) + 1e-9)
    music_curve_db = [[round(float(i * 0.5 + 0.25), 1), round(float(v), 2)] for i, v in enumerate(db_c)]

    metrics = {
        "ok": True,
        "music_curve_db": music_curve_db,
        "energy_mae_music_bus": round(curve_mae(music), 3),
        "duration_s": dur, "sr": SR,
        "rms_db_mean": round(float(rms_db.mean()), 2),
        "rms_db_max": round(float(rms_db.max()), 2),
        "energy_mae": round(mae, 3),
        "low_band_ratio_S4": round(low_ratio, 3),
        "low_band_ratio_all": round(low_all, 3),
        "high_8k_ratio": round(high_ratio, 4),
        "typewriter_below_music_db": round(float(typewriter_below_db), 1),
        "onsets": len(onsets),
        "onset_times": onsets,
        "chroma_corr_first_last": round(chroma_corr, 3),
        "drop_rms_db": round(float(drop_db), 2),
        "peak_t": tp,
        "energy_meas": [[round(float(a), 2), round(float(b), 3)] for a, b in zip(t_meas, E_meas)],
        "energy_target": [[round(float(a), 2), round(float(b), 3)] for a, b in zip(t_meas, E_target)],
    }
    with open(os.path.join(outdir, "metrics.json"), "w", encoding="utf-8") as f:
        json.dump(metrics, f, ensure_ascii=False, indent=2)
    print(json.dumps({k: metrics[k] for k in (
        "duration_s", "energy_mae", "low_band_ratio_S4", "high_8k_ratio",
        "typewriter_below_music_db", "onsets", "chroma_corr_first_last", "drop_rms_db")},
        ensure_ascii=False, indent=2))
    print("mix ->", os.path.join(outdir, "mix.wav"))


if __name__ == "__main__":
    main()
