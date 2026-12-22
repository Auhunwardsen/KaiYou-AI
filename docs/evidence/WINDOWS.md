# Windows verification and handoff

All results here were measured on one Windows test PC. KaiYou also imports and starts on Linux in the automated tests (`tests/test_universal.py`); macOS and real non-NVIDIA GPUs are not yet tested on hardware.

## Recorded device run

For current automated checks, use the [test guide](../development/HOW_TO_WORK.md). The counts below come from earlier hardware runs.

See [On-device verification](ON_DEVICE.md), [GPU tests](GPU_VIDEO.md), [FL validation](FL_VALIDATION.md) and [regression results](../history/REGRESSION.md). The updated run reached 295 distinct passes with two skips. The sections below preserve the earlier baseline.

## Original Windows results

294 distinct tests passed across the Windows runs. Two were skipped. The Linux activity test is platform-specific and the ZIP image recognition test needs Tesseract. Three center tests and 35 core and GUI tests passed. The remaining group initially passed 246 tests with 12 skips. Ten of those skips passed after adding FFmpeg and psutil. The targeted rerun also repeated one passing Pillow case. The nested Blackhole suite passed and the vendored engine files match the source backup byte for byte.

## Running and maintaining the suite

Use the root START HERE.md for launch instructions. This source handoff keeps version 1.2.0 so that local update checks still match the original release. The native dashboard lives in kaiyou/dashboard.py and reads worker reports through kaiyou/center.py. It refreshes while open and pauses polling when minimized. Workers publish independently through dev/report.py. No browser server is needed.

The startup GPU notice runs on the GUI service thread and posts its result to the main window. A first run saves a hardware fingerprint silently. Only a later change triggers the notice. FL Companion can run separately. Its export reporting requires the sibling kaiyou-app directory. Export preferences appear after three successful exports for that area.

## Reproducing the checks

Use a disposable Python 3.12 environment with Tk on Windows. Run these PowerShell commands from kaiyou-app. The short temporary folder avoids Windows path length failures and file replacement errors seen with redirected temporary folders. Use a local writable location. Test in a clean copy because the analysis tests regenerate fixtures.

    python -m pip install pytest pillow numpy requests mido psutil imageio-ffmpeg
    $env:TEMP = (New-Item -ItemType Directory -Force ..\..\test-temp).FullName
    $env:TMP = $env:TEMP
    $env:KAIYOU_HOME = Join-Path $env:TEMP "isolated-home"
    python -B -m pytest -q tests/test_center.py
    python -B -m pytest -q tests/test_core.py tests/test_skins.py tests/test_gui.py
    python -B -m pytest -q -rs tests --ignore=tests/test_center.py --ignore=tests/test_core.py --ignore=tests/test_gui.py --ignore=tests/test_skins.py

Make ffmpeg.exe available on PATH for the media tests. The verification used the executable from imageio-ffmpeg in an isolated Python runtime. The GUI tests open temporary windows. The mock service binds to localhost. The plugin test uses a temporary Git repository. Run the groups separately. A combined sandbox run encountered a native Windows exception during Tk updates and Git could not start its local shell. Both passed in the dedicated Windows run. Windows fixtures use a temporary user profile, a portable ELF sample, a fake Blender process and simulated link entries when Windows denies symlink creation. The process termination check uses a spy.

Run python dev/capture_center.py to regenerate the two demo screenshots with Pillow 13. Run python package.py from the suite root to rebuild the handoff. The script checks the archive before replacing the previous output. Distribute the Live Handoff ZIP alone. The original release ZIP, recovery copy, temporary runtime, logs and test data outside the suite folder are excluded.

## Original checklist before the on-device run

- Run setup on a clean Windows installation and check Ollama, actual hardware detection and a GPU swap. Rendering with GPU pipelines, Blender, and hardware encoders still needs real workloads.
- Try the FL Studio watcher and a real MIDI export. Check /learned and the dashboard after three exports. Test Skin Studio with a user-supplied mesh.
- Compile the optional Craft UI patches in their matching upstream projects. Those source trees are absent here. No patches were applied to installed software.
- Keep Blackhole and HexBin intact. Review the original 02_STATUS_AND_TODO.md for longer-term work.
