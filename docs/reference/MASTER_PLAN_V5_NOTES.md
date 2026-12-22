# Master plan v5: what it means for KaiYou

Source: [MASTER_PLAN_V5.docx](guides/MASTER_PLAN_V5.docx) (the owner's 19 December 2026 research document, v5.0).
It is research and performance ideas, not a task list. This file maps it onto what exists, so a task only
appears in [dev/task_ledger.json](../../dev/task_ledger.json) when it is real, owned and testable.

Status words: **built**, **partial**, **idea**. Read `LANGUAGE.md` first: the v5 document proposes a Rust core
(`kai_core`), a GPU viewport and MaterialX/FunDSP studios. KaiYou's own rule is to stay Python until a measured
slow spot justifies native code, so those stay ideas until a measurement says otherwise.

## What v5 asks for, and where it stands

| v5 section | Idea | KaiYou today | Where it belongs |
| --- | --- | --- | --- |
| 2 Release sequence | 1.5.3 … 2.0 milestones | Not followed. KaiYou is on 1.6 now | [ROADMAP.md](../ROADMAP.md) owns order |
| 3 Polyglot stack | Rust `kai_core`, PyO3, wgpu, MaterialX, FunDSP | No Rust core ships. A [standalone Rust raster pilot](../../dev/evaluations/raster/README.md) compares one CPU stage with NumPy | [LANGUAGE.md](LANGUAGE.md) decides |
| 4A 3D studio | Parametric shapes, CSG, MaterialX node editor | Skin Studio does 2D/3D previews; `/model3d` drives Blender | Idea. Blender already does this |
| 4B Audio studio | Lock-free audio, FunDSP, MIDI timeline | `music.py` bridges to FL Companion | Idea. FL Studio already does this |
| 4C Video/VFX studio | Zero-copy GPU decode, node compositor, OCIO | Editor + FFmpeg + hwenc (NVENC/AMF/QSV) | Partial. Craft apps own the GPU pipeline |
| 5 Engineering standards | SQLite WAL, manifest versioning, permission tiers 0–3, fuzz tests | Journal, undo, atomic writes, `diskcache`, `timebase` built; tiers now in `capabilities.py` and `/approvals`; SQLite hygiene and fuzz tests done (T-13, T-16) | T-12 left: the prompt itself |
| 6 Command surface | `/ask /learn /model /status /system /help` + tiers | Six hubs exist; effects read/change/system/unknown; tier derived from effect | Done in the registry (T-12) |
| 7 Workstreams 01–16 | Sixteen checklists with acceptance gates | 01–04 and 06–09 are largely built; 05, 10–16 are ideas | Re-defined as T-12 … T-16 below |
| 9 Source TODO | Skin Studio, speed, gaming impact | Most items are in `TODO.md` and `docs/reference/MASTER_PLAN.md` | Those two files own them |

## What v5 adds that is not already tracked

Only a few things in v5 are real, near-term gaps rather than research:

1. **Permission tiers 0–3.** Done in the registry, `/approvals` and a wired gate (T-12). Left: `GATED_TIERS`
   is empty — gating every unknown command broke commands the tests expect to run without a yes, so the
   owner names which commands should ask first.
2. **SQLite hygiene.** Done (T-13): WAL, `foreign_keys=ON`, `busy_timeout`, versioned migrations and a
   pre-migration backup in both databases.
3. **Embedding model versioning.** Done (T-14): model and vector size recorded; a change clears and re-embeds.
4. **Diagnostic bundle.** Done (T-15): `/diagnostics` writes a redacted ZIP; nothing is sent anywhere.
5. **Fuzz and golden tests.** Done (T-16): parser fuzz tests and PSNR/SSIM golden checks run in CI.

Everything else in v5 (Rust core, GPU viewport, MaterialX, FunDSP, Unreal gameplay, deployment center) is
research or belongs to Blender, FL Studio, the Craft apps or Unreal. It stays in this file as an idea, not a task.

## How to use this file

- A v5 idea becomes a task only when it is small, owned and has a test. Then it gets a `T-##` in
  [dev/task_ledger.json](../../dev/task_ledger.json).
- A v5 idea that is a product direction goes to [IDEAS.md](../IDEAS.md).
- An idea already measured and rejected (Rust rewrite, rebuilding Blender, a web UI) stays rejected; see
  [LANGUAGE.md](LANGUAGE.md) and the Declined list in IDEAS.md.
