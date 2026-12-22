# Operating, backing up and packaging KaiYou

1. Choose the right [installation path](../../START%20HERE.md). A source checkout needs Python dependencies. A portable extraction includes a runtime.
2. Select a [profile](../user/PROFILES.md). Close the application and its workers before backing up the entire profile directory. Keep a separate copy of any original source documents and project assets.
3. The [project board](../../project-board/README.md) stores progress in its own folder. Back it up separately. Its generated status page reflects the last board write.
4. Check [automated coverage](HOW_TO_WORK.md), [GPU evidence](../evidence/GPU_VIDEO.md) and [FL validation](../evidence/FL_VALIDATION.md) before making hardware claims. A previous release report applies to that build.

## Structure and ownership

| Layer | Main files | Responsibility |
| --- | --- | --- |
| Launch | KaiYou Hub.bat, kaiyou-app/kaiyou/profiles.py, live_center.py | Choose a profile and start the native shell |
| Shell | hub.py, hub_icons.py, dashboard.py | Navigation, settings, worker reports and learning controls |
| Chat | gui.py, service.py, commands.py, brain.py | Route commands and prompts, retrieve context and stream replies |
| Agent runtime | agent_runtime/ | Bounded `/team` supervisor, shared single-model pool, read-only capability gateway, task budgets, cancellation and durable task state |
| Storage | store.py, preferences.py, learn.py, guide_index.py | Profile records, named preferences, history and guide indexing |
| Network | webmind.py, bandwidth.py, polite.py | Approved sources, daily allowance, activity checks and speed control |
| Creative | editor.py, create.py, skins.py, skinstudio.py, valve_models.py | Media editor, local generation, Workshop geometry and textures |
| Music | fl-companion/companion.pyw | Separate embedded companion process, scoped exports and playback tools |
| Progress | project-board/board.py, progress.json, STATUS.md, kaiyou-app/kaiyou/project.py | Shared task state, generated editor preview and read-only local viewer |
| Distribution | package.py, verify.py, SHA256SUMS.txt | Build and verify each release |

Unqualified Python filenames in the table live under kaiyou-app/kaiyou. The classic launcher uses its own defaults. The desktop hub is the main entry point. Avoid modifying the vendored Blackhole engine when extending the rate policy.

## Data and learning

The shared board records project work. Profile records are independent. Live uses %LOCALAPPDATA%\KaiYou\Live. Named profiles live in %LOCALAPPDATA%\KaiYou\Profiles. The data folder contains nova.db for chats, knowledge, settings and named preferences, learn.sqlite for behavior, config.json for configuration, workers for activity reports and workshop for the Valve cache. The profile also contains FL Companion data. Keep databases local and close the hub before copying them.

Teach a preference with /teach tone = brief. Use /preferences to review or /forget preference tone to remove it. Removing a preference leaves its original chat transcript. The hub checks approved guide files around once per minute and reindexes changes when resources permit. Fifteen job slots admit batches with four simultaneous readers. They do not represent fifteen independent model sessions. Use /usage and /tune to review activity. /update previews supported updates. A portable ZIP is upgraded by extracting a new verified release. Learned text does not grant permission to execute code.

## Passing a task between agents

Run the following in PowerShell from a portable extraction. In a source checkout, set `$py = "python"` instead of using the bundled interpreter.

    $py = ".\runtime\python.exe"
    & $py -B project-board/board.py list
    & $py -B project-board/board.py add mix-check --title "Verify the melody" --owner "Audio" --status running --detail "Checking the exported MIDI"
    & $py -B project-board/board.py set mix-check --status blocked --owner "Studio" --detail "Needs a Piano roll export. See FL_VALIDATION.md."

Use a unique task ID, change only the task you own, report checkpoints and record the evidence or exact blocker. For an existing task use set. The CLI serializes writes and replaces progress.json atomically. Every CLI write also regenerates STATUS.md. Other models can read the JSON file without KaiYou. The project board server is read-only and local to the machine. Workers on another PC need an explicit file handoff. No automatic cloud sync is enabled.

## Release checks

Both layouts include the catalog and its public documents, including the source map and shared handoff. Keep local paths, conversations, secrets and private logs out of those files. The portable layout omits the development evaluation programs and retains their instructions and recorded results. The source layout includes them. The developer report generated at `dev/LIVE_HANDOFF.md` is ignored in both layouts.

