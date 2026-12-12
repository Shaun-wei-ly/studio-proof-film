# -*- coding: utf-8 -*-
"""
proof_studio.py — PROOF-FILM 产线 CLI（v0.1）

    python runtime/proof_studio.py compile
    python runtime/proof_studio.py lint
    python runtime/proof_studio.py verify
    python runtime/proof_studio.py audio
    python runtime/proof_studio.py preview --t 36
    python runtime/proof_studio.py render --workers 2
    python runtime/proof_studio.py qc
    python runtime/proof_studio.py mux
    python runtime/proof_studio.py run
    python runtime/proof_studio.py status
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
PROOF = os.path.join(STUDIO, "proof")
OUT = os.path.join(PROOF, "out")
SHEET = os.path.join(PROOF, "beat-sheet-v0.2.json")
COMPILED = os.path.join(OUT, "compiled.json")
PY = r"C:\Program Files\Python39\python.exe"


def load(p):
    with open(p, encoding="utf-8-sig") as f:
        return json.load(f)


def cfg():
    return load(os.path.join(STUDIO, "studio.config.json"))


def run(cmd, **kw):
    return subprocess.run(cmd, **kw)


def step_compile():
    r = run([PY, os.path.join(HERE, "beatsheet.py"), "compile", SHEET, "--out", COMPILED],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout.strip() or r.stderr.strip())
    return r.returncode == 0


def step_lint(write=True):
    r = run([PY, os.path.join(HERE, "beatsheet.py"), "lint", SHEET],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        rep = json.loads(r.stdout)
    except Exception:
        rep = {"ok": False, "raw": r.stdout + r.stderr}
    if write:
        os.makedirs(OUT, exist_ok=True)
        with open(os.path.join(OUT, "lint.json"), "w", encoding="utf-8") as f:
            json.dump(rep, f, ensure_ascii=False, indent=2)
    print(json.dumps({"ok": rep.get("ok"), "errors": len(rep.get("errors", []))}, ensure_ascii=False))
    return bool(rep.get("ok"))


def step_verify():
    r = run([PY, os.path.join(STUDIO, "verify", "ck_demo.py")],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout.strip() or r.stderr.strip())
    return r.returncode == 0


def step_audio():
    t0 = time.time()
    r = run([PY, os.path.join(HERE, "audio_build.py")],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout.strip() or r.stderr[-1200:])
    print("audio elapsed %.1fs" % (time.time() - t0))
    return r.returncode == 0


def step_preview(t):
    c = cfg()
    idx = int(round(t * 30))
    tmp = os.path.join(OUT, "preview_frames")
    os.makedirs(tmp, exist_ok=True)
    for p in glob.glob(os.path.join(tmp, "*.jpg")):
        os.remove(p)
    cmd = [PY, os.path.join(HERE, "capture.py"),
           "--html", os.path.join(HERE, "render", "proof.html"),
           "--episode", COMPILED, "--frames", tmp,
           "--duration", "120", "--fps", "30",
           "--start-index", str(idx), "--end-index", str(idx + 1),
           "--port", str(c["render"]["ports"][0]),
           "--width", "1280", "--height", "720"]
    r = run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    src = os.path.join(tmp, "%05d.jpg" % idx)
    dst = os.path.join(OUT, "preview_%05d.jpg" % idx)
    ok = os.path.exists(src)
    if ok:
        shutil.copyfile(src, dst)
    print(json.dumps({"ok": ok, "t": t, "frame": idx, "out": dst if ok else None,
                      "log": (r.stdout or r.stderr)[-400:]}, ensure_ascii=False, indent=2))
    return ok


def step_render(workers=2):
    c = cfg()
    frames = os.path.join(OUT, "frames")
    if os.path.isdir(frames):
        shutil.rmtree(frames, ignore_errors=True)  # 全量重渲；增量渲染后续加 --incremental
    os.makedirs(frames, exist_ok=True)
    ports = c["render"]["ports"]
    n = 3600
    procs = []
    t0 = time.time()
    for k in range(workers):
        s = int(n * k / workers)
        e = int(n * (k + 1) / workers)
        cmd = [PY, os.path.join(HERE, "capture.py"),
               "--html", os.path.join(HERE, "render", "proof.html"),
               "--episode", COMPILED, "--frames", frames,
               "--duration", "120", "--fps", "30",
               "--start-index", str(s), "--end-index", str(e),
               "--port", str(ports[k % len(ports)]),
               "--width", "1280", "--height", "720"]
        procs.append(subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                      text=True, encoding="utf-8", errors="replace"))
    logs = []
    for p in procs:
        out, _ = p.communicate()
        logs.append((out or "")[-500:])
    have = len(glob.glob(os.path.join(frames, "*.jpg")))
    ok = all(p.returncode == 0 for p in procs) and have >= n
    print(json.dumps({"ok": ok, "frames": have, "elapsed_s": round(time.time() - t0, 1),
                      "workers": workers, "logs": logs}, ensure_ascii=False, indent=2))
    return ok


def step_qc():
    r = run([PY, os.path.join(HERE, "proof_qc.py"),
             "--compiled", COMPILED,
             "--metrics", os.path.join(OUT, "audio", "metrics.json"),
             "--frames", os.path.join(OUT, "frames"),
             "--out", os.path.join(OUT, "qc-proof.json")],
            capture_output=True, text=True, encoding="utf-8", errors="replace")
    print(r.stdout.strip() or r.stderr[-1200:])
    return r.returncode == 0


def step_mux():
    c = cfg()
    ff = c["paths"]["ffmpeg"]
    frames = os.path.join(OUT, "frames")
    audio = os.path.join(OUT, "audio", "mix.wav")
    mp4 = os.path.join(OUT, "proof-film-120s.mp4")
    if not os.path.exists(audio):
        audio = None
    cmd = [ff, "-y", "-hide_banner", "-loglevel", "error",
           "-framerate", "30", "-i", os.path.join(frames, "%05d.jpg")]
    if audio:
        cmd += ["-i", audio, "-c:a", "aac", "-b:a", "192k", "-shortest"]
    cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", mp4]
    r = run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    ok = r.returncode == 0 and os.path.exists(mp4)
    print(json.dumps({"ok": ok, "mp4": mp4 if ok else None,
                      "size_mb": round(os.path.getsize(mp4) / 1048576, 2) if ok else None,
                      "stderr": (r.stderr or "")[-500:]}, ensure_ascii=False, indent=2))
    return ok


def step_status():
    frames = len(glob.glob(os.path.join(OUT, "frames", "*.jpg")))
    items = {
        "sheet": os.path.exists(SHEET), "compiled": os.path.exists(COMPILED),
        "lint": os.path.exists(os.path.join(OUT, "lint.json")),
        "math_check": os.path.exists(os.path.join(OUT, "math-check.json")),
        "mix": os.path.exists(os.path.join(OUT, "audio", "mix.wav")),
        "frames": frames, "qc": os.path.exists(os.path.join(OUT, "qc-proof.json")),
        "mp4": os.path.exists(os.path.join(OUT, "proof-film-120s.mp4")),
    }
    print(json.dumps(items, ensure_ascii=False, indent=2))
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["compile", "lint", "verify", "audio", "preview",
                                    "render", "qc", "mux", "run", "status"])
    ap.add_argument("--t", type=float, default=30.0)
    ap.add_argument("--workers", type=int, default=2)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    if a.cmd == "compile":
        sys.exit(0 if step_compile() else 1)
    if a.cmd == "lint":
        sys.exit(0 if step_lint() else 1)
    if a.cmd == "verify":
        sys.exit(0 if step_verify() else 1)
    if a.cmd == "audio":
        sys.exit(0 if (step_compile() and step_audio()) else 1)
    if a.cmd == "preview":
        sys.exit(0 if (step_compile() and step_preview(a.t)) else 1)
    if a.cmd == "render":
        ok = step_compile() and step_render(a.workers)
        sys.exit(0 if ok else 1)
    if a.cmd == "qc":
        sys.exit(0 if (step_compile() and step_qc()) else 1)
    if a.cmd == "mux":
        sys.exit(0 if step_mux() else 1)
    if a.cmd == "status":
        step_status(); sys.exit(0)
    if a.cmd == "run":
        ok = step_compile() and step_lint() and step_verify() and step_audio()
        if not ok:
            print(json.dumps({"ok": False, "stage": "compile/lint/verify/audio"}))
            sys.exit(1)
        ok = step_render(a.workers) and step_qc()
        if not ok:
            print(json.dumps({"ok": False, "stage": "render/qc"}))
            sys.exit(1)
        ok = step_mux()
        step_status()
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
