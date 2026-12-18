# KaiYou 1.3 architecture and agent handoff

## First five minutes

1. Read QUICK START.txt. Use the Windows Portable edition to run the hub without a separate Python install. Verify files.bat checks the original archive contents. The editable board will change after first use.
2. Read [project status](../project-board/STATUS.md). Confirm the current task in [progress.json](../project-board/progress.json). Report changes through board.py. A shared copy of the project folder is essential. Extracting a second ZIP makes a separate board.
3. Use a new profile for experiments and back up any profile before upgrading. Keep profile data, model files, proprietary installers and temporary output out of release archives.
4. Review the [release checklist](RELEASE_1_3.md) and evidence in [GPU_VIDEO.md](GPU_VIDEO.md), [FL_VALIDATION.md](FL_VALIDATION.md) and [REGRESSION.md](REGRESSION.md). The numbered handoff documents record the earlier 1.2 series.

## Structure and ownership

| Layer | Main files | Responsibility |
| --- | --- | --- |
| Launch | KaiYou Hub.bat, nova-ai/nova/profiles.py, live_center.py | Choose a profile and start the native shell |
| Shell | hub.py, hub_icons.py, dashboard.py | Navigation, settings, worker reports and learning controls |
| Chat | gui.py, service.py, commands.py, brain.py | Route commands and prompts, retrieve context and stream replies |
| Storage | store.py, preferences.py, learn.py, guide_index.py | Profile records, named preferences, history and guide indexing |
| Network | webmind.py, bandwidth.py, polite.py | Approved sources, daily allowance, activity checks and speed control |
| Creative | editor.py, create.py, skins.py, skinstudio.py, valve_models.py | Media editor, local generation, Workshop geometry and textures |
| Music | fl-companion/companion.pyw | Separate embedded companion process, scoped exports and playback tools |
| Progress | project-board/board.py, progress.json, STATUS.md, nova-ai/nova/project.py | Shared task state, generated editor preview and read-only local viewer |
| Distribution | package.py, verify.py, SHA256SUMS.txt | Build and verify each release |

Unqualified Python filenames in the table live under nova-ai/nova. The classic launcher uses its own defaults. The desktop hub is the main entry point. Avoid modifying the vendored Blackhole engine when extending the rate policy.

## Data and learning

The shared board records project work. Profile records are independent. Live uses %LOCALAPPDATA%\KaiYou\Live. Named profiles live in %LOCALAPPDATA%\KaiYou\Profiles. The data folder contains nova.db for chats, knowledge, settings and named preferences, learn.sqlite for behavior, config.json for configuration, workers for activity reports and workshop for the Valve cache. The profile also contains FL Companion data. Keep databases local and close the hub before copying them.

Teach a preference with /teach tone = brief. Use /preferences to review or /forget preference tone to remove it. Removing a preference leaves its original chat transcript. The hub checks approved guide files around once per minute and reindexes changes when resources permit. Twenty job slots admit batches with four simultaneous readers. They do not represent twenty independent model sessions. Use /usage and /tune to review activity. /update previews supported updates. A portable ZIP is upgraded by extracting a new verified release. Learned text does not grant permission to execute code.

## Passing a task between agents

Run the following in PowerShell from a portable extraction. In the original development tree substitute ../test-runtime/python/python.exe for the bundled interpreter.

    $py = ".\runtime\python.exe"
    & $py -B project-board/board.py list
    & $py -B project-board/board.py add mix-check --title "Verify the melody" --owner "Audio" --status running --detail "Checking the exported MIDI"
    & $py -B project-board/board.py set mix-check --status blocked --owner "Studio" --detail "Needs a Piano roll export. See FL_VALIDATION.md."

Use a unique task ID, change only the task you own, report checkpoints and record the evidence or exact blocker. For an existing task use set. The CLI serializes writes and replaces progress.json atomically. Every CLI write also regenerates STATUS.md. Other models can read the JSON file without KaiYou. The project board server is read-only and local to the machine. Workers on another PC need an explicit file handoff. No automatic cloud sync is enabled.

## Release checks

Use a clean Windows development staging folder with Python 3.12, Pillow, NumPy, psutil and mido. The test environment also needs pytest. Run project-board/test_board.py and the nova-ai tests in disposable profiles. dev/check_hub.py creates sample captures, so run it from a test copy. Build the developer ZIP with python package.py. For the portable edition stage a clean runtime under ../test-runtime/python and run python package.py --portable. Extract to a new path and run Verify files.bat before modifying anything. Check the exact runtime, board, profile picker, saved preferences and embedded workspaces.

Each archive contains its own file hashes. Confirm the separate ZIP checksum before sending a copy. Keep full GPU runtimes, open SQLite files, Valve downloads and private prompts outside both ZIPs.

## Research and storage lifecycle

Select a file or folder in Knowledge. The Markdown importer reads UTF-8 text in bounded windows, divides it into overlapping passages, and replaces that source inside a SQLite transaction. Search uses stored passages and their paths. A changed file can be imported again without duplicating the old passages. The original note remains where you selected it. Use /research local followed by a topic to return up to five cited Markdown excerpts without invoking a model or web search.

The searchable index contains a copy of the text. Keep the profile private. Removing a source clears indexed passages but does not erase original files, earlier conversations, or backup copies. Automatic guide indexing, optional web reference downloads, and user imports are separate paths. The optional Blackhole reference store uses memory.hxm. The web learner uses monthly HexBin files and an inbox. Neither is a replacement for your original documents.

See [Markdown](../nova-ai/docs/MARKDOWN.md) for the worked example and [extension guide](../nova-ai/docs/EXTENDING.md) for a tested plugin and cleanup workflow.
