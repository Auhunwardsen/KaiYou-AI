# KaiYou integration review

First pass against main at d6ea244. Locations refer to that revision. Keep this list updated with evidence, user impact and a closing check.

| Priority | Finding and location | How to close |
|---|---|---|
| High | Preview recovery coverage is incomplete. TODO.md line 9, dev/NEXT_SESSION.md lines 32–33 and docs/ROADMAP.md line 71 still flag exports, thumbnails and mid-render faults. This is a test gap, not a reproduced crash. | In a disposable profile, interrupt rendering, confirm the previous output and edits survive, and verify a subsequent render succeeds. |
| Medium | Video planning has no documented handoff to rendering. TODO.md line 64, kaiyou-app/kaiyou/commands.py lines 1094–1099 and kaiyou-app/kaiyou/video_plan.py line 180. The chat command deliberately plans only. | Trace the current video generation path and test a user-confirmed plan-to-render action with a fake frame renderer. Keep planning free of side effects. |
| Medium | The model command policy sends mixed signals. kaiyou-app/kaiyou/agent_tools.py lines 38 and 142 describe videoplan as a plan and also say the model may never run it. Runtime behavior needs verification. | Compare direct user invocation, registry classification and agent dispatch with and without arguments. Assert no render starts. |
| Low | Stale handoff pointer. AGENTS.md line 124 highlights a work-links merge while dev/NEXT_SESSION.md lines 22 and 34 record it completed under T-10. | Point the startup note to the current ledger and remove the obsolete merge reminder. |

## Resume

Check the active version branch before changing code. Start with the preview failure cases and record evidence here. Keep tests silent and isolated from desktop launches. No runtime changes or large regression run in this checkpoint.
