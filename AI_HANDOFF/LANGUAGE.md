# Should KaiYou move to Rust (or another language)?

Short answer: not the app as a whole. Keep Python for the app, keep heavy math in numpy/C libraries, and only
move a piece to a compiled language when a measurement shows Python is the bottleneck and numpy can't fix it.

## Where KaiYou's time actually goes
Measured 2026-12-19 on the 2-core Linux build machine (slower than a desktop PC). One test mesh: 59,168 triangles.

| Work | Time | What limits it |
|---|---|---|
| Chat reply | seconds | The local LLM (Ollama, already C++/CUDA). Python adds well under 1%. |
| Image / video generation | seconds to minutes | PyTorch/diffusers kernels on the GPU. Already native. |
| Video export | depends on length | FFmpeg encoders (NVENC/AMF/QSV/CPU). Already native. |
| Skin Studio 3D preview frame, 800x600 | 204 ms before, **143 ms now** (73 ms while orbiting) | numpy sorting of pixel fragments |
| Load a 59k-triangle OBJ | 166 ms, once per model | pure-Python text parsing |
| UV island mask / wireframe, 1024 px | 61 / 46 ms, once per model | one Pillow call per triangle |
| Finish generator field, 384 px | 42 ms | per-pixel Python loop |

Everything users wait on for long already runs in native code (Ollama, PyTorch, FFmpeg, SQLite). A Rust rewrite
of the 35,000 lines of app code would not make any of those faster, would take months, and would lose the
self-repair and plugin features, which depend on KaiYou being able to read, test and patch its own Python.

## What was changed now
- The 3D preview's depth test now uses one integer sort instead of two float sorts plus a unique pass:
  30% faster per frame (204 -> 143 ms; orbit frames 108 -> 73 ms). Output matches the old renderer on all but
  0.004% of pixels (ties at equal depth).

## Where a compiled language would pay off (in order)
1. **3D preview on the GPU.** The real fix for smooth orbiting is drawing with the graphics card (an optional
   OpenGL binding such as moderngl), keeping today's CPU renderer as the fallback. Expected: 60+ fps. This is a
   library choice, not a language change.
2. **A small native helper, only if still needed.** If a CPU path must get faster than numpy allows (for example
   the triangle rasterizer), write that one function in Rust (PyO3 + maturin) or C, ship prebuilt wheels for
   Windows/macOS/Linux, and keep the numpy version as the fallback so a missing binary never breaks KaiYou.
3. **Packaging, not rewriting.** The bigger win for "anyone can use it" is a one-file installer so users don't
   need Python installed: Nuitka (compiles Python to C) or PyInstaller. Self-repair and plugins would then need
   a writable source copy next to the executable.

## Not worth it
- Rewriting the GUI, commands, learning, storage or updater in Rust: they spend their time waiting on the
  user, the disk, the network or the LLM.
- Go, C#, or Electron: a full rewrite with no speed gain where it matters, and Electron breaks the "no web GUI,
  light on resources" rule.
