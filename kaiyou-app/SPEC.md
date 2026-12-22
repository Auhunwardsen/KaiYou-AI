# Original KaiYou implementation specification

This early specification preserves the initial module contracts. Check [current architecture](../docs/reference/ARCHITECTURE.md), [features](../docs/FEATURES.md) and [project rules](../docs/RULES.md) before implementing a change.

Users: anyone, on any hardware (NVIDIA, AMD, Intel, Apple or CPU only) and on Windows, macOS or Linux.
Windows has the most features. The first owner's PC (i7-13700K, RTX 3080) is one test machine, not a target.
Goal: a free, offline, self-learning personal assistant. **Lightweight, fast, low resource use, simple to use**,
driven by easy slash commands. Runs locally via **Ollama** (no credits, no cloud).

## Hard rules
- Python 3.10+ **standard library only** for required code. `numpy` is optional (use if importable, fall back to pure Python).
  Other packages (pypdf, python-docx, psutil) are optional and must degrade gracefully when missing.
- Windows-first, but every module must import and run on macOS and Linux too (tests run on Linux, Python 3.13). Guard Windows-only calls (winreg, ctypes.windll, creationflags, powershell, .bat paths) and say politely when a feature is Windows-only.
- No personal assumptions in code or defaults: the user profile (name, interests, tone) comes from first-run setup (`/setup`). Music and FL Studio features are optional.
- Chat must never show a traceback or hang: every model failure gives a short message (see docs/reference/LOCAL_AGENT.md).
- Server binds **127.0.0.1:8765** only (privacy). Everything stays on the PC.
- Idle footprint target: < 60 MB RAM, ~0% CPU. No polling loops faster than needed. Background work must be debounced/batched.
- Never block the HTTP thread on slow work longer than necessary; use threads.
- All data lives in `~/KaiYou` (`os.path.join(os.path.expanduser("~"), "KaiYou")`), overridable with env `KAIYOU_HOME`.
  Subfolders: `data/` (sqlite), `uploads/`, `decompiled/`, `exports/`.

## Layout (`kaiyou-app/`)
```
kaiyou-app/
  kaiyou/__init__.py
  kaiyou/config.py       # core agent
  kaiyou/llm.py          # core agent  (Ollama client)
  kaiyou/store.py        # core agent  (SQLite + vector index)
  kaiyou/brain.py        # core agent  (retrieval, prompting, self-learning)
  kaiyou/commands.py     # core agent  (slash-command dispatcher)
  kaiyou/server.py       # core agent  (HTTP server; `python -m kaiyou.server`)
  kaiyou/decompiler.py   # decompiler agent
  kaiyou/tools/KaiYouDecompile.java   # decompiler agent (Ghidra headless script)
  kaiyou/pctools.py      # pc-tools agent
  kaiyou/service.py      # core agent  (in-process facade for the GUI)
  kaiyou/app.py          # core agent  (desktop entry: pyw -m kaiyou.app)
  kaiyou/gui.py          # UI agent    (tkinter desktop window)
  tests/               # each agent adds its own test_*.py (plain python, runnable with `python3 -m pytest` or directly)
  setup_kaiyou.bat, start_kaiyou.bat, stop_kaiyou.bat, uninstall_kaiyou.bat, README.md   # core agent
```

## Module contracts

### kaiyou/decompiler.py
```python
def analyze(path: str, out_dir: str, deep: bool = True) -> dict
# returns {
#   "type": str,            # e.g. "Windows PE (native x64)", ".NET assembly", "Java JAR", "Python 3.12 .pyc", "FL Studio project (.flp)"
#   "summary": str,         # one or two lines
#   "report": str,          # markdown, <= 12000 chars, written to be fed to an LLM for explanation
#   "outputs": [str],       # files/folders written under out_dir (decompiled sources, extracted files, full report .md)
#   "tools_used": [str],
#   "missing_tools": [{"name": str, "why": str, "install": str}],
# }
# Never raises; errors go into report.
```

