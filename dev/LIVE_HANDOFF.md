# Live handoff

Updated 2026-12-20 15:01 by `dev/handoff.py`. Do not edit by hand. Read `AGENTS.md` for the rules first.

## Who is doing what

- Claude: quiet. No activity. It may have been closed or lost its connection.
- The owner's last messages to Claude, newest first:
  - 2026-12-19 22:01: Get pushed now almost out of credits
  - 2026-12-19 21:55: get your workers back in here to get everything up that I said before the git mess
  - 2026-12-19 21:53: 1
  - 2026-12-19 21:53: stash yours because development went crazy
  - 2026-12-19 21:52: dig deep into GIT find develpment #11 76 commits a ton was done
  - 2026-12-19 21:49: stop
- Claude's last words: The second failure is simple: that GitHub job never installs the test tool. The old checksum error stopped it earlier, so nobody noticed. Fixing both.
- Local team: not working

## State of the code

- Main working copy: branch `work-stability-audit`, last commit a6f0533 Fix/refresh integrity manifest (#24); 6 commits not on GitHub's `development`
- Local team's copy: not found

## Next

- Main plan: T-09, Move Skin Studio and Editor rendering to the isolated worker. Test recovery and fallback before switching. (Claude or another strong AI, not the local team)
- Local team still has: creations-dir, getdata, battery, battery-saver, valve-list, hash-cache, valve-build, islands-pts, uv-wire-pts, drag-scale, x11-fullscreen, cpu-recent, repair-tests-for
- Backlog: `TODO.md`

## Notes from whoever worked last

- 2026-12-20 13:14: Codex: pushed PR 22 manifest repair 5e89c44, local verification passed. Prior Windows runner missing Tk en.msg. Next verify CI and resume preview recovery audit.
- 2026-12-19 23:21: CodeGPT: Merged main layout cleanup into development (5e23d74), removed the duplicate old-path MASTER_PLAN_V5.docx left by the merge, refreshed the manifest; verify.py passes 460 files, full headless suite 1258 passed, 27 skipped, all CI jobs green on bec81de. Main and development trees match.
- 2026-12-19 22:50: CodeGPT: Pushed work-fixes to c79596e. Verified all 21 local branch tips match GitHub and all 9 worktrees are clean. Main and development have identical tracked files. PRs #9, #12, #14, #16, #17 and #18 have no commits outside development; #13 and #15 contain separate pushed work pending review. No PRs merged or closed.
- 2026-12-19 22:47: CodeGPT: Verified clean local main at 4ee1fa4 (PR #11), with identical tracked files to origin/development. verify.py verified 460 files; main CI 50580687113 passed. Squash merge left separate ancestry; no rewrite or duplicate merge. Unreviewed work branches were left alone.
- 2026-12-19 22:22: CodeGPT: done - Tk availability guard (tests/tk_test.py, tk_available()) wired into all GUI tests so a CI Windows host with an incomplete Tcl/Tk data dir skips instead of failing; manifest refreshed (460 files), verify.py, check_command_inputs.py and evolve.validate_install() all pass; committed 6cd79e8 and pushed to development. Not finished - waiting on the exact-commit CI run. Next - confirm CI green for 6cd79e8, then continue remaining main-branch fixes.
- 2026-12-19 18:56: Copilot: right-panel/adaptable-rules WIP pushed through 1d6bcd4. Focused panel/pane tests (11) and capability tests (15) pass; manifest verification passes. Full local run at a729953 had one registry mismatch, fixed in a729953; CI now includes the new Windows layout tests. Check Actions for exact 1d6bcd4 before promotion.
- 2026-12-19 18:55: Copilot: Hub details panel and adaptable-rule slice pushed on work-ui-layout (9f7a069, a729953); focused panel/capability tests and verify.py pass. Running full headless regression next; matching context panels for other windows remain future work.
- 2026-12-19 17:10: Codex provenance: /sources done and 35 targeted headless tests passed. Persistent trust tags still open. Parent handles integration.
- 2026-12-19 17:07: Codex: original CI passed on 77e0c24. Added quiet timer/cover tests. Investigating intermittent Windows Tcl initialization and verifying extended CI.
- 2026-12-19 16:55: Codex: local T-04, T-07, 3-role model check, paired eval and Windows recovery fix complete. Full regression rerunning. Next inspect CI before promoting.

Details of every local task: `dev/LOCAL_WORK.md`.
