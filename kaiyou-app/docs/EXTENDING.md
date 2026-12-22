# Extend KaiYou without changing the core

If a change belongs in the shared project, start with [AGENTS.md](../../AGENTS.md) and `python dev/agent_scope.py` from the repository root. Check how the change affects command help, profiles, permissions and the [self-guide](KAIYOU_SELF.md). A local customization can stay within one profile.

## Pick the smallest change

| Goal | Start here | How to undo |
| --- | --- | --- |
| Remember a default | /teach tone = concise | /forget preference tone |
| Add a reference collection | Import Markdown files or a folder in Knowledge | /knowledge remove followed by the exact path |
| Change display and scheduling | Hub settings | Restore defaults |
| Add a local command | Use a profile plugin | /plugin disable followed by its name |
| Share a production task | Use project-board/board.py and Copy handoff | Update the existing task with set |

## Try the optional loop timer

1. Review Samples/Extensions/bartime.py. It performs arithmetic only and needs no network, model or background process.
2. Copy the file into the plugins folder for one profile. For Live use %LOCALAPPDATA%\KaiYou\Live\plugins. For a named profile use %LOCALAPPDATA%\KaiYou\Profiles\yourname\plugins. A custom KAIYOU_HOME overrides these locations. Use a distinct filename if that plugin already exists.
3. In Chat run /plugin reload and /bartime 120 8. Expect 16 seconds. Try /plugin list and /plugin disable bartime.
4. To implement a different command, copy the example, change its filename, command key, usage, description and function, then reload. Pick a unique name. Test in a disposable profile first. Plugin Python runs with your Windows account permissions. Inspect code before installing it.

## Keep it light

Leave optional models and renderers outside the source folder. Use the smaller Live Handoff archive on a development PC with Python installed. Keep only one active board per working copy. Lower Local learners or pause them if editing media. Use /usage and /tune to review changes before applying them.

For cleanup, close the hub and copy the profile and project-board/progress.json to a dated backup first. Verify that the backup opens in an isolated folder. Keep personal code and notes outside the release directory. Retain the previous version until a replacement passes launch and search checks. Replacing the app folder alone does not remove your saved profile. Never clean open SQLite files, user source folders, or the only copy of a project.

## Contribute

Work on a new Git branch. Keep changes small, publish a board checkpoint, add a regression test and include the result in the handoff. Review staged files for personal data. Never commit profile folders, credentials, custom prompts, model downloads or local machine logs. See docs/development/STRUCTURE.md for ownership and release steps.
