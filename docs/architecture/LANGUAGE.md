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
