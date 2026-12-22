# KaiYou

[![Main CI](https://github.com/Auhunwardsen/KaiYou-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Auhunwardsen/KaiYou-AI/actions/workflows/ci.yml?query=branch%3Amain)
[First session](START%20HERE.md) · [User guide](kaiyou-app/README.md) · [Documentation](docs/README.md) · [Roadmap](ROADMAP.md) · [Language choices](docs/architecture/LANGUAGE.md)

KaiYou is a local-first desktop workspace for projects that span research, creative tools and computer tasks. The Hub brings together a personal assistant, a searchable library, specialist reviewers and tools for images, video, 3D and music. Choose a profile to keep your conversations, preferences and learning records together.

For example, you can import session notes, recall a tempo without a model, ask two reviewers to check a mix plan and open FL Companion to build a MIDI pattern. You choose when to run each step. A review alone changes no project files.

| What you want to do | Available in this checkout | What you need |
| --- | --- | --- |
| Find a source or save a preference | Local search, imports, named preferences and profile history | A profile and files you choose |
| Ask for an explanation or review | Chat, source references and bounded `/team` reviews | A running Ollama server and suitable model today |
| Create or inspect an asset | Editor, Skin Studio, FL Companion and generation jobs | Tools vary by task. Blender, FFmpeg, models and drivers may be needed |
| Check what happened | Dashboard, World Tree, job status and journal entries | Inspect the actual output before relying on a result |

**Current boundary.** KaiYou has direct tools and limited agent workflows. Live NVIDIA NOCA control and the independent inference replacement are planned. See [Features and limits](FEATURES.md) for tested paths and simulations.

![KaiYou Hub with navigation and workspace](Screenshots/KaiYou%20-%20Hub.png)

## Start KaiYou

| What you have | What to do |
| --- | --- |
| Windows source checkout or GitHub source ZIP | Open `kaiyou-app\setup_kaiyou.bat`. Use Python 3.12 with Tcl/Tk. Then open **KaiYou Hub.bat** from the repository root. |
| Windows Portable ZIP with a bundled runtime | Extract the whole folder to a writable location. Run **Verify files.bat** before editing the board, then **KaiYou Hub.bat**. |
| macOS or Linux source checkout | Use the [Python setup](START%20HERE.md#macos-and-linux) for the classic desktop app. Windows system tools require Windows. |

Choose a profile in the Hub. Skip model setup to try the offline example below. The [quick start](QUICK%20START.txt) also works as a plain-text guide.

### Try it with the sample notebook

1. In **Knowledge**, import [Research notes.md](Samples/Research%20notes.md).
2. In **Chat**, enter `/research local pocketgroove`. Look for the 142 BPM exercise comparing two hi-hat patterns.
3. Enter `/teach response style = concise with examples`, then `/preferences`. To remove it, enter `/forget preference response style`.
4. With a model running, ask what should stay constant between takes. The note says to keep the bass unchanged. Use `/sources` to inspect the context supplied for the answer.

Search and named preferences work without a model. Generated replies currently use a separately installed [Ollama](https://ollama.com) server and a local model.
Use `/model setup` to preview the recommendation. Optional web research, model downloads and web learning use the network.
Web learning starts off in a new profile. [Profiles](docs/user/PROFILES.md) separate data within an account and share its filesystem permissions.

## Explore the workspace

| Goal | Start here |
| --- | --- |
| Study a folder of notes | [Import, check recall and watch edits](kaiyou-app/docs/MARKDOWN.md) |
| Get a second opinion | [Run a read-only team review](kaiyou-app/docs/AGENT_RUNTIME.md) and check `/team status` |
| Make images or 3D assets | [Create](kaiyou-app/docs/CREATE.md), [3D generation](kaiyou-app/docs/MODEL3D.md) and `/jobs` |
| Design a weapon finish | [Skin Studio](kaiyou-app/docs/SKIN_STUDIO.md) includes offline preview meshes |
| Work with music | [FL Companion](fl-companion/README.md) covers the optional integration and its startup watcher |
| Follow project work | [Project Monitor and board](project-board/README.md) display reported progress independently of generation jobs |

## Approved direction

KaiYou will own reasoning, memory, model management and orchestration. The plan is to retire Ollama completely, supply independent inference to KaiYou and full NVIDIA NOCA, and make NOCA a core computer-interaction and execution component. Existing installations still use Ollama. NOCA currently has a synthetic display fixture only. NOCA Lite is optional if a specific task benefits.

[Project vision](PROJECT.md) · [Verified capabilities](FEATURES.md) · [Decisions](DECISIONS.md) · [Roadmap](ROADMAP.md) · [Changes](CHANGELOG.md)

Knowledge should survive model changes. [The AI design](docs/architecture/AI.md) explains the current boundaries. [Language choices](docs/architecture/LANGUAGE.md) depend on measured workload, output quality and portability.

### Design and creative goals

The [development roadmap](ROADMAP.md) starts the visual overhaul with the entire KaiYou Hub, including Home, project navigation and the shared layout. It extends to every tool and companion with fewer overlapping commands. Game Maker is planned as a workspace inside the Hub. It aims to bring original designs, sound, materials, models, animation and visuals together in a playable Unreal Engine project. Today `/game` creates Godot 4 starter projects. Blackhole storage reuse and virtual compute will be evaluated for reducing redundant work and keeping the desktop responsive under load.

## Work on the project

Contributors start with [AGENTS.md](AGENTS.md) and `python dev/agent_scope.py`. Review the [source map](docs/development/STRUCTURE.md), [development workflow](dev/README.md), [current tasks](TODO.md) and [task evidence](task_ledger.json).
The package version is defined in [kaiyou/__init__.py](kaiyou-app/kaiyou/__init__.py). A passing branch build does not publish a release.

From the repository root, check the checkout with `python verify.py` and `python dev/check_command_inputs.py`.
See [testing and packaging](docs/development/HOW_TO_WORK.md) for the test environment and CI coverage.
Keep private profiles, model weights and generated outputs outside Git. Treat files under `kaiyou-app/tests/fixtures` as analysis inputs and never execute them.

The [repository license](LICENSE) covers original project code. Third-party tools, models and assets retain their own terms.
