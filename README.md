# KaiYou

[![Main CI](https://github.com/Auhunwardsen/KaiYou-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Auhunwardsen/KaiYou-AI/actions/workflows/ci.yml?query=branch%3Amain)
[First session](START%20HERE.md) · [User guide](kaiyou-app/README.md) · [Documentation](docs/README.md) · [Roadmap](docs/ROADMAP.md)

KaiYou is a local desktop assistant for working with your files, remembering preferences and using creative tools.
The Hub brings chat, searchable notes, media editing, Skin Studio and optional FL Studio tools into one workspace.
You can look up a project note, ask for a review and open the relevant tool without moving your notes between services.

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
Web learning starts off in a new profile. [Profiles](docs/reference/PROFILES.md) separate data within an account and share its filesystem permissions.

## Explore the workspace

| Goal | Start here |
| --- | --- |
| Study a folder of notes | [Import, check recall and watch edits](kaiyou-app/docs/MARKDOWN.md) |
| Get a second opinion | [Run a read-only team review](kaiyou-app/docs/AGENT_RUNTIME.md) and check `/team status` |
| Make images or 3D assets | [Create](kaiyou-app/docs/CREATE.md), [3D generation](kaiyou-app/docs/MODEL3D.md) and `/jobs` |
| Design a weapon finish | [Skin Studio](kaiyou-app/docs/SKIN_STUDIO.md) includes offline preview meshes |
| Work with music | [FL Companion](fl-companion/README.md) covers the optional integration and its startup watcher |
| Follow project work | [Project Monitor and board](project-board/README.md) display reported progress independently of generation jobs |

## Where the project is going

The goal is for KaiYou to carry useful knowledge across sessions, check results and reuse verified procedures even when its model changes.
Today's learning stores references, preferences and outcomes. The [knowledge design](docs/AI.md) explains which connections still need work.

- **Local inference.** Removing the Ollama dependency is planned. The replacement runtime and embedding model remain open. NVIDIA Nemotron is a model candidate.
- **Computer interaction.** NVIDIA NOCA is a candidate for tasks where direct integrations are missing. The repository includes a [synthetic display fixture](dev/evaluations/noca/README.md). Live desktop control through NOCA is unimplemented.
- **Performance.** Keep the interface responsive during generation and indexing. [Language choices](docs/reference/LANGUAGE.md) depend on measured performance, output quality and portability.

## Work on the project

Start with the [source map](docs/STRUCTURE.md), [development workflow](dev/NEXT_SESSION.md) and [current tasks](TODO.md).
The package version is defined in [kaiyou/__init__.py](kaiyou-app/kaiyou/__init__.py). A passing branch build does not publish a release.

From the repository root, check the checkout with `python verify.py` and `python dev/check_command_inputs.py`.
See [testing and packaging](docs/reference/HOW_TO_WORK.md) for the test environment and CI coverage.
Keep private profiles, model weights and generated outputs outside Git. Treat files under `kaiyou-app/tests/fixtures` as analysis inputs and never execute them.

The [repository license](LICENSE) covers original project code. Third-party tools, models and assets retain their own terms.
