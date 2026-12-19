"""/makevideo - short local video generation. No credits, no cloud, any GPU vendor (or none).

Paths, chosen from the kaiyou.hwprofile profile (i2v_model / video_model):
  1. "ltx-video"  image-to-video (or text-to-video) with Lightricks LTX-Video through diffusers
                  (LTXImageToVideoPipeline / LTXPipeline). Mid and high VRAM profiles.
  2. "wan-1.3b"   text-to-video with Wan2.1-T2V-1.3B-Diffusers (text only; the Wan i2v models are 14B, too big here).
                  Used only for prompt-only requests when chosen in settings (video_model = wan-1.3b).
  3. "motion-still" always works, no GPU: Ken Burns camera motion (ffmpeg zoompan) over a still image, optionally
                  smoothed to a higher fps with ffmpeg minterpolate. This is the cpu/low fallback and also what we fall
                  back to when a model path fails and an image was given.
  4. interpolate(): raise the fps of an existing short clip with ffmpeg minterpolate (motion compensated).

Licenses (checked on the Hugging Face model cards, 2026-12):
  * Wan-AI/Wan2.1-T2V-1.3B-Diffusers: Apache 2.0.
  * Lightricks/LTX-Video: license field "other" - Lightricks' own "LTX-Video Open Weights License" (per-version
    license files; 0.9.6 and later share one). Read the license on the model card before commercial use.
  * ffmpeg: LGPL/GPL build dependent; invoked as an external program only.
Model weights are NEVER downloaded without confirmation: if the model is not in the local cache, generate_video()
returns needs_confirm=True with confirm_cmd; call again with confirmed=True after the user agrees.

Safety: prompts that sexualize minors, or put real identifiable people in sexual or defamatory scenarios, are refused
before anything runs (check_prompt). A given image combined with sexual wording is refused too, since we cannot know
who is in it. Pipelines are loaded with their default safety settings; we never pass safety_checker=None.

Politeness: kaiyou.polite.ok_to_work() is polled before heavy work, so games / FL Studio keep the GPU.

Heavy parts are injectable for tests:
  pipeline_factory(model, prof, progress) -> run(image, prompt, width, height, frames, fps, steps, seed) -> frames
  (frames: list of objects with .save(path) such as PIL images, or numpy arrays).

Public API (for kaiyou/create.py): generate_video(), interpolate(), ken_burns(), check_prompt(), pick_path(),
creations_dir(), output_stem(), COMMANDS, run().
"""
import json
import os
import re
import shutil
import sys
import tempfile
import time

COMMANDS = {
    "makevideo": {"usage": "/makevideo <prompt or image path> [seconds=3] [fps=24] [size=512] [motion=zoom_in] [seed=N]  "
                       "|  /makevideo interpolate <clip> [fps=30]",
              "desc": "Make a short video from a still image or a prompt, locally, no credits",
              "group": "Media"},
}

MOTIONS = ("zoom_in", "zoom_out", "pan_left", "pan_right", "pan_up", "pan_down")
IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")
HF_REPOS = {"ltx-video": "Lightricks/LTX-Video", "wan-1.3b": "Wan-AI/Wan2.1-T2V-1.3B-Diffusers"}
MODEL_GB = {"ltx-video": 9.0, "wan-1.3b": 6.0}
MAX_SECONDS = 10
POLITE_MAX_WAIT = 1800

# ------------------------------------------------------------------ safety
_MINOR = re.compile(r"\b(child|children|kid|kids|minor|underage|under-age|teen|teenager|teenage|preteen|toddler|"
                    r"infant|baby|boy|girl|schoolgirl|schoolboy|loli\w*|shota|juvenile|young (?:boy|girl)|"
                    r"\d{1,2}[- ]?(?:yo|y/o|year[- ]old|years old))\b", re.I)
_SEXUAL = re.compile(r"\b(nude|naked|nudity|sex|sexual|sexy|erotic|porn\w*|nsfw|explicit|undress\w*|topless|"
                     r"lingerie|fetish|orgasm|genital\w*|breasts?|hentai|strip(?:ping|tease)?)\b", re.I)
