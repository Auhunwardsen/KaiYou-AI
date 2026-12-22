# Active work

Application development is paused until the owner resumes it. This list orders the next work. The [ledger](task_ledger.json) owns task status and evidence. See the [roadmap](ROADMAP.md) for acceptance criteria. Do not start a feature simply because it appears here.

Open bugs share this queue. The [handoff](.audit/agent-handoff.md) summarizes unfinished work, blockers and the next action. Follow [agent instructions](AGENTS.md) when changing status.

The [scope report](dev/README.md) shows the current checkpoint, unfinished work and blockers. Check the [capability register](FEATURES.md) before treating a planned outcome as available. Board reports and personal reminders do not change this queue.

## Knowledge and inference

- [ ] T-42 Verify recipe freshness and access-controlled agent memory before adding context automatically.
- [ ] T-44 Measure recall, conflicting and removed sources, tool refusals, first-token delay and peak RAM/VRAM.
- [ ] T-45 Compare local runtime candidates including Nemotron model trials. Migrate chat, tools, embeddings, setup, probes and profile recovery. Verify operation without Ollama.
- [ ] T-46 Connect full NOCA to independent inference without requiring Lite. Run a bounded isolated task, check cancellation and verify the result.

## Integration and reliability

- [ ] T-09 Verify preview recovery after real device loss and interruption during multi-file export.
- [ ] T-11 Review unique preserved changes, including lock recovery, before any branch cleanup.
- [ ] T-12 Review which additional actions require explicit approval.
- [ ] T-22 Confirm DPI and theme parity before extending shared desktop components.
- [ ] T-47 Test live asset exchange, duplicate events and recovery across applications.
- [ ] T-48 Measure streaming at 125% and 150% scaling, foreground audio under load and full-frame raster performance including transfer costs. Compare with the [Rust pilot](dev/evaluations/raster/README.md).
- [ ] T-43 Evaluate a unified long-running job queue separately from the existing shared resource policy.
- [ ] T-19 Define platform adapters for hardware and process controls.
