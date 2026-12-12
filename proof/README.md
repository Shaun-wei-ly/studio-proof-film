# PROOF-FILM v0.1 · 60 秒验证报告

> 日期：2026-12-09
> 目标：只验证"音画共振"（一个主时钟 + 一条能量曲线 + 一份 beat-sheet），不追求内容完整。
> 结论：**架构成立，管线跑通，QC 全部 error 级通过；R12 一条 warn 待正式版解决。**

---

## 1. 成片

| 项 | 值 |
|---|---|
| 文件 | `out/proof-film-60s.mp4`（5.87 MB） |
| 规格 | 1280×720 / 30 fps / 60.00 s / H.264 High / AAC 192k 44.1k stereo |
| 章节 | S0 档案启封 0–4s · S1 抛题 4–12s · S3 工具 12–20s · S4 证明 20–52s · S5 收束 52–60s |
| 内容 | C-K 定理极简版：1 个历史点 + `形式解 → 优级数 → 收敛半径为正 → 推广` 的 4 个逻辑单元 + 1 个爆点（40s） |

## 2. QC 结果（`out/qc-proof.json`）

| 检查 | 阈值 | 实测 | 结果 |
|---|---|---|---|
| 能量形状相关（音乐总线 vs E(t)） | ≥0.80 | **0.939** | ✅ |
| 能量仿射拟合 MAE | ≤0.18 | **0.052** | ✅ |
| 峰前 RMS drop | ≤ −12 dB | **−16.2 dB** | ✅ |
| 峰值是否为全片最大（±1.5s） | 是 | 是 | ✅ |
| 事件-音效锁 中位差 | ≤80 ms | **9 ms** | ✅ |
| 事件-音效锁 p95 | ≤150 ms | **13 ms** | ✅ |
| 低频占比（S4，<200Hz） | ≥0.75 | **0.90** | ✅（warn 级） |
| >8k 高频占比 | ≤0.03 | 0.001 | ✅（warn 级） |
| 打字机 vs 音乐 | ≤−6 dB | **−6.0 dB** | ✅ |
| 首尾 chroma 相关 | ≥0.80 | **0.99** | ✅（warn 级） |
| R12 打字期镜头光流 | ≤0.15 px/帧 | **0.27** | ⚠️ warn（v0 已知偏差） |
| 静态 lint R1–R16 | 0 error | 0 error | ✅ |

**成本**：渲染 1800 帧（2 进程）99 秒；音频合成 5.7 秒；全流程 `run` 约 2 分钟。

## 3. 已按拍板落地的 5 项

1. **BPM**：120 单网格 + 弦乐半速写作（`tempo` 字段固定，编译时 `bar:beat → 秒` 唯一解释）。
2. **题材**：C-K 极简版；爆点 1 个（60s 版按 spec §11 放宽）；"normal form" 在正式版作为独立卡点。
3. **配乐**：60s 用 procedural stems（8 个 stem，全部 D 小调，可替换 licensed stems）。
4. **静音也成立**：已具备——画面结构不依赖音频（`静音看画面` 待你主观验收）。
5. **工作台**：以"暗桌 + 单光源 + 纸"作为系列统一资产（v0 为几何化剪影，正式版再建模）。

## 4. 管线（命令）

```powershell
$PY='C:\Program Files\Python39\python.exe'
cd F:\HuaweiMoveData\Users\bx\Desktop\0\studio
& $PY runtime/proof_studio.py compile   # beat-sheet → compiled.json
& $PY runtime/proof_studio.py lint      # R1–R16 静态检查
& $PY runtime/proof_studio.py verify    # 数学核验（math-check.json）
& $PY runtime/proof_studio.py audio     # 8 stems + mix + metrics
& $PY runtime/proof_studio.py preview --t 40
& $PY runtime/proof_studio.py render --workers 2
& $PY runtime/proof_studio.py qc
& $PY runtime/proof_studio.py mux
& $PY runtime/proof_studio.py run       # 以上全部
```

## 5. 已知偏差 / 下一轮

1. **R12（warn）**：v0 渲染器里"打字机 + 几何动画"同屏运动，光流 0.27 > 0.15。正式版按 spec §4.4 实现"几何呼吸态"（打字时几何只做 ≤1% 缓动），把该指标压到阈值内。
2. **历史事实未定稿**：Cauchy 1842 / Kovalevskaya 1874 / normal form 条件 / Weierstrass 私授 / Stockholm 教职年份，全部待核查后再进字幕（`meta.notes` 已标注）。
3. **视觉是 v0**：工作台、几何、字体、光效都还是几何化占位；下一轮按 `library/looks.json` 的单项 token 逐个替换（不引入风格包）。
4. **配乐是 mock**：procedural 只验证架构与能量弧；正式片换 licensed stems（同调性、同 BPM 即可复用 beat-sheet）。
5. **字幕节奏**：v0 已按 4 字/秒 + 2s hold；正式版需按观众测试微调（3.5–4.5 字/秒区间）。
6. **黑场/片头**：S0 的"档案启封"还只是暗场推近，正式版需要材质（纸纹、胶片颗粒、光斑）与道具细节。

## 6. 文件

```
proof/
├─ beat-sheet-60s.json        宪法（人写）
├─ out/compiled.json          编译产物（机器读）
├─ out/lint.json              R1–R16 静态检查
├─ out/math-check.json        数学核验
├─ out/audio/mix.wav          procedural 混音
├─ out/audio/metrics.json     能量/频带/onset/chroma 指标
├─ out/frames/                1800 帧
├─ out/qc-proof.json          渲染后 QC
├─ out/proof-film-60s.mp4     成片
└─ out/contact-sheet.jpg      30 帧总览
```
