# KaiYou Suite: Master Development Plan

> Use the [current roadmap](../../ROADMAP.md) for scheduling and [features](../../FEATURES.md) for implementation status. This document preserves the original proposal.
>
> Converted from the supplied development-plan document. The document describes a 1.5.2 candidate, but this branch is based on the verified 1.5.1 source handoff; claims about 1.5.2 remain unverified until its source and tests are recovered.

_19 December 2026  •  Baseline: 1.5.2 development candidate  •  Target: 2.0 production ecosystem_

Mission: one local-first, native desktop intelligence ecosystem that coordinates software development, game creation, 3D, textures, audio, video, VFX, automation and deployment. Increase capability without increasing interface complexity or uncontrolled resource consumption.


## Architecture and non-negotiables

Natural language / native UI / optional commands → Kai AI intent router → capability registry and runtime supervisor → specialized applications and agents → shared projects, assets, memory, models and permissions → local runtimes and Unreal Engine. Blackhole and HexBin remain integral to learning. Preserve offline operation, CPU fallback, platform portability, backwards compatibility and reversible changes. Never require cloud credits for core operation.


## Baseline and evidence

The 1.5.2 candidate was previously reported to contain a native Game Studio foundation, editor launch, project selection, creative-tool navigation and simplified command discovery; 51 targeted tests reportedly passed. Full regression, real Unreal integration and complete runtime agent orchestration are not established. Re-run tests before relying on these results. Preserve 1.5.1 and 1.5.2 as rollback checkpoints.


## Release sequence

1.5.3 — unified registry, intent routing and shared infrastructure. 1.5.4 — runtime agents, learning, repair and resource control. 1.5.5 — creative interoperability and knowledge. 1.6 — Game Studio alpha with real project and build workflows. 1.7 — profiling, worlds, cinematics and deployment. 1.8 — validated model evolution. 2.0 — production ecosystem. These are milestone labels, not dates.


## Development agents and runtime agents

The source plan's named Astra/Sol development-team roster was an external workflow proposal, not a requirement for
KaiYou to run multiple models. Owner direction for the app runtime is one configured local reasoning model shared by
chat and all logical agent roles; no role-specific model instances.

Built-in Kai AI runtime agents are a separate P0 feature. Kai AI acts as supervisor; logical roles include Research, Learning, Developer, Creative, Optimization, Repair, Testing and Deployment. Every role uses the same configured local model through a shared pool; roles are task scopes, not separate models. Dynamically instantiate bounded workers, assign capability-scoped permissions, coordinate dependencies and terminate idle workers. Allow peer assistance and independent verification; prevent recursive delegation loops.

Task contract: task ID, objective, dependencies, relevant file references, acceptance criteria, permitted capabilities, budget, deadline, status, result, evidence and escalation reason. Use a shared durable task ledger; agents exchange diffs, summaries and test evidence, not entire histories. Assign file ownership, merge changes transactionally, checkpoint and resume after interruption.

Efficiency policy: deterministic operations first; one specialist for ordinary tasks, parallel specialists only for independent work, supervisor review for high-risk changes. Cache by content and version; retrieve only relevant context; cap retries, depth, tokens and wall time. Adapt concurrency to RAM, VRAM, CPU, thermal and foreground activity. Track input/output tokens, elapsed time, cache hit rate, peak memory and successful task cost.


## Unified command surface

/ask — conversation and tasks; /learn — knowledge, memory and feedback; /model — evaluation and upgrades; /status — health, growth and diagnostics; /system — apps, projects, maintenance and settings; /help — contextual discovery. Preserve old aliases such as /growth. Registry entries describe intent, arguments, permissions, dependencies, resource cost, risk, handler, validation and rollback. Natural language is default; advanced and developer views progressively reveal controls. Ambiguous or risky requests require clarification or approval.


## 01 | Baseline and architecture


**Priority:** P0 • All

