"""The generation worker: a separate process that runs the heavy part of /image and /makevideo.

Why: a CUDA or driver crash, or the operating system killing a process that ran out of memory, ends the process it
happens in. Here that is this worker, not KaiYou. kaiyou/genclient.py starts it (`python -m kaiyou.genworker <port>`),
watches it, and starts a fresh one when it dies or hangs.

Protocol over a localhost multiprocessing.connection (HMAC authkey from the environment, never a file):
  parent -> worker   {"id": n, "op": "t2i" | "i2i" | "decode" | "video" | "unload" | "ping", "payload": {...}}
  worker -> parent   {"id": n, "type": "progress", "text": str}          zero or more
                     {"id": n, "type": "result", "value": ...}  or  {"id": n, "type": "error", "kind": "oom" | "error",
                                                                      "message": str, "exc": str}
                     {"type": "ready", "pid": int}                       once, after connecting
                     {"type": "bye"}                                     the worker left after sitting idle

The model stays loaded between jobs. After `idle_unload_minutes` without work (default 10) the worker unloads
everything and exits, which also releases the GPU driver context; the next job starts a new one.

GenWorker is plain Python with an injectable send(), so tests drive it in-process with torch and diffusers mocked.
"""
import gc
import os
import sys
import threading
import time
import traceback

IDLE_POLL = 2.0
LATENT_CAP = 32


class GenWorker:
    def __init__(self, send, engine=None):
        self.send = send
        self.engine = engine
        self.video = {}         # (model, signature) -> run function; at most one is kept
        self.latents = {}       # token -> latent tensor of a draft, so decode_full needs no tensor round trip
        self._token = 0
        self.rid = None
        self.last_used = time.time()

    # -- helpers ------------------------------------------------------
    def progress(self, text):
        self.send({"id": self.rid, "type": "progress", "text": str(text)})

    def _engine(self):
        if self.engine is None:
            from kaiyou import create
            self.engine = create.Engine()
        self.engine.progress = self.progress
        return self.engine

    def _drop_video(self):
        if self.video:
            self.video.clear()
            self._empty_caches()

    @staticmethod
    def _empty_caches():
        gc.collect()
        torch = sys.modules.get("torch")
        for mod in ("cuda", "xpu", "mps") if torch is not None else ():
            try:
                m = getattr(torch, mod, None)
                if m is not None and m.is_available():
                    m.empty_cache()
            except Exception:
                pass

    def loaded(self):
        """What is in memory, for the parent's VRAM check: [[kind, model, signature]]."""
        out = [["image", k, v.get("sig")] for k, v in (self.engine.pipes.items() if self.engine else ())]
        out += [["video", k[0], k[1]] for k in self.video]
        return out

    # -- operations ---------------------------------------------------
    def op_skin_preview(self, p):
        if not hasattr(self, "_skin_preview"):
            from kaiyou.skinstudio import _PreviewRenderer
            self._skin_preview = _PreviewRenderer()
        return self._skin_preview.render(p)

    def op_ping(self, p):
        return {"pid": os.getpid(), "loaded": self.loaded()}

    def op_t2i(self, p):
        self._drop_video()
        eng = self._engine()
        drafts = eng.t2i(p["key"], p["prof"], p["prompt"], p["seeds"], tuple(p["size"]), p["steps"])
        out = []
        for d in drafts:
            token = None
            if d.get("latent") is not None:
                self._token += 1
                token = self._token
                self.latents[token] = d["latent"]
                while len(self.latents) > LATENT_CAP:
                    self.latents.pop(next(iter(self.latents)))
            out.append({"image": d["image"], "latent": token, "nsfw": bool(d.get("nsfw")), "seed": d["seed"]})
        return {"drafts": out, "loaded": self.loaded()}

    def op_decode(self, p):
        eng = self._engine()
        lat = self.latents.get(p["token"])
        if lat is None:
            raise KeyError("that draft is no longer in the worker (it was restarted)")
        img = eng.decode_full(p["key"], p["prof"], {"latent": lat, "image": None})
        return {"image": img, "loaded": self.loaded()}

    def op_i2i(self, p):
        self._drop_video()
        img, nsfw = self._engine().i2i(p["key"], p["prof"], p["prompt"], p["image"], p["seed"], p["steps"],
                                       p["strength"])
        return {"image": img, "nsfw": bool(nsfw), "loaded": self.loaded()}

    def op_unload(self, p):
        n = self.engine.unload() if self.engine else 0
        n += len(self.video)
        self._drop_video()
        self.latents.clear()
        return {"unloaded": n}

    def op_video(self, p):
        """Run a video model and write the frames as PNG files into p['outdir']; returns their paths."""
        from kaiyou import videogen
        prof, model = p["prof"], p["model"]
        sig = (model, repr(sorted((k, prof.get(k)) for k in ("dtype", "offload", "vae_tiling", "vae_slicing",
                                                              "backend", "device"))))
        key = (model, sig[1])
        run = self.video.get(key)
        if run is None:
            if self.engine is not None:
                self.engine.unload()   # one model on the GPU at a time
            self._drop_video()
            self.progress(f"Loading {model}...\n")
            run = videogen._default_pipeline_factory(model, prof, self.progress)
            self.video[key] = run
        frames = run(p.get("image"), p["prompt"], p["width"], p["height"], p["frames"], p["fps"], p["steps"], p["seed"])
        paths = []
        os.makedirs(p["outdir"], exist_ok=True)
        for i, fr in enumerate(frames):
            path = os.path.join(p["outdir"], f"w{i:05d}.png")
            if hasattr(fr, "save"):
                fr.save(path)
            else:
                from PIL import Image
                Image.fromarray(fr).save(path)
            paths.append(path)
        return {"frames": paths, "loaded": self.loaded()}

    # -- dispatch -----------------------------------------------------
    def handle(self, msg):
        """Run one request and send its result or error. Never raises: a failed job must not end the worker."""
        from kaiyou import vramwatch
        self.rid = msg.get("id")
        fn = getattr(self, "op_" + str(msg.get("op")), None)
        try:
            if fn is None:
                raise ValueError(f"unknown operation {msg.get('op')!r}")
            value = fn(msg.get("payload") or {})
            self.send({"id": self.rid, "type": "result", "value": value})
        except BaseException as e:   # noqa: includes KeyboardInterrupt from a terminal: report, stay alive
            oom = vramwatch.is_oom(e)
            if oom:   # give memory back right away so the retry one step down has room
                if self.engine:
                    self.engine.unload()
                self.video.clear()
                self._empty_caches()
            try:
                self.send({"id": self.rid, "type": "error", "kind": "oom" if oom else "error", "exc": type(e).__name__,
                           "message": str(e)[:600], "trace": traceback.format_exc()[-1500:]})
            except Exception:
                pass
        finally:
            self.last_used = time.time()

    def idle_exit(self, minutes):
        """Unload everything and say whether the process should now exit."""
        if minutes and time.time() - self.last_used >= minutes * 60:
            self.op_unload({})
            return True
        return False


