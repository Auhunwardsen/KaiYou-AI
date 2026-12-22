# Current local model setup and tool calling

This guide applies to the Ollama adapter in the current application. [Removing that dependency](../architecture/AI.md) is planned. The current build has no NOCA setup step.

To try KaiYou without a model, import the [sample notebook](../../Samples/Research%20notes.md) and use `/research local pocketgroove`. For generated replies, start a local Ollama server, then review `/model setup`. The configured address defaults to `http://127.0.0.1:11434`.

[Configuration defaults](../../kaiyou-app/kaiyou/config.py) use `qwen3.5:9b`, `qwen3.5:4b` for lite mode and `nomic-embed-text` for embeddings. The following table shows recommendations for a new setup. Existing profiles can differ.

## 1. Model plan (`/model setup`)

[Model setup](../../kaiyou-app/kaiyou/model_setup.py) uses the first matching hardware tier. These are estimates. Leave room for active applications and the context window.

| VRAM | Model | Context | Lite |
|---|---|---|---|
| 15 GB+ | qwen3:14b | 32K | qwen3.5:4b |
| 9.5 GB+ (example: a 10 GB card) | qwen3.5:9b | 32K | qwen3.5:4b |
| 7 GB+ | qwen3.5:9b | 16K | qwen3.5:4b |
| 3.5 GB+ | qwen3.5:4b | 16K | qwen3.5:2b |
| CPU / integrated | qwen3.5:2b | 8K | qwen3.5:0.8b |
| CPU only, under 6 GB RAM | qwen3.5:0.8b | 4K | qwen3.5:0.8b |

Apple Silicon uses 60% of unified memory as VRAM (16 GB RAM or more). Sizes shown to the user before any download are in `model_setup.SIZE_GB`.

- `/model setup` previews the plan. `/model setup yes` pulls the base model, saves a
  variant `<base>-agent` with the larger `num_ctx` (Ollama `/api/create`), and points
  KaiYou at it with `keep_alive 10m` and tools on.
- Use the same variant name in KaiYou, OpenCode and AnythingLLM. Ollama then keeps one
  copy in VRAM. Different names or context sizes would load a second copy or reload it.
- `/model keepalive yes` sets the per-user `OLLAMA_KEEP_ALIVE=10m` (journaled, `/revert`).
- `/model opencode yes` writes `~/.config/opencode/opencode.json` (or `opencode.kaiyou.json`
  if one exists) for `http://127.0.0.1:11434/v1`. `/revert` moves it to quarantine.
- AnythingLLM: choose Ollama as the provider and select the same `-agent` model.
- The installer already sets `OLLAMA_FLASH_ATTENTION=1` and `OLLAMA_KV_CACHE_TYPE=q8_0`,
  which roughly halves the context memory.
- New-install defaults are now `qwen3.5:9b` / `qwen3.5:4b` with an 8K context. Existing
  configs keep their saved model until `/model setup yes`.
- KaiYou never installs Ollama, OpenCode or AnythingLLM itself.

