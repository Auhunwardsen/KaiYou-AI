"""First-run setup, as a short chat conversation (`/setup`).

KaiYou offers this once, when there is no profile yet. Every question can be skipped, nothing is required, and
nothing is downloaded until the user answers "yes" to a plain description of what would be downloaded.

Steps: name (optional) -> interests (optional) -> tone (optional) -> model (hardware check, then a yes/no).
The answers are saved in the settings (user_name, user_interests, tone) and can be changed later with
`/setup name ...`, `/setup interests ...`, `/setup tone ...` or from the settings API.
"""
import re

from . import model_setup

COMMANDS = {"setup": {"usage": "/setup [skip | show | name <x> | interests <x> | tone <x>]",
                      "desc": "First-run setup: your name and interests, and a model that fits this PC",
                      "group": "AI Model"}}

YES = ("y", "yes", "yes please", "ok", "okay", "sure", "go", "do it", "download")
NO = ("n", "no", "nope", "not now", "later")
SKIP = ("skip", "pass", "none", "-", "no thanks", "nothing")
STOP = ("cancel", "stop", "exit", "quit", "/setup skip", "skip setup", "skip all")
TONES = {"1": "short and direct", "2": "friendly and detailed", "3": "formal and precise"}


def run(name, args):
    """Only reached when a command runs outside the chat window (for example from another app)."""
    return "Open the KaiYou window and type /setup to set up your profile and model."


def _clean_name(text):
    text = re.sub(r"^(?:hi|hello|hey)[,!. ]+", "", text.strip(), flags=re.I)
    m = re.match(r"(?:my name is|i am|i'm|im|call me|it's|its)\s+(.+)", text, re.I)
    text = (m.group(1) if m else text).strip(" .!\"'")
    return text[:40]


def _gen(items):
    """A real generator (callers close() it when a chat ends)."""
    yield from items