### kaiyou/pctools.py
```python
COMMANDS: dict[str, dict]   # "pc": {"usage": "/pc", "desc": "CPU, RAM, GPU, disk at a glance"}, ...
def run(name: str, args: str = "") -> dict
# returns {"text": markdown str, "needs_confirm": bool, "confirm_cmd": str | None}
# Destructive actions (clean, kill, power plan switch) NEVER act unless args end with the word "yes";
# without it they preview and return needs_confirm=True, confirm_cmd="/clean yes" etc.
```

### Desktop app (no web GUI)
`pyw -m kaiyou.app` → single-instance guard (if 127.0.0.1:8765 answers, POST /api/focus and exit) → `KaiYouService()`
→ `start_api_server(service, port)` (daemon thread) → `kaiyou.gui.KaiYouWindow(service).run()` → `service.shutdown()`.
GUI sets `service.on_focus = fn` and `service.on_quit = fn` (both called from an API thread — marshal to Tk with `after`).

### kaiyou/service.py — KaiYouService (in-process facade, thread-safe)
status() → `{"ok","ollama","name","model","embed_model","lite","counts":{memory,idea,note,todo,chunks},"learning","alerts":n,"working_on":str|None}`
commands() → `[{"cmd","usage","desc","group"}]` · conversations() → `[{"id","title","updated"}]` newest first
conversation(id) → `{"id","title","messages":[{"id","role":"user|assistant","content","rating"}]}` · delete_conversation(id)
chat(conv_id|None, message) → iterator of `{"type":"meta","conv_id"}`, `{"type":"token","text"}`, `{"type":"done","message_id"}` | `{"type":"error","text"}`
stop() · feedback(message_id, rating ±1, note="") · items(kind, q="") → `[{"id","kind","text","done","created"}]`
add_item(kind, text) → item dict (+"existing") · update_item(id, text=None, done=None) · delete_item(id)
settings() / update_settings(partial) → dict (name, personality, model, lite_model, lite, embed_model, keep_alive, num_ctx,
watch_folders, ollama_url, port, plugin_index_url) · import_file(src) → path in ~/KaiYou/uploads · ask(question, context, source) → str
alerts() → `[{"id","text","created"}]` · dismiss_alert(id) · activity(limit=100) → `[{"time","source","text"}]` newest first
working_on() → str|None · shutdown()

### HTTP API (kaiyou/server.py — localhost only, for FL Companion; Host/Origin checked)
- `GET /api/status`, `GET /api/commands`, `GET /api/items?kind=&q=`
- `POST /api/items/add {"kind","text"}` → `{"ok","id","item"}` · `/api/items/update {"id","text"?,"done"?}` · `/api/items/delete {"id"}`
- `POST /api/chat {"conv_id","message"}` → streamed NDJSON (same events as service.chat)
- `POST /api/ask {"question","context","source"}` → `{"answer"}` (503 `{"error"}` if Ollama is down)
- `POST /api/focus`, `POST /api/shutdown` → `{"ok":true}`
Headless: `python -m kaiyou.server [--port N]`.

### Built-in command modules (commands.BUILTIN_MODULES, imported lazily, skipped if missing)
kaiyou.pctools, kaiyou.optimize, kaiyou.journal, kaiyou.powertools, kaiyou.music — each: `COMMANDS {name: {usage, desc, group}}`,
`run(name, args) -> {"text","needs_confirm","confirm_cmd",["llm_followup"]} | iterator[str]`, optional `on_idle(ctx) -> str|None`
(non-empty = alert). Plugins: ~/KaiYou/plugins (single .py or folder with plugin.json), managed by `/plugin`.

## Slash commands (dispatcher in commands.py; PC ones delegate to pctools.run)
Core: /help /new /alerts /working /plugin /plugins /tools /remember /forget /memories /profile /idea /ideas /note /notes /todo /todos /done /save /search
/learn /knowledge /reflect /summarize /calc /decompile /model /lite /unload /export /stats
PC (from pctools.COMMANDS): /pc /top /gpu /big /clean /startup /find /open /net /kill /power /sysinfo /updates
UI-only (handled in the window): /timer