Check both file lists with `python dev/validate_repo.py` before packaging. Layout checks do not verify that a Windows runtime has been staged.

Use a clean Windows development staging folder with Python 3.12, Pillow, NumPy, psutil and mido. The test environment also needs pytest. Run project-board/test_board.py and the kaiyou-app tests in disposable profiles. `kaiyou-app/dev/check_hub.py` creates sample captures, so run it from a test copy. Build the developer ZIP with python package.py. For the portable edition stage a clean runtime under ../test-runtime/python and run python package.py --portable. Extract to a new path and run Verify files.bat before modifying anything. Check the exact runtime, board, profile picker, saved preferences and embedded workspaces.

Each archive contains its own file hashes. Confirm the separate ZIP checksum before sending a copy. Keep full GPU runtimes, open SQLite files, Valve downloads and private prompts outside both ZIPs.

## Research and storage lifecycle

Select a file or folder in Knowledge. The Markdown importer reads UTF-8 text in bounded windows, divides it into overlapping passages, and replaces that source inside a SQLite transaction. Search uses stored passages and their paths. A changed file can be imported again without duplicating the old passages. The original note remains where you selected it. Use /research local followed by a topic to return up to five cited Markdown excerpts without invoking a model or web search.

The searchable index contains a copy of the text. Keep the profile private. Removing a source clears indexed passages but does not erase original files, earlier conversations, or backup copies. Automatic guide indexing, optional web reference downloads, and user imports are separate paths. The optional Blackhole reference store uses memory.hxm. The web learner uses monthly HexBin files and an inbox. Neither is a replacement for your original documents.

See [Markdown](../../kaiyou-app/docs/MARKDOWN.md) for the worked example and [extension guide](../../kaiyou-app/docs/EXTENDING.md) for a tested plugin and cleanup workflow.

## Study workflow

In Learning controls open Study Markdown. Import Samples/Research notes.md. Choose Books, enter a book number and open it. Select a numbered topic, then use Check and Review. Watch edits enables idle refresh for that file. Set Local learners in Hub settings, then use Run team and Shared notes. The two-pass local analysis creates a shared keyword index before connecting topics. Cached reports live in the profile database and are invalidated when the document changes. Each team uses up to 15 scheduled jobs and at most four concurrent workers. A separate guide queue handles bundled documentation. See [Markdown study](../../kaiyou-app/docs/MARKDOWN.md).

## Storage integrity and capacity

Run the read-only check from the Windows Portable folder with the hub idle. It checks existing SQLite stores, verifies Blackhole block hashes and reconstructed files, and parses each existing monthly HexBin archive within the same limits used for downloads.

    .\runtime\python.exe -I -B kaiyou-app\dev\check_storage.py

This targets the Live profile by default. Set KAIYOU_HOME to the absolute path of a named profile to check it. Zero web archives is normal when web learning has never saved a page. The audit never downloads data. A failed check is a reason to preserve a copy before repair. Keep the complete profile backup, including blackhole/memory.hxm, blackhole/web-YYYYMM.hxb, data/nova.db, data/learn.sqlite, data/hexstore.khs, data/agent_tasks.json, settings, inbox and locally added plugins.

Local learning and study share a batch gate within each hub. Each batch has at most 15 jobs and at most four simultaneous workers. A legacy setting above 15 is lowered on launch. The production board independently accepts 15 running reports and keeps queued tasks and history. Changing a display filter does not start more workers. The limit does not control unrelated processes or external model services.

## Live web learning path

The Hub in kaiyou-app/kaiyou/live_center.py registers watched study notes, webmind.on_idle with the active service, and web_index.refresh as separate idle steps. Dashboard Learn now and Start focus also run indexing. WebMind uses bandwidth.py and the vendored HexBin learner to save monthly web archives. The profile's blackhole/webmind.json tracks source checks, discovery and retry times. Only article extracts with source metadata go to blackhole/inbox/web. The web_index.py reader checks regular files, rejects links, and indexes changed text in data/nova.db for retrieval as untrusted reference. Search discovery is separate from article counts. Do not package these profile files.

For a regression check use the isolated tests in test_learning_transport.py, test_web_failures.py, test_budget_failure.py, test_learning_display.py and test_web_index.py. For an on-device check compare Activity with saved article counts, ask chat to cite a newly learned source and check the next idle pass. Avoid repeatedly pressing Learn now when a site requests a cooldown.
