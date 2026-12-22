# KaiYou project vision

KaiYou should help someone finish a project across conversations and applications. It should remember what was tried, explain what informed a choice, use the right tool with permission and check what actually changed.

## Purpose

KaiYou is a personal desktop assistant and a set of connected applications. The long-term goal is continuity across a project. Someone should be able to return to a mix, a design or a software investigation and see the relevant files, decisions, failed attempts and remaining work. KaiYou should be able to explain the evidence behind a suggestion before asking to act.

## What exists and what needs to connect

| Part | Starting point | Intended outcome |
| --- | --- | --- |
| Workspace | Profile picker, Hub, Dashboard and application windows | A consistent view of the active project, task state and recoverable outputs across tools |
| Knowledge | Preferences, indexed text, Blackhole ingestion and versioned HexStore records | Recall that respects source updates, permissions, scope and model changes |
| Reasoning | Local model, read-only team reviews and model-free workers | Select the smallest reliable method, assign bounded work and verify each result |
| Execution | Commands, creative tools and specialist workers | Direct APIs and full NVIDIA NOCA working under KaiYou’s authorization, cancellation and verification rules |
| Performance | Native desktop, background work and resource leases | Responsive input, uninterrupted audio and measured gains on supported hardware |

The [feature register](FEATURES.md) describes the current limits. The [roadmap](ROADMAP.md) defines which gaps have approved work. A research note, saved recipe or successful demonstration cannot authorize execution.

## A workspace organized around the task

The whole KaiYou Hub is the starting point for the graphical redesign. Its home screen should help people resume a project, see work in progress and choose the next action. Someone who wants to create a scene should be able to start with that goal, see relevant tools and keep their place when switching between them. Common actions should be visible without memorizing commands. The graphical overhaul spans the entire suite. Navigation, visual hierarchy and keyboard behavior should feel familiar while a timeline, a mixer and a 3D viewport each keep the space they need.

### Game Maker as a connected project

Game Maker will be a workspace inside KaiYou Hub. The long-term goal is to take an original game from a brief to a playable Unreal Engine project. Imagine a small exploration game set in a flooded observatory. The user approves a layout, visual style and gameplay loop. KaiYou coordinates level designs, meshes, materials, textures, lighting, animation, effects, interface artwork, music and spatial sound. The user can audition the ambience or change a surface without rebuilding unrelated assets. A play test verifies that the player can move, interact, complete the objective and restart.

Blackhole can help identify repeated content. Versioned records can connect each output to its sources. Virtual compute can avoid repeated work when inputs, permissions and results still match. The [roadmap](ROADMAP.md) calls for measuring whether this leaves enough resources to overlap preparation, generation and review without disturbing gameplay, editing or audio. Extra disk space alone cannot supply RAM, GPU memory or execution time.

## How a request should move through KaiYou

1. Establish the selected profile, goal, inputs, constraints and what counts as done. Identify missing information before making a consequential change.
2. Retrieve relevant records with their sources. Check freshness and access. Use deterministic tools for known operations and inference for judgments that need it.
3. Assign bounded subtasks with explicit dependencies. Keep project memory independent of a worker or model. Resolve conflicting findings against the original evidence.
4. Choose a direct application interface where it can do the work reliably. For desktop interaction, plan for full NOCA with scoped observations. Ask for required approval and respect cancellation.
5. Inspect the output and report partial results, failures and recovery options. Record the evidence, cost and limits of reusable procedures. A new request needs a new permission check.

This sequence is the design goal. Today the user coordinates many transitions between applications.

## A working example

A musician asks KaiYou to reduce video export time while a mix is playing. A good result starts with the project's delivery requirements and current audio workload. KaiYou should retrieve earlier export measurements, check whether they still apply, estimate the available resources and offer a reversible trial. After the user approves, it should verify the file and check for audio interruptions. It should record the settings, evidence and limitations so a later session can tell whether the procedure is safe to reuse.

This is a target workflow. Consult [Features](FEATURES.md) for individual capabilities available today.

## What belongs to KaiYou

KaiYou owns reasoning, task planning, model selection and lifecycle, memory, authorization and verification. It should be possible to replace an inference engine without losing the user's preferences or project history. Model-generated claims need evidence before they become trusted knowledge.

Full NVIDIA NOCA is the approved computer-interaction and execution component. KaiYou will decide when to use it, supply an authorized goal and verify the result. Direct integrations remain valuable for well-defined operations. Independent inference will serve the assistant and NOCA. Retiring Ollama completely is part of this design. Lite is optional only for a measured use case. Hardware-specific acceleration must preserve a usable fallback. See the [language guide](docs/architecture/LANGUAGE.md) for workload boundaries.

## How to judge progress

- Repeat a task after restarting, correcting a fact or changing a model. Measure correct recall and whether obsolete evidence still affects the result.
- Compare completion, errors and refusal of unauthorized work on repeatable application tasks. Distinguish a plan from a verified output.
- Measure latency, memory and foreground responsiveness on the same workload before changing a component or language. Check behavior on a machine without the preferred accelerator.

[Decisions](DECISIONS.md) · [Roadmap](ROADMAP.md) · [Current work](TODO.md)
