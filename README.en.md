# Studio PROOF-FILM

411 s / 1280×720

A validation project for an animation pipeline. The objective is to write the criteria for a valid image as checkable specifications so that the pipeline becomes reusable.

## Problem

Animation quality depends on experience that is difficult to transfer. Unless the criteria can be written as checkable items, the pipeline cannot be handed over and cannot stay consistent across people or runs.

## Method

The pipeline is divided into four layers, each independently checkable:

```
grammar GRAMMAR → specification SPEC → storyboard beat-sheet → render → QC
```

| Layer | Content | Location |
|---|---|---|
| Grammar | Shot types, duration distribution, transitions, subtitle tiers | `grammar/GRAMMAR.md` |
| Specification | Style parameters, palette, typography, prohibitions | `spec/PROOF-FILM-SPEC-v1.1-amendments.md` |
| Storyboard | Structured data (JSON Schema) | `schemas/beat-sheet.schema.json` |
| QC | Structure, mathematics, image | `runtime/proof_qc.py` |

## Reference analysis

Five reference films were measured quantitatively: cut points, rhythm distribution, camera motion, subtitle statistics. Results in `catalog/refs/ANALYSIS-五参考片-v1.md`; measurement scripts in `catalog/refs/analyze_*.py`.

## Validated versions

| Version | Content | Length |
|---|---|---|
| segment3-v0.1 / v0.2 | Proof segment structure | 240 s |
| front-cut-v0.1 | Opening segment | 171 s |
| opening-v0.3 | Opening, remade | 95 s |
| full-cut-v0.1 / v0.2 | Full film | 411 s |

Films are attached to Releases; storyboards, QC output and frame thumbnails remain in `proof/`.

## Structure

| Directory | Content |
|---|---|
| `grammar/` | Animation grammar and camera parameters |
| `spec/` | Style specification, opening structure, proof segment, writing rules |
| `schemas/` | JSON Schemas for beat sheets and studio config |
| `runtime/` | Generation, measurement, audio and QC scripts; `runtime/render/` holds per-version render pages |
| `catalog/` | Reference film entries and quantitative analysis |
| `library/` | Asset library index |
| `verify/` | Demo verification script |

## Usage

```bash
python runtime/proof_studio.py --episode proof/proof.json      # generate
python runtime/measure.py --frames out/frames                  # measure
python runtime/proof_qc.py --json out/compiled.json            # QC
```

## Known limitations

- Render pages are per-version HTML files, not yet unified into one renderer
- Measurement and QC scripts are not yet shared with the main engine
- Audio is composed per track and not yet integrated into a common score system

## License

MIT.