- [ ]  Verify archive integrity and inventory source, commands, apps and dependencies
- [ ]  Reconcile original TODO and candidate changes
- [ ]  Run full regression baseline and record environment
- [ ]  Map dependencies and duplicated code
- [ ]  Create versioned task ledger, snapshots and rollback checkpoints
Acceptance gate: Clean extraction, reproducible test report and reconciled backlog.


## 02 | Unified interface


**Priority:** P0 • Sol 1 + Astra Light

- [ ]  Central capability registry and schema validation
- [ ]  Consolidate six command categories and preserve aliases
- [ ]  Natural language intent routing with confidence and ambiguity handling
- [ ]  Contextual help and simple/advanced/developer views
- [ ]  Central permission and argument checks
- [ ]  Benchmark routing overhead and test every legacy alias
Acceptance gate: Legacy behavior preserved; new capabilities discoverable without new top-level commands.


## 03 | Shared application infrastructure


**Priority:** P0 • Sol 1

- [ ]  Define application API, discovery and version negotiation
- [ ]  Shared project format, asset registry and event bus
- [ ]  Dependency-aware workflows, progress and cancellation
- [ ]  Transactions, undo, structured errors and recovery
- [ ]  Plugin compatibility checks and asset provenance
Acceptance gate: Two or more apps exchange validated assets through a common project.


## 04 | Built-in agent engine


**Priority:** P0 • Sol 1 + Sol 2

- [ ]  Establish KaiYou as the primary intelligence and supervisor, with logical Research, Learning, Developer, Creative, Optimization, Repair, Testing, and Deployment roles.
- [ ]  Dynamically create bounded workers from role definitions; roles must not require separate always-loaded models.
- [ ]  Reuse loaded local models through a shared model pool and choose sequential or concurrent work from measured hardware capacity.
- [ ]  Define task contracts with dependencies, acceptance criteria, scoped capabilities, budgets, deadlines, status, evidence, and escalation.
- [ ]  Share memory and knowledge by reference with provenance; validate proposed learning before it becomes shared knowledge.
- [ ]  Support bounded collaboration and independent verification without duplicating full context or recursively delegating.
- [ ]  Let users optionally add logical roles to a task; scale only when work is independent enough to benefit.
- [ ]  Add cancellation, checkpoint/resume, failure recovery, and idle-worker termination.
- [ ]  Route work across built-in applications through explicit capability boundaries and approval for risky effects.
- [ ]  Measure model/tool calls, context use, elapsed time, memory, success, and recovery; improve workflows from verified outcomes.
- [ ]  Protect foreground responsiveness with hardware-aware concurrency caps, resource reserves, and graceful queue/throttle behavior.
- [ ]  Reuse the same engine for Game Studio, self-learning, self-repair, and cross-application automation.
Acceptance gate: A user can add agents to a local multi-app task; it completes with bounded resources, responsive foreground use, scoped permissions, independent evidence, cancellation/recovery, and measured quality/cost.


## 05 | Self-learning


**Priority:** P1 • Sol 2

- [ ]  Audit Blackhole and HexBin; unify learning events
- [ ]  Provenance, confidence, deduplication and contradiction handling
- [ ]  Semantic and lexical retrieval with incremental indexing
- [ ]  Separate temporary and persistent memory; retention controls
- [ ]  Validate and quarantine new knowledge
- [ ]  Feedback-driven intent learning and reusable workflow capture
- [ ]  Measure retrieval and task success
Acceptance gate: Validated learning improves held-out tasks without contaminating trusted knowledge.


## 06 | Model evolution


**Priority:** P1 • Sol 2

- [ ]  Inventory models and runtimes; hardware-aware selection
- [ ]  Benchmark quality, latency, memory and resource use
- [ ]  Build consented, validated training datasets
- [ ]  Optional adapter fine-tuning and quantization
- [ ]  Evaluate candidates for regression and forgetting
- [ ]  Version, promote and roll back only after approval
- [ ]  Schedule training within resource budgets
Acceptance gate: Candidate beats defined baseline on held-out tests; rollback verified.


## 07 | Repair and reliability


**Priority:** P0 • Sol 1 + Sol 2

