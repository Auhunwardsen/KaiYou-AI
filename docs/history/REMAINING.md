# Remaining work on development

## Resume T-09 | In progress

T-06 through T-08 have recorded evidence in dev/task_ledger.json. Skin Studio previews now use the shared generation worker protocol. A failed worker startup falls back to local rendering. A crashed render is not repeated in the Hub. The next request can start a fresh worker. Tests covered 2D and 3D restarts between requests and a simulated timeout. Editor still uses a separate FFmpeg process with one retry on failed output. A real render and a missing-input check preserved the last good frame. Exports and material thumbnails have not been migrated.

- Compare draft and settled frames with fixed inputs. Scrub and orbit rapidly, reject stale results, then close mid-render.
- Simulate worker death, timeout and out-of-memory. Verify responsive UI, intact edits, bounded restart, fallback and a successful next render. Record frame times and memory before and after.
- Record tests and remaining hardware gaps in dev/task_ledger.json before closing T-09.

## Next priorities

1. **AI quality and reliability.** Reproduce the paired Ollama evaluation in dev/evaluations/answer_eval.py against the same model and prompts. Inspect remaining failures and demonstrate a real self-build retry in a disposable profile. Keep development models separate from the app.
2. **Finish Phase A.** Add video proxies and Create caching with invalidation checks. Migrate remaining powertools video commands to exact frame timing and test long fractional-rate clips. Verify Blender cancellation leaves no child processes or partial final output.
3. **Desktop and shared formats.** Build the top menu from capabilities.py, then a collapsible right panel and tray support. Test keyboard access and layout restoration. T-07 covers shared_contracts.py fixtures. Prove live adoption with an asset round trip between apps including provenance and rejection of malformed input.
4. **CS2 Skin Studio.** Match seed placement across 2D, 3D and four random thumbnails. Add crease-aware normals and height/normal shading beyond the existing material preview. Test knife/glove OBJ import, recent files and missing UV feedback. Keep the universal tool parked.
5. **Resource use.** Check embedding suspension under battery saver and macOS borderless fullscreen. Benchmark persistent OBJ caching and repair staging separately. Require cache invalidation and prove staged edits cannot change originals.

## Decisions and proof still needed

- Preserve skip-and-continue crash replay pending an owner decision on stopping at the first error. Optional portable ffmpeg is also undecided.
- Separate real Torch, Diffusers, GPU failure and memory tests from simulations. Verify Windows installers, FL Companion watcher and Git and ZIP updates in disposable installs. Compile and exercise FilmCraft and PhotoCraft patches before claiming support.
- Use DEVELOPMENT_PLAN.md for longer-term Game Studio, Unreal, learning and deployment milestones. Its preserved TODO predates completed optimizations. Use TODO.md and current code for individual items.
- Before promotion, run the full isolated suite, verify.py and exact-commit CI. Record skips, platform coverage and rollback evidence. Promotion requires owner approval.
