# PROOF-FILM 规范 v1.1（修订与落地参数）

> 基于 `PROOF-FILM-SPEC-v1.md`（原作者版，已存于同目录）。
> 本文件只写**修订、解析后的机器参数、以及落地时必须补的定义**；未列出的条款沿用 v1。
> 目标：让 v1 从"风格文档"变成"编译器与 lint 能直接执行的宪法"。
> 日期：2026-12-09

---

## 0. 阅读结论

v1 的骨架是对的，可以直接进 skill 与架构：

- **一个主时钟**（beat grid）→ 解决"字幕/镜头/震动/音效各自定时"的经典翻车；
- **一条能量曲线 E(t)** → 把"燃"从特效数量变成曲线形状；
- **一份宪法 `beat-sheet.json`** → 所有模块只读不改，改风格只改它。

但有 **10 处**在工程化时会打架，必须按下面修订，否则编译器无解、lint 无法断言。

---

## 1. 十条修订（A1–A10）

### A1 单一时钟：120 BPM 主网格，弦乐"半速写作"（必须改）
v1 写"电子段 120 / 弦乐段 60"两个 BPM。双 tempo map 会让同一份 `beat-sheet` 的 `bar:beat` 在两种速度下有歧义，stems 也无法对齐。
**改为**：全片只有 **120 BPM** 一个主网格（1 拍 = 0.5 s，1 小节 4/4 = 2 s）；弦乐部分**按二分音符写作**（听感 60）。这样 `2 s = 4 拍` 永远是整数拍，两段共用一套时间码。

### A2 能量曲线的"峰前静默"改用绝对秒（必须改）
v1 表里 48% 处 E=0.25、50% 处 E=0.80。7 分钟片里 2% = **8.4 秒**，违反 v1 自己写的"峰前 0.5–1.0 s drop-out"。
**改为**：`energy.peaks = [{id:"B1", at_pct:50, pre_drop_s:0.8, level:"S3"}, ...]`；drop-out 位置 = `peak_time − pre_drop_s` 计算得出。E(t) 用锚点 + 峰值窗口覆盖，不再手写 48%。

### A3 中文字符速率（必须改，否则字幕像闪烁）
v1 给 S3/S4 定 16 分音符 = 0.125 s/字 = **8 字/秒**——中文阅读会来不及，且失去"敲出来的重量"。
**改为**：
- 叙述字幕（S1/S3/S4）默认 **8 分音符 = 0.25 s/字 = 4 字/秒**；
- 16 分音符只用于 **≤6 字的标签/公式/结论词**（不用于整句）；
- 每行 **≤ 18 个中文字**；行后 `hold = 4 拍 = 2 s`；
- 新增 **R2b**：CJK 字速率 ∈ [3.0, 5.5] 字/秒；Latin 字符 ∈ [8, 20] 字/秒。

### A4 内容容量公式（选题深度由它决定，必须先算）
`行时长 = 行字数 / 字速率 + hold(2 s)`，`S4 行数 = S4 时长 / 行时长`，`S4 时长 = (90%−38%) × 总时长`。

| 总时长 | S4 时长 | 每行 12 字 | 每行 15 字 | 每行 18 字 |
|---|---|---|---|---|
| 4:00 | 125 s | 28 行 / 336 字 | 25 行 / 375 字 | 22 行 / 396 字 |
| 6:00 | 187 s | 42 行 / 504 字 | 38 行 / 570 字 | 34 行 / 612 字 |
| 7:00 | 218 s | 49 行 / 588 字 | 44 行 / 660 字 | 39 行 / 702 字 |
| 8:00 | 250 s | 56 行 / 672 字 | 50 行 / 750 字 | 45 行 / 810 字 |

→ **一支 4–8 分钟的证明电影，正文容量只有 350–800 字 ≈ 4–9 个逻辑单元**。C-K 定理建议 6–8 分钟、6–8 个 unit；4 分钟只够 3–4 个 unit。
另：hold 占 S4 的 30–40%——"静"是结构，不是浪费。

