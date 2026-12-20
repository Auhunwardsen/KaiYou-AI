"""A stand-in generation worker for tests: run with `python -m fake_genworker <port>` by kaiyou.genclient.WorkerClient.
It has the worker protocol of kaiyou.genworker but fake operations: some of them crash, hang or run out of memory."""
import os
import sys
import time

from kaiyou import genworker


class FakeWorker(genworker.GenWorker):
    def op_echo(self, p):
        self.progress("working 1/2\n")
        self.progress("working 2/2\n")
        return {"pid": os.getpid(), "text": p.get("text", "")}

    def op_crash(self, p):
        self.progress("about to crash\n")
        os._exit(p.get("code", 139))

    def op_hang(self, p):
        self.progress("started\n")
        time.sleep(600)

    def op_oom(self, p):
        raise RuntimeError("CUDA out of memory. Tried to allocate 2.00 GiB")

    def op_fail(self, p):
        raise ValueError("bad input")

    def op_slow(self, p):
        for i in range(60):
            self.progress(f"step {i + 1}/60\n")
            time.sleep(0.05)
        return {"pid": os.getpid()}

    def op_t2i(self, p):
        return {"drafts": [{"image": f"img{s}", "latent": 7, "nsfw": False, "seed": s} for s in p["seeds"]],
                "loaded": [["image", p["key"], ("float16", "none", True, True, False, "cuda")]]}

    def op_video(self, p):
        if p["prompt"] == "crash":
            self.progress("loading\n")
            os._exit(139)
        from PIL import Image
        os.makedirs(p["outdir"], exist_ok=True)
        paths = []
        for i in range(p["frames"]):
            path = os.path.join(p["outdir"], f"w{i:05d}.png")
            Image.new("RGB", (p["width"], p["height"]), (i * 9, 0, 0)).save(path)
            paths.append(path)
        self.progress("step 1/1\n")
        return {"frames": paths, "loaded": []}

    def op_decode(self, p):
        return {"image": f"full{p['token']}", "loaded": []}

    def op_i2i(self, p):
        return {"image": "refined:" + str(p["image"]), "nsfw": False, "loaded": []}


def main():
    conn = genworker.connect_from_env()
    worker = FakeWorker(conn.send)
    conn.send({"type": "ready", "pid": os.getpid()})
    genworker.serve(conn, worker, float(os.environ.get("KAIYOU_GENWORKER_IDLE", "10")), poll=0.2)


if __name__ == "__main__":
    main()
