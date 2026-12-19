"""In-memory stand-in for kaiyou.service.KaiYouService, used to test the GUI."""
import os
import shutil
import tempfile
import threading
import time

REPLY = """### Here's a plan
Try a **dark trap** groove at *140 BPM* with `Sytrus` pads.

- Kick on 1 and the *and* of 2
- 808 glides between root and fifth
  - keep the glide short
1. Lay drums
2. Add melody

| Part | Bars | Level |
|---|---|---|
| Intro | 8 | -12 dB |
| Hook | 16 | -6 dB |

```python
def bpm_to_ms(bpm):
    return 60000 / bpm
```
> Tip: run `/boost` before recording. See https://www.image-line.com for docs.
"""


class FakeService:
    def __init__(self, delay=0.004):
        self.delay = delay
        self.on_focus = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._id = 100
        self.convs = {1: {"id": 1, "title": "808 glide tricks", "updated": time.time() - 3600,
                          "messages": [{"id": 1, "role": "user", "content": "How do I glide 808s?", "rating": 0},
                                       {"id": 2, "role": "assistant", "content": "Use **portamento** on the 808 channel.", "rating": 1}]},
                      2: {"id": 2, "title": "Why is my PC slow?", "updated": time.time() - 7200, "messages": []}}
        self.items_db = [
            {"id": 1, "kind": "memory", "text": "Produces trap and drill in FL Studio 2024", "done": False, "created": time.time()},
            {"id": 2, "kind": "idea", "text": "Flute melody over 808 slides, 142 BPM", "done": False, "created": time.time()},
            {"id": 3, "kind": "idea", "text": "Chop a soul vocal, pitch down 3 semitones", "done": False, "created": time.time()},
            {"id": 4, "kind": "todo", "text": "Mix the hook of 'Night Drive'", "done": False, "created": time.time()},
            {"id": 5, "kind": "todo", "text": "Back up sample library", "done": True, "created": time.time()},
            {"id": 6, "kind": "note", "text": "ASIO buffer 128 for recording", "done": False, "created": time.time()},
        ]
        self.settings_db = {"name": "KaiYou", "personality": "Friendly, concise.", "model": "llama3.1:8b",
                            "lite_model": "llama3.2:3b", "lite": False, "embed_model": "nomic-embed-text",
                            "keep_alive": "5m", "num_ctx": 4096, "watch_folders": [], "ollama_url": "http://127.0.0.1:11434"}
        self.alerts_db = [{"id": 1, "text": "C: drive is 92% full. Try /big or /clean.", "created": time.time()}]
        self.feedback_log = []
        self.chats = []

    # --- status / commands
    def status(self):
        c = {k: sum(1 for i in self.items_db if i["kind"] == k) for k in ("memory", "idea", "note", "todo")}
        c["chunks"] = 42
        return {"ok": True, "ollama": True, "name": self.settings_db["name"], "model": self.settings_db["model"],
                "embed_model": "nomic-embed-text", "lite": self.settings_db["lite"], "counts": c, "learning": False,
                "alerts": len(self.alerts_db), "working_on": "Learning: indexing Documents 34/120"}

    def commands(self):
        out = [{"cmd": f"/{n}", "usage": u, "desc": d, "group": g} for n, u, d, g in [
            ("help", "/help", "Show all commands", "Core"), ("idea", "/idea <text>", "Save an idea", "Memory"),
            ("ideas", "/ideas", "List ideas", "Memory"), ("todos", "/todos", "List todos", "Memory"),
            ("reflect", "/reflect", "What KaiYou learned about you", "Memory"),
            ("unload", "/unload", "Free the model from VRAM", "Model"),
            ("beat", "/beat [style]", "A fresh beat idea", "Music"),
            ("optimize", "/optimize", "Safe PC speed-ups", "PC"),
            ("decompile", "/decompile <path>", "Analyze / decompile a file", "Tools")]]
        try:
            from kaiyou import pctools
            out += [{"cmd": "/" + k, **v} for k, v in pctools.COMMANDS.items()]
        except Exception:
            pass
        return out

    # --- conversations
    def conversations(self):
        return sorted(({"id": c["id"], "title": c["title"], "updated": c["updated"]} for c in self.convs.values()),
                      key=lambda c: -c["updated"])

    def conversation(self, conv_id):
        return self.convs.get(conv_id)

    def delete_conversation(self, conv_id):
        self.convs.pop(conv_id, None)

    def chat(self, conv_id, message):
        self._stop.clear()
        self.chats.append(message)
        with self._lock:
            if conv_id not in self.convs:
                self._id += 1
                conv_id = self._id
                self.convs[conv_id] = {"id": conv_id, "title": message[:40], "updated": time.time(), "messages": []}
        yield {"type": "meta", "conv_id": conv_id}
        if message.startswith("/pc"):
            from kaiyou import pctools
            text = pctools.run("pc")["text"]
        elif message.startswith("/"):
            text = f"Ran `{message}`. Try `/clean yes` next."
        else:
            text = REPLY
        for i in range(0, len(text), 3):
            if self._stop.is_set():
                break
            yield {"type": "token", "text": text[i:i + 3]}
            time.sleep(self.delay)
        self._id += 1
        conv = self.convs[conv_id]
        conv["messages"] += [{"id": self._id - 1000, "role": "user", "content": message, "rating": 0},
                             {"id": self._id, "role": "assistant", "content": text, "rating": 0}]
        conv["updated"] = time.time()
        yield {"type": "done", "message_id": self._id}

    def stop(self):
        self._stop.set()

    def feedback(self, message_id, rating, note=""):
        self.feedback_log.append((message_id, rating, note))

    # --- items
    def items(self, kind, q=""):
        return [dict(i) for i in self.items_db if i["kind"] == kind and q.lower() in i["text"].lower()]

    def add_item(self, kind, text):
        self._id += 1
        it = {"id": self._id, "kind": kind, "text": text, "done": False, "created": time.time()}
        self.items_db.insert(0, it)
        return dict(it)

    def update_item(self, item_id, text=None, done=None):
        for i in self.items_db:
            if i["id"] == item_id:
                if text is not None:
                    i["text"] = text
                if done is not None:
                    i["done"] = bool(done)

    def delete_item(self, item_id):
        self.items_db = [i for i in self.items_db if i["id"] != item_id]

    # --- settings / files / alerts / activity
    def settings(self):
        return dict(self.settings_db)

    def update_settings(self, partial):
        self.settings_db.update(partial)
        return dict(self.settings_db)

    def import_file(self, src_path):
        d = os.path.join(tempfile.gettempdir(), "kaiyou_fake_uploads")
        os.makedirs(d, exist_ok=True)
        dst = os.path.join(d, os.path.basename(src_path))
        shutil.copyfile(src_path, dst)
        return dst

    def alerts(self):
        return list(self.alerts_db)

    def dismiss_alert(self, alert_id):
        self.alerts_db = [a for a in self.alerts_db if a["id"] != alert_id]

    def activity(self, limit=100):
        now = time.time()
        return [{"time": now - i * 40, "source": s, "text": t} for i, (s, t) in enumerate([
            ("learn", "Indexed 34/120 files in Documents"), ("memory", "Saved fact: prefers 140 BPM trap"),
            ("reflect", "Updated profile from 3 recent chats"), ("watch", "New file: Downloads/kick_808.wav"),
            ("pc", "Disk check: C: 92% full")])][:limit]

    def working_on(self):
        return "Learning: indexing Documents 34/120"
