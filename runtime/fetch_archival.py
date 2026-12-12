# -*- coding: utf-8 -*-
"""
fetch_archival.py — 通过本机 headless Edge（Bing 图片搜索）抓取历史图像素材

背景：pwsh/python 直连被限；Edge 可访问网络（Bing 已测通），Wikimedia 被阻断。
用途：为 PROOF-FILM 第二幕的"数学家肖像 / 历史档案"准备做旧素材。
说明：19 世纪人物肖像本身属公版；扫描件的出版方可能有主张——仅作内部样片与原型使用，
      正式发布前需替换为 Commons/Met 等明确公版来源，并在片尾标注出处。
"""
import base64
import html
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request

import websocket

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(HERE)
OUT = os.path.join(STUDIO, "proof", "assets", "archive")
CFG = json.load(open(os.path.join(STUDIO, "studio.config.json"), encoding="utf-8-sig"))
EDGE = CFG["paths"]["edge"]
PORT = 9614

QUERIES = [
    ("cauchy_manuscript", "Cauchy manuscript equations aux derivees partielles 1842"),
    ("cauchy_memoire", "Cauchy memoire integration equations aux derivees partielles page"),
    ("kovalevskaya_thesis", "Kovalevskaya 1874 dissertation title page Goettingen"),
    ("weierstrass_notes", "Weierstrass lectures manuscript mathematics page"),
    ("pde_textbook_19c", "19th century partial differential equations textbook page"),
    ("cauchy_portrait2", "Augustin Louis Cauchy portrait photograph 19th century")
]


def wait_json(url, tries=240):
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


SEARCH_JS = """
(async()=>{
  const q=%s;
  try{
    const r=await fetch("https://www.bing.com/images/search?q="+encodeURIComponent(q)+"&qft=+filterui:imagesize-medium",{headers:{"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}});
    const txt=await r.text();
    const un=s=>s.replace(/&quot;/g,'"').replace(/&amp;/g,'&');
    const murl=[...txt.matchAll(/murl&quot;:&quot;(.*?)&quot;/g)].map(x=>un(x[1]));
    const turl=[...txt.matchAll(/turl&quot;:&quot;(.*?)&quot;/g)].map(x=>un(x[1])).filter(Boolean);
    return JSON.stringify({ok:true,n:txt.length,murl:murl.slice(0,10),turl:turl.slice(0,10)});
  }catch(e){return JSON.stringify({ok:false,err:String(e)})}
})()
"""

FETCH_IMG_JS = """
(async()=>{
  const url=%s;
  try{
    const r=await fetch(url,{headers:{"User-Agent":"Mozilla/5.0"}});
    if(!r.ok) return JSON.stringify({ok:false,err:"http "+r.status});
    const buf=await r.arrayBuffer();
    const blob=new Blob([buf]);
    const data=await new Promise((res,rej)=>{const fr=new FileReader();fr.onload=()=>res(fr.result);fr.onerror=rej;fr.readAsDataURL(blob);});
    const img=new Image();
    await new Promise((res,rej)=>{img.onload=res;img.onerror=rej;img.src=data;});
    if(img.naturalWidth<240||img.naturalHeight<240) return JSON.stringify({ok:false,err:"too small",w:img.naturalWidth,h:img.naturalHeight});
    return JSON.stringify({ok:true,w:img.naturalWidth,h:img.naturalHeight,data:data,url:url});
  }catch(e){return JSON.stringify({ok:false,err:String(e)})}
})()
"""


def main():
    os.makedirs(OUT, exist_ok=True)
    prof = tempfile.mkdtemp(prefix="arch_")
    proc = subprocess.Popen(
        [EDGE, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
         "--no-first-run", "--disable-extensions", "--disable-background-networking",
         "--disable-web-security", "--remote-debugging-port=%d" % PORT,
         "--remote-allow-origins=*", "--user-data-dir=%s" % prof,
         "--window-size=800,600", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    saved = {}
    try:
        if not wait_json("http://127.0.0.1:%d/json/version" % PORT):
            raise SystemExit("Edge 没起来")
        targets = wait_json("http://127.0.0.1:%d/json/list" % PORT)
        page = next(t for t in targets if t.get("type") == "page")
        cdp = CDP(page["webSocketDebuggerUrl"])
        cdp.send("Page.enable"); cdp.send("Runtime.enable")
        for key, q in QUERIES:
            print("== query:", key, q)
            r = cdp.send("Runtime.evaluate", {"expression": SEARCH_JS % json.dumps(q),
                                              "awaitPromise": True, "returnByValue": True})
            val = r.get("result", {}).get("value") or "{}"
            info = json.loads(val)
            if not info.get("ok"):
                print("  search fail:", info.get("err")); continue
            cand = info.get("murl", []) + info.get("turl", [])
            got = False
            for url in cand:
                if not url:
                    continue
                expr = FETCH_IMG_JS % json.dumps(url)
                try:
                    rr = cdp.send("Runtime.evaluate", {"expression": expr,
                                                       "awaitPromise": True, "returnByValue": True})
                    v = rr.get("result", {}).get("value") or "{}"
                    j = json.loads(v)
                except Exception as e:
                    print("  err:", str(e)[:80]); continue
                if not j.get("ok"):
                    continue
                data = j["data"].split(",", 1)[1]
                raw = base64.b64decode(data)
                ext = ".png" if "png" in j["data"][:30] else ".jpg"
                dst = os.path.join(OUT, key + ext)
                with open(dst, "wb") as f:
                    f.write(raw)
                print("  saved", dst, j["w"], "x", j["h"], len(raw), "bytes")
                saved[key] = {"file": dst, "w": j["w"], "h": j["h"], "source_url": j["url"], "query": q}
                got = True
                break
            if not got:
                print("  miss")
        cdp.close()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except Exception:
            proc.kill()
        shutil.rmtree(prof, ignore_errors=True)
    with open(os.path.join(OUT, "sources.json"), "w", encoding="utf-8") as f:
        json.dump({"note": "原型素材，正式发布前替换为明确公版来源并标注", "saved": saved},
                  f, ensure_ascii=False, indent=2)
    print("done ->", OUT)


if __name__ == "__main__":
    main()
