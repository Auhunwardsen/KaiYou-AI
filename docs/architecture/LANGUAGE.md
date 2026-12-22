# Choosing a language for a subsystem

Choose the smallest change that improves a real task. Measure the current implementation first. Keep the Python entry point stable when moving computation behind a native library or worker.

## Implementation and candidate boundaries

Paths below are relative to `kaiyou-app/kaiyou/` unless marked otherwise. The middle column describes this checkout. The last column guides experiments under [D-05](../../DECISIONS.md). Candidate languages add no installation requirements.

| Area and task | Current code | Decision and measurement |
| --- | --- | --- |
| Reasoning, permissions and sub-agents (T-12, T-42) | Python in `service.py`, `agent_runtime/`, `workers.py` and `approvals.py` | Keep routing, budgets, approvals and verification in KaiYou. Separate scheduler wait from inference time. Check cancellation and plan isolation. |
| Knowledge and Blackhole (T-42, T-44) | Python, SQLite and the versioned `hexstore.py` alongside the vendored Blackhole engine | Measure lookup and write latency, recall and memory before changing storage. Preserve record versions and profile isolation. Rebuild derived indexes independently of model changes. |
| Inference (T-45) | Python `inference.py` provider contract and current Ollama adapter in `llm.py` | Compare independent engines behind the provider, including a C++ backend candidate. Measure cold and warm first token, streaming, embeddings, cancellation and release of memory. Retire Ollama completely. |
| Computer interaction (T-46, T-47) | Python application bridges such as `studio_bridge.py`. NOCA has only a synthetic transcript fixture here. | Prefer reliable direct APIs. Use full NOCA as the planned computer agent behind a bounded interface. Keep upstream Go or Python work external. Follow [D-03](../../DECISIONS.md) for optional Lite evaluation. |
| Desktop graphics (T-22, T-48) | Python/Tk, `ui/event_pump.py`, `skeletons.py` and `worldtree.py` | Profile input-to-paint latency and dropped frames during streaming at 125% and 150% scaling. Keep UI updates on the Tk thread. |
| Skin Studio (T-09, T-48) | Python, NumPy and Pillow in `skins.py` and `skinstudio.py` | Test Rust for pixel selection first. Compare C++ or GPU paths only if whole-frame results justify another implementation. Keep NumPy as the reference and fallback. |
| Audio, video and generation (T-09, T-47, T-48) | Python workers, FFmpeg and native library kernels. FL Companion uses Python and `.pyw` launchers. | Separate decode, device transfer, generation and encode time. Count foreground audio underruns. Check CPU fallback and device loss before preferring CUDA on supported hardware. |
| Platform tools (T-19) | Python adapters such as `winplace.py` and Windows batch launchers. `tools/KaiYouDecompile.java` is a Ghidra script. | Keep platform dependencies behind capability checks. Evaluate C#/.NET only for a measured Windows integration gap. Keep analysis tools isolated. |
| Project board and automation | Repository `project-board/` uses Python, HTML, CSS and JavaScript. Node checks browser behavior. | Keep browser code in the board. Consider TypeScript only for a demonstrated maintainability gain. Keep development toolchains out of application startup. |

## Application experiments in priority order

These are design options for when application work resumes. T-42 remains first in [the active queue](../../TODO.md). The order below ranks language experiments only. Record the time spent inside each stage on the same input before committing to a port.

### 1. Test a small Rust kernel in Skin Studio

Start with pixel selection in `skins.py`. The [Windows pilot](../../dev/evaluations/raster/README.md) matched 30 configurations and measured a 2.44× to 5.52× improvement for that stage alone. Keep scene editing, camera controls and presentation in Python. Time projection, copying, selection, shading and display separately on the same orbit trace. Include still frames, overlapping faces, depth ties and the slowest supported machine.

For example, if selection accounts for 20 ms of a 100 ms frame, a 4× improvement saves 15 ms before additional costs. A 16 ms copy would erase the gain. Keep NumPy if the complete frame or input response regresses. A graphics API or shader experiment only makes sense if enough work stays on the device.

### 2. Profile interactive and creative applications

| Application | Keep in place | Experiment only if the measured cost warrants it |
| --- | --- | --- |
| Hub, Dashboard and World Tree | Python/Tk window lifecycle, themes, accessibility and event dispatch | Record redraw count and main-thread stalls while resizing. Reduce repeated layout and drawing before considering a platform-specific C# control. Verify keyboard focus and theme parity. |
| Chat and agent progress | Python streaming and `ui/transcript.py` text and link semantics | Replay a fixed long response without a model. Time Markdown parsing separately from widget insertion. Test a Rust parser only if parsing dominates. Compare text, tags, link targets and cancellation. |
| FL Companion | Python MIDI composition, settings and export in `fl-companion/` | Profile `synth.py` and `render.py` on the same eight-bar preview. Try Rust for sample mixing if arithmetic dominates. Compare duration, clipping, sample output and foreground audio continuity. Preserve standalone operation. |
| KaiYou Editor | Python timeline and controls in `editor.py` with FFmpeg processing | Compare existing filters and codecs first. Consider C++ for a custom CPU filter or GPU processing for a chain that avoids repeated transfers. Check audio sync, quality, cancellation and partial exports. |
| Create and video generation | Python job control in `create.py`, `genclient.py` and `videogen.py` with isolated workers | Separate model load, inference, decoding and device transfer. Reuse accelerated libraries first. Consider custom GPU kernels only for residual compute on supported devices. Test interruption, memory recovery and CPU behavior. |
| Blender and 3D tools | Python validation and Blender `bpy` scripts in `model3d.py` | Separate process startup and rendering from mesh preparation. Test Rust or C++ only for costly geometry operations. Compare topology, UVs and exported assets. Preserve script validation. |
| Craft Studio | Python installation, checksum verification and rollback in `craft.py` | The [FilmCraft](../../Craft%20Patches/filmcraft/CHANGES.md) and [PhotoCraft](../../Craft%20Patches/photocraft/CHANGES.md) patches already target upstream Rust files. Test each against its documented base. A stored patch does not prove the installed app includes it. |