- [ ]  Health monitoring, dependency checks and structured diagnostics
- [ ]  Detect hangs and crashes; safe bounded recovery
- [ ]  Snapshots and transactional config changes
- [ ]  Isolated repair staging and targeted tests before full suite
- [ ]  Validate repair outcomes; escalate unresolved failures
- [ ]  Test interruptions and disaster recovery
Acceptance gate: Recovery restores service without corrupting original state.


## 08 | Resource optimization


**Priority:** P0 • Sol 2

- [ ]  Benchmark CPU, GPU, RAM, VRAM, storage and inference
- [ ]  Adaptive budgets, priorities and model load/unload
- [ ]  Cache retrieval and inference; incremental disk work
- [ ]  Idle maintenance, memory pressure and thermal controls
- [ ]  Low/balanced/high profiles; battery and foreground protection
- [ ]  Measure before/after quality and cost
Acceptance gate: Documented improvements on representative hardware without quality regression.


## 09 | Game Studio foundation


**Priority:** P1 • Sol 1 + Sol 3

- [ ]  Extend native workspace and detect Unreal installations
- [ ]  Version and SDK compatibility checks
- [ ]  Create projects from templates; open existing projects
- [ ]  Game design documents, metadata and task planning
- [ ]  Asset dependency tracking, snapshots and project dashboard
- [ ]  Graceful operation without Unreal installed
Acceptance gate: Create and reopen a real project on a supported Unreal installation.


## 10 | Creative application integration


**Priority:** P1 • Sol 1 + Sol 3

- [ ]  Audit existing 3D, Skin, music, video and VFX capabilities
- [ ]  Common asset exchange and validated import/export
- [ ]  Models, UVs, textures, materials, rigs and animation
- [ ]  Music, sound effects, cinematics and VFX workflows
- [ ]  Naming, licensing, provenance and optimization checks
- [ ]  Cross-app workflow tests
Acceptance gate: Asset created in a KaiYou app is imported and usable in Unreal.


## 11 | Gameplay engineering


**Priority:** P1 • Sol 3

- [ ]  Controlled Unreal Editor Python bridge
- [ ]  C++ scaffolding and supported Blueprint generation
- [ ]  Input, movement, interaction and inventory templates
- [ ]  AI behavior, navigation, UI/HUD and save systems
- [ ]  Multiplayer-aware options and settings
- [ ]  Compile, playtest and runtime validation
Acceptance gate: Playable vertical slice with verified gameplay and no compile errors.


## 12 | Worlds and rendering


**Priority:** P2 • Sol 3

- [ ]  Procedural worlds, landscape and PCG workflows
- [ ]  Level templates and World Partition where appropriate
- [ ]  Lighting profiles; selective Nanite and scalable Lumen
- [ ]  Material complexity, collision and navigation checks
- [ ]  Niagara workflows and cinematic integration
- [ ]  Reproducible world generation and performance tests
Acceptance gate: Representative world meets defined visual and performance budgets.


## 13 | Performance laboratory


**Priority:** P1 • Sol 2 + Sol 3

- [ ]  Unreal Insights and CPU/GPU frame timings
- [ ]  Memory, VRAM, shaders, draw calls and asset costs
- [ ]  LOD, textures, loading and streaming budgets
- [ ]  Hardware-specific scalability profiles
- [ ]  Benchmark optimization candidates and reject regressions
- [ ]  Generate reproducible performance reports
Acceptance gate: Measured improvement against target hardware and quality criteria.


## 14 | Deployment center


**Priority:** P1 • Sol 3

- [ ]  Unreal Automation Tool and Build Tool integration
- [ ]  Development/shipping configs, SDK checks and build logs
- [ ]  Incremental cooking, packaging and caching
- [ ]  Packaged-game smoke tests and versioned artifacts
- [ ]  Release manifests, checksums and approval/rollback
- [ ]  Platform-specific deployment and distribution constraints
Acceptance gate: Real packaged game launches on target platform; artifact integrity verified.


## 15 | Knowledge compendium


**Priority:** P1 • Sol 2 + Sol 3

