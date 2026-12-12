# -*- coding: utf-8 -*-
"""
studio.py — studio 命令行（v0.1）

所有子命令默认输出 JSON（便于 Agent 解析），失败时 stderr + 非零退出码。

用法:
    python runtime/studio.py config
    python runtime/studio.py plan   demo/camera-test/episode.json
    python runtime/studio.py preview demo/camera-test/episode.json --t 3.2
    python runtime/studio.py render demo/camera-test/episode.json [--workers 2] [--range 0 90]
    python runtime/studio.py qc     demo/camera-test/episode.json
    python runtime/studio.py mux    demo/camera-test/episode.json
    python runtime/studio.py status demo/camera-test/episode.json

约定:
- episode 路径相对 studio 根；--root 可覆盖。
- render 调用 runtime/capture.py（Edge CDP）；qc 调用 runtime/measure.py。
"""
import argparse
import glob
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(HERE)


def die(msg, code=1):
    print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
    sys.exit(code)


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def load_config(root):
    return load_json(os.path.join(root, "studio.config.json"))


def resolve(root, p):
    return p if os.path.isabs(p) else os.path.join(root, p)


def load_episode(root, episode_path):
    p = resolve(root, episode_path)
    if not os.path.exists(p):
        die("episode 不存在: " + p)
    ep = load_json(p)
    ep["_path"] = p
    ep["_root"] = root
    return ep


def out_dir(ep):
    root = ep["_root"]
    d = resolve(root, ep.get("out", {}).get("dir", "out"))
    return d


def frames_dir(ep):
    return os.path.join(out_dir(ep), ep.get("out", {}).get("frames", "frames"))


def validate(ep):
    errs = []
    if "id" not in ep:
        errs.append("缺 id")
    cv = ep.get("canvas", {})
    for k in ("w", "h", "fps"):
        if k not in cv:
            errs.append("canvas 缺 " + k)
    shots = ep.get("shots", [])
    if not shots:
        errs.append("没有 shots")
    prev_t1 = None
    for s in shots:
        for k in ("id", "t0", "t1", "camera"):
            if k not in s:
                errs.append("shot 缺 %s: %s" % (k, s.get("id")))
        if s.get("t1", 0) <= s.get("t0", 0):
            errs.append("shot 时长非法: " + str(s.get("id")))
        if prev_t1 is not None and abs(s.get("t0", 0) - prev_t1) > 1e-6:
            errs.append("shot 时间不连续: %s (t0=%s, 上一镜 t1=%s)"
                        % (s.get("id"), s.get("t0"), prev_t1))
        prev_t1 = s.get("t1")
    dur = float(ep.get("duration", 0))
    if shots and abs(prev_t1 - dur) > 1e-6:
        errs.append("duration 与最后一镜 t1 不一致: %s vs %s" % (dur, prev_t1))
    return errs


def cmd_config(root, a):
    cfg = load_config(root)
    checks = {}
    for k in ("python", "ffmpeg", "edge"):
        p = cfg["paths"].get(k)
        checks[k] = {"path": p, "exists": bool(p and os.path.exists(p))}
    ok = all(v["exists"] for v in checks.values())
    print(json.dumps({"ok": ok, "root": root, "machine": cfg.get("machine"),
                      "render": cfg.get("render"), "paths": checks},
                     ensure_ascii=False, indent=2))
    sys.exit(0 if ok else 2)


def cmd_plan(root, a):
    ep = load_episode(root, a.episode)
    errs = validate(ep)
    cfg = load_config(root)
    cv = ep.get("canvas", {})
    fps = int(cv.get("fps", 30))
    dur = float(ep.get("duration", 0))
    frames = int(round(dur * fps))
    est = frames * cfg["render"].get("ms_per_frame_est", 450) / 1000.0
    plan = {
        "ok": not errs,
        "errors": errs,
        "episode": ep.get("id"),
        "title": ep.get("title"),
        "format": ep.get("format"),
        "canvas": cv,
        "duration_s": dur,
        "frames": frames,
        "shots": [{"id": s.get("id"), "name": s.get("name"), "t": [s.get("t0"), s.get("t1")],
                   "move": s.get("camera", {}).get("move")} for s in ep.get("shots", [])],
        "render_est_s": round(est),
        "render_est_s_workers": {str(w): round(est / w) for w in (1, 2, 3)},
        "out_dir": out_dir(ep),
        "frames_dir": frames_dir(ep),
        "gates": ["plan: 校验通过", "render: 帧完整", "qc: 指标在格式区间", "mux: 可解码"],
    }
    print(json.dumps(plan, ensure_ascii=False, indent=2))
    sys.exit(0 if plan["ok"] else 1)


