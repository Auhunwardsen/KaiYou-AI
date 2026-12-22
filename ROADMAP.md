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

## Release evidence

Require a verified package, passing CI for the selected revision, profile recovery checks and device-specific evidence before claiming live support. [Research](docs/README.md#research) is a source of hypotheses. Only an approved decision changes this roadmap.