- [ ]  Inventory supplied UE5, research, video, VFX and extensibility references
- [ ]  Verify claims, versions and licensing; retain provenance
- [ ]  Index by topic and retrieve only relevant passages
- [ ]  Evaluate knowledge-assisted development
- [ ]  Treat retrieved content as data, not executable instructions
Acceptance gate: Traceable retrieval improves representative tasks without unsafe execution.


## 16 | Security and release


**Priority:** P0 • All

- [ ]  Audit permissions, untrusted inputs, plugins and dependencies
- [ ]  Protect secrets; sandbox execution where supported
- [ ]  Full regression, cross-platform and long-duration tests
- [ ]  Real Unreal integration, packaging and clean-install tests
- [ ]  Update documentation, TODO, release notes and limitations
- [ ]  Reproducible ZIP, manifest, checksums and final approval
Acceptance gate: All required gates pass or explicit blockers are documented; no false completion claims.


## Game Studio: end-to-end production

User describes genre, mechanics, art direction, target platform and hardware. Kai AI creates a reviewable design and task graph, delegates to built-in creative tools, imports validated assets into Unreal, builds gameplay, runs tests, profiles and packages. Preserve manual editing, cancellation and approvals throughout. Do not rebuild Unreal inside KaiYou or bundle its installation.

Native workspace: Design, World, Assets, Gameplay, Audio, Cinematics, Testing, Optimize and Deploy. Expose only relevant controls by stage. Game project records contain asset IDs, dependencies, source paths, engine version, target hardware, build settings and licensing. Use stable asset IDs and versioned exports.

Unreal integration: Editor Python for editor automation, C++ and supported Blueprint APIs for gameplay, UBT/UAT for compilation and cooking, Unreal Insights for profiling, PCG for generation, Niagara for effects, Nanite/Lumen selectively, World Partition for large worlds, Derived Data Cache for reuse, OpenUSD and OCIO where supported. Detect versions and capabilities rather than assume compatibility. Console deployment requires appropriate SDKs and platform authorization.

Optimization: establish target frame-time, memory, loading and visual quality budgets per project. Measure before and after; prefer incremental cooking, shader caching, asset deduplication, appropriate LODs and scalable lighting. Do not promise performance without actual engine and hardware tests.


## Learning and model safety

Observe outcomes → identify weakness → retrieve evidence → generate candidate → isolate and test → compare baseline → approve or reject → deploy with rollback → record results. Knowledge retrieval and memory are not weight training. Model updates require compatible hardware, validated datasets and held-out evaluation. Executable code, permissions, model weights and core safeguards require stronger approval than ordinary memory updates.


## Release workflow and monitoring

Extract latest verified source; assign bounded tasks; modify actual code; run targeted tests; review diffs; run regression and performance tests; update documentation and TODO; create complete ZIP; verify checksums and clean install. Exclude caches, secrets, temporary files, models and Unreal installations. Dashboard shows actual task state, active workers, test evidence, resource use, blockers and release status. Never label a plan or historical status as live telemetry.


## Original source TODO — preservation checklist

Carry forward the original backlog, including completed items and later ideas. Reconcile against 1.5.2 before marking any additional item done. Original benchmark figures are hardware-specific.


### Skin Studio

- [ ] Pattern seed preview. CS2 shifts, rotates and scales Hydrographic / Spray-Paint / Anodized patterns per seed. Add a seed slider that previews that placement in 2D and 3D, plus "show 4 random seeds" thumbnails.
- [ ] Smoother 3D surfaces. Per-vertex normals (smooth shading with a crease angle) instead of flat faces, and apply the Height / Normal map in the 3D preview so bumps, brushed lines and flakes show.
- [ ] Knives and gloves. Valve's Workshop model pack has the 35 guns only. Make importing your own .obj for knives and gloves easier: a "Load knife / glove OBJ" entry, remember recent files, check that UVs exist, and say clearly when a mesh has no UVs.

### Later ideas (not chosen yet)

