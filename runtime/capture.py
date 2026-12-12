# -*- coding: utf-8 -*-
"""
capture.py — Edge CDP 逐帧捕获（studio v0.1）

用法:
    python runtime/capture.py --html runtime/render/index.html \
        --episode demo/camera-test/episode.json \
        --frames demo/out/camera-test/frames --duration 6 --fps 30 \
        --start-index 0 --end-index 180 --port 9600

约定:
- 页面暴露 window.loadEpisode(ep) / window.renderAt(t) / window.__film.seek(t)
- 帧写入 frames/{index:05d}.jpg；已存在的帧默认跳过（断点续渲）
- 多进程并行：不同进程传不同 --start-index/--end-index/--port
- 路径与尺寸从 studio.config.json 读（可用 --config 指定）
"""
import argparse
import base64
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websocket  # websocket-client

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(HERE)


def load_config(path=None):
    p = path or os.path.join(STUDIO, "studio.config.json")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def wait_json(url, tries=200):
    for _ in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                return json.load(r)
        except Exception:
            time.sleep(0.25)
    return None


class CDP:
    def __init__(self, ws_url):
        self.ws = websocket.create_connection(ws_url, timeout=180,
                                              max_size=256 * 1024 * 1024)
        self.id = 0

    def send(self, method, params=None):
        self.id += 1
        self.ws.send(json.dumps({"id": self.id, "method": method,
                                 "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.id:
                if "error" in msg:
                    raise RuntimeError("%s: %s" % (method, msg["error"]))
                return msg.get("result", {})

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--html", required=True)
    ap.add_argument("--episode", default=None, help="episode JSON；不给则用页面内默认")
    ap.add_argument("--frames", required=True)
    ap.add_argument("--fps", type=int, default=None)
    ap.add_argument("--duration", type=float, default=None)
    ap.add_argument("--width", type=int, default=None)
    ap.add_argument("--height", type=int, default=None)
    ap.add_argument("--start-index", type=int, default=0)
    ap.add_argument("--end-index", type=int, default=-1)
    ap.add_argument("--port", type=int, default=9600)
    ap.add_argument("--quality", type=int, default=None)
    ap.add_argument("--config", default=None)
    ap.add_argument("--query", default="", help="附加到 URL 的查询串，如 v=A")
    a = ap.parse_args()

    cfg = load_config(a.config)
    EDGE = cfg["paths"]["edge"]
    W = a.width or cfg["render"]["width"]
    H = a.height or cfg["render"]["height"]
    FPS = a.fps or cfg["render"]["fps"]
    quality = a.quality or cfg["render"]["jpeg_quality"]
    edge_args = list(cfg["render"].get("edge_args", []))

    html = os.path.abspath(a.html)
    url = Path(html).as_uri() + "?export=1" + (("&" + a.query) if a.query else "")
    fdir = os.path.abspath(a.frames)
    os.makedirs(fdir, exist_ok=True)

    ep = None
    if a.episode:
        with open(os.path.abspath(a.episode), encoding="utf-8") as f:
            ep = json.load(f)
        if a.duration is None:
            a.duration = float(ep.get("duration", 6.0))
        if a.fps is None:
            FPS = int(ep.get("canvas", {}).get("fps", FPS))
    duration = float(a.duration if a.duration is not None else 6.0)
    total = int(round(duration * FPS))
    end = a.end_index if a.end_index >= 0 else total
    end = min(end, total)

    prof = tempfile.mkdtemp(prefix="studio_edge_")
    proc = subprocess.Popen(
        [EDGE] + edge_args + [
            "--remote-debugging-port=%d" % a.port,
            "--remote-allow-origins=*",
            "--user-data-dir=%s" % prof,
            "--window-size=%d,%d" % (W, H),
            "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        if not wait_json("http://127.0.0.1:%d/json/version" % a.port):
            sys.exit("浏览器没起来（端口 %d）" % a.port)
        targets = wait_json("http://127.0.0.1:%d/json/list" % a.port)
        page = next((t for t in (targets or []) if t.get("type") == "page"), None)
        if page is None:
            sys.exit("没有页面目标")
        cdp = CDP(page["webSocketDebuggerUrl"])
        cdp.send("Page.enable")
        cdp.send("Runtime.enable")
        cdp.send("Emulation.setDeviceMetricsOverride",
                 {"width": W, "height": H, "deviceScaleFactor": 1, "mobile": False})
        cdp.send("Page.navigate", {"url": url})
        time.sleep(1.0)
        # 等待渲染页启动
        for _ in range(150):
            r = cdp.send("Runtime.evaluate",
                         {"expression": "!!(window.__film && window.__ready)",
                          "returnByValue": True})
            if r.get("result", {}).get("value"):
                break
            time.sleep(0.1)
        else:
            sys.exit("页面未就绪（window.__film 不存在）")

        if ep is not None:
            payload = json.dumps(json.dumps(ep, ensure_ascii=False), ensure_ascii=False)
            cdp.send("Runtime.evaluate",
                     {"expression": "window.loadEpisode(JSON.parse(%s))" % payload,
                      "returnByValue": True})
            time.sleep(0.15)

        errs = cdp.send("Runtime.evaluate",
                        {"expression": "JSON.stringify(window.__getErrors ? window.__getErrors() : [])",
                         "returnByValue": True}).get("result", {}).get("value")
        if errs and errs not in ("[]", "null"):
            print("PAGE ERRORS:", errs, file=sys.stderr)

        t0 = time.time()
        done = 0
        for i in range(a.start_index, end):
            p = os.path.join(fdir, "%05d.jpg" % i)
            if os.path.exists(p) and os.path.getsize(p) > 1024:
                continue
            cdp.send("Runtime.evaluate", {
                "expression": "new Promise(r => { window.renderAt(%f); "
                              "requestAnimationFrame(() => requestAnimationFrame(() => r(1))); })"
                              % (i / FPS),
                "awaitPromise": True, "returnByValue": True})
            shot = cdp.send("Page.captureScreenshot",
                            {"format": "jpeg", "quality": quality})
            with open(p, "wb") as f:
                f.write(base64.b64decode(shot["data"]))
            done += 1
            if done % 60 == 0:
                dt = time.time() - t0
                print("  [%d-%d] %d/%d  %d ms/帧"
                      % (a.start_index, end, done, end - a.start_index,
                         dt / done * 1000), flush=True)
        dt = time.time() - t0
        print("完成 %d 帧，用时 %.0fs（%.0f ms/帧）"
              % (done, dt, dt / max(1, done) * 1000), flush=True)
        cdp.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        shutil.rmtree(prof, ignore_errors=True)


if __name__ == "__main__":
    main()
