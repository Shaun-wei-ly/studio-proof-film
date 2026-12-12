# Studio PROOF-FILM

411 s / 1280×720

## Problem

Animation pipeline quality depends on experience that is difficult to transfer. Unless the criteria for a valid image are written as checkable specifications, the pipeline cannot be reused.

## Method

The pipeline is split into four layers, each verifiable:

```
grammar GRAMMAR → specification SPEC → storyboard beat-sheet → render → QC
```

| Layer | Content | File |
|---|---|---|
| Grammar | Shot types, duration distribution, transitions, subtitle tiers | `grammar/GRAMMAR.md` |
| Specification | Style parameters, palette, typography, prohibitions | `spec/PROOF-FILM-SPEC-v1.1.md` |
| Storyboard | Structured data (JSON Schema) | `schemas/beat-sheet.schema.json` |
| QC | Structure, mathematics, image | `runtime/proof_qc.py` |

Reference films were analyzed quantitatively: cut points, rhythm distribution, camera motion, subtitle statistics. Results in `catalog/refs/ANALYSIS-five-reference-films-v1.md`.

## Validation

| Version | Content | Length |
|---|---|---|
| segment3-v0.1 / v0.2 | Proof segment structure | 240 s |
| front-cut-v0.1 | Opening segment | 171 s |
| opening-v0.3 | Opening, remade | 95 s |
| full-cut-v0.1 / v0.2 | Full film | 411 s |

## Status

Migration in progress. Grammar and specifications will be merged into the main engine documentation.
