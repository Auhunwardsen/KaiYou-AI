# Self-repair and self-build (kaiyou/selfrepair.py, added 2026-12-18)

KaiYou can propose repairs in a **testing copy**. The default configuration enables idle repair attempts. Availability depends on the local model, available resources and test environment. A candidate can fail or produce no useful improvement. Applying a change to the installed application requires the user’s confirmation.

Prompt learning, application repair and repository development have separate responsibilities. A preference can influence an answer without changing code. A local repair does not update GitHub or close a development task. See [model setup](LOCAL_AGENT.md) and [repository instructions](../../AGENTS.md).

## Loop

1. **Find work** (`next_work`), in this order:
   - queued goals from `/selfbuild <goal>`;
   - new error signatures in `data/kaiyou.log` raised inside KaiYou's own code (dedupe list `seen`);
   - one improvement for the command with the most failures or the slowest average
     (`evolve` usage stats, `self_build_ideas` setting).
2. **Testing version**: `make_stage` copies `kaiyou/`, `tests/` and `dev/` to `data/selfbuild/<id>/suite/kaiyou-app`.
   It also copies the read-only siblings `Samples/` and `fl-companion/`, so the layout matches the real suite.
   Caches, the output the tests write again (`tests/screens`, `tests/fixtures`) and example media are skipped,
   so a copy stays a few MB.
3. **Change**: the local model returns JSON search/replace edits (`ask_patch`). Lessons from earlier
   attempts are included in the prompt. `apply_edits` only accepts `.py` files under `kaiyou/` or `tests/`.
   Each `old` snippet must occur exactly once, and the result must parse. The plugin safety scan must
   not report more risky calls than before. These are **protected** and can never be edited:
   `kaiyou/engines/` (Blackhole/HexBin, the user's code), `selfrepair.py`, `journal.py`, `plugins.py`
   and `polite.py`.
4. **Test**: `run_tests` runs pytest in a separate process at below-normal priority with a temporary
   KAIYOU_HOME and `KAIYOU_HEADLESS_TESTS=1`. In that mode conftest skips every test that opens a Tk window,
   so background testing never steals focus from the user. GUI code is therefore less covered by
   self-repair, so review GUI diffs by eye. If pytest is missing it runs an import check instead. `baseline()` caches the result of
   the unchanged app per source hash.
5. **Retry**: if tests fail, the model sees the pytest failure report and the code with its change
   already applied. It may correct itself up to `MAX_RETRIES` (2) times, and each retry is tested again.
   Collection errors (a new test that cannot import) and edits rejected by the snippet check are fed
   back too, so the model can correct a wrong snippet or a missing function.
6. **Judge**: a candidate is ready only if it adds no failures. If the unchanged app already fails,
   the candidate must fix at least one of those failures. A **build** must also add or update a test in
   `tests/` (unless it made an already failing test pass): a live run on 2026-12-18 showed a model writing
   a buggy /bpm that passed every old test because it skipped the test it was asked to write. Missing
   tests are fed back as a retry.
7. **Learn**: every attempt saves a lesson note (`source: selfrepair`) that later attempts read.
   A ready candidate raises an alert.
8. **Review and apply**:
   - `/selfrepair show <id>` shows the diff and the test result.
   - `/selfrepair try <id>` opens the testing version as its own app. It uses a separate profile,
     port +10 and self-repair off.
   - `/selfrepair apply <id> yes` refuses if a main file changed since staging. It backs up, copies,
     runs `evolve.validate_install` and rolls back automatically on failure. It is journaled as
     `restore_files`, so `/revert` restores it.

## Commands and settings

- `/selfrepair` shows status; `/selfrepair now` starts one cycle; the subcommands are show, try, apply,
  discard, on and off.
- `/selfbuild <goal>` queues a goal and starts building it. `/selfbuild` with no goal lists the queue.
- Idle hook (`on_idle`, a built-in module): at most one automatic attempt every 6 hours, only while the
  PC is idle (the polite gate) and Ollama is up.
- Config: `self_repair` (default true) and `self_build_ideas` (default true).
- `prune()` keeps the newest 20 failed or discarded attempts. Applied attempts keep their backups so
  they can be reverted.

## Limits

- The model is a local 9B. Expect many attempts to fail. Failures are cheap and become lessons.
- Tests prove only what they cover. Review the diff before applying.
- Applying needs a KaiYou restart to load the new code.

## Gaming and other PCs

- The model's answer is streamed. A watcher polls `polite.user_busy()` every 3 s (a fullscreen or borderless
  game, fullscreen video, or an audio app such as FL Studio). When one starts, the stream is cancelled (Ollama
  stops generating), any test run is killed with its whole process tree, the model is unloaded and the work is
  put back for about an hour later. Stopped attempts keep no copy and no lesson.
- Test runs use low priority on every OS (`BELOW_NORMAL` on Windows, `nice 10` elsewhere).
- GPU load is read for any vendor (`polite.gpu_percent`): nvidia-smi, else Windows' GPU Engine counters
  (AMD, Intel, any WDDM driver), else Linux sysfs `gpu_busy_percent`. Audio apps are detected by process
  name on Windows, macOS and Linux. Borderless-fullscreen detection is Windows-only; elsewhere the GPU-load
  check covers games.