**Gaming comes first:** keep-alive was -1 (forever) at first, but Ollama then held about 7 GB of VRAM
even with KaiYou closed and games lagged, so it is now 10m (changed 2026-12-18 at the user's request).
KaiYou also frees VRAM at once (`brain._polite_unload`, setting `polite_unload`) when the polite gate
reports FL Studio or another audio app, a fullscreen or borderless-fullscreen game, or a busy GPU.
`polite.user_busy()` is polled during self-repair: a game starting mid-run kills the test process,
unloads the model and puts the work back for later. `/unload` still works.

## 2. Inner prompt (`/prompt`)

`kaiyou/inner_prompt.py` maintains `data/inner_prompt.md` in each profile. It is added to every
system prompt.

- **Core** is written by the user (`/prompt edit` opens it in the editor; `/prompt add`, `/prompt set`).
  KaiYou never changes it. It is seeded with the standing rules: no emojis, short answers,
  vendor-neutral hardware, revertible changes, and no interference with games or FL Studio.
- **Self notes** are maintained by KaiYou. An idle step (`brain._idle_inner_prompt`) runs at
  most once a day, and only after new corrections, liked answers or reflect insights. It asks
  the local model for at most 8 short notes on how to answer. `/prompt improve` runs it now.
  `/prompt self off` disables it.
- Safety: notes containing commands, slash commands, code, links or rule-override wording are
  dropped (`clean_notes`). The prompt states that Core and safety rules win over notes.
- Every save keeps the previous file in `data/inner_prompt_history/` (last 30).
  `/prompt history` lists them and `/prompt revert [n]` restores one.
- Prompt learning changes response notes. [Self-repair](SELF_REPAIR.md) is a separate workflow that can stage code in a testing copy. Applying a repair requires approval. `/update` handles application updates.

## 3. Tool calling (`kaiyou/agent_tools.py`)

With `agent_tools` on (default), `brain.respond()` offers Ollama tool schemas and runs at most
4 tool rounds before a final plain answer. The tools are read-only: `search_memory`,
`search_knowledge`, `list_todos`, `hardware_summary`, `current_time`, and `run_readonly_command`.
The command tool checks `READONLY_COMMANDS` in [agent_tools.py](../../kaiyou-app/kaiyou/agent_tools.py). For example, `/help` accepts a topic, while `/hw`, `/recipe` and `/studio` are restricted to calls without arguments. This tool cannot start an arbitrary studio action. Results are clipped to 4,000 characters and treated as untrusted reference data.

A model that rejects tools falls back to plain streaming for the rest of the session.
Each call is logged to the activity feed.

## 4. Resource checks and performance

- polite.py: audio-app check via psutil (cached 10 s, `tasklist` fallback). It also waits
  when the GPU is above 70% (nvidia-smi, optional, cached). The result cache is now keyed
  by its arguments.
- create.py: inference_mode, bf16 only where native, guarded cudnn.benchmark and
  channels_last, and optional `torch_compile` (default off). VAE slicing and tiling apply
  under 12 GB. The idle-unload timer no longer fires mid-run.
- videogen.py: the image engine is unloaded before video. VRAM is released in a `finally`
  block, and the DirectML device placement bug is fixed.
- config.py: the save is retried on Windows PermissionError when another process holds
  config.json.
- brain.py: KAIYOU_LEARN_DELAY and KAIYOU_IDLE_AFTER are read per instance (this fixed an
  order-dependent test).

## Verification (this machine, 2026-12-18)

- Full suite: 407 passed, 4 skipped (`kaiyou-app/tests`). Board tests: 6 passed.
- `model_setup.recommend()` on the real RTX 3080 returned qwen3.5:9b, a 32K context and the
  qwen3.5-9b-agent variant.
- Live on this PC (later the same day): Ollama 0.40.23 was installed with winget, and `/model setup yes` ran on the Live
  and classic profiles. qwen3.5:9b plus qwen3.5-9b-agent (32K), qwen3.5:4b and nomic-embed-text were installed.
  `ollama ps` showed 100% GPU, a 32K context and keep-alive Forever, with 9.4 of 10 GB VRAM in use. Five live chats
  answered correctly in 1-6 s with 8 real tool calls. /doctor ran with a model summary.
- Two bugs were found only by the live run and fixed: (1) the API rejects keep_alive "-1" as a string, so `LLM._keep_alive()`
  now sends bare numbers as ints; (2) qwen3.5 thinking mode sometimes ends with empty content (about half the
  time after a tool result), so an empty round is retried once with `think: false`.
- Suite: 410 passed after these fixes. The torch speedups are still untested against real torch.

## 5. First run and chat failures (universal use)

First run (`kaiyou/firstrun.py`, `/setup`): if `setup_done` is false, the window sends `/setup` once. It is a chat
flow: optional name, interests, tone (saved as `user_name`, `user_interests`, `tone`; `Config.get("personality")`
adds them as one sentence), then a hardware check, the recommended model with its download size, and a yes/no.
Nothing downloads without `yes`. Any normal question typed mid-setup ends the setup and is answered. Existing
installs are marked done on load (and the old "music producer" personality is moved into `user_interests`).

Chat failures never show a traceback or hang (`llm.py`, `service.py`, tests in `tests/test_universal.py` using
the switches in `tests/mock_ollama.py`):

| Case | What the user sees |
|---|---|
| Ollama not running / not installed | how to start it / where to install it; commands without a model still work |
| Model missing | offer to download (size shown); only a `yes` as the next message starts it |
| Load timeout, server timeout | "took too long": wait or use `/lite` (`llm.stream_timeout`, default 600 s) |
| Not enough memory | one retry with `lite_model` (remembered 10 minutes) plus a note; clear message if that fails too |
| Stream cut mid-answer | the partial text is kept and marked as cut off |
| Input longer than `num_ctx` | `llm.fit_messages` drops old messages, then shortens the longest ones; a note says so |
| Empty reply | brain retries once without thinking, then a short message |
| Non-UTF-8 output | decoded with replacement characters |
| Stop | works while the model is still loading (`_open_cancellable`) and mid-answer |
