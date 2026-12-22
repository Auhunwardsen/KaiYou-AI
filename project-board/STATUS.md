# KaiYou production

[Live dashboard](http://127.0.0.1:8766) · [Agent instructions](README.md) · [Project structure](../docs/development/STRUCTURE.md)

**72 of 72 completed** · 0 running · 0 blocked · 0 queued

Updated on each board command. Reopen this preview if your editor caches it.

## Done

| Task | Owner | Latest report | Updated UTC |
| --- | --- | --- | --- |
| Final verification and main promotion | Codex | Main fast-forwarded to 0be8c2d. Astra integration suite 202 passed, 4 skipped. Check GitHub Actions for exact commit delivery status. | 2026-12-19T23:13:50Z |
| Editor preview recovery | Astra 1 | Verified FFmpeg 320x180 render and preservation of the last frame on input failure. | 2026-12-19T23:11:51Z |
| Skin Studio preview isolation | Astra 2 | Tested 2D/3D process restarts. Synthetic 512px frames identical, isolated first frame 276ms vs local 12ms. | 2026-12-19T23:11:51Z |
| Show reference sources for chat replies | Astra 4 | Conversation-local /sources command, 35 targeted tests passed. | 2026-12-19T23:11:51Z |
| Model tool argument validation | Astra 5 | Malformed requests rejected before supervisor dispatch. 74 targeted checks passed. | 2026-12-19T23:11:51Z |
| Verify remaining features | Astra 3 | Open items reconciled with code and recorded in ROADMAP.md. | 2026-12-19T23:09:49Z |
| Stop test exports opening Explorer | Codex | Silent Windows tests passed including Cold Nights folder suppression and timer alert mock. 180 passed, one skipped in GUI-first order. | 2026-12-19T23:08:32Z |
| Verify published CI pipeline | Codex | Verified three Linux versions on 77e0c24. Extended workflow adds Windows coverage, preflight and reports. Check Actions for run status. | 2026-12-19T23:08:32Z |
| Windows regression checks and handoff | Codex | Windows 939 passed, 6 skipped. New jobs panel and queue 28 passed. Installer validated, GitHub CI tracked on the development branch. | 2026-12-19T23:00:41Z |
| Native generation jobs panel | Codex | View &gt; Generation jobs. 28 checks passed including native Windows controls and draft-only retry. | 2026-12-19T22:59:25Z |
| Cross-platform CI | Sol 4 | CI workflow added for 3.12, 3.13 and optional 3.14. Corrected Linux path handling and GPS fixture. Focused WSL rerun passed. | 2026-12-19T22:55:49Z |
| Command routing regression | Sol 5 | 1470 parse and registry cases passed without invoking handlers. | 2026-12-19T22:51:12Z |
| Real model answer checks | Sol 2 | Two paired local Ollama runs. Reference checks 0/2 to 2/2. Formatting and tool compliance vary. | 2026-12-19T22:51:11Z |
| Connect native agent supervisor | Codex | Research, testing and supervisor each returned 42 for 17+25 on real local Ollama. 39 tests passed. | 2026-12-19T22:51:11Z |
| Shared project and asset formats | Sol 1 | T-07 contract definitions and exchange fixtures passed 25 tests. App adoption still pending. | 2026-12-19T22:49:22Z |
| Focus and retry corrections | Sol 3 | 19 tests passed for concurrent focus updates and malformed results. | 2026-12-19T22:49:22Z |
| Repair and verify Live self-learning | Codex | 17 articles indexed, 4 automatically. Local model cited a scheduled article. 4 other requests rate-limited. Suite 870 passed, 23 skipped. Final 14 checks passed. | 2026-12-19T21:03:15Z |
| Windows verification | Codex | 852 passed and 22 skipped in isolated suite. 25 focused tests passed after integration. Windows Hub relaunched into Project Monitor. | 2026-12-19T20:41:58Z |
| Native command menu | Codex | Windows Hub menu opened Project Monitor directly. Dynamic menu rebuilt twice with stable counts. | 2026-12-19T20:40:24Z |
| Hub file drops, tray and saved panes | Codex | Windows tray registration, both drop handlers and pane save verified. Physical file drops and notifications require manual validation. | 2026-12-19T20:40:24Z |
| Chat attachments and replies | Codex | Local Ollama summarized a synthetic Markdown note and returned the exact requested reference number on follow-up. | 2026-12-19T20:38:46Z |
| Editor and CS2 Studio | Creative | 50 tests passed, four GUI checks skipped. Skin Studio widths reset on reopen. | 2026-12-19T20:36:08Z |
| Hub theme and window placement | Hub | Hub launched on Windows. 34 focused checks passed, one skipped. | 2026-12-19T20:36:07Z |
| FL Companion | Music | 9 tests passed plus isolated native Tk and copied-folder checks. | 2026-12-19T20:36:07Z |
| Native project monitor and release | Coordinator | Final extracted release verified: 296 checksums and all core imports; 126 commands; 117 integrated tests passed, 5 headless skips; 11 board tests passed; source release approved. | 2026-12-19T06:24:36Z |
| FL Companion reliability | 6.2 Sol medium | Seven focused tests plus real virtual-Tk smoke passed. Actual beat audio and samples rendered; notes remain project-specific and watcher-pipe EOF saves and exits cleanly. Windows watcher mocked. | 2026-12-19T06:24:18Z |
| Core regression and safety | 6.2 Sol medium | 47 updated core tests passed. Original baseline plus exact reruns: 627 distinct tests passed (incl. 10 virtual display tests); one optional torch test skipped. | 2026-12-19T06:24:18Z |
| Simple live command center | 6.2 Sol medium | Actual Tk display validation succeeded: 6 tests passed (dashboard and center). Independent read sources, truthfulness and refresh recovery verified. | 2026-12-19T06:23:09Z |
| Independent integration review and approval | Astra medium | Final independent approval for source handoff. Combined engine/runtime check 2547 passed/1 headless skip; final dashboard/FL/memory/music check 26 passed/1 display skip; 11 board checks and 126 commands validated. | 2026-12-19T06:23:09Z |
| Service stability | Astra light | Runtime hardening complete. 34 focused checks passed, one GUI skip. Default web learning off; prior explicit saved preferences retained. | 2026-12-19T06:21:00Z |
| Rebuild candidate ZIPs and verify with real Ollama | Release | Rebuilt from 95f5a21; portable runtime verified by running the suite | 2026-12-19T04:45:43Z |
| Universal hardware and smaller package | Claude | Any-vendor GPU load, cross-OS audio apps, /gpu for AMD/Intel/Apple; portable 50.7 to 42.0 MB with pytest; 95f5a21 | 2026-12-19T04:45:43Z |
| Gaming-first background work | Claude | Borderless fullscreen detection, self-repair stops on game start, keep_alive 10m (0a16835) | 2026-12-19T00:26:28Z |
| Local agent model, inner prompt and tool calling | KaiYou - Learning | Added /model setup (qwen3.5:9b, 32K agent variant on 10 GB cards; shared with OpenCode/AnythingLLM), /prompt with user Core and self-updating Self notes plus history and revert, read-only Ollama tool calling and VRAM release when games or FL Studio need the GPU. Full suite 407 passed. Real Ollama not installed, so the integration remains unverified. | 2026-12-18T21:49:29Z |
| Test and fix the 1.3 candidate | Release | Full suite was not run on the candidate. Fixed a broken test file, two stale tests, a Windows config save PermissionError, a polite cache that ignored its options and order-dependent timing. Result: 407 passed, 4 skipped. | 2026-12-18T21:49:29Z |
| Optimize 3D preview and Blender handoff | KaiYou · Skin Studio | 3D preview now reuses cached float RGB texture arrays, skips fully offscreen faces, drops stale pose frames, and adapts resolution for dense meshes. Blender discovery accepts KAIYOU_BLENDER_PATH. Candidate packaged; tests deliberately not run, runtime performance unmeasured. | 2026-12-18T20:20:18Z |
| Large-file and self-learning improvements | KaiYou · Learning | Implementation complete: .md/.markdown/.txt imports up to 32 MiB, /learn --deep and --topic, full text search, richer collision-safe web inbox references, one-time idle web-learning migration, Ollama startup recovery, complete-stream validation, and CS2 preview caching. Candidate ZIPs built. Tests for the latest changes were not run at the user&#x27;s request; runtime validation remains open. | 2026-12-18T20:11:28Z |
| Schedule up to 15 local jobs | Knowledge | Hub and study batches share a gate with at most 15 slots and four concurrent workers. Production board rejects a sixteenth running entry. | 2026-12-18T18:57:50Z |
| Blackhole and HexBin integrity | KaiYou | 9 engine files identical to recovery. Live SQLite checks passed, Blackhole verified 8 blocks and 8 files. HexBin parsed one empty web archive. | 2026-12-18T18:57:50Z |
| Desktop access | KaiYou | Verified the desktop shortcut target and icon. Recreate it after moving the suite. | 2026-12-18T18:57:18Z |
| Topic review and saved knowledge checks | KaiYou | Verified Markdown outline, answer checks, review, unchanged scores, edit refresh, unwatch, restart and deletion. | 2026-12-18T18:54:27Z |
| Parallel study and shared notes | KaiYou | Verified parallel term extraction, cross-topic links, shared reports across sessions, pause and cache invalidation. | 2026-12-18T18:54:27Z |
| Markdown study panel | Sol | Added a resizable, nonmodal Study Markdown window in Learning controls. It includes file/folder import, paged book/topic lists, numeric selection, Check, Answer, Review, file watching, Run team and Shared notes. Tested minimum sizing and all command routes, and exercised real import, study and watch commands on a synthetic notebook in an isolated profile. | 2026-12-18T18:53:49Z |
| Markdown study outlines | Sol | Markdown headings produce offline study topics with excerpt points and source-backed recall cards. Four focused tests passed. | 2026-12-18T18:51:49Z |
| Save 1.3 to GitHub | Release | Pushed KaiYou 1.3 to github.com/Auhunwardsen/KaiYou-AI on codex/kaiyou-1.3. Source checkpoint fa40c62. Main unchanged. | 2026-12-18T18:49:07Z |
| Large Markdown ingestion | KaiYou | Tested 5.7 MB Markdown, end-of-file recall after restart, replacement, malformed input and scoped removal. | 2026-12-18T18:47:12Z |
| Local Markdown research | Sol | Local research searches indexed Markdown, returns cited passages, and uses no web or model calls. Four focused tests passed. | 2026-12-18T18:46:43Z |
| Knowledge Markdown import controls | Sol | Knowledge now includes native multi-file and folder pickers. Markdown imports run in a single background job, report in Knowledge, and refresh the local index overview and current search. Isolated UI test covered both pickers, cancellation, duplicate-job prevention, reports, and refreshed results. | 2026-12-18T18:46:11Z |
| Verify and deliver KaiYou 1.3 | Release | Verified the 1.3 Windows Portable candidate in a fresh path with spaces. Bundled libraries, hub restart and MIDI comparison passed. | 2026-12-18T18:44:17Z |
| Measure image refinement with production weights | KaiYou · Image generation | SD-Turbo on RTX 3080. Verified 512x512 draft and 640x640 refined output in 2.87 seconds at 3.84 GB peak allocation. | 2026-12-18T18:44:16Z |
| Offline prompts | Sol | Named preferences and attributed guide excerpts are available offline. The full Windows test suite also passed the Git plugin check. | 2026-12-18T18:44:16Z |
| Verify the Windows regression suite | KaiYou · Windows validation | Extracted 1.3 candidate passed 352 tests. One platform skip. Five board checks passed separately. | 2026-12-18T18:42:26Z |
| Launcher review | Sol | Added mido and required libraries in developer setup, Python launcher fallbacks and bundled standalone Companion support. | 2026-12-18T18:42:26Z |
| Inspect imported MIDI notes in FL Studio | FL Studio | FL Studio 2025 imported and re-exported the melody. All 23 pitches and relative starts matched at 142 BPM. MIDI data verified. The separate WAV test was silent. | 2026-12-18T18:41:28Z |
| Streaming bandwidth check | Sol | One fake HTTPS stream exercised the 9%, 3%, 1%, and recovered 9% limits. All 3 bandwidth tests passed. | 2026-12-18T18:41:03Z |
| Board handoff verification | Sol | Five board tests passed, covering Markdown formatting, concurrent publication, validation, and local HTTP routes. | 2026-12-18T18:40:59Z |
| Dashboard controls | Sol | Added combined owner and status filters, status-aware search, accessible layout, stale snapshot and manual refresh states, and per-task handoff copy. Board tests and JavaScript interaction smoke checks passed. | 2026-12-18T18:40:16Z |
| Hub accessibility | Sol | Added F6 focus switching, arrow and Home/End navigation, visible settings button focus, combined larger text and high contrast, and optional compact abbreviations. Verified keyboard, minimum window sizing, and preference persistence across restart in an isolated profile. | 2026-12-18T18:40:03Z |
| Windows portable version | KaiYou | Extracted bundled runtime passed hub UI, embedded Companion, settings and guide search on Windows. First render now uses a bounded wait in tests. | 2026-12-18T18:37:23Z |
| Audit 1.3 release priorities and verification gaps | Overview | Source and board audit recorded in docs/history/RELEASE_1_3.md. Check active transfer limits, FL MIDI inspection and clean portable extraction. | 2026-12-18T18:37:09Z |
| Run the ZIP image OCR check | KaiYou · Knowledge tools | ZIP image extraction and recall passed with FFmpeg, Tesseract 5.5.0 and English data in a temporary test environment. | 2026-12-18T18:33:39Z |
| Deliver the verified project guide and ZIP | Handoff | Windows guide, screenshots and verified source archive with SHA256SUMS.txt. | 2026-12-18T18:28:36Z |
| Skin Studio and Valve Workshop models | Skin Studio | 35 official models cached on Live. Real AK-47 loaded. Five standalone previews and six materials and patterns. | 2026-12-18T18:28:36Z |
| Live learning speed and gaming cap | KaiYou | Simulated game cap, lower manual target, recovery and audio protection passed. | 2026-12-18T18:28:36Z |
| Learn preferences from prompts | Sol | Tested profile isolation, updating, recall and removal of named preferences. | 2026-12-18T18:28:36Z |
| Separate sibling profiles and learning databases | Local storage | Verified profile isolation, migration, concurrent writers and restart persistence. | 2026-12-18T18:09:25Z |
| Unify the native suite and project monitor | Desktop | Hub integration test opened chat, project progress, editor, Skin Studio and embedded FL Companion. | 2026-12-18T18:09:24Z |
| Verify CUDA video and automatic NVENC selection | KaiYou · Media tools | The RTX 3080 rendered a 90-frame CUDA resize and NVENC encode. KaiYou /video compress also selected NVENC and both results decoded in full. Evidence in docs/evidence/GPU_VIDEO.md. | 2026-12-18T18:05:00Z |
| Smoke-test local image generation | KaiYou · Image generation | The real /image command generated a verified 128×128 PNG with an offline tiny safetensors model on CUDA. Evidence in docs/evidence/GPU_VIDEO.md. | 2026-12-18T18:05:00Z |
| Verify Blender render and model export | KaiYou · 3D tools | Blender Cycles rendered the controller on OptiX. KaiYou generated a Workbench preview and exported GLB and OBJ from the model script. Evidence in docs/evidence/ON_DEVICE.md. | 2026-12-18T18:05:00Z |
| Verify FL Companion MIDI and audio exports | FL Companion | Eight MIDI exports parsed successfully. Both WAV previews and all 11 one-shots were readable and non-silent. Evidence in docs/evidence/FL_VALIDATION.md. | 2026-12-18T18:05:00Z |
| Verify native FL Studio rendering | FL Studio | FL Studio 2025 rendered the disposable 3OSC demo to a 2.01-second stereo WAV, successfully decoded by FFmpeg. Evidence in docs/evidence/FL_VALIDATION.md. | 2026-12-18T18:05:00Z |
