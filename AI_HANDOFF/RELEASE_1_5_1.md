# KaiYou 1.5.1 source stability handoff

December 19, 2026. This patch is based on the supplied 1.5.0 source ZIP, not a rebuilt Windows Portable distribution. Preserve the original archive and back up your data before switching to a fresh extraction. No live profile, PC settings, model weights, or private data were modified in preparing this release.

## Changes

- Runtime: web learning is opt-in for new profiles (existing saved choices are retained); shutdown rejects new chat submissions, broken stream cleanup releases active chat state, worker file decoding isolates malformed/oversized/nonregular inputs, and stale detection starts at 120 seconds.
- Command Center: independently reports worker-file and guide-worker sources, distinguishes unavailable/partial data, recovers from rendering errors, and reports refresh state. The standalone Project Monitor.bat reads the existing board without starting a profile or AI service; the original Hub workflow remains available.
- Jobs/CLI: recover valid queue rows, pin writes to the opening profile, save priorities immediately, preserve terminal states when consumers close streams, and report malformed CLI input and errors.
- Memory: validate local export structure before merging; roll back unsuccessful database imports.
- FL Companion: protect existing exports with unique names, isolate autosaved notes by project, atomically replace settings and notes, handle malformed command options, and request graceful watcher shutdown. Built-in music commands also preserve prior MIDI exports.
- Release: package version derived from source version, root TODO preserved, manifests reject invalid/duplicate paths and separate data integrity from dependency checks.
- The nine bundled Blackhole/HexBin engine source files are byte-for-byte identical to the input archive.

## Independent review and test evidence

Four implementation agents plus an Astra Medium reviewer coordinated the work. The independent reviewer approved for source handoff. Reported evidence (runs overlap; do not add counts into a single total):

- Combined vendored-engine and runtime review: 2,547 passed, 1 GUI skip. Installation self-check: 126 commands registered.
- Original 1.5.0 baseline: 616 passed, 11 skipped, 1 missing fixture from the temporary test copy. Restoring the omitted Samples folder and rerunning the exact failing test passed (617 passing baseline checks across those two runs). All 10 display-skipped tests subsequently passed under a virtual display: 627 distinct baseline tests passed, one optional PyTorch test skipped.
- Updated runtime: 34 focused passes, 1 GUI skip; queue/CLI/memory: 47 focused passes; FL: 7 focused passes; independent integrated FL, memory, music, and dashboard review: 26 passes and 1 display skip. The virtual display verified dashboard and center (6 passes), and the standalone monitor's read/refresh, filter, selection, malformed-file recovery and close. Board and manifest suite: 11 passes.
- Real offline Companion generation: four MIDI files, 11 readable non-silent one-shots and a 15.021-second non-silent mixed WAV. Three repeated standalone chords exports produced distinct files and category-only learning events. A real Tk Companion smoke test switched projects with separate notes, exported MIDI, accepted an apostrophe-containing command and saved notes/settings on watcher-pipe EOF before exiting successfully.

The extracted 1.5.1 ZIP passed 296 manifest checks, loaded all core desktop libraries, registered 126 commands, passed all 11 board/manifest tests, and passed 117 integrated tests with 5 headless skips. The final archive rebuild only updates this release record and completed board status.

## Remaining real-world validation

No live Windows PC, real GPU pipeline, actual Ollama model, FL Studio installation or Windows watcher was tested during this release. The Windows watcher was tested with mocks; GUI smoke tests used a Linux virtual display. No portable Windows Python runtime was available to build a portable release. The existing music slash commands still use a shared Documents export folder rather than the embedded Companion's profile-scoped folder. Existing saved web-learning choices are not reset automatically; review Learning controls if an earlier version enabled the feature. The optional legacy local browser board remains in the package for compatibility, though the new monitor is native and read-only.

Use the supplied SHA256SUMS.txt and Verify files.bat before running KaiYou Hub.bat. For this source release, Python 3.12 with Tk and the desktop libraries is required; follow QUICK START.txt.