### 3. Choose service boundaries before new toolchains

- **Knowledge, study and agents.** Inspect SQLite query plans and profile HexStore access before considering Rust for bulk parsing. Split time waiting for a model lease in `agent_runtime/pool.py` from retrieval and execution. A faster parser cannot release a busy model slot. Preserve record identity, provenance, permissions and plan boundaries.
- **Inference and execution.** Compare independent runtimes through the same Python contract. A C++ engine can run as a separate process. Keep scheduling and model policy in KaiYou. An external Go component does not require a second KaiYou orchestrator. Test full NOCA against direct application APIs on identical disposable tasks.
- **Board, plugins and host tools.** Keep the Python board API and JavaScript client. Evaluate TypeScript when recurring schema mismatches justify a build step. Keep Java in the host script and prefer the supported host API for studio adapters. Test a missing host and an incompatible version.

For each experiment record the source revision, workload, baseline, candidate, correctness checks, resource costs, fallback and decision in the existing evaluation area. Update the ledger and relevant application guide after verified adoption.

## Cross-language contract

Keep stable Python callers. Specify a versioned request and result for a worker, including job identity, timeouts, cancellation, error mapping and resource cleanup. KaiYou checks permissions before dispatch and verifies results before recording success. A timeout after an external action requires checking state before retrying.

For a native array kernel, document shape, element width, strides, ownership and bounds. The experimental `ctypes` bridge passes contiguous arrays and caller-owned output. Validate sizes before crossing the boundary. Test malformed input in isolation. A missing or incompatible library must leave the reference path usable. Exercise both package layouts without developer toolchains.

## How a pilot earns integration

1. Pick a representative input and a slower machine. Record hardware, driver, software versions, warm-up and repetitions.
2. Measure end-to-end time, peak RAM and VRAM, and input latency during the task. Include conversion, copying and process startup.
3. Define the inputs, outputs, errors, cancellation and version compatibility across the boundary. Use a narrow library call for small predictable kernels and a separate worker when crash isolation matters.
4. Compare results with the existing path. Test missing binaries, interrupted jobs and fallback on supported platforms. Record where a candidate wins and where it regresses.

The [Rust raster pilot](../../dev/evaluations/raster/README.md) measures a subset of the CPU renderer on Windows. It checks pixel IDs, face indices, depth and interpolation against NumPy. It excludes projection and shading. A faster kernel alone cannot establish smoother interaction.

## Earlier performance measurements
Measured 2026-12-19 on the 2-core Linux build machine (slower than a desktop PC). One test mesh: 59,168 triangles.

| Work | Time | What limits it |
|---|---|---|
| Chat reply | seconds | Model inference dominated the reported case. Time Python overhead separately on the target device. |
| Image / video generation | seconds to minutes | PyTorch/diffusers kernels on the GPU. Already native. |
| Video export | depends on length | FFmpeg encoders (NVENC/AMF/QSV/CPU). Already native. |
| Skin Studio 3D preview frame, 800x600 | 204 ms before, **143 ms after optimization** (73 ms while orbiting) | numpy sorting of pixel fragments |
| Load a 59k-triangle OBJ | 166 ms, once per model | pure-Python text parsing |
| UV island mask / wireframe, 1024 px | 61 / 46 ms, once per model | one Pillow call per triangle |
| Finish generator field, 384 px | 42 ms | per-pixel Python loop |

The larger operations already delegate work to native libraries. Measure the remaining orchestration and transfer costs before choosing a new implementation. Any packaging change must preserve plugin loading and the separate testing copy used for self-repair.

## Earlier renderer optimization

- The 3D preview's depth test now uses one integer sort instead of two float sorts plus a unique pass:
  30% faster per frame (204 -> 143 ms; orbit frames 108 -> 73 ms). Output matches the old renderer on all but
  0.004% of pixels (ties at equal depth).

## Next measurements

Under T-48, record p50, p95 and p99 frame times, input delay, dropped frames and total process memory on identical scenes. Measure complete frames during orbit and stationary previews, then compare those measurements with the raster pilot. For chat, separate first-token latency from GUI redraw and keystroke delays. Use the [evaluation guide](../../dev/evaluations/README.md) to reproduce the relevant checks. Keep experimental build products outside the source tree.
