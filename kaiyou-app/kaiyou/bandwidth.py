"""Live rate policy for HexBin. The vendored engine keeps its URL checks and daily reservations."""
from collections import deque
import os
import ssl
import threading
import time
from urllib.error import URLError
from kaiyou import config, polite

GAME_CAP = 3.0
_recent = deque(maxlen=8192)
_lock = threading.Lock()


def gaming():
    # A Direct3D fullscreen notification is a strong signal. For borderless games use
    # the foreground process only, so a minimized game does not hold the cap down.
    if polite._notification_state() == 3:
        return True
    if os.name != "nt":
        return False
    try:
        import ctypes
        import psutil
        user = ctypes.windll.user32
        user.GetForegroundWindow.restype = ctypes.c_void_p
        pid = ctypes.c_ulong()
        user.GetWindowThreadProcessId(ctypes.c_void_p(user.GetForegroundWindow()), ctypes.byref(pid))
        return psutil.Process(pid.value).name().lower() in {
            "cs2.exe", "valorant-win64-shipping.exe", "fortniteclient-win64-shipping.exe",
            "rocketleague.exe", "gta5.exe", "r5apex.exe", "overwatch.exe", "league of legends.exe",
            "cod.exe", "dota2.exe", "minecraft.windows.exe", "robloxplayerbeta.exe"}
    except Exception:
        return False


def policy(cfg, playing=None):
    playing = gaming() if playing is None else playing
    target = max(.1, min(10., float(cfg.get("web_share_percent") or 1)))
    effective = min(target, GAME_CAP) if playing else target
    link = max(1., float(cfg.get("link_mbps") or 100))
    return dict(share=target, effective=effective, gaming=playing, link=link, mbps=link*effective/100)


def measured():
    with _lock:
        cutoff = time.monotonic() - 4
        while _recent and _recent[0][0] < cutoff:
            _recent.popleft()
        return sum(n for _, n in _recent)*8/4_000_000


class Paused(Exception):
    pass


def _web_transport(hexbin, default):
    """Use the bundled public CA roots for Wikipedia on Windows.

    Keep the engine's transport for custom sources, including local trust roots.
    """
    if os.name != "nt":
        return default
    from urllib import request, parse
    try:
        import certifi
        context = ssl.create_default_context(cafile=certifi.where())
    except (ImportError, OSError):
        return default
    wiki = request.build_opener(request.ProxyHandler({}), hexbin.NoRedirect(),
                                request.HTTPSHandler(context=context))

    class Transport:
        def open(self, req, **kwargs):
            parts = parse.urlsplit(req.full_url)
            target = wiki if parts.scheme == "https" and parts.hostname == "en.wikipedia.org" else default
            return target.open(req, **kwargs)

    return Transport()


def live_learner(hexbin, mem, urls, cfg, opener=None):
    class LiveLearner(hexbin.Learner):
        # HexBin consults rate before each body read. Keep checking during an open request.
        def __init__(self, *args, **kwargs):
            self._enabled = cfg.get("web_learning")
            self._next = float("inf")
            self._audio_check = 0
            super().__init__(*args, **kwargs)
            self._next = 0

        @property
        def rate(self):
            now = time.monotonic()
            if now >= self._next:
                self._next = now + .25
                current = config.Config()
                if self._enabled and not current.get("web_learning"):
                    raise Paused("Web learning paused")
                if opener is None and now >= self._audio_check:
                    self._audio_check = now + 4
                    if polite.on_battery() or polite.running_audio_app():
                        raise Paused("Paused for audio work or battery")
                self._enabled = current.get("web_learning")
                self._rate = policy(current)["mbps"] * 125000
            return self._rate

        @rate.setter
        def rate(self, value):
            self._rate = value

    class Response:
        def __init__(self, response):
            self.response = response
            self.headers = response.headers

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.response.close()

        def read(self, count):
            block = self.response.read(count)
            if block:
                with _lock:
                    _recent.append((time.monotonic(), len(block)))
            return block

    class Meter:
        def open(self, request, **kwargs):
            reservation_day = mem.settings.get("day")
            try:
                response = transport.open(request, **kwargs)
            except (URLError, ssl.SSLCertVerificationError) as error:
                reason = error.reason if isinstance(error, URLError) else error
                if isinstance(reason, ssl.SSLCertVerificationError):
                    # Certificate verification fails before the HTTPS request is sent.
                    settings = mem.settings
                    reserved = hexbin.MAX + 1
                    if settings.get("day") == reservation_day and settings.get("used", 0) >= reserved:
                        try:
                            mem.commit(mem.docs, mem.refs, dict(settings, used=settings["used"] - reserved))
                        except OSError:
                            # Keep the original network error for the caller's retry policy.
                            pass
                raise
            return Response(response)

    from kaiyou import explorer
    caps = policy(cfg)
    learner = LiveLearner(mem, urls, mbps=caps["link"]*caps["effective"],
                     daily_bytes=max(1, int(cfg.get("web_budget_mb_day") or 60)*1_000_000 - explorer.used_today()))
    transport = opener if opener is not None else _web_transport(hexbin, learner.opener)
    learner.opener = Meter()
    return learner
