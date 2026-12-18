# KaiYou AI 1.3

KaiYou brings a Windows command center, local knowledge search, music tools, media editing and a CS2 finish designer into one desktop hub.

[Quick start](QUICK%20START.txt) · [Project guide](KaiYou%20Project%20Guide.docx) · [Structure and agent handoff](AI_HANDOFF/STRUCTURE.md) · [Latest reported status](project-board/STATUS.md)

![KaiYou command center](Screenshots/KaiYou%20-%20Hub.png)

## Run on Windows

1. Extract the **Windows Portable** release ZIP to a writable folder. The repository source ZIP does not include Python. For a source checkout, install Python 3.12 with Tk and run nova-ai/setup_kaiyou.bat.
2. In a release extraction, run **Verify files.bat** before editing the project board.
3. Open **KaiYou Hub.bat** and select or create a profile. Use F6 and arrow keys to navigate. Choose Hub settings for text size, contrast and layout.
4. In Knowledge, import Markdown files or a folder. Type `/research local groove` in Chat to find matching local notes. Try `/teach response style = concise` and `/preferences` for personal settings.

Offline search and named preferences work without a generative model. Conversational generation needs a configured Ollama installation. Local learning updates references and preferences. The hub can schedule 15 guide jobs with up to four simultaneous readers. Automatic web learning starts disabled in a new hub profile.

## Production dashboard

Open **Project Board.bat**, then visit [the local dashboard](http://127.0.0.1:8766) on that PC. Use **Copy handoff** on any task. Run project-board/monitor.cmd for terminal updates. Agents publish progress with [board.py](project-board/README.md). The GitHub status file is a snapshot of the committed board. Local changes require a Git commit to appear here.

![Live board example](Screenshots/KaiYou%20-%20Project%20board.png)

## Media and storage

The suite includes original sample music, a controller model and five preview meshes. For the 35 tested Valve models use Download Workshop models inside Skin Studio. Personal profiles and model downloads belong outside Git. Read the [GPU](AI_HANDOFF/GPU_VIDEO.md), [FL Studio](AI_HANDOFF/FL_VALIDATION.md) and [test](AI_HANDOFF/REGRESSION.md) reports for hardware coverage and limitations. Test fixtures in nova-ai/tests/fixtures are analysis inputs. Do not run them.

The repository license applies to original project code. Bundled runtime components retain their own license notices. Third-party applications and their model packs are obtained separately.

[Add a command, customize or clean up](nova-ai/docs/EXTENDING.md) · [Import Markdown and research notes](nova-ai/docs/MARKDOWN.md)

In Learning controls, open **Study Markdown** to check recall, watch file edits and run a local team. **Shared notes** shows related topics across the selected notebook. See the [study template](nova-ai/docs/MARKDOWN.md).
