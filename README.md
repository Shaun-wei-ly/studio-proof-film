# Studio PROOF-FILM

411 秒 / 1280×720

动画产线的验证工程。目标是把「什么样的画面成立」写成可检查的规范，使产线可复用。

## 问题

动画质量依赖难以传承的经验。若判据不能写成可检查的条目，产线无法移交，也无法在多人或多次制作之间保持一致。

## 方法

产线分为四层，每层可独立检验：

```
语法 GRAMMAR → 规范 SPEC → 分镜 beat-sheet → 渲染 → 质检 QC
```

| 层 | 内容 | 位置 |
|---|---|---|
| 语法 | 镜头类型、时长分布、转场、字幕层级 | `grammar/GRAMMAR.md` |
| 规范 | 风格参数、配色、排版、禁止项 | `spec/PROOF-FILM-SPEC-v1.1-amendments.md` |
| 分镜 | 结构化数据（JSON Schema） | `schemas/beat-sheet.schema.json` |
| 质检 | 结构、数学、画面三类 | `runtime/proof_qc.py` |

## 参考片分析

五支参考片以量化方法测量：镜头切点、节奏分布、镜头运动、字幕统计。结果见 `catalog/refs/ANALYSIS-五参考片-v1.md`，测量脚本为 `catalog/refs/analyze_*.py`。

## 验证版本

| 版本 | 内容 | 时长 |
|---|---|---|
| segment3-v0.1 / v0.2 | 证明段结构 | 240 s |
| front-cut-v0.1 | 开场段 | 171 s |
| opening-v0.3 | 开场重制 | 95 s |
| full-cut-v0.1 / v0.2 | 全集 | 411 s |

各版本的成片见 Releases；分镜、质检结果与分帧缩略图保留在 `proof/`。

## 组成

| 目录 | 内容 |
|---|---|
| `grammar/` | 动画语法与摄影机参数 |
| `spec/` | 风格工程规范、开场结构、证明段结构、文案规范 |
| `schemas/` | beat-sheet 与 studio 配置的 JSON Schema |
| `runtime/` | 生成、测量、音频、质检脚本；`runtime/render/` 为各版本的渲染页 |
| `catalog/` | 参考片条目与量化分析 |
| `library/` | 素材库索引 |
| `verify/` | 演示校验脚本 |

## 用法

```bash
python runtime/proof_studio.py --episode proof/proof.json      # 生成
python runtime/measure.py --frames out/frames                  # 测量
python runtime/proof_qc.py --json out/compiled.json            # 质检
```

## 已知限制

- 渲染页为逐版本独立 HTML，尚未合并为统一渲染器
- 测量与质检脚本尚未与主引擎共用
- 音频为分轨合成，未接入统一配乐系统

## 许可

MIT。