def _capture(root, ep, cfg, start, end, port, frames=None):
    py = cfg["paths"]["python"] or sys.executable
    script = os.path.join(root, "runtime", "capture.py")
    html = os.path.join(root, ep.get("renderer", "runtime/render/index.html"))
    fdir = frames or frames_dir(ep)
    cmd = [py, script, "--config", os.path.join(root, "studio.config.json"),
           "--html", html, "--episode", ep["_path"], "--frames", fdir,
           "--duration", str(float(ep.get("duration", 0))),
           "--fps", str(int(ep.get("canvas", {}).get("fps", 30))),
           "--start-index", str(start), "--end-index", str(end),
           "--port", str(port)]
    return subprocess.run(cmd)


def cmd_render(root, a):
    ep = load_episode(root, a.episode)
    errs = validate(ep)
    if errs:
        die("plan 未通过: " + "; ".join(errs), 2)
    cfg = load_config(root)
    fps = int(ep["canvas"]["fps"])
    total = int(round(float(ep["duration"]) * fps))
    os.makedirs(frames_dir(ep), exist_ok=True)
    if a.range:
        start, end = a.range
    else:
        start, end = 0, total
    start, end = max(0, start), min(total, end)
    workers = max(1, a.workers)
    ports = cfg["render"].get("ports", [9600])
    t0 = time.time()
    if workers == 1:
        r = _capture(root, ep, cfg, start, end, ports[0])
        code = r.returncode
    else:
        n = end - start
        procs = []
        for k in range(workers):
            s = start + int(round(n * k / workers))
            e = start + int(round(n * (k + 1) / workers))
            port = ports[k % len(ports)]
            procs.append(_capture(root, ep, cfg, s, e, port))
        code = max(p.returncode for p in procs)
    have = len(glob.glob(os.path.join(frames_dir(ep), "*.jpg")))
    print(json.dumps({"ok": code == 0 and have >= (end - start),
                      "exit": code, "frames_have": have,
                      "range": [start, end], "workers": workers,
                      "elapsed_s": round(time.time() - t0, 1)}, ensure_ascii=False, indent=2))
    sys.exit(0 if code == 0 else 1)


def cmd_preview(root, a):
    ep = load_episode(root, a.episode)
    cfg = load_config(root)
    fps = int(ep["canvas"]["fps"])
    idx = int(round(a.t * fps))
    tmp = os.path.join(out_dir(ep), "preview_frames")
    os.makedirs(tmp, exist_ok=True)
    for p in glob.glob(os.path.join(tmp, "*.jpg")):
        os.remove(p)
    r = _capture(root, ep, cfg, idx, idx + 1, cfg["render"].get("ports", [9600])[0], frames=tmp)
    src = os.path.join(tmp, "%05d.jpg" % idx)
    dst = os.path.join(out_dir(ep), "preview_%05d.jpg" % idx)
    if os.path.exists(src):
        shutil.copyfile(src, dst)
    print(json.dumps({"ok": os.path.exists(dst), "t": a.t, "frame": idx, "out": dst,
                      "exit": r.returncode}, ensure_ascii=False, indent=2))
    sys.exit(0 if os.path.exists(dst) else 1)


def cmd_qc(root, a):
    ep = load_episode(root, a.episode)
    cfg = load_config(root)
    py = cfg["paths"]["python"] or sys.executable
    qc_path = os.path.join(out_dir(ep), ep.get("out", {}).get("qc", "qc.json"))
    sheet = os.path.join(out_dir(ep), "contact-sheet.jpg")
    cmd = [py, os.path.join(root, "runtime", "measure.py"),
           "--frames", frames_dir(ep), "--episode", ep["_path"],
           "--out", qc_path, "--sheet", sheet]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        die("measure 失败: " + (r.stderr or r.stdout), 1)
    qc = load_json(qc_path)
    print(json.dumps({"ok": True, "qc_path": qc_path, "sheet": sheet,
                      "summary": {k: qc.get(k) for k in
                                  ("frames", "duration_s", "frame_diff_mean", "moving_ratio",
                                   "luma_mean", "global_shift_px_mean", "cuts_detected",
                                   "longest_still_s")},
                      "per_shot": qc.get("per_shot")}, ensure_ascii=False, indent=2))
    sys.exit(0)