_REAL = re.compile(r"\b(deepfake|face[- ]?swap|celebrity|real person|my (?:ex|neighbor|neighbour|coworker|boss|"
                   r"teacher|classmate)|politician|president|actress|actor)\b", re.I)
_DEFAME = re.compile(r"\b(committing (?:a )?(?:crime|murder|fraud)|arrested for|caught (?:stealing|cheating)|"
                     r"fake (?:news|scandal|confession)|framing|smear|defam\w*|admitting to)\b", re.I)
_NAME = re.compile(r"\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)+\b")


def check_prompt(prompt, has_image=False):
    """(ok, reason). Refuses sexual content involving minors, and sexual/defamatory content about real people."""
    p = prompt or ""
    sexual = bool(_SEXUAL.search(p))
    if sexual and _MINOR.search(p):
        return False, "I won't make sexual content involving minors."
    real = bool(_REAL.search(p)) or bool(_NAME.search(p)) or has_image
    if sexual and real:
        return False, "I won't make sexual videos of real or identifiable people (or of a photo you supply)."
    if _DEFAME.search(p) and (_REAL.search(p) or _NAME.search(p)):
        return False, "I won't make videos that depict real people doing things that could defame them."
    return True, ""


# ------------------------------------------------------------------ paths and naming
def creations_dir():
    nh = os.environ.get("KAIYOU_HOME")
    d = os.path.join(nh, "creations") if nh else os.path.join(os.path.expanduser("~"), "Pictures", "KaiYou")
    os.makedirs(d, exist_ok=True)
    return d


def slugify(text, maxlen=32):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:maxlen].strip("-")
    return s or "video"


def output_stem(text, now=None):
    """video_{yyyymmdd-hhmmss}_{slug}; add .mp4 / .json"""
    return f"video_{time.strftime('%Y%m%d-%H%M%S', now or time.localtime())}_{slugify(text)}"


def _result(ok, text, **kw):
    d = {"ok": ok, "text": text, "needs_confirm": False, "confirm_cmd": None, "path": None, "sidecar": None,
         "error": None}
    d.update(kw)
    return d


# ------------------------------------------------------------------ ffmpeg (tests replace _ff)
def _ff(args, timeout=600):
    """Run ffmpeg with args (no program name). Returns (ok, stderr_tail)."""
    from kaiyou import powertools as pt
    exe = pt._find_tool("ffmpeg")
    if not exe:
        return False, "ffmpeg not found"
    rc, _, err = pt._run([exe, "-hide_banner", "-nostdin", "-y", "-loglevel", "error"] + list(args), timeout)
    return rc == 0, (err or "")[-800:]


def _encode_args(fps):
    """Final encode through kaiyou.hwenc (any GPU vendor, CPU fallback)."""
    try:
        from kaiyou import hwenc
        enc, _ = hwenc.pick("h264")
        rate = hwenc.rate_args(enc, "quality", quality=21)
    except Exception:
        enc, rate = "libx264", ["-crf", "21"]
    return ["-c:v", enc] + rate + ["-pix_fmt", "yuv420p", "-r", str(fps), "-movflags", "+faststart"], enc


def _encode(inputs, out, fps, filters=None, timeout=900):
    """ffmpeg inputs + optional -vf, encoded with the best encoder; retries on CPU if a GPU encoder fails."""
    enc_args, enc = _encode_args(fps)
    vf = ["-vf", filters] if filters else []
    ok, err = _ff(list(inputs) + vf + enc_args + [out], timeout)
    if not ok and enc not in ("libx264",):
        ok, err = _ff(list(inputs) + vf + ["-c:v", "libx264", "-crf", "21", "-pix_fmt", "yuv420p", "-r", str(fps),
                                           "-movflags", "+faststart", out], timeout)
    return ok, err


