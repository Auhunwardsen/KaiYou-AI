# Architecture

## 1. Current request path

```mermaid
flowchart LR
  UI[Hub or classic desktop] --> S[KaiYouService]
  API[Local HTTP API] --> S
  S --> D[Command dispatcher]
  S --> B[Brain]
  D --> T[Studio and system tools]
  D --> A[Team reviews]
  B --> K[(Profile data and indexed sources)]
  B --> P[Shared inference provider]
  A --> P
  P --> L[Ollama adapter]
  A --> H[(HexStore references and outcomes)]
  T --> E[(Behavioral events)]
```

[service.py](../../kaiyou-app/kaiyou/service.py) connects the profile store, brain, command context and setup. [inference.py](../../kaiyou-app/kaiyou/inference.py) defines the provider contract. [llm.py](../../kaiyou-app/kaiyou/llm.py) implements the current transport. See [AI and knowledge](AI.md) for planned Ollama removal and full NOCA integration. Only the Lite variant is optional.

The local API and [shared asset contracts](SHARED_CONTRACTS.md) have different responsibilities. A command can request work today. Versioned asset records describe what applications exchange. Reliable delivery between live applications still needs testing.

### Execution and storage boundaries

| Path | Runs today | Limit |
| --- | --- | --- |
| `/workers` | Local threads inspect sources and save findings in HexStore | These workers do not call the chat model or modify source documents. |
| `/team` | The profile supervisor schedules read-only roles under task and model budgets | A review cannot deploy changes. A busy model call may delay foreground work. |
| `/jobs` | Specialist generation workers report progress | The project board and team supervisor have separate state and lifecycles. |
| `/absorb` and `/recall` | The Blackhole adapter indexes inbox content and media evidence | Imported material is untrusted. Verify a recipe before relying on it. |
| Suite guides | Catalog selection determines automatic search and seeding | The public self-guide has a checkpoint snapshot. The contributor handoff and research are excluded. |

The [target design](../../PROJECT.md) places independent inference and full NOCA behind KaiYou’s decisions. No live NOCA edge belongs in the current request diagram. For ownership and retention see [learning storage](LEARNING_STORAGE.md).

### Planned Hub workspace boundary

Under [D-07](../../DECISIONS.md), the redesigned Hub owns navigation, selected project and visible job state. Game Maker is a workspace within that shell. It coordinates asset generation and review through KaiYou’s tools. An approved project operation targets a selected external Unreal installation. The Hub must reconcile the observed output before showing success. Current `/game` templates use Godot. No live Unreal project lifecycle is verified here.

## 2. Command routing example
```mermaid
sequenceDiagram
  participant U as User
  participant G as GUI
  participant D as commands.dispatch
  participant M as Command module
  participant J as Journal
  participant L as learn.py
  participant S as KaiYouService
  U->>G: /export clip.mp4 youtube
  G->>S: submit command
  S->>D: dispatch("export", args)
  D->>M: run(name, args)
  M->>J: record supported changes and undo data
  M-->>D: {text, needs_confirm, confirm_cmd}
  D->>L: note(command, ok, seconds)
  D-->>S: result
  S-->>G: result
  G-->>U: text, or asks to type "yes" if needs_confirm
```

## 3. Command-module contract
A module exposes `COMMANDS = {name: {usage, desc, group}}` and `run(name, args)` returning a dict `{"text", "needs_confirm", "confirm_cmd", optional "llm_followup"}` or a generator for streaming. An optional `on_idle(ctx)` runs when the PC is free. Register the module in `BUILTIN_MODULES` and `_DEFAULT_GROUPS` in `kaiyou/commands.py`. The core `REGISTRY` wins over a module command with the same name (this once hid `/export` presets and `/video`).

### File analysis and PC tools

The analysis entry point is [decompiler.py](../../kaiyou-app/kaiyou/decompiler.py). It reports detected format, available tools and outputs. The PC command module is [pctools.py](../../kaiyou-app/kaiyou/pctools.py). Check actual command permissions and preview behavior before execution. Earlier module contracts are preserved in the [original specification](../history/SPEC_ORIGINAL.md).

## 4. The self-learning loop
```mermaid
flowchart TD
  A[Any part of the app does something] --> B[learn.note area,event,ok,seconds]
  B --> C[(data/learn.sqlite<br/>2000 events max, no paths or prompts)]
  C --> D[learn.preferred: pick the preset or option that worked]
  C --> E[learn.avoided: skip an option that failed 3 times in a row]
  D --> A
  E --> A
  C --> F[/learned insights + dashboard/]
  G[Brain memory + web mind + Blackhole absorb] --> H[(Knowledge store)]
  H --> I[Better chat answers]
```
Two layers exist and both must stay: the **knowledge layer** (brain, store, absorb, webmind: what the AI knows) and the **behavior layer** (`learn.py`: which options work on this PC).

## 5. Hardware flexibility
```mermaid
flowchart TD
  HW[hwprofile.detect: GPU vendor, VRAM, RAM, CPU] --> FP[Fingerprint]
  FP -- changed since last run --> NEW[Re-pick profile, tell the user once]
  HW --> BE{Backend}
  BE -->|NVIDIA| CUDA
  BE -->|AMD Linux| ROCm
  BE -->|AMD Windows| ROCm-wheels-or-DirectML
  BE -->|Intel Arc| XPU
  BE -->|Apple| MPS
  BE -->|none| CPU
  HW --> PR{Profile by VRAM}
  PR -->|16GB+| high
  PR -->|8-12GB| mid
  PR -->|6GB or less| low
  PR -->|no GPU| cpu
  ENC[hwenc.pick: video encoder] --> V[NVENC / AMF / QSV / CPU<br/>confirmed by a real 2-frame test encode]
```
A 10 GB RTX 3080 with 32 GB RAM is one example of the mid profile. Backend detection and driver support vary. See [device evidence](../evidence/ON_DEVICE.md).

## 6. Image generation with Draft then Refine

`create.py` combines these steps to limit GPU load.
1. Make several tiny drafts (384-512 px, 1-2 steps) with a few-step model (SD-Turbo / SDXL-Turbo).
2. Decode with TAESD (tiny decoder), score cheaply, pick the best draft (or let the user pick with `/image pick n`).
3. Upscale and refine only the winner with img2img.
4. Reuse prompt embeddings and weights, unload after idle, pause for games or DAWs.
Sources and licenses: `kaiyou-app/docs/CREATE.md`. No speedup has been measured on real hardware.

## 7. Safety design

This is the intended path for actions that need confirmation. Some actions such as clearing caches have no restore path. Consult [Features](../../FEATURES.md) before promising undo.
```mermaid
flowchart LR
  REQ[Action request] --> RISK{Changes the PC<br/>or deletes?}
  RISK -- no --> RUN[Run]
  RISK -- yes --> CONF[needs_confirm: user types yes]
  CONF --> JRN[Write to journal first]
  JRN --> DO[Do it, quarantine instead of delete]
  DO --> REV[Offer undo when a restore path exists]
  WEB[Web text] --> UNT[Labeled untrusted reference, never instructions]
  PLG[Git plugin] --> SCAN[Risk scan + explicit yes]
  BPY[Generated Blender script] --> AST[AST validator before running]
```
