# CPU rasterizer benchmark

Measures candidate generation and stable depth selection for projected synthetic Skin Studio meshes. The benchmark checks exact pixel IDs, face indices, quantized depth, and interpolation weight bits against the NumPy reference, then reports medians and peak traced allocations for the raster stage. Projection and shading are outside the measurement.
Run from the repository root on 64-bit Windows with KaiYou's Python dependencies and a Rust MSVC toolchain. This pilot uses local build outputs and has no runtime integration.

    $rasterDll = Join-Path ([System.IO.Path]::GetTempPath()) 'kaiyou-raster-benchmark.dll'
    rustc -O --crate-type cdylib -C panic=abort -C link-arg=/noentry -C link-arg=/nodefaultlib -C link-arg=msvcrt.lib dev/evaluations/raster/raster.rs -o $rasterDll
    python dev/evaluations/raster/benchmark.py $rasterDll

If using LLVM and MinGW on Windows, add `-C linker=lld-link` and replace `-C link-arg=msvcrt.lib` with `-C link-arg=C:/msys64/mingw64/lib/libmsvcrt.a`.
