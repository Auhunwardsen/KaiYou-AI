# KaiYou TODO

A living list. Add, reorder, or tick items (`- [x]`) as they are done. Ticked items are built; the rest are planned.
Paths are relative to `kaiyou-app/`. Timings were measured on 2026-12-18 on an RTX 3080 / i7 PC, so treat
them as rough guides; every change must stay universal (any CPU, AMD/Intel/NVIDIA/no GPU, Windows/macOS/Linux).

Last checked against the code: 2026-12-19.

## Integration checkpoint

- [x] Answer exact saved preference questions from the current profile and show provenance in /sources.
- [x] Limit agent summaries to bounded, completed dependencies from the same plan.
- [ ] Verify recipe freshness and access-controlled agent memory before adding more context automatically.
- [ ] Record a repeatable baseline for recall, corrections, source removal, tool refusals, latency and peak memory.
- [ ] Compare local inference runtimes for chat, tools and embeddings using the [migration criteria](docs/AI.md).
- [ ] Migrate setup, diagnostics, model lifecycle and existing profiles. Verify recall after an embedding change and test rollback.
- [ ] Verify clean installation and profile upgrade without Ollama, including offline use and cancellation.
- [ ] Test a verified procedure after its source, application version or permission changes.
- [ ] Check shared asset delivery, duplicate handling and recovery between two live applications.
- [ ] Compare native raster performance including transfer costs, output parity and portable fallback.

- [x] Show each checkout against its own upstream in the live handoff.
- [x] Automate pushing committed work and reusing one GitHub draft PR per batch.
- [x] Check draft identity and commit after publishing, and skip identical main trees.
- [x] Refresh open HexStore readers after another handle replaces the shared file.
- [x] Restore exported HexStore record metadata and count added and removed keys.
- [ ] Review lock recovery separately from the read and restore fixes.
- [x] Read Studio dashboard data in the background and skip tool version probes.
- [ ] Review unmerged branch patches and preserve unique changes before any cleanup (T-11).

- [x] Separate chat queue scheduling from widget construction and test bounded turns.
- [x] Extract transcript formatting and keep wide table headings visible before the first row.
- [ ] Measure input and redraw latency during long replies at 125% and 150% scaling.
- [x] Bound icon retention in both apps and preserve FL normal and hover images.
- [ ] Check live theme and DPI parity before consolidating standalone UI helpers.
- [ ] Rebuild both legacy 1.5.1 candidates from an approved revision and verify layout and profile isolation.
- [x] Separate generation child and thread priority. Verify desktop isolation with simulated OS calls.
- [ ] Measure responsiveness during guide indexing and generation on real hardware.
- [ ] Evaluate [NOCA](docs/AI.md) with fake chat data in an isolated test VM.
- [ ] Compare [Nemotron 3 Nano 4B](docs/AI.md) with the configured local model before changing defaults.

- [x] Add on-demand /team review plans, a generation jobs panel and /sources for chat context.
- [x] Keep timer and cover tests quiet. Check command inputs, package integrity, Windows behavior and Linux GUI tests in CI.
- [ ] Complete T-09 preview isolation and fault testing. See [remaining work](docs/ROADMAP.md).

## Skin Studio

- [x] **Pattern seed preview.** CS2 shifts, rotates and scales Hydrographic / Spray-Paint / Anodized patterns per
      seed. Add a seed slider that previews that placement in 2D and 3D, plus "show 4 random seeds" thumbnails.
      Done: Material Generator has a Seed slider (1-99999) that re-renders the 3D preview live and a strip of four
      random-seed thumbnails (click to adopt). The 2D/3D preview shows the reseeded look before adding layers.
- [x] **Smoother 3D surfaces.** Per-vertex normals (smooth shading with a crease angle) instead of flat faces,
      and apply the Height / Normal map in the 3D preview so bumps, brushed lines and flakes show.
      Done: `prepare_mesh3d` averages per-vertex normals and `render_3d` interpolates them across each pixel for
      shading and the material preview; curved surfaces shade smoothly. Height/normal maps are still not applied
      to the 3D preview (the material preview uses roughness/metal/pearl).
- [x] **Knives and gloves.** Valve's Workshop model pack has the 35 guns only. Make importing your own `.obj`
      for knives and gloves easier: a "Load knife / glove OBJ" entry, remember recent files, check that UVs exist,
      and say clearly when a mesh has no UVs.
      Done: Import OBJ offers a recent-files menu first (up to 8 remembered in settings), and a mesh with no UVs
      is flagged in red in the model label and status line.

### Later ideas (not chosen yet)

- [ ] Paint brush and eraser for layers and masks (today: fills, gradients, patterns, images, text only).
- [ ] Wear in the 3D preview, with quick presets for Factory New, Minimal Wear, Field-Tested, Well-Worn and
      Battle-Scarred.
- [ ] GPU 3D viewer for full-speed orbiting (needs an extra library such as an OpenGL binding; keep the
      current CPU renderer as the fallback).
- [ ] Stickers / decals placed directly on the 3D model.
- [ ] A universal texture and material tool for other games and 3D work, separate from Skin Studio, which stays CS2
      only. Parked by the owner on 2026-12-19: do not start without their yes.

## Speed and lighter impact (algorithms)

Measured hot spots first, then smaller ones.