class Setup:
    def __init__(self, cfg, llm, detect=None):
        self.cfg, self.llm = cfg, llm
        self._detect = detect          # tests pass a function returning a hardware dict
        self.state = None              # None | name | interests | tone | model
        self.offered = False           # asked once this session (so we don't nag)
        self.rec = None

    # -- when to start --------------------------------------------------
    def needs(self):
        """True while the profile has never been set up or skipped."""
        return not self.cfg.get("setup_done")

    def should_offer(self):
        return self.needs() and not self.offered

    def wants(self, msg):
        """True when `msg` belongs to the setup flow (so the service should route it here)."""
        low = msg.strip().lower()
        if low == "/setup" or low.startswith("/setup "):
            return True
        return self.state is not None and not low.startswith("/")

    # -- steps ----------------------------------------------------------
    def _hardware(self):
        hw = {}
        try:
            if self._detect:
                hw = self._detect()
            else:
                from . import hwprofile
                hw = hwprofile.detect()
        except Exception:
            hw = {}
        self.rec = model_setup.recommend(hw)
        ram = (hw or {}).get("ram_gb") if isinstance(hw, dict) else 0
        return (f"This PC: {self.rec['gpu']}" + (f", {self.rec['vram_gb']:g} GB video memory" if self.rec["vram_gb"] else "")
                + (f", {ram:g} GB RAM" if ram else "") + ".")

    def _finish(self, note=""):
        self.state = None
        self.cfg.update({"setup_done": True})
        return note

    def handle(self, msg, cancel=None):
        """Return a generator of text for this message, or None when the message is not for setup
        (a normal question typed mid-setup ends the setup politely and is answered as usual)."""
        text = msg.strip()
        low = text.lower()
        self.offered = True
        if low.startswith("/setup"):
            arg = text[6:].strip()
            return _gen(self._command(arg))
        if low in STOP:
            return _gen([self._finish("Setup closed. Type /setup whenever you want to do it.")])
        if self.state in ("name", "interests", "tone") and (len(text) > 120 or text.endswith("?")):
            self.state = None  # they asked a real question: stop interviewing and answer it
            return None
        return self._step(text, low, cancel)

    def _command(self, arg):
        low = arg.lower()
        if low in ("skip", "off"):
            return [self._finish("Setup skipped. KaiYou works without it. Type /setup any time to do it later.")]
        if low in ("show", "profile"):
            c = self.cfg
            return [("**Your profile**\n\n"
                     f"- Name: {c.get('user_name') or '(not set)'}\n"
                     f"- Interests: {c.get('user_interests') or '(not set)'}\n"
                     f"- Tone: {c.get('tone') or '(not set)'}\n\n"
                     "Change with `/setup name <x>`, `/setup interests <x>`, `/setup tone <x>`.")]
        for key, cfgkey in (("name", "user_name"), ("interests", "user_interests"), ("tone", "tone")):
            if low.startswith(key + " ") or low == key:
                value = arg[len(key):].strip()
                if key == "name":
                    value = _clean_name(value)
                self.cfg.update({cfgkey: value})
                return [f"Saved. {key.capitalize()}: {value or '(cleared)'}."]
        # start (or restart) the interview
        hw_line = self._hardware()
        self.state = "name"
        return [("**Welcome to KaiYou.** I am a private assistant that runs on your own PC with a local model "
                 "(Ollama). Nothing leaves your computer, and every question below can be skipped.\n\n"
                 f"{hw_line}\n\n"
                 "First, what should I call you? (Type a name, or `skip`.)")]

    def _step(self, text, low, cancel):
        skipped = low in SKIP
        if self.state == "name":
            if not skipped:
                self.cfg.update({"user_name": _clean_name(text)})
            self.state = "interests"
            who = f"Nice to meet you, {self.cfg.get('user_name')}. " if self.cfg.get("user_name") and not skipped else ""
            return _gen([who + "What are you into? A few words are enough (for example: photography, "
                         "Python, cooking, music, school). Or type `skip`."])
        if self.state == "interests":
            if not skipped:
                self.cfg.update({"user_interests": text[:200]})
            self.state = "tone"
            return _gen(["How should I talk to you?\n\n1. Short and direct\n2. Friendly and detailed\n"
                         "3. Formal and precise\n\nType 1, 2 or 3, your own words, or `skip`."])
        if self.state == "tone":
            if not skipped:
                self.cfg.update({"tone": TONES.get(low, text[:80])})
            self.state = "model"
            return _gen([self._model_offer()])
        if self.state == "model":
            if low in YES:
                return self._download(cancel)
            if low in NO or skipped:
                return _gen([self._finish("No download. You can do it later with `/model setup`. "
                                          "You are all set. What would you like to do?")])
            return _gen(["Please answer `yes` to download, or `no` to skip this step."])
        self.state = None
        return None

    def _model_offer(self):
        rec = self.rec or model_setup.recommend({})
        up = False
        try:
            up = self.llm.is_up(max_age=0)
        except Exception:
            pass
        if not up and not model_setup.ollama_installed():
            self._finish()
            return ("Last step: KaiYou needs Ollama to run a local model, and it is not installed. " +
                    model_setup.INSTALL_HELP + "\n\nYou are all set otherwise. What would you like to do?")
        text = (f"Last step: a model that fits this PC ({rec['why']}).\n\n"
                f"{model_setup.download_text(rec, self.llm if up else None)}\n\n"
                "Ollama downloads these once and keeps them on your disk. Nothing is downloaded unless you say yes.")
        if not up:
            text += "\n\nOllama is installed but not running, so start it first (Start menu, the Ollama app, or `ollama serve`)."
        return text + "\n\nDownload now? (`yes` / `no`)"

    def _download(self, cancel):
        rec = self.rec or model_setup.recommend({})

        def gen():
            yield from model_setup.install(self.llm, self.cfg, rec, cancel)
            yield self._finish("\n\nYou are all set. What would you like to do?")
        return gen()
