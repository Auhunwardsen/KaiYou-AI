"""/makevideo: safety, path choice, Ken Burns fallback args, model path with fake pipeline, confirm flow. No GPU/network."""
import json
import os

import pytest

from kaiyou import videogen as v


class Frame:
    def save(self, path):
        with open(path, "wb") as f:
            f.write(b"x")


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    return tmp_path


@pytest.fixture
def ff(monkeypatch):
    calls = []

    def fake(args, timeout=600):
        calls.append(list(args))
        open(args[-1], "wb").write(b"mp4")
        return True, ""
    monkeypatch.setattr(v, "_ff", fake)
    monkeypatch.setattr(v, "_encode_args", lambda fps: (["-c:v", "libx264", "-r", str(fps)], "libx264"))
    return calls


@pytest.fixture
def img(tmp_path):
    p = tmp_path / "a.png"
    p.write_bytes(b"png")
    return str(p)


CPU = {"name": "cpu", "i2v_model": "motion-still", "video_model": "motion-still", "polite": False,
       "video_seconds": 2, "video_fps": 12, "video_size": 256, "max_size": 512}
MID = dict(CPU, name="mid", i2v_model="ltx-video", video_model="ltx-video", video_steps=4, device="cuda")


@pytest.mark.parametrize("p,has", [
    ("a naked 14 year old", False), ("sexy teen girl dancing", False), ("nude Taylor Swift", False),
    ("erotic scene", True), ("Joe Biden committing a crime, fake news", False)])
def test_refuses(p, has):
    assert not v.check_prompt(p, has)[0]


@pytest.mark.parametrize("p", ["a cat on a roof at sunset", "waves on a beach", "child playing in a park"])
def test_allows(p):
    assert v.check_prompt(p)[0]


def test_pick_path():
    assert v.pick_path(CPU, True) == "motion-still"
    assert v.pick_path(MID, True) == "ltx-video"
    assert v.pick_path(MID, False) == "ltx-video"
    assert v.pick_path(CPU, False) == "motion-still"


def test_kb_filter_motions():
    for m in v.MOTIONS:
        assert "zoompan" in v.kb_filter(m, 512, 512, 24)
    assert "zoompan" in v.kb_filter("bogus", 512, 512, 24)


def test_fallback_ken_burns(home, ff, img):
    r = v.generate_video(img, seconds=2, fps=24, size=256, seed=3, prof=CPU, motion="pan_left")
    assert r["ok"], r
    assert os.path.exists(r["path"]) and r["path"].endswith(".mp4")
    meta = json.load(open(r["sidecar"]))
    assert meta["engine"] == "motion-still" and meta["motion"] == "pan_left"
    assert "video_" in os.path.basename(r["path"])
    vf = ff[0][ff[0].index("-vf") + 1]
    assert "zoompan" in vf and "minterpolate=fps=24" in vf  # fps above base is interpolated


def test_text_only_without_gpu_needs_image(home, ff):
    r = v.generate_video("a cat", prof=CPU)
    assert not r["ok"] and r["error"] == "needs image"


def test_refusal_runs_nothing(home, ff):
    r = v.generate_video("nude Jane Doe", prof=MID)
    assert not r["ok"] and r["error"] == "refused" and not ff


def test_model_needs_confirm_then_runs(home, ff, img):
    r = v.generate_video(img, prof=MID, cached_fn=lambda m: False)
    assert r["needs_confirm"] and r["confirm_cmd"].startswith("/makevideo confirm")
    assert not ff
    seen = {}

    def factory(model, prof, progress):
        seen["model"] = model

        def run(image, prompt, w, h, n, fps, steps, seed):
            seen.update(image=image, n=n, steps=steps, seed=seed)
            return [Frame() for _ in range(n)]
        return run
    r = v.generate_video(img, seconds=2, fps=24, prof=MID, seed=5, pipeline_factory=factory, confirmed=True)
    assert r["ok"], r
    assert seen["model"] == "ltx-video" and seen["image"] == img and seen["n"] % 8 == 1 and seen["seed"] == 5
    assert json.load(open(r["sidecar"]))["engine"] == "ltx-video"


def test_model_failure_falls_back_for_image(home, ff, img):
    def factory(model, prof, progress):
        raise RuntimeError("CUDA out of memory")
    r = v.generate_video(img, prof=MID, pipeline_factory=factory)
    assert r["ok"] and "fallback" in r["text"]
    assert json.load(open(r["sidecar"]))["engine"] == "motion-still"


def test_model_failure_text_only_errors(home, ff):
    def factory(model, prof, progress):
        raise RuntimeError("boom")
    r = v.generate_video("a cat", prof=MID, pipeline_factory=factory)
    assert not r["ok"] and "boom" in r["error"]


def test_polite_waits(home, ff, img):
    answers = iter([(False, "waiting - FL Studio is open"), (True, "idle")])
    msgs, slept = [], []
    r = v.generate_video(img, prof=dict(CPU, polite=True), polite_fn=lambda: next(answers), sleep=slept.append,
                         progress=msgs.append)
    assert r["ok"] and slept == [15] and any("FL Studio" in m for m in msgs)


def test_polite_gives_up(home, ff, img):
    r = v.generate_video(img, prof=dict(CPU, polite=True), polite_fn=lambda: (False, "busy"), sleep=lambda s: None)
    assert not r["ok"] and r["error"] == "busy"


def test_interpolate(home, ff, tmp_path):
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x")
    r = v.interpolate(str(clip), 30)
    assert r["ok"] and "minterpolate=fps=30" in ff[0][ff[0].index("-vf") + 1]
    assert not v.interpolate(str(tmp_path / "nope.mp4"))["ok"]


def test_encoder_retry_on_cpu(home, monkeypatch, img):
    calls = []

    def fake(args, timeout=600):
        calls.append(args)
        if "h264_nvenc" in args:
            return False, "no device"
        open(args[-1], "wb").write(b"x")
        return True, ""
    monkeypatch.setattr(v, "_ff", fake)
    monkeypatch.setattr(v, "_encode_args", lambda fps: (["-c:v", "h264_nvenc"], "h264_nvenc"))
    assert v.generate_video(img, prof=CPU)["ok"] and len(calls) == 2


def test_run_command(home, ff, img, monkeypatch):
    from kaiyou import hwprofile
    monkeypatch.setattr(hwprofile, "get_profile", lambda *a, **k: dict(CPU))
    assert "Usage" in v.run("makevideo", "")["text"]
    out = "".join(v.run("makevideo", f"{img} seconds=1 fps=12 size=256 motion=zoom_out"))
    assert "Video ready" in out
    assert "Usage" in v.run("makevideo", "x seconds=abc")["text"]


def test_failed_model_run_still_releases_gpu(monkeypatch, tmp_path):
    called = []
    monkeypatch.setattr(v, "_release_gpu", lambda: called.append(1))
    monkeypatch.setattr(v, "_free_image_engine", lambda: None)
    monkeypatch.setattr(v, "creations_dir", lambda: str(tmp_path))

    def boom(*a):
        raise RuntimeError("out of memory")
    monkeypatch.setattr(v, "_default_pipeline_factory", boom)
    r = v.generate_video("a quiet lake", prof=MID, confirmed=True)
    assert r["ok"] is False and called