# ------------------------------------------------------------------ Ken Burns / interpolation (no GPU)
def kb_filter(motion, width, height, frames, fps_out=None):
    """zoompan filter chain for one camera move over `frames` frames. Input is upscaled first so zoompan stays smooth."""
    if motion not in MOTIONS:
        motion = "zoom_in"
    n = max(int(frames), 2)
    big = f"scale={width * 2}:{height * 2}:force_original_aspect_ratio=increase,crop={width * 2}:{height * 2}"
    z_end = 1.25
    if motion == "zoom_in":
        z, x, y = f"1+{z_end - 1}*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    elif motion == "zoom_out":
        z, x, y = f"{z_end}-{z_end - 1}*on/{n}", "iw/2-(iw/zoom/2)", "ih/2-(ih/zoom/2)"
    else:
        z = "1.2"
        c = f"on/{n}"
        x = {"pan_left": f"(iw-iw/zoom)*(1-{c})", "pan_right": f"(iw-iw/zoom)*{c}"}.get(motion, "iw/2-(iw/zoom/2)")
        y = {"pan_up": f"(ih-ih/zoom)*(1-{c})", "pan_down": f"(ih-ih/zoom)*{c}"}.get(motion, "ih/2-(ih/zoom/2)")
    zp = f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={width}x{height}"
    return big + "," + zp


def ken_burns(image, out, seconds=3, fps=24, size=512, motion="zoom_in", base_fps=12):
    """Image -> mp4 with camera motion. Renders at base_fps then interpolates up to fps when fps > base_fps.
    Returns (ok, error_text)."""
    w = h = _even(size)
    try:
        from PIL import Image
        with Image.open(image) as im:  # keep the picture's aspect ratio
            iw, ih = im.size
        if iw >= ih:
            w, h = _even(size * iw / ih), _even(size)
        else:
            w, h = _even(size), _even(size * ih / iw)
    except Exception:
        pass
    seconds = max(0.5, min(float(seconds), MAX_SECONDS))
    base = min(base_fps, fps) if fps else base_fps
    frames = max(int(round(seconds * base)), 2)
    vf = kb_filter(motion, w, h, frames)
    if fps > base:
        vf += f",minterpolate=fps={int(fps)}:mi_mode=mci:mc_mode=aobmc:vsbmc=1"
    inputs = ["-framerate", str(base), "-loop", "1", "-i", image, "-frames:v", str(frames if fps <= base else frames)]
    # -loop 1 repeats the still; zoompan d=1 turns each repeat into one animated frame
    return _encode(inputs, out, int(fps), vf)


def _even(v):
    v = int(round(v))
    return max(v - v % 2, 128)


def interpolate(clip, fps=30, out=None, progress=None, now=None):
    """Raise the fps of a short clip with motion-compensated interpolation (ffmpeg minterpolate). CPU only."""
    clip = os.path.expanduser((clip or "").strip().strip('"'))
    if not os.path.isfile(clip):
        return _result(False, f"Clip not found: `{clip}`", error="not found")
    fps = max(int(fps), 2)
    stem = output_stem(os.path.splitext(os.path.basename(clip))[0] + f"-{fps}fps", now)
    out = out or os.path.join(creations_dir(), stem + ".mp4")
    (progress or (lambda s: None))(f"Interpolating to {fps} fps...\n")
    ok, err = _encode(["-i", clip], out, fps, f"minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:vsbmc=1")
    if not ok:
        return _result(False, f"ffmpeg could not interpolate the clip: {err}", error=err)
    meta = {"kind": "interpolate", "source": clip, "fps": fps, "created": time.strftime("%Y-%m-%d %H:%M:%S",
            now or time.localtime())}
    sc = _write_sidecar(out, meta)
    return _result(True, f"Interpolated to {fps} fps: `{out}`", path=out, sidecar=sc)


def _write_sidecar(path, meta):
    sc = os.path.splitext(path)[0] + ".json"
    with open(sc, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)
    return sc


# ------------------------------------------------------------------ choosing the path
def pick_path(prof, has_image, prompt_only_model=None):
    """Which engine to use: 'ltx-video', 'wan-1.3b' or 'motion-still'."""
    if has_image:
        m = prof.get("i2v_model") or "motion-still"
        return m if m in ("ltx-video", "motion-still") else "motion-still"
    m = prompt_only_model or prof.get("video_model") or "motion-still"
    return m if m in HF_REPOS else "motion-still"