- [x] `kaiyou/skins.py` `render_3d`: per-triangle bounding-box rasterizing generates every pixel of each box
      (~80% of a frame). Options: scanline spans per triangle, int32 index arrays instead of int64, and skip
      triangles under one pixel early. Part done: the `lexsort` + `unique` z-buffer is now one integer sort.
- [ ] `kaiyou/skins.py` `parse_obj` (a numpy version saved only 4-5% and was dropped; the `.npz` cache is untried): ~280 ms for a 59k-triangle Valve model in pure Python. Parse with numpy
      (`np.loadtxt`-style on the v/vt/f lines) and cache the parsed mesh as `.npz` next to the workshop zip.
- [x] `kaiyou/skins.py` `uv_wire` / `islands_mask`: one Python call per edge / triangle (110k edges ~70 ms).
      Batch the drawing (one `ImageDraw.line` call per chunk of segments) or rasterize with numpy.
- [x] `kaiyou/finish_library.py` `_field`: a Python loop over every pixel of a 384x384 field (147k iterations).
      Vectorize with numpy (meshgrid + the same formula), Pillow fallback unchanged.
- [x] `kaiyou/skins.py` `composite`: `alpha.point(lambda ...)` per layer with opacity < 1. Use a precomputed
      256-entry lookup table (`alpha.point(table)`), which is the C path in Pillow.
- [x] `kaiyou/skinstudio.py` `_checker`: builds the checkerboard by pasting 16 px tiles in a double loop.
      Build one 32 px tile and expand it with `Image.resize(..., NEAREST)` or numpy `tile` (O(1) Python calls).
- [x] `kaiyou/valve_models.py`: opens and scans the workshop zip on every `build()` / `list_models()` call to
      validate it. Cache the member list keyed by the archive's size and mtime. Part done: the last two parsed
      models are kept in memory.
- [x] `kaiyou/store.py` `VectorIndex.search` with tags: builds the tag mask with a Python loop over all rows on
      every query. Keep a per-tag numpy index (updated on insert) so tagged search stays a single vector op.
      Done: int32 tag codes next to the matrix; mask step 8.3 ms -> 0.02 ms at 200k rows.
- [x] `kaiyou/selfrepair.py` `make_stage` (file hashes are cached now; hard-linking is still open): hashes every `.py` file and copies the whole tree per
      attempt. Cache file hashes by (size, mtime) and hard-link unchanged files into the testing copy where the
      filesystem allows it (fall back to copy). Done: `_tree_copy` hard-links each staged file (copy fallback) and
      `apply_edits` unlinks the link before writing so a staged edit never touches the real app.
- [x] `kaiyou/polite.py` `cpu_percent`: blocks the calling thread for 0.4 s per sample. Keep one cheap background
      sampler (or psutil's non-blocking `cpu_percent(None)`) and read the latest value.
- [x] `kaiyou/absorb.py`: `name LIKE '%.zip/%'` cannot use an index (full table scan). Store a "from archive"
      flag or the archive path in its own indexed column.
      Done: `zip_members` side table kept by triggers (62 ms -> 0.004 ms at 1M files); the ZIP version check is a
      range scan on the UNIQUE(name) index (57 ms -> 0.002 ms for a new ZIP).

## Desktop UI and polish

Rules, current status and build order: `docs/reference/UI_RULES.md`.

- [x] Shared shortcut helper (Cmd on macOS, Ctrl elsewhere), shortcuts in tooltips, platform dialog button order.
- [x] Draggable splitters, saved pane widths, and pull a window back when its monitor is gone.
- [ ] Top menu bar built from the capability registry (T-06).
- [x] Light theme, and follow the system theme.
- [ ] Collapsible right-hand panel, then a tray icon.

## Shared code (from `dev/MODULE_MAP.md`)

- [x] One strict ZIP unpacker and one downloader for `craft`, `plugins` and `updater` (`kaiyou/safe_archive.py`).
- [x] One `creations_dir` and one `_run`, then the 11 copies of `_r` together with T-06.

## Lighter impact while gaming or making music

- [x] Self-repair test runs: run only the tests that import the changed modules first (fast fail), then the
      full suite, so a stopped run wastes less CPU.
- [x] 3D preview: lower the drag-frame size automatically when a frame takes longer than ~60 ms, and pause
      rendering while the window is minimized or hidden.
- [x] Background learning: skip embedding work when on battery saver, not only on battery (`polite.on_battery`).
- [x] Battery check on macOS and Linux (`polite.on_battery` only works on Windows).
- [ ] (Linux X11 done, macOS open) Borderless-fullscreen detection on Linux (X11 `_NET_WM_STATE_FULLSCREEN`) and macOS. Today only the
      GPU-load check covers games there.

## Still open from earlier work

- [ ] Watch a live self-build with the real model that needs a retry (only tested with simulated replies).
- [ ] Test the create/videogen GPU speedups against real torch workloads.
- [ ] Decide whether the portable download should offer ffmpeg (large) as an optional add-on.

## Known limits

- `explorer.py` judges relevance by words when no model runs. A page that uses all words of a question close together
  about something else can still pass; with a model running, the model checks every page.
- `/videoplan` suggests a separate `/makevideo` request. The clip API does not support per-frame resume. Keep `video_plan.render` for a compatible frame backend. See docs/INTEGRATION_REVIEW.md.
- T-11: `archive/legacy/nova-ai/` keeps only the old Nova menu module and its test; the app does not use it.
