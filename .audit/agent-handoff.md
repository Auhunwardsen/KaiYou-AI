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
- verify.py passed 478 entries. Hub and window tests passed 39 with 2 Tk skips, including a pass for the original resize test. Check both hosted runs before closing. TODO above unchanged.
