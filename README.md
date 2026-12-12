中文 | [English](README.en.md)

---

# Studio PROOF-FILM

411 秒 / 1280×720

## 问题

动画产线的质量依赖难以传承的经验。若不能把「什么样的画面成立」写成可检查的规范，产线无法复用。

## 方法

将产线拆为四层，逐层可检验：

```
语法 GRAMMAR → 规范 SPEC → 分镜 beat-sheet → 渲染 → 质检 QC
```

| 层 | 内容 | 文件 |
|---|---|---|
| 语法 | 镜头类型、时长分布、转场、字幕层级 | `grammar/GRAMMAR.md` |
| 规范 | 风格参数、配色、排版、禁止项 | `spec/PROOF-FILM-SPEC-v1.1.md` |
| 分镜 | 结构化数据（JSON Schema） | `schemas/beat-sheet.schema.json` |
| 质检 | 结构、数学、画面三类 | `runtime/proof_qc.py` |

参考片分析采用量化方法：镜头切点、节奏分布、镜头运动、字幕统计，结果见 `catalog/refs/ANALYSIS-五参考片-v1.md`。

## 验证

| 版本 | 内容 | 时长 |
|---|---|---|
| segment3-v0.1 / v0.2 | 证明段结构 | 240 s |
| front-cut-v0.1 | 开场段 | 171 s |
| opening-v0.3 | 开场重制 | 95 s |
| full-cut-v0.1 / v0.2 | 全集 | 411 s |

## 状态

迁移中。语法规格与参考片分析将并入主引擎文档。
