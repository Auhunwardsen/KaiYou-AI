# Approved development roadmap

Application work resumes when the owner authorizes it. The sequence below describes acceptance criteria, independent of release dates. [TODO](TODO.md) sets the active order. Use the [ledger](task_ledger.json) for status and [decisions](DECISIONS.md) for scope.

## From current implementation to acceptance

| Workstream | Starting evidence | What would demonstrate completion |
| --- | --- | --- |
| Knowledge and sub-agents (T-42, T-44) | Preferences, indexed text, worker findings and same-plan filtering | Correct recall after edit, removal and restart. Reject stale recipes and unrelated or unauthorized agent results. Measure errors and latency. |
| Independent inference (T-45) | Provider interface with an Ollama default | Fresh setup and upgraded profiles run chat, embeddings and tools with Ollama absent. Preserve user records and test recovery. |
| Computer interaction (T-46) | Synthetic transcript rendering | Full NOCA completes and cancels a bounded task on an isolated target. Check resulting state independently. Lite adds no prerequisite. |
| Desktop and application integration (T-09, T-22, T-47) | Shared controls in parts of chat and Dashboard, preview workers and asset schemas | Check live themes and scaling, recover interrupted exports, and prove duplicate-safe exchange between two applications. |
| Workload management (T-19, T-43, T-48) | Resource policies, separate queues and a Rust pilot | Measure end-to-end responsiveness, foreground audio, memory and fallback before adopting a kernel, platform adapter or unified queue. |
| Permissions and preservation (T-12, T-11) | Tier definitions and preserved branch tips | Verify actual approval coverage and recovery. Review unique patches individually before any branch cleanup. |

Use the [task ledger](task_ledger.json) for status. Dependencies and acceptance criteria belong here. The first open task remains the one at the top of [TODO](TODO.md).

## 1. Establish a reliable knowledge baseline

Test recall after correction, removal and restart. Keep profile and task boundaries intact. Compare source attribution and refusal of unsupported claims with and without indexed references. Verify recipe freshness and authorization before reusing an earlier result.

## 2. Build independent inference and retire Ollama

Define the model capabilities required by KaiYou and NOCA. Compare local runtime candidates on identical inputs. Test streaming, structured tool calls, model lifetime, embedding compatibility, cancellation and memory pressure. Validate a fresh installation and a profile upgrade with Ollama absent. Preserve original records, rebuild derived indexes and test restoration. Remove remaining runtime, setup and diagnostic dependencies.

## 3. Integrate NVIDIA NOCA as a core execution path

Evaluate full NOCA without requiring Lite. Start on a disposable target with synthetic data. Route inference through KaiYou, validate permissions before each consequential action and support cancellation. Compare the observed output with the requested result. Test failure recovery, stale UI state and attempts to exceed authorization. Verify when an API can perform the same work more reliably.

## 4. Integrate applications and improve measured performance

Test asset exchange, duplicate events and recovery in two real applications. Profile streaming latency, guide indexing, preview rendering and media generation during foreground audio work. Use the [subsystem language guide](docs/architecture/LANGUAGE.md) to compare language candidates on end-to-end performance and correctness. Retain portable paths and test device loss, interrupted exports and shutdown.

## 5. Redesign the entire KaiYou Hub and simplify the suite

**T-61 — Redesign the main Hub first.** Replace the current home and navigation design as a whole. Start with a visual inventory and before-and-after prototypes of first launch, the home screen, an active project and a narrow window. Define a consistent visual identity, hierarchy, icons, typography, color, spacing, motion and accessible states. Show project selection, recent work, search, tools, running jobs, approvals and recovery without presenting the full command catalog on the home screen.

The Hub is the entry point for all workspaces, including Game Maker. Keep the selected profile, current project, breadcrumbs or equivalent navigation, unsaved edits, active jobs and a predictable way home across tool switches. Test Home → project → creative tool → preview → job result → Home and reopening after restart. Verify keyboard-only use, no cross-profile state leakage and recovery after cancellation or a missing external tool. Use T-56 to reduce clutter and T-57 to extend the design to every surface.

