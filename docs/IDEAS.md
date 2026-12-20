# Ideas and concepts

Not commitments. When the owner says yes to one, move it to FEATURES.md.

## Concepts that guide KaiYou

- **One place for everything.** A personal command center instead of twenty separate tools.
- **It grows with you.** It learns what works for this person on this PC and uses that everywhere.
- **Invisible until needed.** Fast, light, and quiet while gaming or making music.
- **Always reversible.** Safe to try anything, because it can be undone.
- **Build on good work.** Use open-source projects and official tools where their license allows it.

## Waiting for a decision

| Idea | Question for the owner |
| --- | --- |
| Optional ffmpeg download with the portable version | Worth the larger optional download? |
| Crash replay stops at the first bad step | Today it skips the bad step and continues. Change it? |
| One window trial with Qt (PySide6) | Docking and a more modern look, but a large download and rewriting each window |
| Watching which apps are used to suggest help | Useful for "learns my habits", but private. Would need to be off by default and stay local |

## Good candidates

- GPU 3D viewer for Skin Studio, with the current renderer as fallback.
- Stickers placed directly on the 3D weapon; paint brush and eraser; wear presets.
- OpenUSD export and denoised renders from `/model3d`.
- Edit only the masked part of a picture at full quality, then blend it back.
- First-run benchmark that picks the model, context size and quantization for the PC.
- One-file Windows build, compared against the portable ZIP on a clean PC.

## Parked

- A universal texture and material tool for other games and 3D work. Do not start without the owner's yes.

## Declined

- Decompiling paid plugins to copy them.
- Web-based interfaces, including Tauri and Electron.
- Bundling Valve models or other copyrighted assets.
- Rebuilding Unreal or Blender inside KaiYou.
- Rewriting KaiYou in another language. Only a measured slow spot justifies native code
  ([why](reference/LANGUAGE.md)).

## Technology to re-check each release

| Area | Current position |
| --- | --- |
| Python | 3.12 or 3.13. 3.14 is tested in CI but optional |
| Ollama and models | Probe features when running; never hard-code versions. Re-test the default models |
| Video models | Only through the worker, behind the memory step-down, after checking the license |
| Packaging | Try Nuitka against the portable ZIP |
