# -*- coding: utf-8 -*-
"""
fetch_pd_images.py — 用本机 Edge（headless, --disable-web-security）抓公版历史图像

原因：本机网络在 pwsh/python 直连被限制/超时，但 Edge 走系统代理可用；
用 CDP 打开 about:blank，在页面里 new Image + canvas.toDataURL 取回原图。

用法:
    python runtime/fetch_pd_images.py            # 抓默认候选列表
    python runtime/fetch_pd_images.py --list     # 只打印候选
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

import websocket

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(HERE)
OUT = os.path.join(STUDIO, "proof", "assets", "archive")
CFG = json.load(open(os.path.join(STUDIO, "studio.config.json"), encoding="utf-8-sig"))
EDGE = CFG["paths"]["edge"]

CANDIDATES = [
    ("kovalevskaya", ["Sofya Kovalevskaya.jpg", "Sofia Kovalevskaya.jpg",
                      "Sofja Wassiljewna Kowalewskaja 1.jpg", "Kovalevskaya.jpg"]),
    ("weierstrass", ["Karl Weierstrass.jpg", "Karl Weierstraß.jpg",
                     "Karl Weierstrass (1886).jpg", "Karlweierstrass.jpg"]),
    ("cauchy", ["Augustin Louis Cauchy.jpg", "Augustin-Louis Cauchy.jpg",
                "Augustin Louis Cauchy.png", "Cauchy.jpg"]),
    ("mittag_leffler", ["Gösta Mittag-Leffler.jpg", "Gosta Mittag-Leffler.jpg"]),
    ("goettingen", ["Göttingen Universität 1900.jpg", "Goettingen 1900.jpg"]),
]
BASE = "https://commons.wikimedia.org/wiki/Special:FilePath/"


def wait_json(url, tries=200):
    for _ in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=1) as r:
                return json.load(r)
        except Exception:
            time.sleep(0.25)
    return None


class CDP:
    def __init__(self, ws):
        self.ws = websocket.create_connection(ws, timeout=180, max_size=256 * 1024 * 1024)
        self.id = 0

    def send(self, method, params=None):
        self.id += 1
        self.ws.send(json.dumps({"id": self.id, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv())
            if msg.get("id") == self.id:
                if "error" in msg:
                    raise RuntimeError(method + ": " + json.dumps(msg["error"]))
                return msg.get("result", {})

    def close(self):
        try:
            self.ws.close()
        except Exception:
            pass


EXPR = """
(async () => {
  const src = %s;
  const img = new Image();
  img.crossOrigin = 'anonymous';
  const p = new Promise((res, rej) => { img.onload = () => res(true); img.onerror = () => rej('load-fail'); });
  img.src = src;
  try { await p; } catch(e) { return JSON.stringify({ok:false, err:String(e)}); }
  const c = document.createElement('canvas');
  c.width = img.naturalWidth; c.height = img.naturalHeight;
  const g = c.getContext('2d'); g.drawImage(img, 0, 0);
  let data;
  try { data = c.toDataURL('image/png'); }
  catch(e) { return JSON.stringify({ok:false, err:'tainted'}); }
  return JSON.stringify({ok:true, w:img.naturalWidth, h:img.naturalHeight, data:data});
})()
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        for name, files in CANDIDATES:
            print(name, files)
        return
    os.makedirs(OUT, exist_ok=True)
    prof = tempfile.mkdtemp(prefix="pd_img_")
    port = 9611
    proc = subprocess.Popen(
        [EDGE, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
         "--no-first-run", "--disable-extensions", "--disable-background-networking",
         "--disable-web-security", "--allow-running-insecure-content",
         "--remote-debugging-port=%d" % port, "--remote-allow-origins=*",
         "--user-data-dir=%s" % prof, "--window-size=800,600", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    saved = {}
    try:
        if not wait_json("http://127.0.0.1:%d/json/version" % port):
            sys.exit("Edge 没起来")
        targets = wait_json("http://127.0.0.1:%d/json/list" % port)
        page = next(t for t in targets if t.get("type") == "page")
        cdp = CDP(page["webSocketDebuggerUrl"])
        cdp.send("Page.enable"); cdp.send("Runtime.enable")
        for name, files in CANDIDATES:
            got = False
            for fn in files:
                url = BASE + fn.replace(" ", "%20")
                expr = EXPR % json.dumps(url)
                try:
                    r = cdp.send("Runtime.evaluate", {"expression": expr,
                                                      "awaitPromise": True,
                                                      "returnByValue": True})
                    val = r.get("result", {}).get("value")
                    if not val:
                        continue
                    j = json.loads(val)
                    if not j.get("ok"):
                        print("SKIP", name, fn, j.get("err"))
                        continue
                    data = j["data"].split(",", 1)[1]
                    raw = base64.b64decode(data)
                    dst = os.path.join(OUT, name + ".png")
                    with open(dst, "wb") as f:
                        f.write(raw)
                    print("OK  ", name, "<-", fn, j["w"], "x", j["h"], len(raw), "bytes")
                    saved[name] = {"file": dst, "src": fn, "w": j["w"], "h": j["h"]}
                    got = True
                    break
                except Exception as e:
                    print("ERR ", name, fn, str(e)[:100])
            if not got:
                print("MISS", name)
        cdp.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        shutil.rmtree(prof, ignore_errors=True)
    with open(os.path.join(OUT, "sources.json"), "w", encoding="utf-8") as f:
        json.dump({"base": BASE, "saved": saved}, f, ensure_ascii=False, indent=2)
    print("saved ->", OUT)


if __name__ == "__main__":
    main()
