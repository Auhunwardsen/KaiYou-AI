# Approved development roadmap

Application development remains paused for repository reconciliation. [TODO](TODO.md) sets the active order. Use the [ledger](task_ledger.json) for status and [decisions](DECISIONS.md) for scope.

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