### A5 R12 / R13 必须可测（否则不是 lint）
- **R12（唯一主角）**：字幕逐字敲出期间，镜头光流 ≤ **0.15 px/帧 @4fps**，几何尺度速度 ≤ **0.5%/s**；几何爆发期间，字幕只允许整句闪现（与 R15 联动）。
- **R13（首尾回环）**：首 4 s 与末 4 s 的 **chroma 相关 ≥ 0.80**（12 维音级轮廓，FFT 提取）。

### A6 数学核验门（v1 缺，必须有）
新增角色 **B0 证明核验官**：每个 `unit` 必须挂 `math_check`（脚本 id + 断言），渲染前 error 级门禁。核验输出（数值/误差/界）同时作为 `value-pop` 的数字来源——这样"证据面板"不是装饰，是真的算过。
C-K 的可执行核验：一个解析可解的 PDE 例子（如 `u_t = u_x`，`u(x,0)=e^x`）+ 优级数逐项界的数值验证 + 部分和收敛曲线。

### A7 音频来源与 stems（v1 只写了需求，没定来源）
三选一，**60 秒验证片用 procedural，正式片用 licensed stems**：

| 方案 | 质量 | 可控性 | 成本 | 适用 |
|---|---|---|---|---|
| procedural（numpy 合成） | 中（能验证节奏，不够"昂扬"） | 完全可控、可复现 | 0 | 60 s 验证、架构调试 |
| licensed stems（Artlist/Musicbed 等） | 高 | BPM/调性要挑，需掐 stem | 中 | 正式片 |
| AI 生成（带 stem 导出） | 中高 | BPM/调性不稳，stem 可能不干净 | 低 | 备选 |

`beat-sheet.stems[]` 必须写：`id / kind / bpm / key_root / source / gain_curve(读 E(t))`。

### A8 "卡片/章节切换"与硬切预算（否则 R10 无法判定）
- 只有 `unit.cut = true` 或 **section 边界**允许硬切；
- S4 硬切 ≤ 2 次，且相邻两镜连续运镜 ≥ 8 s；
- 其余一律连续运镜。

### A9 "唯一主角"状态机
任一时刻 `active ∈ {subtitle, geometry, camera, value_pop}`，互斥优先级：
`value_pop > geometry(爆发) > subtitle(逐字) > camera(drift)`；`shake` 期间禁止 `orbit`；`subtitle` 为 active 时 `geometry` 只能呼吸态（A5）。

### A10 事实核验：历史线必须有来源表
字幕只写核验过的事实。C-K 的 5 个待核点（**目前都是待核，不是定稿**）：
1. Cauchy 1842 的原始结果范围（单个方程？解析解？）；
2. Kovalevskaya 1874 学位论文的推广（方程组 + **normal form** 条件——这正是"卡点"）；
3. Weierstrass 在柏林私下指导（女性不能正式入学）；
4. Göttingen 学位（是否 in absentia）；
5. Stockholm 教职年份（1884？1889？）与"欧洲第一位女教授"的准确表述。
另：v1 §14 提到的"达布"与 C-K 主线的关系需核实或删除。

---

## 2. 解析后的机器参数（可直接写进 format 与 lint）

