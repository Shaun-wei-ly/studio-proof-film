# -*- coding: utf-8 -*-
"""
beatsheet.py — PROOF-FILM 宪法编译器 + 静态 lint

用法:
    python runtime/beatsheet.py compile proof/beat-sheet-60s.json --out proof/out/compiled.json
    python runtime/beatsheet.py lint    proof/beat-sheet-60s.json

编译：bar:beat -> 秒（120 BPM 单网格）；字幕行 -> 字符级时间；事件/爆点/能量锚点 -> 绝对秒。
lint：R1/R2/R2b/R5/R6/R7/R10/R11/R14/R15/R16 + 结构检查（静态可判定部分）。
"""
import argparse
import json
import os
import re
import sys

BAR_S = 2.0
BEAT_S = 0.5
STEP = {"1/4": 1.0, "1/8": 0.5, "1/12": 1.0/3.0, "1/16": 0.25, "1/32": 0.125}  # 以拍为单位
STEP_S = {k: v * BEAT_S for k, v in STEP.items()}
TOTAL_CAPS = {"S1": 8, "S2": 4, "S3": 3}


def die(msg):
    print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
    sys.exit(1)


def load(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def parse_at(s):
    m = re.match(r"^bar\s+(\d+):(\d+(?:\.\d+)?)$", str(s).strip())
    if not m:
        raise ValueError("时间码格式应为 'bar N:M'，得到: %r" % s)
    bar, beat = int(m.group(1)), float(m.group(2))
    return (bar - 1) * BAR_S + (beat - 1) * BEAT_S


def compile_bs(bs):
    dur = float(bs["meta"]["duration_s"])
    fps = int(bs["meta"]["fps"])
    anchors = sorted([(float(p[0]), float(p[1])) for p in bs["energy"]["anchors"]])
    xs = [p[0] for p in anchors]
    ys = [p[1] for p in anchors]

    def E(t):
        p = t / dur * 100.0
        if p <= xs[0]:
            return ys[0]
        if p >= xs[-1]:
            return ys[-1]
        for i in range(len(xs) - 1):
            if xs[i] <= p <= xs[i + 1]:
                k = (p - xs[i]) / max(1e-9, xs[i + 1] - xs[i])
                return ys[i] + (ys[i + 1] - ys[i]) * k
        return ys[-1]

    sections = []
    for s in bs["sections"]:
        sections.append({"id": s["id"], "name": s.get("name", ""),
                         "t0": round(float(s["t"][0]) / 100.0 * dur, 3),
                         "t1": round(float(s["t"][1]) / 100.0 * dur, 3),
                         "b_role": s.get("b_role", "")})

    units = []
    problems = []
    for u in bs["units"]:
        try:
            t0 = parse_at(u["at"])
        except ValueError as e:
            problems.append({"rule": "STRUCT", "level": "error", "msg": str(e), "unit": u.get("id")})
            t0 = 0.0
        lines = []
        t = t0
        for ln in u.get("subtitle", []):
            step = STEP_S[ln["char_grid"]]
            text = ln["text"]
            n = len(text)
            hold = float(ln.get("hold_beats", 4)) * BEAT_S
            char_times = [round(t + i * step, 3) for i in range(n)]
            end = t + n * step + hold
            lines.append({"text": text, "style": ln.get("style", "answer"),
                          "grid": ln["char_grid"], "char_step_s": step,
                          "char_count": n, "hold_s": hold,
                          "t0": round(t, 3), "t1": round(end, 3),
                          "char_times": char_times, "cjk": bool(ln.get("cjk", True))})
            t = end
        unit = {
            "id": u["id"], "type": u["type"], "t0": round(t0, 3), "t1": round(t, 3),
            "cut": bool(u.get("cut", False)), "lines": lines,
            "geometry": u.get("geometry", {"op": "none"}),
            "camera": u.get("camera", []), "audio": u.get("audio", []),
            "shake": u.get("shake"), "value_pop": u.get("value_pop"),
            "lock": u.get("lock"), "math_check": u.get("math_check"),
            "notes": u.get("notes", "")
        }
        # 事件绝对时间
        for c in unit["camera"]:
            c["t"] = round(parse_at(c["at"]), 3)
        for a in unit["audio"]:
            a["t"] = round(parse_at(a["at"]), 3)
        units.append(unit)

    displays = []
    for dp in bs.get("displays", []):
        t0 = parse_at(dp["at"])
        ddur = float(dp.get("dur_s", 4.0))
        displays.append({"text": dp["text"], "style": dp.get("style", "statement"),
                         "t0": round(t0, 3), "t1": round(t0 + ddur, 3),
                         "in_s": float(dp.get("in_s", 0.5)), "out_s": float(dp.get("out_s", 0.5))})

    peaks = []
    for pk in bs["energy"]["peaks"]:
        tp = float(pk["at_pct"]) / 100.0 * dur
        peaks.append({"id": pk["id"], "t": round(tp, 3),
                      "pre_drop_s": float(pk["pre_drop_s"]),
                      "drop": [round(tp - float(pk["pre_drop_s"]), 3), round(tp - 0.05, 3)],
                      "shake_level": pk.get("shake_level", "S3")})

    events = {"camera": [], "audio": [], "shake": [], "value_pop": []}
    for u in units:
        for c in u["camera"]:
            events["camera"].append({"unit": u["id"], **c})
        for a in u["audio"]:
            events["audio"].append({"unit": u["id"], **a})
        if u["shake"]:
            st = None
            for e in events["camera"]:
                if e["unit"] == u["id"] and e["move"] == "push_in":
                    st = e["t"]
            if st is None:
                st = u["t0"]
            events["shake"].append({"unit": u["id"], "t": st, "level": u["shake"]["level"]})
        if u["value_pop"]:
            vp = dict(u["value_pop"])
            vp["t"] = round(parse_at(vp["at"]), 3) if vp.get("at") else u["t0"]
            vp["unit"] = u["id"]
            events["value_pop"].append(vp)

    compiled = {
        "meta": bs["meta"], "fps": fps, "duration_s": dur,
        "tempo": bs["tempo"],
        "energy_anchors_s": [[round(x / 100.0 * dur, 3), y] for x, y in anchors],
        "sections": sections, "units": units, "displays": displays, "peaks": peaks,
        "events": events, "stems": bs.get("stems", []),
        "qc_overrides": bs.get("qc_overrides", {}),
        "problems": problems,
        "debug": {"E_at": [[round(t, 1), round(E(t), 3)] for t in range(0, int(dur) + 1, 2)]}
    }
    return compiled


def lint(bs, compiled):
    res = []

    def add(rule, level, msg, unit=None):
        res.append({"rule": rule, "level": level, "msg": msg, "unit": unit})

    units = compiled["units"]
    dur = compiled["duration_s"]
    s4 = next((s for s in compiled["sections"] if s["id"] == "S4"), None)

    # R1: 每行 hold >= 2s
    for u in units:
        for i, ln in enumerate(u["lines"]):
            if ln["hold_s"] < 2.0 - 1e-9:
                add("R1", "error", "行后静默 %.2fs < 2s: %s" % (ln["hold_s"], ln["text"]), u["id"])
    # R2 / R2b: 字符网格与速率
    for u in units:
        for ln in u["lines"]:
            step = ln["char_step_s"]
            if abs(step - STEP_S[ln["grid"]]) > 1e-9:
                add("R2", "error", "字符步长不在网格上", u["id"])
            rate = 1.0 / step
            if ln["cjk"]:
                if ln["grid"] == "1/16" and ln["char_count"] > 6:
                    add("R2b", "error", "中文行用 1/16 网格且超过 6 字", u["id"])
                if not (3.0 <= rate <= 6.6):
                    add("R2b", "error", "中文字速率 %.2f 不在 [3.0,6.6]: %s" % (rate, ln["text"]), u["id"])
            if ln["char_count"] > 18:
                add("R2b", "error", "行超过 18 字: %d" % ln["char_count"], u["id"])
    # R5: 震动配额（编译前从 bs 统计更直接）
    cnt = {"S1": 0, "S2": 0, "S3": 0}
    for u in bs["units"]:
        sh = u.get("shake")
        if sh:
            lv = sh.get("level", "S1")
            cnt[lv] = cnt.get(lv, 0) + 1
    for lv, cap in TOTAL_CAPS.items():
        if cnt.get(lv, 0) > cap:
            add("R5", "error", "%s 震动 %d 次，超过配额 %d" % (lv, cnt[lv], cap))
    # R6: tool_intro 三件套
    for u in units:
        if u["type"] != "tool_intro":
            continue
        moves = [c["move"] for c in u["camera"]]
        evs = [a["event"] for a in u["audio"]]
        if "pull_back" not in moves:
            add("R6", "error", "tool_intro 缺 pull_back", u["id"])
        if "whoosh" not in evs:
            add("R6", "error", "tool_intro 缺 whoosh", u["id"])
        if "key_change" not in evs:
            add("R6", "error", "tool_intro 缺 key_change", u["id"])
    # R7: breakthrough 三件套
    for u in units:
        if u["type"] != "breakthrough":
            continue
        moves = [c["move"] for c in u["camera"]]
        evs = [a["event"] for a in u["audio"]]
        if "push_in" not in moves:
            add("R7", "error", "breakthrough 缺 push_in", u["id"])
        if not any(e in ("thud", "elec_hit") for e in evs):
            add("R7", "error", "breakthrough 缺 thud/elec_hit", u["id"])
        if not u["shake"] or u["shake"].get("level") not in ("S2", "S3"):
            add("R7", "error", "breakthrough 缺 S2/S3 震动", u["id"])
    # R10: S4 硬切 <= 2
    if s4:
        cuts = [u for u in units if u["cut"] and s4["t0"] - 0.05 <= u["t0"] < s4["t1"]]
        if len(cuts) > 2:
            add("R10", "error", "S4 硬切 %d 次 > 2" % len(cuts))
    # R11: S4 的 unit 必须有几何操作（非 none）
    if s4:
        for u in units:
            if s4["t0"] - 0.05 <= u["t0"] < s4["t1"]:
                op = (u.get("geometry") or {}).get("op", "none")
                if op in (None, "", "none"):
                    add("R11", "error", "S4 unit 缺几何操作", u["id"])
    # R14: 爆点数（<120s 放宽 1-2）
    npk = len(compiled["peaks"])
    lo, hi = (2, 3) if dur >= 120 else (1, 2)
    if not (lo <= npk <= hi):
        add("R14", "error", "爆点数 %d 不在 [%d,%d]" % (npk, lo, hi))
    # R16: 数学核验引用（answer/tool_intro/breakthrough 必须有）
    for u in units:
        if u["type"] in ("answer", "tool_intro", "breakthrough"):
            if not u.get("math_check"):
                add("R16", "error", "缺 math_check", u["id"])
            else:
                mc = str(u["math_check"]).split("::")[0]
                if not os.path.exists(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), mc)):
                    add("R16", "error", "math_check 文件不存在: " + mc, u["id"])
    # R17：禁止把"分类标签"写进画面（用户明确要求）
    BANNED = ["数学难题", "需要的工具", "所需工具", "知识点", "所属领域", "基础清单"]
    for dp in compiled.get("displays", []):
        for b in BANNED:
            if b in dp["text"]:
                add("R17", "error", "画面出现分类标签字样: %s" % dp["text"])
    for u in units:
        for ln in u["lines"]:
            for b in BANNED:
                if b in ln["text"]:
                    add("R17", "error", "字幕出现分类标签字样: %s" % ln["text"], u["id"])
    # R18：fade 大字的字体/样式必须有区分（≥3 种）
    styles = {dp["style"] for dp in compiled.get("displays", [])}
    if len(styles) < 3:
        add("R18", "error", "fade 大字样式少于 3 种（当前 %d）" % len(styles))
    # R19：中后段密度递增（S3+S4 的 unit 数 > S1+S2）
    s1s2 = [u for u in units if u["t0"] < compiled["sections"][2]["t1"]]
    s3s4 = [u for u in units if u["t0"] >= compiled["sections"][2]["t1"]]
    if len(s3s4) <= len(s1s2):
        add("R19", "error", "中后段内容密度未递增（S3+S4 %d <= S1+S2 %d）" % (len(s3s4), len(s1s2)))

    # R21/R23：文学化/抒情/夸张修辞一律拦截（见 spec/WRITING-STYLE.md）
    BANNED = ["一个.{0,4}岁", "年轻人", "天才", "传奇", "宿命", "命运", "史诗", "浪漫",
              "伟大的", "奇迹", "不可思议", "震撼", "仿佛", "宛如", "不是.{0,14}而是",
              "与其说", "划时代", "颠覆", "炸裂", "突然", "魂", "神迹"]
    def banned(text):
        import re as _re
        for pat in BANNED:
            m = _re.search(pat, text or "")
            if m:
                return m.group(0)
        return None
    for dp in compiled.get("displays", []):
        b = banned(dp["text"])
        if b:
            add("R21", "error", "画面文案含文学化/夸张表达「%s」: %s" % (b, dp["text"]))
    for u in units:
        for ln in u["lines"]:
            b = banned(ln["text"])
            if b:
                add("R21", "error", "字幕含文学化/夸张表达「%s」: %s" % (b, ln["text"]), u["id"])
    # R22：历史类文案应带年份或可核验人名（warn）
    import re as _re2
    for dp in compiled.get("displays", []):
        if dp["style"] in ("history", "statement") and dp["t0"] < 0.32 * compiled["duration_s"]:
            if not (_re2.search(r"18\d{2}|19\d{2}", dp["text"]) or
                    _re2.search(r"Cauchy|Kovalevskaya|Weierstrass", dp["text"])):
                add("R22", "warn", "历史文案缺年份/文献标记: %s" % dp["text"])

    # 结构：unit 单调、不超时长
    last = 0.0
    for u in units:
        if u["t0"] < last - 0.5:
            add("STRUCT", "error", "unit 重叠: %s" % u["id"], u["id"])
        last = max(last, u["t1"])
    if last > dur + 0.05:
        add("STRUCT", "error", "内容结束 %.2fs 超过片长 %.2fs" % (last, dur))
    # 能量锚点
    xs = [p[0] for p in bs["energy"]["anchors"]]
    if any(xs[i] > xs[i + 1] for i in range(len(xs) - 1)):
        add("STRUCT", "error", "能量锚点未排序")
    # 警告：S4 连续运镜（粗查：S4 内 cut=False 且相邻 unit 间隔 < 8s 时无 cut）— 仅提示
    if s4:
        add("R-A9", "info", "S4 连续运镜检查需渲染后由 qc 的 flow 指标复核")
    errors = [r for r in res if r["level"] == "error"]
    warns = [r for r in res if r["level"] == "warning"]
    return {"ok": len(errors) == 0, "errors": errors, "warnings": warns, "all": res}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["compile", "lint"])
    ap.add_argument("sheet")
    ap.add_argument("--out", default=None)
    a = ap.parse_args()
    if not os.path.exists(a.sheet):
        die("beat-sheet 不存在: " + a.sheet)
    bs = load(a.sheet)
    compiled = compile_bs(bs)
    if a.cmd == "compile":
        out = a.out or os.path.splitext(a.sheet)[0] + ".compiled.json"
        os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
        with open(out, "w", encoding="utf-8") as f:
            json.dump(compiled, f, ensure_ascii=False, indent=2)
        print(json.dumps({"ok": True, "out": os.path.abspath(out),
                          "units": len(compiled["units"]),
                          "duration_s": compiled["duration_s"]}, ensure_ascii=False, indent=2))
    else:
        report = lint(bs, compiled)
        print(json.dumps(report, ensure_ascii=False, indent=2))
        sys.exit(0 if report["ok"] else 1)


if __name__ == "__main__":
    main()
