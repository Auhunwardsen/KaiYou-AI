# Windows regression verification

The regression run used portable Python 3.12.16 on Windows and a disposable copy of the source and fixtures. The test copy placed `kaiyou-app` and `fl-companion` side by side. `TEMP`, `TMP`, `KAIYOU_HOME`, and the profile and app-data paths pointed inside the disposable test workspace. The media run used the existing FFmpeg 9.0.2 executable from the portable runtime on `PATH`. No dependencies were installed. Tk windows were opened only by the automated GUI tests.

## Results

| Test group | Result |
| --- | --- |
| Center and FL export event integration | 3 passed |
| Core, Skin Studio, and GUI | 34 passed in the group, plus the Git plugin test on a targeted rerun |
| Other KaiYou tests with FFmpeg available | 256 passed, 2 skipped |

The Git plugin test initially hit a Windows sandbox restriction when Git for Windows tried starting its shell. The targeted rerun with a disposable profile, local repository, and loopback mock service passed outside that restriction.

An initial combined run produced Tk image errors that did not recur when the center tests ran separately from the core, Skin Studio, and GUI group. The same initial run saw a ZIP revert assertion fail once. Its targeted rerun passed. The failing run used a fixture that wrote ZIP entries with the current time, and a separate check confirmed that a two-second entry timestamp change alters the digest of an otherwise identical archive. This can cause the fixture to present three distinct archives to the engine where it expects two.

## Follow-up fixes

The ZIP revert test now uses a fixed entry timestamp and passed again. A new device-code test passed after /doctor was corrected to identify intentionally disabled devices. The center GUI test now holds a real Tcl dropdown open while a worker changes status. All four center checks passed. The running window also reported successive successful renders after the fix. This brings the total to 295 distinct passes across groups and two skips.

## Remaining coverage limits

- ZIP image OCR requires Tesseract. The availability checks found FFmpeg but no Tesseract executable in the checked Windows install locations, portable runtime, or `PATH`.
- The automated suite exercised the model export flow and mocked Blender trials. A separate on-device run used portable Blender 4.5.3 LTS to render the controller with Cycles and OptiX on the RTX 3080. KaiYou also generated a Workbench preview and exported GLB and OBJ through its model3d path. [On-device verification](../reference/ON_DEVICE.md)
- The Linux activity test is skipped on Windows.

## Latest Windows checks

The final focused run passed 44 tests across preferences, bandwidth, Valve archive handling, materials, original meshes, Skin Studio and the Command Center. These overlap earlier runs. The game signal and audio pause were simulated. The hosted Windows Studio downloaded Valve's pack and loaded the AK-47. The Live profile has 35 cached Workshop models. A new profile needs a separate download.

The live production board serves reported task state. Use project-board/monitor.cmd in the terminal, with once for a snapshot. The Live profile opened in monitor mode after the update. Web learning is opt-in. Learning updates local records and retrieved context. It does not patch application code or train model weights.

## OCR follow-up

The formerly skipped test_media_inside_zip_is_analyzed passed with FFmpeg and checksum-verified Tesseract 5.5.0.20241111 with English tessdata_fast in a temporary folder. The test generated a text image, placed it in a ZIP, ran the ingestion path and found ZIPPED through recall. No system-wide OCR installation was made.

## KaiYou 1.3 Windows release

The extracted 1.3 source candidate ran the complete kaiyou-app/tests suite against disposable user and application data. It recorded 352 passes in 144.74 seconds. The only skip was a platform-specific check in test_powertools.py on Windows. The later test for a cap change within an open stream passed with a simulated clock and game signal. It exercised 9%, 3%, 1% and recovery to 9% without reopening the response. All five board tests passed including Markdown publication and concurrent writes.

Cold-start UI testing exposed a brittle 1.2-second wait. The integration check now waits for the first successful render with a 12-second deadline. The bundled Python and UI passed a fresh extraction test covering search, remembered settings, embedded FL Companion, local indexing and restart. The project board was rendered in a temporary Chrome profile and displayed live counts, search, owner filters and Copy handoff controls. Browser captures show task counts at capture time.

## Markdown follow-up

Thirty focused Windows tests passed together, covering large documents, restart, selective removal, offline prompts, desktop controls, bandwidth and core behavior. A UTF-8 test file over 5 MB retained a final unique phrase after restart. The importer replaced earlier content after an edit and preserved prior entries on an invalid replacement. Separate local research tests verified that matching and unmatched local queries avoid model and web calls.

## Study and shared notes

The final focused run passed 57 tests covering study, Markdown, preferences, local research, offline chat, storage, guide workers, learning speed, desktop dashboard and core commands. These overlap the earlier suite. A separate isolated desktop check imported a notebook, opened a topic, answered a generated check and toggled watching in Learning controls.

## Stability limit and engine verification

The final storage and integration run passed 42 tests including the bundled engine runner. All six production board tests passed, including rejection of the sixteenth running entry and admission after a slot is released. All nine vendored Blackhole and HexBin engine files matched the original recovery archive byte for byte. The app keeps its web speed adaptation outside the vendor code. The new read-only check is documented in STRUCTURE.md.