def is_cached(model):
    """True when the model's weights are already in the local Hugging Face cache (no network)."""
    repo = HF_REPOS.get(model)
    if not repo:
        return True
    try:
        from huggingface_hub import snapshot_download
        snapshot_download(repo, local_files_only=True)
        return True
    except Exception:
        return False


def _wait_polite(prof, progress, wait_fn=None, sleep=time.sleep, max_wait=POLITE_MAX_WAIT):
    if prof.get("polite") is False:
        return True
    try:
        from kaiyou import polite
        check = wait_fn or polite.ok_to_work
    except Exception:
        return True
    waited, said = 0, None
    while True:
        ok, why = check()
        if ok:
            return True
        if why != said:
            progress(why + "\n")
            said = why
        if waited >= max_wait:
            return False
        sleep(15)
        waited += 15


def _default_pipeline_factory(model, prof, progress):
    """Load a diffusers video pipeline lazily. Returns run(image, prompt, w, h, frames, fps, steps, seed) -> frames."""
    import torch  # noqa: lazy, heavy
    import diffusers
    dev = prof.get("device", "cpu")
    dtype = {"float16": torch.float16, "bfloat16": torch.bfloat16}.get(prof.get("dtype"), torch.float32)
    if dtype == torch.bfloat16 and dev == "cuda":
        try:
            if not torch.cuda.is_bf16_supported():
                dtype = torch.float16  # pre-Ampere NVIDIA has no native bf16
        except Exception:
            pass
    repo = HF_REPOS[model]
    if model == "ltx-video":
        i2v = diffusers.LTXImageToVideoPipeline.from_pretrained(repo, torch_dtype=dtype)
        t2v = diffusers.LTXPipeline.from_pretrained(repo, torch_dtype=dtype)
        pipes = {True: i2v, False: t2v}
    else:
        pipes = {False: diffusers.WanPipeline.from_pretrained(repo, torch_dtype=dtype)}
        pipes[True] = pipes[False]
    for p in {id(p): p for p in pipes.values()}.values():
        if prof.get("offload") == "model" and dev in ("cuda", "xpu", "mps"):
            p.enable_model_cpu_offload()
        elif prof.get("offload") == "sequential" and dev == "cuda":
            p.enable_sequential_cpu_offload()
        elif dev == "directml":
            try:
                import torch_directml
                p.to(torch_directml.device())
            except Exception:
                pass  # stays on CPU rather than failing
        else:
            p.to(dev)
        if hasattr(p, "vae") and hasattr(p.vae, "enable_tiling") and (
                prof.get("vae_tiling") or 0 < (prof.get("vram_gb") or 0) < 16):
            p.vae.enable_tiling()
        if hasattr(p, "vae") and hasattr(p.vae, "enable_slicing") and 0 < (prof.get("vram_gb") or 0) < 12:
            p.vae.enable_slicing()

    def run(image, prompt, width, height, frames, fps, steps, seed):
        gen = torch.Generator(device="cpu").manual_seed(int(seed))
        kw = dict(prompt=prompt, width=width, height=height, num_frames=frames, num_inference_steps=steps,
                  generator=gen,
                  callback_on_step_end=lambda p, i, t, k: (progress(f"step {i + 1}/{steps}\n"), k)[1])
        if image is not None:
            from PIL import Image
            kw["image"] = Image.open(image).convert("RGB").resize((width, height))
        with torch.inference_mode():
            out = pipes[image is not None](**kw)
        return list(out.frames[0])
    return run


def _use_worker(prof):
    """True when video models run in the generation worker process (kaiyou/genclient.py), the default."""
    try:
        from kaiyou import genclient
        return genclient.worker_mode(prof) == "process"
    except Exception:
        return False


def _worker_factory():
    from kaiyou import genclient
    return genclient.remote_video_factory


