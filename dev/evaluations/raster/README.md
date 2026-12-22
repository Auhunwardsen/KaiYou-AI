# CPU rasterizer benchmark

Measures candidate generation and stable depth selection for projected synthetic Skin Studio meshes. The benchmark checks exact pixel IDs, face indices, quantized depth, and interpolation weight bits against the NumPy reference, then reports medians and peak traced allocations for the raster stage. Projection and shading are outside the measurement.
Run from the repository root on 64-bit Windows with KaiYou's Python dependencies and a Rust MSVC toolchain. This pilot uses local build outputs and has no runtime integration.

    $rasterDll = Join-Path ([System.IO.Path]::GetTempPath()) 'kaiyou-raster-benchmark.dll'
    rustc -O --crate-type cdylib -C panic=abort dev/evaluations/raster/raster.rs -o $rasterDll
    python dev/evaluations/raster/benchmark.py $rasterDll

The default build uses the Rust standard library and the MSVC runtime selected by the toolchain. Do not suppress the default libraries on the hosted Windows runner. If only LLVM and MinGW import libraries are available with the Windows MSVC Rust target, use the isolated minimal runtime build instead.

    rustc -O --crate-type cdylib --cfg minimal_crt -C panic=abort -C linker=lld-link -C link-arg=/noentry -C link-arg=/nodefaultlib -C link-arg=C:/msys64/mingw64/lib/libmsvcrt.a dev/evaluations/raster/raster.rs -o $rasterDll
    python dev/evaluations/raster/benchmark.py $rasterDll --check-only

## Local pilot evidence

On 2026-12-22 the benchmark at `c17be73` ran on an Intel Core i7-13700K, Windows x64 build 26300, Python 3.11.9, NumPy 2.2.3 and Rust 1.80.1. The build used the LLVM and MinGW fallback above. The reference and Rust outputs matched across five synthetic meshes, three views and both culling settings (30 cases).

| Input | NumPy median | Rust median | Stage speedup |
| --- | ---: | ---: | ---: |
| 400 × 300, 288 faces | 6.02 ms | 2.47 ms | 2.44× |
| 400 × 300, 3,200 faces | 9.26 ms | 3.31 ms | 2.80× |
| 600 × 450, 4,608 overlapping faces | 64.67 ms | 11.73 ms | 5.52× |

Each path ran 15 times per timed input after parity checks, alternating which ran first. These are single-machine results for projected geometry. `tracemalloc` misses some native allocations and cannot establish total RAM or VRAM use. T-48 still needs full-frame and input measurements under the [language policy](../../../docs/architecture/LANGUAGE.md).

Pass `--check-only` after the DLL path to run only the exact comparisons. Full Windows CI builds into the runner temporary directory and checks correctness without enforcing machine-specific timings. The application does not load this DLL.
