# KaiYou 1.3 production

[Live dashboard](http://127.0.0.1:8766) · [Agent instructions](README.md) · [Project structure](../AI_HANDOFF/STRUCTURE.md)

**28 of 29 completed** · 1 running · 0 blocked · 0 queued

Updated on each board command. Reopen this preview if your editor caches it.

## Running

| Task | Owner | Latest report | Updated UTC |
| --- | --- | --- | --- |
| Save 1.3 to GitHub | Release | Staging clean sources and guide for a new 1.3 branch. Personal profile data remains outside Git. | 2026-12-18T18:47:13Z |

## Done

| Task | Owner | Latest report | Updated UTC |
| --- | --- | --- | --- |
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
| Audit 1.3 release priorities and verification gaps | Overview | Source and board audit recorded in AI_HANDOFF/RELEASE_1_3.md. Check active transfer limits, FL MIDI inspection and clean portable extraction. | 2026-12-18T18:37:09Z |
| Run the ZIP image OCR check | KaiYou · Knowledge tools | ZIP image extraction and recall passed with FFmpeg, Tesseract 5.5.0 and English data in a temporary test environment. | 2026-12-18T18:33:39Z |
| Deliver the verified project guide and ZIP | Handoff | Windows guide, screenshots and verified source archive with SHA256SUMS.txt. | 2026-12-18T18:28:36Z |
| Skin Studio and Valve Workshop models | Skin Studio | 35 official models cached on Live. Real AK-47 loaded. Five standalone previews and six materials and patterns. | 2026-12-18T18:28:36Z |
| Live learning speed and gaming cap | KaiYou | Simulated game cap, lower manual target, recovery and audio protection passed. | 2026-12-18T18:28:36Z |
| Learn preferences from prompts | Sol | Tested profile isolation, updating, recall and removal of named preferences. | 2026-12-18T18:28:36Z |
| Schedule up to 20 local learning jobs | Knowledge | Tested 20 admitted jobs with four concurrent readers and serialized writes. | 2026-12-18T18:09:25Z |
| Separate sibling profiles and learning databases | Local storage | Verified profile isolation, migration, concurrent writers and restart persistence. | 2026-12-18T18:09:25Z |
| Unify the native suite and project monitor | Desktop | Hub integration test opened chat, project progress, editor, Skin Studio and embedded FL Companion. | 2026-12-18T18:09:24Z |
| Verify CUDA video and automatic NVENC selection | KaiYou · Media tools | The RTX 3080 rendered a 90-frame CUDA resize and NVENC encode. KaiYou /video compress also selected NVENC and both results decoded in full. Evidence in AI_HANDOFF/GPU_VIDEO.md. | 2026-12-18T18:05:00Z |
| Smoke-test local image generation | KaiYou · Image generation | The real /image command generated a verified 128×128 PNG with an offline tiny safetensors model on CUDA. Evidence in AI_HANDOFF/GPU_VIDEO.md. | 2026-12-18T18:05:00Z |
| Verify Blender render and model export | KaiYou · 3D tools | Blender Cycles rendered the controller on OptiX. KaiYou generated a Workbench preview and exported GLB and OBJ from the model script. Evidence in AI_HANDOFF/ON_DEVICE.md. | 2026-12-18T18:05:00Z |
| Verify FL Companion MIDI and audio exports | FL Companion | Eight MIDI exports parsed successfully. Both WAV previews and all 11 one-shots were readable and non-silent. Evidence in AI_HANDOFF/FL_VALIDATION.md. | 2026-12-18T18:05:00Z |
| Verify native FL Studio rendering | FL Studio | FL Studio 2025 rendered the disposable 3OSC demo to a 2.01-second stereo WAV, successfully decoded by FFmpeg. Evidence in AI_HANDOFF/FL_VALIDATION.md. | 2026-12-18T18:05:00Z |