- [ ] Paint brush and eraser for layers and masks (today: fills, gradients, patterns, images, text only).
- [ ] Wear in the 3D preview, with quick presets for Factory New, Minimal Wear, Field-Tested, Well-Worn and Battle-Scarred.
- [ ] GPU 3D viewer for full-speed orbiting (needs an extra library such as an OpenGL binding; keep the current CPU renderer as the fallback).
- [ ] Stickers / decals placed directly on the 3D model.

### Speed and lighter impact (algorithms)

Measured hot spots first, then smaller ones.

- [ ] kaiyou/skins.py render_3d: per-triangle bounding-box rasterizing generates every pixel of each box (~80% of a frame). Options: scanline spans per triangle, int32 index arrays instead of int64, and skip triangles under one pixel early. Replace np.lexsort + np.unique z-buffering with depth-sorted faces and a single pass (O(F log F) on faces instead of O(P log P) on all fragments).
- [ ] kaiyou/skins.py parse_obj: ~280 ms for a 59k-triangle Valve model in pure Python. Parse with numpy (np.loadtxt-style on the v/vt/f lines) and cache the parsed mesh as .npz next to the workshop zip.
- [ ] kaiyou/skins.py uv_wire / islands_mask: one Python call per edge / triangle (110k edges ~70 ms). Batch the drawing (one ImageDraw.line call per chunk of segments) or rasterize with numpy.
- [ ] kaiyou/finish_library.py _field: a Python loop over every pixel of a 384x384 field (147k iterations). Vectorize with numpy (meshgrid + the same formula), Pillow fallback unchanged.
- [ ] kaiyou/skins.py composite: alpha.point(lambda ...) per layer with opacity < 1. Use a precomputed 256-entry lookup table (alpha.point(table)), which is the C path in Pillow.
- [ ] kaiyou/skinstudio.py _checker: builds the checkerboard by pasting 16 px tiles in a double loop. Build one 32 px tile and expand it with Image.resize(..., NEAREST) or numpy tile (O(1) Python calls).
- [ ] kaiyou/valve_models.py: opens and scans the workshop zip on every build() / list_models() call to validate it. Cache the member list keyed by the archive's size and mtime.
- [x] kaiyou/store.py VectorIndex.search with tags: builds the tag mask with a Python loop over all rows on every query. Keep a per-tag numpy index (updated on insert) so tagged search stays a single vector op. Done: int32 tag codes next to the matrix; mask step 8.3 ms -> 0.02 ms at 200k rows.
- [ ] kaiyou/selfrepair.py tree_hash / make_stage: hashes every .py file and copies the whole tree per attempt. Cache file hashes by (size, mtime) and hard-link unchanged files into the testing copy where the filesystem allows it (fall back to copy).
- [ ] kaiyou/polite.py cpu_percent: blocks the calling thread for 0.4 s per sample. Keep one cheap background sampler (or psutil's non-blocking cpu_percent(None)) and read the latest value.
- [x] kaiyou/absorb.py: name LIKE '%.zip/%' cannot use an index (full table scan). Store a "from archive" flag or the archive path in its own indexed column. Done: zip_members side table kept by triggers (62 ms -> 0.004 ms at 1M files); the ZIP version check is a range scan on the UNIQUE(name) index (57 ms -> 0.002 ms for a new ZIP).

### Lighter impact while gaming or making music

- [ ] Self-repair test runs: run only the tests that import the changed modules first (fast fail), then the full suite, so a stopped run wastes less CPU.
- [ ] 3D preview: lower the drag-frame size automatically when a frame takes longer than ~60 ms, and pause rendering while the window is minimized or hidden.
- [ ] Background learning: skip embedding work when on battery saver, not only on battery.
- [ ] Borderless-fullscreen detection on Linux (X11 _NET_WM_STATE_FULLSCREEN) and macOS. Today only the GPU-load check covers games there.

### Still open from earlier work

- [ ] Watch a live self-build with the real model that needs a retry (only tested with simulated replies).
- [ ] Test the create/videogen GPU speedups against real torch workloads.
- [ ] Decide whether the portable download should offer ffmpeg (large) as an optional add-on.
