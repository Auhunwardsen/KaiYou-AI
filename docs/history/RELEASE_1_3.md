# KaiYou 1.3 release handoff

This is a source and board review. Earlier completion records describe earlier builds. Capture fresh evidence against the ZIP that will ship.

## Ownership and dependencies

The release lead owns the candidate and the final decision. The desktop lead integrates the native UI. Learning, media and FL owners verify their modules through that UI. The board owner checks that every client sees the same results. The packaging owner builds after integration and reports extraction results to the release lead.

Paths below are relative to kaiyou-app/kaiyou unless marked as suite paths.

## P0 before distribution

1. **Desktop** — The suite launcher KaiYou Hub.bat selects profiles.py or live_center.py. Trace both paths into hub.py and the monitor. Verify one consistent way to reach chat, guides, Skin Studio, FL and project progress. Test keyboard-only navigation, visible focus, readable contrast and 150% scaling. Change appearance, restart, switch profiles and confirm isolation and reset.
2. **Learning** — guide_index.py declares MAX_JOBS = 15. Queue 16 local guides offline, record peak active jobs, cancel one and verify queue recovery. Check that local work respects resource pauses. In bandwidth.py the configured share defaults to 1% and gaming limits it to 3% if higher. Start above 3%, enter and exit a game during one long transfer and measure throughput. Check that the active learner refreshes its limit, respects lower settings and retains the daily budget.
3. **Privacy** — Test explicit preference creation, review, correction, deletion and restart in two profiles using TEACH_KAIYOU.md. Verify which saved instructions reach a new chat. Editing a preference leaves the original transcript intact. Keep raw chat out of automatic learning telemetry.
4. **Board** — Use suite project-board/board.py add or set for writes. project.py reads schema 1 from project-board/progress.json. Update two tasks concurrently, compare CLI list, native monitor and the local progress.json endpoint, then restart. Confirm stable IDs, owners, details, timestamps and status counts. Record each result and blocker in the task detail.
5. **Packaging** — Check suite package.py output names and embedded version labels for 1.3. Exclude temporary edit directories, test output, profiles, downloaded assets and prior archives. Build with package.py --portable. Extract to a new path containing spaces, run Verify files.bat before board updates and launch offline without system Python or the sibling test runtime. Confirm the bundled interpreter loads Tk and both apps open. Record ZIP name, SHA-256 and test machine.

## P1 integration evidence

- **Skin Studio** — valve_models.py references Valve's Workshop geometry ZIP. Check consent, import of an official OBJ, UV alignment in skinstudio.py, cached reopening offline and recovery from an invalid archive. Keep downloaded geometry outside the distributed ZIP.
- **Media** — Use GPU_VIDEO.md as a baseline. Record actual encoder, device, output dimensions and playback after a short export. Repeat with acceleration unavailable. Report untested hardware explicitly.
- **FL** — Follow FL_VALIDATION.md for exports and native render. The board carried a separate open fl-midi-import task at review. Inspect imported note timing, pitch, duration and tempo in FL Studio against the source MIDI before closing it.

If a check cannot run, identify the missing device, application or input on the board. Keep the release summary explicit about which checks ran on the packaged build.