```yaml
grid:        { master_bpm: 120, beat_s: 0.5, bar_s: 2.0, beats_per_bar: 4 }
strings:     { feel: half_time, note_value: "1/2" }
subtitle:    { cjk_rate: [3.0, 5.5], latin_rate: [8, 20], max_cjk_per_line: 18,
               char_grid_narration: "1/8", char_grid_label: "1/16",
               hold_beats: 4, hold_s: 2.0, line_gap_extra_s: 0 }
energy:      { peaks: 2..3, pre_drop_s: [0.5, 1.0], drop_rms_reduction_db: 12,
               e_range: [0, 1] }
camera:      { push_in_s: [0.3, 0.6], pull_back_s: [0.6, 1.2], drift_speed_pct_s: [0.2, 1.0],
               rack_focus_s: [0.4, 0.8], orbit_s: [2, 5], continuous_min_s: 8 }
shake:       { s1: {amp_pct: 0.3, dur_s: 0.15, cap: 8}, s2: {amp_pct: 0.8, dur_s: 0.25, cap: 4},
               s3: {amp_pct: 1.5, dur_s: 0.40, cap: 3}, onset_tol_ms: 80 }
mix:         { typewriter_below_music_db: [6, 10], typewriter_lowpass_hz: 6000,
               low_band_ratio: {strings: [0.60, 1.0], elec: [0.75, 1.0]},
               high_band_max_ratio_8k: 0.03, ducking: {freq: [1000, 4000], depth_db: 3, release_ms: 60} }
qc:          { energy_tolerance: 0.15, event_lock_median_ms: 80, event_lock_p95_ms: 150,
               first_last_chroma_corr: 0.80, unit_count: [6, 9] }
```

**E(t) → 模块的映射（示例，写进 format）**

| 模块 | 映射 |
|---|---|
| strings_sustain | gain = 0.35 + 0.35·E |
| strings_melody | gain = 0.25·E（E<0.2 时 0） |
| elec_sub | gain = max(0, 0.7·E − 0.25) |
| elec_pad | gain = max(0, 0.5·E − 0.2) |
| elec_hit | 仅峰值窗口，其余 0 |
| 镜头 drift 速度 | 0.2 + 0.8·E（%/s） |
| 震动上限 | E<0.4→S1；0.4–0.7→S2；>0.7→S3 |
| 发光半径 / 粒子密度 | 0.3 + 0.7·E / 0.2 + 0.8·E |

---

## 3. 60 秒验证片（按 v1 §11，修订后）

- 结构：S0 0–4 s；S1 4–12 s；S3 12–20 s；S4 20–52 s（含 1 个爆点 + 峰前 drop-out 0.8 s）；S5 52–60 s。
- 内容：C-K 极简版——1 个历史点 + 3 个 unit（优级数 → 收敛半径为正 → 推广）。
- 硬指标：R1–R15 无 error；事件-onset 中位 ≤80 ms / p95 ≤150 ms；E(t) 偏差 ≤0.15；静音看成立、闭眼听成立。
- 字幕预算：S4 = 32 s → 约 5 行 × 15 字 = 75 字，够 3 个 unit 的"标题句 + 结论句"。

---

## 4. 待拍板 5 项（附建议）

| # | 问题 | 建议 |
|---|---|---|
| 1 | BPM 120/60 还是 128/64？ | **120，单网格 + 弦乐半速**（A1，整数拍最省事） |
| 2 | 第一支题材与爆点？ | C-K 接受；爆点按 v1 三个；**加一个"normal form 条件"作为 B0 卡点**；史实先核验（A10） |
| 3 | 配乐来源？ | 60 s 用 procedural 验证架构；正式片买 licensed stems |
| 4 | "静音也成立"是否硬验收？ | **是**，进 CI（R-video：无音轨版跑 qc） |
| 5 | 工作台开场是否系列统一资产？ | 是，但做成可复用 3D 场景（一次建模，多片换光/换物） |

---

## 5. 下一步（建议顺序）

1. `runtime/beatsheet.py`：`bar:beat:sub → 秒` 编译器 + 静态 lint（R1/R2/R2b/R5/R6/R7/R10/R11/R14/R15 可静态；R3/R4/R8/R9/R12/R13 渲染后测）。
2. `formats/proof-film.json` + `grammar/{music,typewriter,vibration,geometry-stage}.md`。
3. 写 60 秒 C-K 的 `beat-sheet.json` 草案（先只填 3 个 unit）。
4. procedural stems mock（8 个 stem）+ 渲染器扩展（typewriter / shake / 7 个几何操作）。
5. 60 秒验证 → 通过后再决定是否抽成独立 skill。
