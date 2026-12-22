# Choosing a language for a subsystem

Choose the smallest change that improves a real task. Measure the current implementation first. Keep the Python entry point stable when moving computation behind a native library or worker.

| Workload | Current approach | When to consider an alternative |
| --- | --- | --- |
| Chat, learning, commands and plugins | Python orchestrates local services and SQLite | Separate provider latency, indexing and Python overhead. Preserve plugin and self-repair access to source. |
| Desktop windows | Python and Tk with bounded callbacks | Measure input delay and redraws first. Consider C#/.NET for a dedicated native tool if platform support and maintenance justify it. The desktop UI remains native. |
| Skin Studio rasterization | NumPy and Pillow | Compare a small Rust or C++ kernel, or GPU drawing, with the CPU path. Keep a fallback when a binary or driver is missing. |
| Video, audio and generation | FFmpeg, library kernels and worker processes | Profile decoding, transfer, encoding and cancellation. Use CUDA only where supported. Keep CPU and other hardware paths available. |
| Developer tools and external agents | Python scripts, JavaScript checks and external tools | Consider TypeScript for tooling or an existing Go CLI for an integration when it reduces maintenance. Keep application permissions in KaiYou. |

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

Measure complete frames during orbit and stationary previews, then compare those measurements with the raster pilot. For chat, separate first-token latency from GUI redraw and keystroke delays. Use the [evaluation guide](../../dev/evaluations/README.md) to reproduce the relevant checks. Keep experimental build products outside the source tree.
