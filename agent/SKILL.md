---
name: studio
description: "本机上的确定性动画产线：JSON（episode/shots/camera/layers）→ 逐帧渲染 → 指标质检 → MP4。适用于讲习、纪录片、动态图形等任何'代码渲染'的视频；不依赖视频生成模型。当需要新建/修改/渲染/质检/交付一支片子，或需要查询运镜与剪辑语法、素材目录时触发。"
license: MIT
type: tool
tags: ["animation", "video", "camera", "deterministic", "pipeline", "studio"]
---

# Studio（本机动画产线 v0.1）

**一句话**：写着色的 JSON，出可复核的成片。第 t 帧只由 t 决定；所有随机数固定种子；所有命令输出 JSON。

---

## 何时用

- 用户要"做一支片 / 改一个镜头 / 换一种运镜 / 查素材目录 / 跑质检 / 出 MP4"
- 需要回答"这个运镜参数怎么写""这个格式的指标区间是多少"
- 需要把一段内容从文字变成画面（**不涉及视频生成模型**）

## 命令（全部 JSON 输出，失败非零退出）

```bash
PY='C:\Program Files\Python39\python.exe'
cd F:\HuaweiMoveData\Users\bx\Desktop\0\studio

& $PY runtime/studio.py config
& $PY runtime/studio.py plan    demo/camera-test/episode.json
& $PY runtime/studio.py preview demo/camera-test/episode.json --t 3.2
& $PY runtime/studio.py render  demo/camera-test/episode.json --workers 1
& $PY runtime/studio.py qc      demo/camera-test/episode.json
& $PY runtime/studio.py mux     demo/camera-test/episode.json
& $PY runtime/studio.py status  demo/camera-test/episode.json
```

## 五条硬契约

1. **确定性**：渲染页暴露 `window.renderAt(t)`，第 t 帧只由 t 决定；禁止 `Math.random`、`setInterval`、跨帧状态（缓存必须由种子重建）。
2. **数据驱动**：片子 = `episode.json`；镜头 = `shots[]`；机位 = `camera`；页面层 = `layers[]`。改内容不改代码。
3. **门禁顺序**：`plan`（校验）→ `preview`（看单帧）→ `render`（帧）→ `qc`（指标）→ `mux`（编码）。**qc 不过不许交付。**
4. **可恢复**：`capture.py` 跳过已存在的帧；重渲某段只传 `--range a b` 并先删对应帧。
5. **素材只描述**：`catalog/entries.json` 是描述与存档，不是模板库；`community` 来源的成品素材**禁止**进入我们的成片。

## 关键文件

| 文件 | 作用 |
|---|---|
| `schemas/studio.schema.json` | episode/shot/camera/format/catalog 契约 |
| `grammar/GRAMMAR.md` | 运镜/剪辑/动态/造型/角色/声音词典（人读） |
| `grammar/camera.json` | 运镜机器可读清单（渲染器按 id 分发） |
| `library/library.json` | 格式档位 + 单项 look token（**没有风格包**） |
| `catalog/entries.json` | 素材目录：只描述/测量/标风险 |
| `runtime/render/index.html` | 纯函数渲染器（Canvas 2D + 相机投影） |
| `runtime/capture.py` | Edge CDP 逐帧捕获（多进程、断点续渲） |
| `runtime/measure.py` | 指标 + 镜头聚合 + 总览图 |
| `studio.config.json` | 本机路径（python/ffmpeg/edge）与渲染参数 |

## Agent 工作流（照做）

1. 读 `plan` 的 JSON，把 `errors` 修到空；把 `frames / render_est_s` 报给用户。
2. 只渲 `preview`，让用户看单帧，确认构图与运镜方向。
3. 得到用户"可以"再 `render`；渲染完 `qc`。
4. `qc` 对比 `library.json` 里该 format 的 `qc_profile`；超区间就报告，不擅自改参数。
5. `mux` 出 MP4；把路径、大小、qc 摘要一起报给用户。

## 禁止

- ❌ 用社区素材拼片、复刻他人风格成品
- ❌ 在没有 `plan` 通过时渲染
- ❌ 擅自调 qc 阈值让结果"通过"
- ❌ 渲染前不报时长/帧数估计（i5 上约 0.4–0.6 s/帧）
- ✅ 新增运镜：先在 `grammar/camera.json` 登记，再写渲染实现，再补一条 demo

---

## 证明电影（proof-film）层（v1.1 草案）

- 总规范：`spec/PROOF-FILM-SPEC-v1.md`（原作者版）+ `spec/PROOF-FILM-SPEC-v1.1-amendments.md`（修订与机器参数）
- 宪法 schema：`schemas/beat-sheet.schema.json`（所有模块只读 beat-sheet，不得各自定时）
- 硬参数：120 BPM 单网格（弦乐半速）；字幕 CJK 3.0–5.5 字/秒、行 ≤18 字、行后 hold 4 拍；爆点 2–3 个、峰前 drop-out 0.5–1.0 s（绝对秒）；震动 S3 ≤3 / S2 ≤4 / S1 ≤8 且必须锁 onset
- 流程：beat-sheet 编译 → 静态 lint（R1/R2/R2b/R5/R6/R7/R10/R11/R14/R15）→ 渲染 → 后置 QC（R3/R4/R8/R9/R12/R13 + energy-arc/event-lock）
- 先跑 60 秒验证片；通过后再决定是否抽成独立 skill。
