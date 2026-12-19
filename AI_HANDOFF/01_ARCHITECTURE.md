# Architecture

## 1. The big picture
```mermaid
flowchart LR
  U[User] --> GUI[KaiYou window<br/>kaiyou/gui.py]
  U --> FLC[FL Companion<br/>companion.pyw]
  FLC -- localhost JSON API --> API[kaiyou/server.py]
  GUI --> SVC[KaiYouService<br/>kaiyou/service.py]
  API --> SVC
  SVC --> BRAIN[Brain: chat + memory<br/>kaiyou/brain.py]
  SVC --> CMD[Command dispatcher<br/>kaiyou/commands.py]
  BRAIN --> LLM[Ollama local model<br/>kaiyou/llm.py]
  BRAIN --> STORE[(SQLite + vector index<br/>kaiyou/store.py)]
  CMD --> MODS[Command modules<br/>pctools, optimize, powertools,<br/>create, model3d, videogen,<br/>skins, craft, learn, ...]
  MODS --> JOURNAL[(Change journal<br/>kaiyou/journal.py)]
  MODS --> LEARN[(Learn layer<br/>kaiyou/learn.py)]
  IDLE[Idle loop, polite-gated<br/>evolve, absorb, webmind] --> BRAIN
  IDLE --> BH[Blackhole engine<br/>kaiyou/engines/blackhole]
```

## 2. What happens when the user types a command
```mermaid
sequenceDiagram
  participant U as User
  participant G as GUI
  participant D as commands.dispatch
  participant M as Command module
  participant J as Journal
  participant L as learn.py
  U->>G: /export clip.mp4 youtube
  G->>D: dispatch("export", args)
  D->>M: run(name, args)
  M->>J: record each PC change (so /revert works)
  M-->>D: {text, needs_confirm, confirm_cmd}
  D->>L: note(command, ok, seconds)
  D-->>G: result
  G-->>U: text, or asks to type "yes" if needs_confirm
```

## 3. Command-module contract
A module exposes `COMMANDS = {name: {usage, desc, group}}` and `run(name, args)` returning a dict `{"text", "needs_confirm", "confirm_cmd", optional "llm_followup"}` or a generator for streaming. An optional `on_idle(ctx)` runs when the PC is free. Register the module in `BUILTIN_MODULES` and `_DEFAULT_GROUPS` in `kaiyou/commands.py`. The core `REGISTRY` wins over a module command with the same name (this once hid `/export` presets and `/video`).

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
The user's RTX 3080 10 GB with 32 GB RAM maps to the mid profile.

## 6. Image generation: "Draft then Refine" (kaiyou/create.py)
Not a new model. It combines published techniques to cut GPU load:
1. Make several tiny drafts (384-512 px, 1-2 steps) with a few-step model (SD-Turbo / SDXL-Turbo).
2. Decode with TAESD (tiny decoder), score cheaply, pick the best draft (or let the user pick with `/image pick n`).
3. Upscale and refine only the winner with img2img.
4. Reuse prompt embeddings and weights, unload after idle, pause for games or DAWs.
Sources and licenses: `kaiyou-app/docs/CREATE.md`. No speedup has been measured on real hardware.

## 7. Safety design
```mermaid
flowchart LR
  REQ[Action request] --> RISK{Changes the PC<br/>or deletes?}
  RISK -- no --> RUN[Run]
  RISK -- yes --> CONF[needs_confirm: user types yes]
  CONF --> JRN[Write to journal first]
  JRN --> DO[Do it, quarantine instead of delete]
  DO --> REV[/revert undoes it/]
  WEB[Web text] --> UNT[Labeled untrusted reference, never instructions]
  PLG[Git plugin] --> SCAN[Risk scan + explicit yes]
  BPY[Generated Blender script] --> AST[AST validator before running]
```
