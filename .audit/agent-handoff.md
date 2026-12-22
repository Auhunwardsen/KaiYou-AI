# KaiYou-AI agent handoff
Work only in D:/Austin/Projects/KaiYou/KaiYou-AI. Use branches, no worktrees.

## CI repair and branch synchronization
- .github/workflows/ci.yml runs full coverage on main and Kai-v1 pushes and PR targets.
- .gitattributes and .gitignore cleaned of conflict markers. Preserve checkout bytes for SHA256SUMS.txt.
- dev/evaluations/__init__.py and test_answer_eval.py isolate both evaluators. dev/claude_log.py now parses under Python 3.11.
- Integrated staged AGENTS.md and CLAUDE.md rules, fixed README links in fl-companion, kaiyou-app, kaiyou-app/kaiyou and project-board, and repaired this mixed-encoding log.
- Removed archived nova-ai appmenu.py and test_appmenu.py per staged cleanup. Kept kaiyou-app/nova/__init__.py and commands.py for plugin and updater compatibility.
- Refreshed .audit/repo-map.md and SHA256SUMS.txt.
- Local verification passed for 478 manifest entries, 1493 tests collected and 84 targeted tests passed.
- Check Actions on both branches for the commit containing this note. Prior macOS runner did not start.
- Next TODO is to verify recipe freshness and access-controlled agent memory before adding more context automatically.

## CI follow-up
- ca0eecd passed Windows and macOS. All Linux jobs failed only the chat title resize assertion.
- kaiyou-app/kaiyou/gui.py now measures labeled header buttons and reserves title space independently of the composer. Refreshed .audit/repo-map.md and SHA256SUMS.txt.
- verify.py passed 478 entries. Hub and window tests passed 39 with 2 Tk skips, including a pass for the original resize test. All six checks passed on each branch at 357d20e. TODO above unchanged.

## Documentation refresh on main

- Rebuilt the entry guides, command reference, app self guide, AI and integration plans, language decisions and developer workflow. No runtime or workflow changes. Leave Kai-v1 at its previous tip.
- Current behavior remains Ollama-backed. Preserve knowledge across the planned provider change. NOCA is a proposed interaction tool and Nemotron is a candidate. No live trial or runtime selection.
- Local checks passed for 478 manifest entries, 260 local links across 64 active Markdown files, 155 command usages, 11 aliases, 1660 input checks, 4 synthetic layouts and package layout. Focused tests passed 178 with 4 Windows stand-in process skips. Use Actions for final commit results.
- Await owner direction before development. First TODO is recipe freshness and access-controlled agent memory. T-09 remains open for physical preview failures.
- Updated files including this handoff:
- `.audit/agent-handoff.md`
- `QUICK START.txt`
- `README.md`
- `SHA256SUMS.txt`
- `START HERE.md`
- `TODO.md`
- `dev/LIVE_HANDOFF.md`
- `dev/LOCAL_MODELS.md`
- `dev/MODULE_MAP.md`
- `dev/NEXT_SESSION.md`
- `dev/README.md`
- `dev/evaluations/README.md`
- `dev/git_workflow/README.md`
- `docs/AI.md`
- `docs/FEATURES.md`
- `docs/IDEAS.md`
- `docs/README.md`
- `docs/ROADMAP.md`
- `docs/RULES.md`
- `docs/STRUCTURE.md`
- `docs/reference/ARCHITECTURE.md`
- `docs/reference/GLOSSARY.md`
- `docs/reference/HOW_TO_WORK.md`
- `docs/reference/LANGUAGE.md`
- `docs/reference/LEARNING_STORAGE.md`
- `docs/reference/LOCAL_AGENT.md`
- `docs/reference/MASTER_PLAN.md`
- `docs/reference/MASTER_PLAN_V5_NOTES.md`
- `docs/reference/MODULE_REFERENCE.md`
- `docs/reference/OPERATIONS.md`
- `docs/reference/PROFILES.md`
- `docs/reference/ROADMAP_BLUEPRINT.md`
- `docs/reference/UI_RULES.md`
- `docs/reference/WINDOWS.md`
- `kaiyou-app/README.md`
- `kaiyou-app/SPEC.md`
- `kaiyou-app/docs/AGENT_RUNTIME.md`
- `kaiyou-app/docs/KAIYOU_SELF.md`
- `kaiyou-app/kaiyou/README.md`

## Retirement archive
- RETIREMENT.md records the baseline and all 16 unique unmerged tips. Original handoff is in the first parent. No runtime changes.
- Baseline CI passed at 88d7dd6. Verify remote tree and ancestry before reorganizing main. Next TODO on main remains T-42.

