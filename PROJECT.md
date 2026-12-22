# KaiYou project vision

KaiYou should help someone finish a project across conversations and applications. It should remember what was tried, explain what informed a choice, use the right tool with permission and check what actually changed.

## A working example

A musician asks KaiYou to reduce video export time while a mix is playing. A good result starts with the project's delivery requirements and current audio workload. KaiYou should retrieve earlier export measurements, check whether they still apply, estimate the available resources and offer a reversible trial. After the user approves, it should verify the file and check for audio interruptions. It should record the settings, evidence and limitations so a later session can tell whether the procedure is safe to reuse.

This is a target workflow. Consult [Features](FEATURES.md) for individual capabilities available today.

## What belongs to KaiYou

KaiYou owns reasoning, task planning, model selection and lifecycle, memory, authorization and verification. It should be possible to replace an inference engine without losing the user's preferences or project history. Model-generated claims need evidence before they become trusted knowledge.

NVIDIA NOCA is the approved computer-interaction and execution component. KaiYou will decide when to use it, supply an authorized goal and verify the result. Direct integrations remain valuable for well-defined operations. Independent inference will serve the assistant and NOCA. Retiring Ollama completely is part of this design.

## How to judge progress

- Repeat a task after restarting, correcting a fact or changing a model. Measure correct recall and whether obsolete evidence still affects the result.
- Compare completion, errors and refusal of unauthorized work on repeatable application tasks. Distinguish a plan from a verified output.
- Measure latency, memory and foreground responsiveness on the same workload before changing a component or language. Check behavior on a machine without the preferred accelerator.

[Decisions](DECISIONS.md) · [Roadmap](ROADMAP.md) · [Current work](TODO.md)
