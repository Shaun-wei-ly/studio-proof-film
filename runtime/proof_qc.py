# -*- coding: utf-8 -*-
"""
proof_qc.py — 渲染后 QC：energy-arc / event-lock / 频带 / R3 / R12 / R13

用法:
    python runtime/proof_qc.py --compiled proof/out/compiled.json \
        --metrics proof/out/audio/metrics.json --frames proof/out/frames \
        --out proof/out/qc-proof.json
"""
import argparse
import json
import os

import cv2
import numpy as np

SR = 44100


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def flow_typing_check(frames_dir, compiled, fps=30):
    files = sorted(f for f in os.listdir(frames_dir) if f.endswith(".jpg"))
    if len(files) < 10:
        return {"ok": False, "reason": "帧不足", "flow": None}
    step = max(1, int(round(fps / 4)))  # 4fps
    picks = files[::step]
    prev = None
    times, flows = [], []
    for i, f in enumerate(picks):
        im = cv2.imread(os.path.join(frames_dir, f), cv2.IMREAD_GRAYSCALE)
        if im is None:
            continue
        im = cv2.resize(im, (480, 270))
        if prev is not None:
            fl = cv2.calcOpticalFlowFarneback(prev, im, None, 0.5, 3, 15, 3, 5, 1.2, 0)
            flows.append(float(np.mean(np.hypot(fl[..., 0], fl[..., 1]))))
            times.append(i * step / fps)
        prev = im
    # 打字窗口
    windows = []
    for u in compiled["units"]:
        for ln in u["lines"]:
            # 只统计"逐字敲出"阶段（不含 hold）
            windows.append((ln["t0"], ln["t0"] + ln["char_count"] * ln["char_step_s"]))
    sel = [f for (t, f) in zip(times, flows) if any(a <= t <= b for a, b in windows)]
    mean_flow = float(np.mean(sel)) if sel else None
    return {"ok": mean_flow is not None and mean_flow <= 0.15,
            "flow_mean_typing": round(mean_flow, 3) if mean_flow is not None else None,
            "threshold": 0.15, "samples": len(sel)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--compiled", required=True)
    ap.add_argument("--metrics", required=True)
    ap.add_argument("--frames", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--mix", default=None)
    a = ap.parse_args()

    comp = load(a.compiled)
    met = load(a.metrics)
    dur = float(comp["duration_s"])
    checks = []

    def add(rule, ok, detail, level="error"):
        checks.append({"rule": rule, "ok": bool(ok), "detail": detail, "level": level})

    # 1) energy-arc：形状相关 + 仿射拟合后的 MAE + drop + 峰值位置
    # 能量形状：优先用音乐总线 dB 曲线（更像"可听能量"），否则退回全混音
    curve = met.get("music_curve_db") or []
    if curve:
        xs = np.array([p[0] for p in curve])
        db = np.array([p[1] for p in curve])
    else:
        xs = np.array([p[0] for p in met["energy_meas"]])
        db = np.array([p[1] for p in met["energy_meas"]]) * 30 - 45
    lo, hi = np.percentile(db, 5), np.percentile(db, 95)
    e_meas = np.clip((db - lo) / max(1e-6, hi - lo), 0, 1)
    dur_s = comp["duration_s"]
    anchors = comp["energy_anchors_s"]
    e_tgt = np.interp(xs, [p[0] for p in anchors], [p[1] for p in anchors])
    corr = float(np.corrcoef(e_meas, e_tgt)[0, 1])
    A = np.vstack([e_tgt, np.ones_like(e_tgt)]).T
    coef, *_ = np.linalg.lstsq(A, e_meas, rcond=None)
    fit = A @ coef
    mae_fit = float(np.mean(np.abs(fit - e_meas)))
    add("ENERGY", corr >= 0.80, "corr(E_target, music_bus)=%.3f (>=0.80)" % corr)
    add("ENERGY", mae_fit <= 0.18, "affine-fit MAE=%.3f (<=0.18)" % mae_fit)
    add("ENERGY_DROP", met["drop_rms_db"] <= -12.0,
        "峰前 RMS drop=%.1f dB (<=-12)" % met["drop_rms_db"])
    # 峰值：音乐总线在 peak±1.5s 内是否为全片最大
    pk_t = float(met["peak_t"])
    db_curve = met.get("music_curve_db") or []
    if db_curve:
        xs = np.array([p[0] for p in db_curve]); db = np.array([p[1] for p in db_curve])
        sel = (xs >= pk_t - 1.5) & (xs <= pk_t + 1.5)
        add("ENERGY_PEAK", bool(sel.any() and db[sel].max() >= db.max() - 0.5),
            "peak 附近 %.1f dB，全片最大 %.1f dB" % (db[sel].max() if sel.any() else -99, db.max()))

    # 2) event-lock：shake / hit / thud 与 onset 的对齐
    onsets = np.array(met.get("onset_times", []))
    lock_events = []
    for ev in comp["events"]["shake"]:
        lock_events.append({"kind": "shake:" + ev["level"], "t": ev["t"]})
    for ev in comp["events"]["audio"]:
        if ev.get("event") in ("elec_hit", "thud", "whoosh", "key_change"):
            lock_events.append({"kind": ev["event"], "t": ev["t"]})
    gaps = []
    if len(onsets):
        for ev in lock_events:
            gaps.append(float(np.min(np.abs(onsets - ev["t"]))))
        gaps = np.array(gaps)
        add("EVENT_LOCK", float(np.median(gaps)) <= 0.080,
            "median gap=%.0f ms (<=80)" % (np.median(gaps) * 1000))
        add("EVENT_LOCK_P95", float(np.percentile(gaps, 95)) <= 0.150,
            "p95 gap=%.0f ms (<=150)" % (np.percentile(gaps, 95) * 1000))
    else:
        add("EVENT_LOCK", False, "没有检测到 onset")

    # 2.5) 递增检查：S3 < S4、两个爆点都有 drop
    if db_curve:
        e_curve = np.interp(xs, [p[0] for p in comp["energy_anchors_s"]],
                            [p[1] for p in comp["energy_anchors_s"]])
        secs = {s["id"]: s for s in comp["sections"]}
        def sec_mean(sid):
            a, b = secs[sid]["t0"], secs[sid]["t1"]
            m = (xs >= a) & (xs <= b)
            return float(e_curve[m].mean()) if m.any() else 0.0
        m1, m3, m4 = sec_mean("S1"), sec_mean("S3"), sec_mean("S4")
        add("ESCALATION", m3 > m1 and m4 > m3,
            "E 均值 S1=%.2f < S3=%.2f < S4=%.2f" % (m1, m3, m4))
        drops = []
        for pk in comp["peaks"]:
            tp = pk["t"]
            pre = db[(xs >= tp - 2.5) & (xs <= tp - 1.0)]
            drop = db[(xs >= tp - 0.75) & (xs <= tp - 0.1)]
            if len(pre) and len(drop):
                drops.append(float(np.median(drop) - np.median(pre)))
        add("ENERGY_DROP_ALL", len(drops) == len(comp["peaks"]) and all(d <= -12 for d in drops),
            "每个爆点前 drop: " + ", ".join("%.1f dB" % d for d in drops))

    # 3) 频带
    add("BAND_LOW", met["low_band_ratio_S4"] >= 0.75,
        "S4 低频占比 %.2f (>=0.75)" % met["low_band_ratio_S4"], level="warn")
    add("BAND_HIGH", met["high_8k_ratio"] <= 0.03,
        ">8k 占比 %.4f (<=0.03)" % met["high_8k_ratio"], level="warn")

    # 4) R3：打字机声低于音乐
    add("R3_TYPEWRITER", met["typewriter_below_music_db"] <= -6.0,
        "打字机比音乐低 %.1f dB (<=-6)" % met["typewriter_below_music_db"])

    # 5) R13：首尾 chroma 相关
    add("R13_LOOP", met["chroma_corr_first_last"] >= 0.80,
        "首尾 chroma corr=%.2f (>=0.80)" % met["chroma_corr_first_last"], level="warn")

    # 6) R12：打字期镜头运动幅度（渲染后光流）
    fl = flow_typing_check(a.frames, comp, fps=int(comp["fps"]))
    add("R12_FLOW", fl["ok"], "打字期光流均值=%s px/帧 (<=0.15)" % fl.get("flow_mean_typing"), level="warn")

    # 静态 lint 结果（若有）
    lint_ok = None
    lint_path = os.path.join(os.path.dirname(a.out), "lint.json")
    if os.path.exists(lint_path):
        lint_ok = load(lint_path).get("ok")
        add("LINT", bool(lint_ok), "静态 lint %s" % ("通过" if lint_ok else "未通过"))

    ok = all(c["ok"] for c in checks if c.get("level") == "error")
    report = {"ok": ok, "checks": checks, "summary": {
        "energy_corr": round(corr, 3), "energy_mae_fit": round(mae_fit, 3),
        "event_lock_median_ms": round(float(np.median(gaps)) * 1000) if len(gaps) else None,
        "event_lock_p95_ms": round(float(np.percentile(gaps, 95)) * 1000) if len(gaps) else None,
        "flow_typing": fl.get("flow_mean_typing")}}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
