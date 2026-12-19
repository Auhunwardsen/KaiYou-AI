# Status, unfinished work and ideas (2026-12-18, version 1.2.0)

## Current on-device update

Read ON_DEVICE.md, GPU_VIDEO.md, FL_VALIDATION.md and REGRESSION.md before the historical notes below. Real hardware checks now cover OptiX, NVENC, CUDA inference with small test weights, FL Studio WAV rendering, Companion MIDI and audio generation, Blackhole recall and native desktop refresh. Remaining gaps include a production diffusion model, text-to-video inference, prompt-to-script through Ollama, real CS2 meshes, alternate GPUs and Craft UI builds.

## Original automated results

See [Windows verification](../reference/WINDOWS.md) for the updated build.
- 290 pytest tests pass, 2 skipped (`python3 -m pytest -q tests/` in `kaiyou-app/`).
- GUI tests pass under a virtual display (needs tkinter; see file 05).
- Fuzz run: 99 commands x 10 hostile inputs, 0 crashes (about 15 risky commands skipped: timer, update, clean, optimize, doctor, install, revert).
- `evolve.validate_install()` reports 116 commands loading.
- No emojis left in the Python source of either app.

## Built but NEVER run on real hardware
- Image generation with real diffusers on a GPU (all paths mocked). Specifically untested: TAESD decode, prompt-embedding reuse, SDXL VAE upcast, offload hooks when switching pipelines, FLUX NF4 load.
- DirectML, ROCm-on-Windows, XPU, MPS backends.
- Windows registry / PowerShell / wmic hardware probes on a real PC.
- AMD AMF and Intel Quick Sync encodes (NVENC logic is the same code path, but no real encode was run).
- Real Blender for `/model3d` (mocked).
- Real Ollama (a mock is used in tests).
- The batch installers on Windows 11.
- Skin Studio with a real CS2 weapon .obj (no Valve models bundled; the user supplies them).
- Pip index names (cu128, rocm6.4) and AMD wheel URLs came from docs and may have moved.

## Craft app patches (in `Craft Patches/`)
- FilmCraft 0001 export presets and 0002 engine changes: compiled and tested (219 export tests, 1493 engine tests; 2 failures that also fail without the patches).
- FilmCraft 0003 UI patch and the PhotoCraft Content Creation patch: written, NOT compiled (slow build on 2 cores). If `cargo check -p filmcraft-ui-egui` fails, drop 0003.
- Not applied to the user's installed Craft apps. Nothing was pushed or opened as a PR.
- Not done: HEVC/AV1 creator presets in FilmCraft, a built-in TGA export preset in PhotoCraft.
- There is no Blender-like Craft app. TextureCraft (3D texture painting) is registered in `craft.py`, but its Windows release asset was never confirmed. Blender itself is driven by `/model3d`.

## Live handoff changes
- The native /center view shows service activity and optional worker reports. Use kaiyou-app/dev/report.py to publish status. The original HTML file was absent from both supplied archives.
- The What I learned tab refreshes alongside the activity feed. Skin Studio and FL Companion now contribute export events.
- The GUI queues create.startup_check() on its service worker. The existing idle fallback remains.
- Removed the unused model3d variable. Use /video for editing and /makevideo for generation.

## Ideas the user raised (some done, some open)
Done: custom icons, settings and UI scale, accent colors, any-GPU video encoding, export presets and frame rates, Skin Studio, 3D via Blender, local video and image generation, learning layer, command center.
Open or partial:
- A Blender-like application inside the Craft family (answered with `/model3d` plus TextureCraft; a native one does not exist).
- "Allocate 1% of the internet" learning: implemented as webmind with a 1% bandwidth and daily cap, approved sources only. Worth tuning with real use.
- subYous (background learners): exist as webmind/absorb/evolve idle jobs; the idea of many small specialist learners is only partly realized.
- Windows debloat "backed by studies": `/optimize` cites research; the evidence list should be kept current.
- Making the learning layer drive more decisions (model choice, default presets per task, idle scheduling).
- Self-updating/building/removing features (`evolve.py`) needs a real-world soak test.

## Suggested next steps, in order
1. Run KaiYou on the user's Windows PC; run `/doctor`, `/hardware`, `/create setup` and report failures.
2. Try one real image, one `/makevideo`, one `/model3d` with Blender installed.
3. Compile the two untested UI patches on Windows.