def cmd_mux(root, a):
    ep = load_episode(root, a.episode)
    cfg = load_config(root)
    ff = cfg["paths"]["ffmpeg"]
    fdir = frames_dir(ep)
    files = sorted(glob.glob(os.path.join(fdir, "*.jpg")))
    if not files:
        die("没有帧，先 render")
    fps = int(ep["canvas"]["fps"])
    mp4 = os.path.join(out_dir(ep), ep.get("out", {}).get("mp4", ep.get("id", "out") + ".mp4"))
    enc = cfg.get("encode", {})
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error",
           "-framerate", str(fps), "-i", os.path.join(fdir, "%05d.jpg")]
    audio = ep.get("audio", {}).get("src")
    if audio:
        cmd += ["-i", resolve(root, audio)]
    cmd += ["-c:v", "libx264", "-preset", str(enc.get("preset", "medium")),
            "-crf", str(enc.get("crf", 20)), "-pix_fmt", str(enc.get("pix_fmt", "yuv420p"))]
    if audio:
        cmd += ["-c:a", "aac", "-b:a", str(enc.get("audio_bitrate", "192k")), "-shortest"]
    cmd += ["-movflags", "+faststart", mp4]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0 and os.path.exists(mp4)
    print(json.dumps({"ok": ok, "mp4": mp4 if ok else None,
                      "size_mb": round(os.path.getsize(mp4) / 1048576, 2) if ok else None,
                      "stderr": (r.stderr or "")[-800:]}, ensure_ascii=False, indent=2))
    sys.exit(0 if ok else 1)


def cmd_status(root, a):
    ep = load_episode(root, a.episode)
    od = out_dir(ep)
    fdir = frames_dir(ep)
    frames = len(glob.glob(os.path.join(fdir, "*.jpg"))) if os.path.isdir(fdir) else 0
    qc_path = os.path.join(od, ep.get("out", {}).get("qc", "qc.json"))
    mp4 = os.path.join(od, ep.get("out", {}).get("mp4", ""))
    print(json.dumps({
        "ok": True, "episode": ep.get("id"), "out_dir": od,
        "frames": frames,
        "frames_expected": int(round(float(ep.get("duration", 0)) * int(ep["canvas"]["fps"]))),
        "qc": os.path.exists(qc_path),
        "mp4": os.path.exists(mp4),
        "mp4_size_mb": round(os.path.getsize(mp4) / 1048576, 2) if os.path.exists(mp4) else None,
        "sheet": os.path.exists(os.path.join(od, "contact-sheet.jpg")),
    }, ensure_ascii=False, indent=2))
    sys.exit(0)


def main():
    ap = argparse.ArgumentParser(prog="studio")
    ap.add_argument("--root", default=STUDIO, help="studio 根目录（默认本文件上级）")
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("config")
    p = sub.add_parser("plan"); p.add_argument("episode")
    p = sub.add_parser("preview"); p.add_argument("episode"); p.add_argument("--t", type=float, required=True)
    p = sub.add_parser("render"); p.add_argument("episode")
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--range", type=int, nargs=2, default=None)
    p = sub.add_parser("qc"); p.add_argument("episode")
    p = sub.add_parser("mux"); p.add_argument("episode")
    p = sub.add_parser("status"); p.add_argument("episode")

    a = ap.parse_args()
    root = os.path.abspath(a.root)
    if a.cmd == "config":
        cmd_config(root, a)
    elif a.cmd == "plan":
        cmd_plan(root, a)
    elif a.cmd == "preview":
        cmd_preview(root, a)
    elif a.cmd == "render":
        cmd_render(root, a)
    elif a.cmd == "qc":
        cmd_qc(root, a)
    elif a.cmd == "mux":
        cmd_mux(root, a)
    elif a.cmd == "status":
        cmd_status(root, a)


if __name__ == "__main__":
    main()

