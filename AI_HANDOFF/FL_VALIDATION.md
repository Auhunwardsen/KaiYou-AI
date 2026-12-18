# FL Companion and FL Studio validation

Validated on Windows on December 18, 2026 with Python 3.12.16 and Tk 8.6.15. The generation test opened the real FL Companion window and submitted commands through its command bar handler. The test profile, exports, settings, and local KaiYou history were written under `../tmp/fl-validation-oqcr5ph3/` relative to the suite root.

## FL Companion

| Test | Observed result |
| --- | --- |
| `/beat drill F# 142` | Generated a four-part MIDI kit, 11 WAV one-shots, a beat plan, and a mixed preview. |
| `/chords dark F#`, `/melody`, `/drums drill`, `/arp bounce 1/16` | Each command saved its own MIDI export. The test profile recorded the four export categories in local KaiYou history. |
| `/render` | Generated a separate preview WAV from the current chords, melody, and drums. |
| MIDI parsing | All eight exports parsed as type 0 MIDI with one track, 96 PPQ, approximately 142 BPM, balanced note-on and note-off counts, and an end-of-track event. The four kit tracks had 12 chord notes, 23 melody notes, 55 drum notes, and 8 bass notes in this run. |
| Audio parsing | Both previews were 15.021 seconds of mono, 16-bit, 44.1 kHz PCM. Their peaks were 30,579 and 31,730 on the 16-bit scale. All 11 one-shots were readable and non-silent. |

The preview playback calls returned without errors during the GUI test. Physical audio output was not monitored.

## FL Studio

No FL Studio session was running before the test. The 2025 and 21 Start menu shortcuts point to a missing `G:\FL STUDIOS\FL64.exe`. Two binaries were found under `G:\Music`. The test used `G:\Music\FL STUDIOS\FL64.exe` version 25.1.6.4997.

FL Studio 2025 launched with a disposable copy of Companion's `1 Chords.mid` on the command line. Windows reported the window as responsive and exposed the Channel Rack and Playlist. The process loaded `FLEngine_x64.dll`. The window metadata did not expose the imported notes, so this confirms startup with the MIDI argument and leaves note import unverified.

An independent WAV export test called FL Studio's documented command-line renderer on a disposable copy of the bundled `3OSC.flp`. It exited with Windows status `0xC0000602` and produced no WAV. Once the FL Studio session had closed, a retry from the actual FL Studio installation directory with /R /Ewav, an explicit /O output directory and the disposable FLP returned exit code 0. FFmpeg decoded the complete 353,904-byte WAV. It contained 2.01 seconds of stereo 16-bit PCM at 44.1 kHz, with a mean level of -19.3 dB and a peak of -9.0 dB. This verifies native FL rendering of the bundled demo. The MIDI import was a separate check. The Companion watcher's fl_running function detected the running FL64 process. [Image-Line command-line export documentation](https://www.image-line.com/fl-studio-learning/fl-studio-online-manual/html/fformats_save_export.htm)

The test used default FL Studio startup settings. No personal project was opened, no preferences were edited manually, and no Companion watcher was installed.

## MIDI follow-up

The included 2 Melody.mid contains 23 positive-velocity note starts at 142 BPM. A disposable command-line render returned a 298,335-frame stereo WAV at 44.1 kHz, approximately the expected duration. All samples were silent. A separate MIDI export attempt produced no output while the original test instance was open. Neither establishes pitch fidelity. The successful 3OSC demo render described above remains valid.

To check pitch fidelity, start a fresh project with a playable instrument and import the melody as described in QUICK START.txt. The first four MIDI pitches should be 69, 68, 68, 69. Confirm 23 starts over four bars. For a machine check, export just those notes from the Piano roll as a new MIDI file and run the included Compare melody.bat with that file dropped onto it. The check compares pitches and relative starts, with a small tolerance for timing resolution. It does not evaluate the instrument or sound quality.

### Successful clean-session MIDI round trip

After the first FL instance exited, the same FL Studio 2025 installation rendered the disposable MIDI with /R /Emid and a separate output directory. The resulting 432-byte file differs from the 235-byte input. Compare melody.bat confirmed every one of the 23 note pitches and relative starts within 1/48 beat. The exported tempo was 422535 microseconds per beat (142 BPM). The input lasts 6.76056 seconds and the exported file 6.76496 seconds. This verifies note import and re-export. The earlier silent WAV is a separate result. Sound routing and physical speakers were not verified.

Recheck the supplied evidence by dropping Samples/FL verification/FL Melody roundtrip.mid onto Compare melody.bat.
