# Your first session with KaiYou

[Project overview](README.md) · [Plain-text setup](QUICK%20START.txt) · [Command guide](kaiyou-app/README.md)

## What to try first

Choose a profile and start with local notes. Add a model when you need generated chat or a team review. Open a creative tool to produce a file. The [capability register](FEATURES.md) explains which paths need separate software and which have only been simulated.

KaiYou currently uses Ollama for generated answers. No NOCA installation is required. Full NOCA belongs to the [future execution design](PROJECT.md).

## Windows

**Source or Live Handoff.** Run `kaiyou-app\setup_kaiyou.bat` from the extracted folder. It checks Python and Tk, installs Python dependencies and offers optional tools. Python 3.12 with Tcl/Tk is the recommended starting point. A GitHub source ZIP needs this setup too.

**Windows Portable.** Extract the complete ZIP to a writable folder and run **Verify files.bat** before using the board. If verification fails, compare a fresh extraction with the original package. Keep the bundled runtime with the launchers.

## macOS and Linux

Use Python 3.12 with Tk and venv support. Run these commands from the source root in a terminal. The last command launches the classic window.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m tkinter
python -m pip install psutil numpy Pillow mido requests
cd kaiyou-app
python -m kaiyou.app
```

Close the Tk test window to continue. If it fails to open, install Tk for that Python interpreter and check that the session has a display.

## Check the basics

Try `/doctor` and `/hardware`. Import [the sample notebook](Samples/Research%20notes.md) into Knowledge and run `/research local pocketgroove`. The result should mention 142 BPM. For a missing result, check the selected profile and wait for indexing to finish.

For generated answers, start Ollama separately and use `/model setup` to review the model and download size. The setup conversation is skippable. No NVIDIA tools are needed for the notebook example. [AI and knowledge](docs/architecture/AI.md) explains the planned migration.

## Windows Hub walkthrough

1. Open **KaiYou Hub.bat** to choose or create a profile. Live Command Center.bat opens Live directly. Use one hub per profile. Customize navigation, contrast, text, refresh interval and up to 15 scheduled local guide jobs with four concurrent readers.
2. Choose **Project progress** then **Monitor in chat**, or start Project Monitor.bat for a small read-only native viewer (no Hub, model, or service starts). Run Project Board.bat to serve the [live board](http://127.0.0.1:8766) on this PC. In a project terminal run project-board/monitor.cmd or read project-board/progress.json from another app. Use board.py to publish work. Independent AI sessions must report changes.
   In the Hub, **View > Project monitor** opens the persistent conversation. On Windows, enable **View > Tray icon and minimized reply alerts** to restore the Hub from the notification area and receive a generic alert when chat finishes while minimized. Closing the window exits.

   Use **File > Attach files** (Ctrl+O or Cmd+O) or drop a file on the Windows Hub. UTF-8 .md, .markdown and .txt files up to 32 MiB each go into this profile's Knowledge index. KaiYou summarizes selected passages with the local model. Ask a specific follow-up to retrieve passages from the most recent four references in this chat. Offline mode displays excerpts. Other file types still use analysis.

   Use /brief to list references and /detach to stop prioritizing them. Indexed text can still appear in other chats in the profile. Remove the source from Knowledge to forget its index. The chat transcript remains until deleted. Reattach after editing the original. Use Learning controls for study checks. For a development brief, request a proposed change, risks and verification steps. Attaching text never authorizes executing commands or installing updates.

   Open **View > Generation jobs** or **Project progress > Generation jobs** for the same generation queue as `/jobs`. Select a job to check progress, pause, resume or cancel at a checkpoint. For a finished or interrupted job, **Copy to chat** fills a draft. Check the command and send it to run again. Agent reviews have their own `/team status` command.

   For a second opinion, try `/team run research,testing | How should I test an export?` then `/team status`. Objectives and reviews are saved locally. Use `/team cancel <id>` to cancel a plan.

   After a normal chat reply, use `/sources` to inspect the file names and saved memory IDs supplied for that reply. These are references, not proof of individual claims. The list lasts for this session and covers the latest answer in each of up to 64 conversations.

3. Default data lives under %LOCALAPPDATA%/KaiYou/Live. Named profiles live under %LOCALAPPDATA%/KaiYou/Profiles. Profiles have no seat limit and share Windows account permissions. Close a profile before backing it up. Sync dated backups only.
4. Check self-learning in **Learning controls**. Enable web learning and use **Learn now** for a manual batch. **Start focus** searches for a topic and fetches articles. An idle Hub checks after about two quiet minutes, normally fetching up to four due pages per hour or eight per ten minutes during focus. Games, audio work and battery use can delay checks. Search matches alone do not count as learned pages.

   Check **Activity** for saved articles and the number indexed for chat. Use /subyous for source progress or /learnweb status for the daily budget. Ask chat about a saved topic and request its source. A paused Local learners setting delays indexing. Up to four new files enter the chat index per pass. This adds reference material to the profile. It does not retrain model weights or install code.

   A certificate error means HTTPS verification failed. The Windows package uses its public CA bundle for Wikipedia. Keep verification enabled. Rate limits stop a batch and retry automatically. The daily cap reserves about 1 MiB per attempt, so it can exceed downloaded bytes. New certificate failures release unused reservations. Old reservations reset at UTC midnight.

5. Open Learning controls to set bandwidth and link Mbps. Web learning starts off. Active learning downloads use at most 3% of configured link speed during detected gaming, respecting lower targets. Idle checks can defer new jobs. Local learning works offline. Read [Skin Studio instructions](kaiyou-app/docs/SKIN_STUDIO.md) and [device checks](docs/evidence/ON_DEVICE.md).
6. Use kaiyou-app/start_kaiyou.bat for the separate classic app. See [GPU tests](docs/evidence/GPU_VIDEO.md), [FL tests](docs/evidence/FL_VALIDATION.md) and [regressions](docs/history/REGRESSION.md). GPU dependencies, private data, model weights and Valve assets stay outside the ZIP. SHA256SUMS.txt lists the packaged files.

[Project structure and handoff](docs/development/STRUCTURE.md) · [Production status](project-board/STATUS.md) · [Verification](docs/development/HOW_TO_WORK.md)

## Additional tools

1. Run /doctor, /hardware and /create setup to review readiness before installing generation tools. Ollama and its models are separate downloads.
2. Optional music integration (for FL Studio users) uses fl-companion/install.bat and Open FL Companion.bat. The installer registers a startup watcher. See fl-companion/README.md for removal. MIDI exports share only their part category with KaiYou. Skin Studio records style, size, result and successful export time. The local history lives under %USERPROFILE%/KaiYou/data or KAIYOU_HOME/data. The command /learned reset clears that history.
3. Read the [docs index](docs/README.md) and [Windows notes](docs/evidence/WINDOWS.md) before extending the app. Craft Patches are optional source patches. Leave the test fixtures under kaiyou-app/tests/fixtures unopened. They are analysis samples.

## Live worker updates

KaiYou activity appears automatically. Other workers must publish status. From the extracted suite folder run the following, using the same KAIYOU_HOME as KaiYou.

    $env:KAIYOU_HOME = "$env:LOCALAPPDATA\KaiYou\Live"  # standalone window only
    py -3.12 kaiyou-app/dev/report.py build running "Running tests"
    py -3.12 kaiyou-app/dev/report.py build done "Tests complete"

Use queued, running, blocked or done. Refresh running reports at least once a minute. After 120 seconds without an update they display as stale. Each worker owns one JSON file under data/workers. Remove its file to retire the row. The first 100 reports by filename are shown. Keep private details out of task labels. The display cannot launch jobs or read external agent sessions.

## Screenshots

These Windows captures use sample data. The other images are archived 1.2.0 references.

![Live Command Center](Screenshots/KaiYou%20-%20Live%20Command%20Center.png)

![What I learned](Screenshots/KaiYou%20-%20What%20I%20learned.png)

## Teaching KaiYou

In Chat type `/teach response style = concise with examples`. Repeat the same name to update it. Use `/preferences` to review and `/forget preference response style` to remove it. Preferences persist per profile. Generating model replies needs a configured local model. Learning updates saved knowledge and preferences. Program updates are manual.

Your standing instructions live in the inner prompt. `/prompt` shows them, `/prompt edit` opens the file and `/prompt add <rule>` appends a rule. KaiYou keeps its own Self notes there as it learns, and `/prompt revert` undoes any change. To set up the local model, type `/model setup` (preview) and then `/model setup yes`. See [local agent setup](docs/user/LOCAL_AGENT.md) for OpenCode and AnythingLLM.

KaiYou can propose changes to its own code. `/selfbuild <goal>` asks it to add or change something in itself, and the idle repair process can prepare candidates for review. Every change is built and tested in a separate testing version first. `/selfrepair` lists candidates, `/selfrepair try <id>` opens the testing version and `/selfrepair apply <id> yes` applies it to the main app. `/revert` undoes it. See [self-repair](docs/user/SELF_REPAIR.md).

![Project monitor](Screenshots/KaiYou%20-%20Hub%20projects.png)

![Weapon studio](Screenshots/KaiYou%20-%20Weapon%20Studio.png)

[Add a command, customize or clean up](kaiyou-app/docs/EXTENDING.md) · [Import Markdown and research notes](kaiyou-app/docs/MARKDOWN.md)
