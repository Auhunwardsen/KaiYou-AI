# Architectural decisions

These decisions govern future integration. [Features](FEATURES.md) records the running system. [Project vision](PROJECT.md) explains the goal.

## Reading these decisions

These are constraints on future changes. Check [current capabilities](FEATURES.md) before describing any decision as shipped. The [roadmap](ROADMAP.md) identifies the evidence required to close each gap. When a decision changes, update affected guides and tests in the same revision and retain historical evidence under its original scope.

## D-01 — KaiYou owns the control flow

KaiYou owns intelligence, reasoning, model management, planning, memory and orchestration. Models propose actions. KaiYou enforces permission, resource limits and cancellation, and verifies outcomes. Shared model capacity prioritizes foreground work. Specialist media engines remain tools.

## D-02 — Retire Ollama completely

Build an independent inference integration for KaiYou and NOCA. Remove required and optional Ollama runtime paths, setup prompts, model pulls, probes, configuration dependencies and compatibility assumptions from the finished product. Keep historical evidence identifiable. Existing installations still use Ollama during the transition.

Model weights, inference engines and application control have different roles. The replacement runtime, embedding model and exact deployment mode remain open. Nemotron is a candidate. Evaluate tool behavior, streaming, cancellation, resource release and offline operation before selecting defaults.

## D-03 — NVIDIA NOCA is a core execution component

Target full NOCA for authorized computer interaction and execution alongside direct APIs. KaiYou selects the route, scopes observations and actions, supplies access to independent inference and checks resulting state. A prior success never grants fresh permission. Begin with synthetic tasks on an isolated target. Retain usable local tools when an interaction target is unavailable. No live NOCA integration ships today.

NOCA Lite is optional. Consider it only for a bounded task where it improves latency, resource use or reliability over the available routes under the same permission and verification rules. Require no Lite installation, startup dependency or automatic fallback. KaiYou’s current `/lite` model setting is separate.

## D-04 — Knowledge survives provider changes

Preserve source records, preferences, provenance, permissions, corrections and verified procedures. Rebuild derived indexes when the embedding identity or dimensions change. Do not treat a vector, model reply or generated report as the primary record. Restrict automatic guides to explicitly approved current user and application documents. Keep proposals and release history outside automatic recall.

## D-05 — Choose languages by measured workload

Keep orchestration and desktop behavior stable while profiling. Evaluate native kernels, workers, platform adapters and accelerators independently. Include transfer costs, cancellation, output parity, memory and fallback behavior. The [language guide](docs/architecture/LANGUAGE.md) defines the evidence for a change.

## D-06 — One authority for each kind of information

Use the [documentation index](docs/README.md) to locate the owner of each subject. Only [AGENTS.md](AGENTS.md) governs contributors. The [ledger](task_ledger.json) owns task state, [TODO](TODO.md) gives the active order and the [changelog](CHANGELOG.md) records changes. Preserve superseded work on [retired](https://github.com/Auhunwardsen/KaiYou-AI/blob/retired/RETIREMENT.md) before removal.

## D-07 — Make KaiYou Hub the shared project workspace

The visual redesign starts with the entire Hub and extends across KaiYou-owned applications. Organize navigation around user goals and active projects. Preserve advanced command access, legacy behavior and approval checks while reducing competing entry points.

Game Maker belongs in the Hub. Unreal Engine is the intended external editor and runtime target. Keep project context, asset approval, progress and recovery in KaiYou. Preserve the current Godot starter path. Blackhole-backed reuse and virtual compute are optimization candidates. Compare them with serial execution under real hardware limits before expanding heavy concurrency. See [rollout and acceptance](ROADMAP.md).
