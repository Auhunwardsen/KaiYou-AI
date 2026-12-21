# KaiYou AI 1.5.1

[![CI](https://github.com/Auhunwardsen/KaiYou-AI/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Auhunwardsen/KaiYou-AI/actions/workflows/ci.yml) · [Release checks and next steps](docs/ROADMAP.md)

Open **View > Generation jobs** or **Project progress > Generation jobs** for the same generation queue as `/jobs`. Select a job to check progress, pause, resume or cancel at a checkpoint. For a finished or interrupted job, **Copy to chat** fills a draft. Check the command and send it to run again. Agent reviews have their own `/team status` command.

After a normal chat reply, use `/sources` to inspect the file names and saved memory IDs supplied for that reply. These are references, not proof of individual claims. The list lasts for this session and covers the latest answer in each of up to 64 conversations.

Use `/team run research,testing | How should I check a mix for clipping?` to queue two local reviews and a supervisor summary. Use `/team status` for the latest plan, `/team status <id>` for an older one and `/team cancel <id>` to stop work. Open `/team` for role names.

Plans start on request. Up to 15 unfinished tasks share four worker slots and one model lease per running service. Chat takes priority between calls. Workers may consult local Knowledge. Reviews are suggestions and cannot change files. Objectives and results stay under the profile in data/agent_tasks.json. A restart preserves results and marks unfinished tasks interrupted.

KaiYou is a private desktop assistant for anyone: a local chat model (Ollama), knowledge search, PC tools, media editing and optional music tools and a CS2 finish designer, in one native app. It runs on any hardware (NVIDIA, AMD, Intel, Apple or CPU only). Windows has the most features; macOS and Linux run the core app.

[Quick start](QUICK%20START.txt) · [Project guide](docs/reference/guides/KaiYou%20Project%20Guide.docx) · [Structure and agent handoff](docs/STRUCTURE.md) · [Runtime-agent scaffold](kaiyou-app/docs/AGENT_RUNTIME.md) · [Development plan](docs/reference/MASTER_PLAN.md) · [Development handoff](docs/history/DEV_HANDOFF_1_5.md) · [Latest reported status](project-board/STATUS.md)

![KaiYou command center](Screenshots/KaiYou%20-%20Hub.png)

## First run on any system

On first start KaiYou offers a short, skippable `/setup`: an optional name and interests, a hardware check, and a model size that fits your PC. It says what would be downloaded and how big it is, and downloads nothing until you answer yes. On macOS or Linux install Python 3.10+ with Tk, then run `python3 -m kaiyou.app` inside kaiyou-app.

## Run on Windows

1. Extract the **Windows Portable** release ZIP to a writable folder. The repository source ZIP does not include Python. For a source checkout, install Python 3.12 with Tk and run kaiyou-app/setup_kaiyou.bat.
2. In a release extraction, run **Verify files.bat** before editing the project board.
3. Open **KaiYou Hub.bat** and select or create a profile. Use F6 and arrow keys to navigate. Choose Hub settings for text size, contrast and layout.
4. In Knowledge, import Markdown files or a folder. Type `/research local groove` in Chat to find matching local notes. Try `/teach response style = concise` and `/preferences` for personal settings.

Offline search and named preferences work without a generative model. Conversational generation needs a separately started [Ollama](https://ollama.com) server with a configured model. Local learning updates references and preferences. The hub can schedule 15 guide jobs with up to four simultaneous readers. Automatic web learning starts disabled in a new hub profile.

## Production dashboard

Open **Project Monitor.bat** for a lightweight, read-only native monitor that refreshes every three seconds without starting a profile or model. For the existing optional browser viewer, open **Project Board.bat**, then visit [the local dashboard](http://127.0.0.1:8766) on that PC. Use **Copy handoff** on any task. Run project-board/monitor.cmd for terminal updates. Agents publish progress with [board.py](project-board/README.md). The GitHub status file is a snapshot of the committed board. Local changes require a Git commit to appear here.

![Live board example](Screenshots/KaiYou%20-%20Project%20board.png)

## Media and storage

The suite includes original sample music, a controller model and five preview meshes. For the 35 tested Valve models use Download Workshop models inside Skin Studio. Personal profiles and model downloads belong outside Git. Read the [GPU](docs/reference/GPU_VIDEO.md), [FL Studio](docs/reference/FL_VALIDATION.md) and [test](docs/history/REGRESSION.md) reports for hardware coverage and limitations. Test fixtures in kaiyou-app/tests/fixtures are analysis inputs. Do not run them.

The repository license applies to original project code. Bundled runtime components retain their own license notices. Third-party applications and their model packs are obtained separately.

[Add a command, customize or clean up](kaiyou-app/docs/EXTENDING.md) · [Import Markdown and research notes](kaiyou-app/docs/MARKDOWN.md)

In Learning controls, open **Study Markdown** to check recall, watch file edits and run a local team. **Shared notes** shows related topics across the selected notebook. See the [study template](kaiyou-app/docs/MARKDOWN.md).
