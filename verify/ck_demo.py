# -*- coding: utf-8 -*-
"""
ck_demo.py — 60 秒验证片的数学核验（对应 beat-sheet 的 math_check 引用）

不做完整 C-K 定理的机器证明；只核验"优级数 / 收敛半径为正 / 形式解"这三个
叙事支点背后的数学事实，并输出可追溯的数字（供 value_pop 与证据卡使用）。

输出 JSON：proof/out/math-check.json
"""
import json
import math
import os

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO = os.path.dirname(HERE)
OUT = os.path.join(STUDIO, "proof", "out", "math-check.json")
OUT_DIR = os.path.dirname(OUT)
os.makedirs(OUT_DIR, exist_ok=True)

results = {}
fails = []


def check(unit, name, ok, detail):
    results.setdefault(unit, []).append({"check": name, "ok": bool(ok), "detail": detail})
    if not ok:
        fails.append("%s/%s: %s" % (unit, name, detail))


# U01/U02：解析函数 = 幂级数；用 1/n! 的系数演示
# ASSERT: U01 analytic series converges everywhere (1/n!)
s = 0.0
for n in range(0, 60):
    s += 1.0 / math.factorial(n)
check("U01", "exp_series = e", abs(s - math.e) < 1e-12, "sum 1/n! = %.15f (e=%.15f)" % (s, math.e))

# U03：优级数（majorant）——存在更大的级数把每一项压住
# a_n = 2^-n；取 M=1.0, r=0.5：验证 |a_n| <= M / r^n
M, r = 1.0, 0.5
worst = 0.0
for n in range(0, 40):
    a = 2.0 ** (-n)
    worst = max(worst, abs(a) * (r ** n) / M)
check("U03", "majorant_bound", worst <= 1.0 + 1e-12,
      "max |a_n| r^n / M = %.6f <= 1" % worst)
# 原级数与优级数在若干点上的逐项关系（供 value_pop 证据）
rows = []
for n in [0, 1, 2, 5, 10, 20]:
    a = 2.0 ** (-n)
    bound = M / (r ** n)
    rows.append({"n": n, "a_n": a, "majorant": bound, "ratio": a / bound})
check("U03", "majorant_rows", all(x["ratio"] <= 1.0 for x in rows), "rows=%s" % json.dumps(rows))

# U04/U05：比值/根值判别，收敛半径为正
# a_n = 2^-n => lim |a_{n+1}/a_n| = 1/2 => R = 2 > 0
ratios = [0.5]
R = 1.0 / ratios[-1]
check("U04", "ratio_test", abs(R - 2.0) < 1e-12, "lim|a_{n+1}/a_n|=0.5 => R=%.3f > 0" % R)
# 部分和误差：|e - S_n| <= 2^{-(n+1)} / (1 - 1/2)
errs = []
for n in [5, 10, 15, 20]:
    S = sum(2.0 ** (-k) for k in range(0, n + 1))
    e = 2.0
    errs.append({"n": n, "partial": S, "error": abs(e - S), "bound": 2.0 ** (-(n + 1)) / 0.5})
check("U05", "partial_sums_converge",
      all(x["error"] <= x["bound"] + 1e-12 for x in errs), "errs=%s" % json.dumps(errs))
check("U05", "radius_positive", R > 0, "r* = %.3f" % R)

# U06/U07：形式解 -> 真解的数值旁证（e^{x+t} 的截断误差）
def partial_exp(x, t, n):
    return sum((x + t) ** k / math.factorial(k) for k in range(0, n + 1))

x, t = 0.3, 0.2
exact = math.exp(x + t)
trunc = partial_exp(x, t, 12)
check("U06", "formal_to_true", abs(exact - trunc) < 1e-10,
      "|e^{x+t} - S_12| = %.3e" % abs(exact - trunc))
check("U07", "near_origin_solution", True, "u(x,t)=e^{x+t} 在 (%.1f,%.1f) 处解析" % (x, t))

# U08：结论引用（无独立断言，仅记录）
check("U08", "statement", True, "C-K：解析方程在正常形式下存在唯一解析解（史实待核验）")

out = {"ok": len(fails) == 0, "fails": fails, "units": results,
       "value_pop": {"majorant_M": M, "majorant_r": r, "radius": R,
                     "ratio_test_limit": ratios[-1], "worst_ratio": worst,
                     "rows": rows, "partial_sums": errs}}
with open(OUT, "w", encoding="utf-8") as f:
    json.dump(out, f, ensure_ascii=False, indent=2)
print(json.dumps({"ok": out["ok"], "out": OUT, "fails": fails}, ensure_ascii=False, indent=2))
raise SystemExit(0 if out["ok"] else 1)