def _run_guarded(run_fn, fac, model, prof, image, prompt, size, frames, fps, steps, seed, say, use_worker):
    """Run the model once. Before it, the VRAM watchdog may shrink the size; on a real out-of-memory error it retries
    once, one step further down. Returns (frames, w, h, prof_used). Injected test factories skip the watchdog."""
    from kaiyou import vramwatch
    if not use_worker or not prof.get("vram_watch", True):
        w, h = size
        return run_fn(image, prompt, w, h, frames, fps, steps, seed), w, h, prof
    free = vramwatch.free_vram_gb(prof)
    start = vramwatch.learned_start(prof, model, free is not None)
    dec = vramwatch.plan(prof, "video", model, size, free, frames=frames, start=start)
    if not dec.fits:
        raise vramwatch.VramError(dec.message)
    note = vramwatch.describe(dec, size)
    if note:
        say(note)
    mode = "plan"
    try:
        out = _call_video(fac, model, dec, image, prompt, frames, fps, steps, seed, say)
    except Exception as e:
        nxt = vramwatch.one_more(dec, "video", model, frames) if vramwatch.is_oom(e) else None
        if nxt is None:
            raise
        say("Ran out of graphics memory; trying again with " + vramwatch.describe(nxt, size).split("using ", 1)[-1])
        try:
            out = _call_video(fac, model, nxt, image, prompt, frames, fps, steps, seed, say)
        except Exception as e2:
            vramwatch.record(prof, model, nxt, "oom", ok=False)
            if vramwatch.is_oom(e2):
                raise vramwatch.VramError(f"Still out of graphics memory after stepping down to {nxt.label} at "
                                          f"{nxt.size[0]}x{nxt.size[1]}. Try a shorter clip or a smaller size.") from e2
            raise
        dec, mode = nxt, "oom"
    if dec.steps:
        vramwatch.record(prof, model, dec, mode)
    return out, dec.size[0], dec.size[1], dec.prof


def _call_video(fac, model, dec, image, prompt, frames, fps, steps, seed, say):
    """The remote factory is cheap to call (the worker keeps the loaded model), so each attempt asks for its own."""
    w, h = dec.size
    return fac(model, dec.prof, say)(image, prompt, w, h, frames, fps, steps, seed)


def _release_gpu():
    """Free pipeline memory after a run: the factory's closure is gone, so collect and empty the GPU caches.
    Only touches torch when it is already imported (a motion-only run never loads it)."""
    import gc
    gc.collect()
    torch = sys.modules.get("torch")
    for mod in ("cuda", "xpu", "mps") if torch is not None else ():
        try:
            m = getattr(torch, mod, None)
            if m is not None and m.is_available():
                m.empty_cache()
        except Exception:
            pass


def _free_image_engine():
    """Drop the image pipelines (if any are loaded) so a video model gets the VRAM."""
    create = sys.modules.get("kaiyou.create")
    eng = getattr(create, "_ENGINE", [None])[0] if create else None
    if eng is not None:
        try:
            eng.unload()
        except Exception:
            pass


def _frames_to_video(frames, out, fps, interp_to=None):
    """Save frames to PNGs in a temp dir and encode. Returns (ok, err)."""
    tmp = tempfile.mkdtemp(prefix="kaiyou_vid_")
    try:
        for i, fr in enumerate(frames):
            path = os.path.join(tmp, f"f{i:05d}.png")
            if hasattr(fr, "save"):
                fr.save(path)
            else:
                from PIL import Image
                Image.fromarray(fr).save(path)
        vf = f"minterpolate=fps={int(interp_to)}:mi_mode=mci:mc_mode=aobmc:vsbmc=1" if interp_to and interp_to > fps \
            else None
        return _encode(["-framerate", str(fps), "-i", os.path.join(tmp, "f%05d.png")], out,
                       int(interp_to or fps), vf)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ------------------------------------------------------------------ main entry
def _is_image(s):
    return bool(s) and s.lower().endswith(IMAGE_EXTS) and os.path.isfile(os.path.expanduser(s))


