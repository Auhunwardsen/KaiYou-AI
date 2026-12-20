# On-device verification

Measured on one test PC, not a target spec: a Windows PC with an i7-13700K, 32 GB RAM and a 10 GB GeForce RTX 3080. KaiYou identified the CUDA backend. Results apply to this machine only.

## 3D rendering

The portable Blender 4.5.3 LTS ZIP was checked against the official SHA-256 manifest. Cycles selected only the RTX 3080 using OptiX. It rendered the original controller at 960 by 720, 16 samples in 6.41 seconds including image saving. KaiYou independently ran the validated source through its model3d path, generated the Workbench preview, and exported GLB and OBJ. This tests a hand-written model script. Prompt-to-script generation still needs an Ollama model.

![OptiX controller render](../../Screenshots/KaiYou%20-%20Cycles.png)

With Blender on PATH, run the following from kaiyou-app to repeat the benchmark. The sample is created entirely by dev/pad_controller.py. The Cycles benchmark requires an NVIDIA GPU and exits if neither OptiX nor CUDA is available.

    blender --background --factory-startup --python-exit-code 1 --python dev/cycles_check.py -- controller.png

In KaiYou use /model3d run followed by the full path to dev/pad_controller.py. The portable Blender executable stays outside the ZIP. Add its directory to the current shell PATH to repeat the export on a system without a Blender installation.

## Local learning

Live Command Center.bat uses a separate profile under %LOCALAPPDATA%\KaiYou\Live. The live process checks the suite guides once a minute and indexes changed Markdown from the handoff and kaiyou-app/docs plus the two app READMEs and START HERE. No personal music libraries or chat folders are selected. The live launcher disables background web learning. Closing the window ends its scans. Searchable data persists locally and is excluded from the ZIP.

The local keyword index and Blackhole recall work without Ollama. The seed command stores selected guides as deduplicated reference material. It does not train model weights. Use the same profile for worker reports, search and recall. In PowerShell from kaiyou-app run the following with a working Python 3.12 installation.

    $env:KAIYOU_HOME = "$env:LOCALAPPDATA\KaiYou\Live"
    python -m kaiyou.seed_guides
    python -c "from kaiyou import absorb; print(absorb.run('recall', 'NVENC')['text'])"

The normal app uses a different data folder by default. To query the live profile in the full app, close the standalone window first and start the app in that same PowerShell session with python -m kaiyou.app. Use /knowledge, /search and /recall. The GUI and service for the full app are separate from the standalone dashboard. Do not run two copies of the standalone dashboard against the same profile.