def serve(conn, worker, idle_minutes=10, poll=IDLE_POLL):
    """Request loop for one connection. Returns when the parent closes it or after the idle exit."""
    while True:
        try:
            if not conn.poll(poll):
                if worker.idle_exit(idle_minutes):
                    try:
                        conn.send({"type": "bye"})
                    except Exception:
                        pass
                    return
                continue
            msg = conn.recv()
        except (EOFError, OSError):
            return
        if msg.get("op") == "exit":
            return
        worker.handle(msg)


def connect_from_env(argv=None):
    """Open the connection the parent is listening on: port in argv, authkey in the environment."""
    from multiprocessing.connection import Client
    argv = sys.argv if argv is None else argv
    port = int(argv[1])
    key = bytes.fromhex(os.environ["KAIYOU_GENWORKER_KEY"])
    return Client(("127.0.0.1", port), authkey=key)


def main(argv=None):
    from . import polite

    conn = connect_from_env(argv)
    # Only the dedicated child may lower process priority on POSIX.
    polite.background_thread()
    lock = threading.Lock()

    def send(m):
        with lock:
            conn.send(m)

    worker = GenWorker(send)
    send({"type": "ready", "pid": os.getpid()})
    try:
        minutes = float(os.environ.get("KAIYOU_GENWORKER_IDLE", "10"))
    except ValueError:
        minutes = 10
    serve(conn, worker, minutes)
    try:
        worker.op_unload({})
    except Exception:
        pass


if __name__ == "__main__":
    main()