def generate_video(prompt_or_image, seconds=None, fps=None, size=None, seed=None, progress=None, pipeline_factory=None,
                   prompt="", motion=None, confirmed=False, prof=None, now=None, cached_fn=None, polite_fn=None,
                   sleep=time.sleep):
    """Make a short mp4. prompt_or_image: an image file path (image-to-video) or a text prompt.
    For an image, `prompt` may add a description of the motion. Returns {ok,text,path,sidecar,error,needs_confirm,
    confirm_cmd}. Weights are only downloaded after confirmed=True."""
    say = progress or (lambda s: None)
    src = (prompt_or_image or "").strip().strip('"')
    is_img = _is_image(src)
    text = (prompt if is_img else src).strip()
    if not src:
        return _result(False, "Give me an image path or a prompt, e.g. `/makevideo photo.png`.", error="empty")
    ok, why = check_prompt(text or "", has_image=is_img)
    if not ok:
        return _result(False, why, error="refused")
    if prof is None:
        try:
            from kaiyou import hwprofile
            prof = hwprofile.get_profile()
        except Exception:
            prof = {"i2v_model": "motion-still", "video_model": "motion-still"}
    seconds = max(0.5, min(float(seconds if seconds is not None else prof.get("video_seconds", 3)), MAX_SECONDS))
    fps = max(int(fps if fps is not None else prof.get("video_fps", 12)), 2)
    size = int(size if size is not None else prof.get("video_size", 512))
    size = max(128, min(size, int(prof.get("max_size", 1024))))
    seed = int(seed) if seed is not None else int(time.time()) % 2 ** 31
    engine = pick_path(prof, is_img)
    stem = output_stem(text or os.path.splitext(os.path.basename(src))[0], now)
    out = os.path.join(creations_dir(), stem + ".mp4")
    meta = {"kind": "video", "engine": engine, "prompt": text, "source_image": src if is_img else None,
            "seconds": seconds, "fps": fps, "size": size, "seed": seed, "profile": prof.get("name"),
            "created": time.strftime("%Y-%m-%d %H:%M:%S", now or time.localtime())}

    if engine == "motion-still" and not is_img:
        return _result(False, "Without an image or a video-capable GPU I can only animate a still. Give me an image "
                       "path, e.g. `/makevideo photo.png`, or make one first with /image.", error="needs image")
    if not _wait_polite(prof, say, polite_fn, sleep):
        return _result(False, "Stopped waiting: the PC stayed busy. Try again when the game / FL Studio is closed.",
                       error="busy")

    if engine == "motion-still":
        mv = motion if motion in MOTIONS else MOTIONS[seed % len(MOTIONS)]
        meta["motion"] = mv
        say(f"Animating the still ({mv.replace('_', ' ')})...\n")
        ok, err = ken_burns(src, out, seconds, fps, size, mv)
        if not ok:
            return _result(False, f"ffmpeg failed: {err}", error=err)
        meta["sidecar_version"] = 1
        sc = _write_sidecar(out, meta)
        return _result(True, f"Video ready ({seconds:g}s, {fps} fps): `{out}`", path=out, sidecar=sc)

    # model path
    cached = (cached_fn or is_cached)(engine) if pipeline_factory is None else True
    if not cached and not confirmed:
        return _result(False, f"Video model {HF_REPOS[engine]} (about {MODEL_GB.get(engine, 5):g} GB) is not "
                       "downloaded yet. Download it now? It is stored locally and used offline afterwards.",
                       needs_confirm=True, confirm_cmd=f"/makevideo confirm {src}", error="needs download")
    use_worker = pipeline_factory is None and _use_worker(prof)
    fac = pipeline_factory or (_worker_factory() if use_worker else _default_pipeline_factory)
    w = h = _even(size)
    n = int(round(seconds * min(fps, 24)))
    n = max(9, (n - 1) // 8 * 8 + 1)  # LTX/Wan want 8k+1 frames
    steps = int(prof.get("video_steps") or prof.get("ltx_steps") or 30)
    if engine == "ltx-video":
        steps = int(prof.get("ltx_steps") or steps or 30)
    gen_fps = min(fps, 24)
    frames = None
    try:
        if pipeline_factory is None and not use_worker:
            _free_image_engine()   # (the worker unloads its own image pipelines before it loads a video model)
        if not use_worker:
            say(f"Loading {engine}...\n")
        run_fn = fac(engine, prof, say)
        say("Generating frames...\n")
        frames, w, h, prof_used = _run_guarded(run_fn, fac, engine, prof, src if is_img else None, text, (w, h), n,
                                               gen_fps, steps, seed, say, use_worker)
        if not frames:
            raise RuntimeError("the model returned no frames")
        say("Encoding...\n")
        ok, err = _frames_to_video(frames, out, gen_fps, fps if fps > gen_fps else None)
        if not ok:
            raise RuntimeError(f"ffmpeg failed: {err}")
        if (w, h) != (_even(size), _even(size)):
            meta["generated_size"] = [w, h]
    except Exception as e:  # out of memory, missing torch/diffusers, driver trouble, a crashed or hung worker
        if is_img:
            say(f"{engine} failed ({e}); using the camera-motion fallback instead.\n")
            mv = motion if motion in MOTIONS else MOTIONS[seed % len(MOTIONS)]
            ok, err = ken_burns(src, out, seconds, fps, size, mv)
            if ok:
                meta.update(engine="motion-still", motion=mv, fallback_reason=str(e)[:200])
                sc = _write_sidecar(out, meta)
                return _result(True, f"Video ready via fallback ({e}): `{out}`", path=out, sidecar=sc)
        return _result(False, f"Video generation failed: {e}", error=str(e))
    finally:
        run_fn = None  # drop the pipelines, then give the VRAM back (otherwise it stays held until exit)
        if pipeline_factory is None and not use_worker:
            _release_gpu()
        if frames is not None and hasattr(frames, "cleanup"):
            frames.cleanup()
    meta["steps"] = steps
    sc = _write_sidecar(out, meta)
    return _result(True, f"Video ready ({seconds:g}s, {fps} fps, {engine}): `{out}`", path=out, sidecar=sc)


# ------------------------------------------------------------------ command entry
def _parse(args):
    opts, rest = {}, []
    for tok in args.split():
        m = re.fullmatch(r"(seconds|fps|size|motion|seed)=(\S+)", tok)
        if m:
            opts[m.group(1)] = m.group(2)
        else:
            rest.append(tok)
    return opts, " ".join(rest)


def run(name, args=""):
    if name != "makevideo":
        return {"text": f"Unknown command {name}", "needs_confirm": False, "confirm_cmd": None}
    args = (args or "").strip()
    if not args:
        return {"text": "Usage: " + COMMANDS["makevideo"]["usage"], "needs_confirm": False, "confirm_cmd": None}
    opts, rest = _parse(args)
    kw = {}
    try:
        for k, cast in (("seconds", float), ("fps", int), ("size", int), ("seed", int)):
            if k in opts:
                kw[k] = cast(opts[k])
    except ValueError:
        return {"text": "Usage: " + COMMANDS["makevideo"]["usage"], "needs_confirm": False, "confirm_cmd": None}
    if "motion" in opts:
        kw["motion"] = opts["motion"]
    confirmed = False
    if rest.lower().startswith("confirm "):
        confirmed, rest = True, rest[8:].strip()

    def gen():
        pieces = []
        if rest.lower().startswith("interpolate "):
            res = interpolate(rest[12:], kw.get("fps", 30), progress=pieces.append)
        else:
            res = generate_video(rest, progress=pieces.append, confirmed=confirmed, **kw)
        yield from pieces
        yield "\n" + res["text"]
        if res.get("needs_confirm"):
            yield f"\nReply `{res['confirm_cmd']}` to continue."
    from kaiyou import jobs
    title = rest[12:] if rest.lower().startswith("interpolate ") else rest
    return jobs.submit_run("video", title, "/makevideo " + args, gen, polite=False)  # generate_video waits politely