**T-56 — Make common actions easy to find.** Audit the command registry, aliases, menus, toolbar buttons, help and typed requests together. Group by user goal and identify overlapping names, ambiguous verbs and dangerous defaults. Start with creating versus editing a video, reviewing versus running a job, and opening a tool versus executing an operation. Give each action one canonical identity and consistent labels. Let users complete frequent tasks from the UI without recalling slash syntax. Keep advanced operations searchable.

Compare first-time users completing the same tasks before and after. Record visible choices, completion time, wrong turns, failed searches and accidental actions. Require fewer redundant choices and wrong turns without losing a supported workflow. Test every legacy spelling, alias, saved shortcut, permission check and help entry against a migration map. A renamed command needs a working alias or documented migration before removal. Never reinterpret an old read-only request as a write.

**T-57 — Redesign navigation, layout and graphics across applications.** T-22 covers shared component checks. T-57 covers complete workflows across every KaiYou-owned interface, including secondary windows, setup and companion tools. Inventory each screen and its primary task, design narrow and wide layouts, then validate the prototype before rolling it out. Use [UI rules](docs/architecture/UI_RULES.md) for the screen list and acceptance checks. Preserve project context, keyboard access and unsaved work across navigation. Verify that common journeys take fewer steps and that changes do not introduce clipping or input lag.

## 6. Build Game Maker inside KaiYou Hub for Unreal Engine

Game Maker belongs inside the Hub. Keep its brief, asset reviews, scene status, build logs and return navigation in the active Hub project. Unreal Engine remains an external project target. The current `/game` command produces Godot 4 starters. Keep those projects usable. The current Studio bridge detects external tools and supplies one Unreal material script. A working Unreal game pipeline remains an objective.

**T-58 — Generate a coherent asset set from one design brief.** Define the game loop, style, target device, scene scale, interaction and resource budgets. Let the user review an asset list and delegate bounded work to specialists. Cover design and level layouts, concept visuals, UI artwork, textures and materials, meshes, animation, lighting, effects, music and sound effects. Support generation, user imports, previews, revisions and approval by asset. Store origin, allowed use, settings, dependencies and a versioned reference for each deliverable. Keep generated candidates separate from approved project assets.

**T-59 — Assemble and verify a playable scene.** Use a user-selected disposable Unreal project. Verify the editor version, required tools and destination before writing. Import the approved assets, connect gameplay logic, collision, camera, input, audio cues and UI, then save and reopen the level. Prefer direct editor operations. Apply the same permission checks to any later NOCA interaction. See [shared contracts](docs/architecture/SHARED_CONTRACTS.md) for the exchange boundary.

In the first acceptance scenario, a player moves through an original environment, triggers a visual and sound cue, completes an objective and can restart. Test a missing dependency, cancellation, reimport and rollback. Replace one material and regenerate only its dependents. Confirm unrelated edits survive, references resolve after reopening and a repeat import creates no duplicates. Record play-test evidence and validate a packaged build on the chosen target before claiming export support.

## 7. Reduce storage and processing pressure during concurrent work

**T-60 — Test Blackhole reuse and bounded parallel execution.** Existing Blackhole ingestion, HexStore records and virtual compute provide starting points. Participating heavy jobs currently share one lease. Keep that safe baseline while testing whether deduplication, compression, cached results and smaller work units allow more useful work to finish together. T-43 covers queue design. T-48 supplies the responsiveness baseline. T-60 measures savings and safe overlap.

1. Run the same scene workload serially, serially with verified reuse, then with reuse and bounded overlap. Compare cold, warm and changed-input runs. Try indexing or audio preparation alongside model or material generation before overlapping heavy jobs.
2. Record logical and physical bytes, scratch space, compression and restore time, cache hits, wall time, peak RAM and VRAM, CPU and GPU load, input delay, frame times and audio underruns. Compare output integrity and quality on the same hardware and inputs.
3. Change a source, setting, model version or permission. Reject stale, corrupt or unauthorized results. Test low memory, disk pressure, cancellation and restart. Return to serial execution when limits are exceeded.
4. Adopt concurrency only where completion improves within agreed memory, audio and responsiveness budgets. Report storage savings independently. Compression can cost CPU time, and virtual compute still depends on physical resources.

## Release evidence

Require a verified package, passing CI for the selected revision, profile recovery checks and device-specific evidence before claiming live support. [Research](docs/README.md#research) is a source of hypotheses. Only an approved decision changes this roadmap.
