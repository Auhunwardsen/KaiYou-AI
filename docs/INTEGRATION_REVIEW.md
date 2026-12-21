# KaiYou integration review

Audit base 3f29d04. Evidence comes from the isolated work-stability-audit branch.
All test paths below are relative to kaiyou-app/tests unless indicated.

## Findings by impact

| Priority | User impact and change | Evidence and limits |
|---|---|---|
| High | One failed callback could stop chat and worker delivery. gui.py now reschedules polling while open. activity_panel.py coalesces requests and skips hidden windows. | test_ui_window.py exercises callback failure, shutdown, hidden windows and retry. Ten rapid refreshes with one blocked response submitted 10 calls before and 1 after. |
| High | Skin Studio could stay stuck exporting after a save or thread launch exception. It now resets and reports the failure. Failed seed generation keeps the last usable strip. | test_skins.py injects startup, export, thumbnail and preview worker faults, verifies retry and scene resend, and checks minimized rendering. T-09 remains open for real device loss and interruption during multi-file writes. |
| High | Video planning did not carry settings into a usable render request. commands.py now formats a separate /makevideo request for compatible square plans. Ambiguous prompts and rectangular plans get generic guidance. | test_video_plan.py checks parameters, zero automatic submissions and no implicit confirmation. The registry classifies /videoplan as read-only. agent_tools.check_command refuses it with or without arguments. |
| Medium | Generation could compete with foreground work. genworker.main calls polite.background_child once in the child before serving requests. | test_genworker.py checks startup order, worker errors, timeout, cancellation and subsequent requests. Windows lowers the serving thread priority. POSIX raises the child’s nice value. GPU scheduling and frame times were not measured. |
| Medium | FL Companion accumulated console rows and links and could drain callbacks indefinitely. companion.pyw trims at 2,201 lines to 2,000, retires obsolete tags and yields after 64 callbacks. | test_fl_companion.py verifies link identity, ordering, continuation and shutdown. Pending commands remain queued. One slow callback can still stall Tk. |
| Medium | A dashboard render failure could make the next identical snapshot appear live without drawing it. board.js restores the previous snapshot and retries. | dev/test_board_refresh.js runs the script against a fake DOM. project-board/test_board.py checks server contracts. |
| Medium | The source ZIP omitted audit tools. package.py now includes both scripts in source handoffs and hashes and verifies archive members in 1 MiB chunks. | project-board/test_verify.py exercises both archive modes with a stub portable runtime. A single 16 MiB repeated-byte fixture measured 46.52 to 3.23 MiB peak Python allocations and 0.197 to 0.145 s elapsed via tracemalloc and perf_counter. These are local fixture results. |

## Shared memory across processes

An already-open reader at c52bb77 missed the first write from another handle in a temporary profile.
Readers now compare file identity, size and modification time before using cached records.
A Windows check kept one reader open while three separate Python processes wrote successive
values to the same key. The reader observed revisions 1, 2 and 3 in order, then an empty store
after deletion. Writes retain their existing exclusive lock and mandatory reload.
Each read adds a filesystem metadata check. Prefer one records_with_meta snapshot for batch views.

## Worker priority

The guide index uses a thread pool. Calling process-wide nice there could penalize the UI on macOS.
Only the dedicated POSIX generation child uses nice at startup. In-process macOS workers leave
priority untouched. [Linux thread priority](https://man7.org/linux/man-pages/man2/setpriority.2.html)
uses an absolute nice floor of 5 to avoid repeated increments. Windows keeps thread background mode.
Tests simulate platform calls and access failures. Hardware scheduling latency remains unmeasured.

## Chat scheduling checkpoint

The previous poll allowed 2,000 events per turn. The UI now yields after 64 events or
when a 5 ms budget expires between callbacks. Pending work requests a 1 ms timer.
On Windows, 21 headless trials queued 2,000 list-append callbacks each. Median first-turn
time went from 1.20 ms (2,000 callbacks at 5d013b3) to 0.043 ms (64 callbacks).
Both delivered every item in order. The test manually advanced the remaining turns.
It measures time before yielding, not total throughput, timer resolution or visible frame rate.
A callback or transcript redraw can still exceed the budget.

## Architecture and next changes

1. Keep Tk and Python responsible for UI, policy, job scheduling and model ownership. The generated source map flags files over 300 lines. The original flat app directory had 45 of 107 Python files above that threshold. Activity scheduling moved out of gui.py with its public methods intact. dev/test_module_map.py checks import cycles. Transcript formatting now lives in ui/transcript.py. The window still owns widget updates and click handling. Next isolate argument parsing from dispatch in commands.py. Preserve command names and test each boundary separately.
2. Keep the clip worker contract in genclient.py and genworker.py. videogen.run submits through jobs.submit_run and the worker emits progress, result or error messages. The fake worker tests check frame files and fallback. video_plan.render is a separate per-frame API. The clip backend needs temporal context and returns a sequence. Connecting it once per frame would duplicate whole clips. A future frame backend must support frame identity, cancellation, resume and cache validation before connecting that API.
3. Benchmark skins.render_3d and _span_pixels on fixed meshes and compare frame latency and peak memory before considering Rust or C++ extensions. Require matching pixel coverage, alpha and color, cancellation and a Python fallback. Keep existing native NumPy, Pillow and FFmpeg processing. No measured case supports a second .NET UI, a TypeScript runtime for the native app or a new FFI dependency. The existing project board remains a separate development tool.
4. In Skin Studio, stage each version before publishing the export set. Inject disk-full and worker termination between file writes in a disposable profile. Require the prior version, journal edits and a successful retry. Keep thumbnail bitmap creation on Tk and measure material generation before moving it off-thread.
5. Keep the owner's engine modules unchanged. The audit did not exercise live games, audio applications, physical GPU failure, real model downloads or cross-vendor performance.

## Icon cache checks

Both applications keep their own assets and can start independently. Each Tk root owns a
128-entry least-recently-used image cache. The FL button keeps normal and hover images alive.
A headless run requested 512 colors of the 16 px chat mask using fake image objects in each
module. Before the change (d53fdc3), 512 objects remained after the root was dropped. After
the change, 128 remained during the run and zero remained after dropping the root and collecting.
These are object counts. Native Tk memory use and visual quality still need live checks.

## Duplicate code review

At 56961bd the module scan reported six matching function pairs. Four are icon helpers
(`_load`, `size`, `_rgb`, `app_icon`) and one is `_colorref` in KaiYou and FL Companion.
Each icon module resolves its own asset directory. Check independent launching and packaged
asset paths before sharing implementations. The sixth pair is `short` in dev/claude_monitor.py
and dev/handoff.py. No tracked Python, Python windowed, JS or batch files larger than 100 bytes
were byte-identical at 5d013b3. Keep the Nova compatibility package for existing plugins.

## Build and CI

The map uses tracked paths in Git and a filtered traversal in unpacked handoffs. It includes .pyw launchers, CI and large files. At the map checkpoint the index decreased from 302,949 to 193,668 characters excluding newlines while growing from 321 to 328 files. Regenerate it after structural changes.

The workflow keeps installation, checksum and command checks. Main, tags, manual dispatch and PRs targeting main receive the full matrix. Other docs-only changes stop at preflight. Board-only changes use board contract tests. Unknown diffs default to full coverage. Python dependency downloads are cached by the shared requirements file. Action revisions are pinned. Obsolete runs cancel per event and ref. Linux runs the existing Xvfb suite, Windows checks desktop isolation and macOS runs headless smoke tests. Python 3.14 remains advisory. No release was published.
