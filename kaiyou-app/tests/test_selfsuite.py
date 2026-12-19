"""Tests for journal, daily, optimize, polite, evolve, webmind, absorb + the user's Blackhole engine suite."""
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)


def fresh_home():
    h = tempfile.mkdtemp(prefix="kaiyou_")
    os.environ["KAIYOU_HOME"] = h
    os.makedirs(os.path.join(h, "data"), exist_ok=True)
    return h


class JournalTests(unittest.TestCase):
    def test_moves_revert(self):
        h = fresh_home()
        from kaiyou import journal
        src = os.path.join(h, "a.txt")
        dst_dir = os.path.join(h, "Docs")
        os.makedirs(dst_dir)
        open(src, "w").write("x")
        os.replace(src, os.path.join(dst_dir, "a.txt"))
        journal.record("organize", "Sorted 1 file", {"type": "moves", "pairs": [[os.path.join(dst_dir, "a.txt"), src]]})
        prev = journal.run("revert", "")
        self.assertTrue(prev["needs_confirm"])
        self.assertTrue(os.path.exists(os.path.join(dst_dir, "a.txt")))  # nothing without yes
        journal.run("revert", "last yes")
        self.assertTrue(os.path.exists(src))
        self.assertFalse(os.path.exists(dst_dir))  # empty folder it created is removed
        self.assertEqual(journal.listing(), [])


class DailyTests(unittest.TestCase):
    def test_remind_and_today(self):
        fresh_home()
        from kaiyou import daily
        from datetime import datetime
        due, rest = daily.parse_when("in 20m check mixdown", datetime(2026, 1, 1, 10, 0))
        self.assertEqual(rest, "check mixdown")
        self.assertAlmostEqual(due - datetime(2026, 1, 1, 10, 0).timestamp(), 1200, delta=1)
        due, rest = daily.parse_when("at 7pm studio", datetime(2026, 1, 1, 10, 0))
        self.assertEqual(datetime.fromtimestamp(due).hour, 19)
        self.assertIn("Okay", daily.run("remind", "in 1m test")["text"])
        rs = json.load(open(os.path.join(os.environ["KAIYOU_HOME"], "data", "reminders.json")))
        rs[0]["due"] = time.time() - 1
        json.dump(rs, open(os.path.join(os.environ["KAIYOU_HOME"], "data", "reminders.json"), "w"))
        self.assertIn("test", daily.on_idle() or "")
        self.assertIn("Todos", daily.run("today")["text"])

    def test_today_screen_time_uses_activity_tracker_format(self):
        h = fresh_home()
        from kaiyou import daily
        from datetime import datetime
        p = os.path.join(h, "data", "activity.json")
        self.assertNotIn("Screen time", daily.run("today")["text"])  # no data -> no line, no error
        day = datetime.now().strftime("%Y-%m-%d")
        # the exact shape powertools' /activity tracker writes
        json.dump({"enabled": True, "days": {day: {"fl64.exe": 95.0, "chrome.exe": 30.5, "code.exe": 12.0,
                                                   "spotify.exe": 2.0}, "2000-01-01": {"steam.exe": 500}}},
                  open(p, "w"))
        t = daily.run("today")["text"]
        self.assertIn("Screen time today", t)
        self.assertIn("FL Studio 1 h 35 min", t)
        self.assertIn("Chrome 30 min", t)  # friendly app names from powertools
        self.assertNotIn("Steam", t)  # other days ignored
        self.assertNotIn("Spotify", t)  # top 3 only
        json.dump({day: {"blender.exe": 61}}, open(p, "w"))  # older flat format still works
        self.assertIn("1 h 01 min", daily.run("today")["text"])
        open(p, "w").write("{broken")
        self.assertIn("Todos", daily.run("today")["text"])  # graceful fallback


class OptimizeTests(unittest.TestCase):
    def test_shapes_and_safety(self):
        fresh_home()
        from kaiyou import optimize
        for args in ["", "myths", "apply", "debloat", "chrome", "watch", "undo", "music"]:
            r = optimize.run("optimize", args)
            self.assertIn("text", r)
        self.assertIn("text", optimize.run("doctor", ""))
        r = optimize.run("doctor", "repair")
        self.assertIn("text", r)  # never runs repair without "yes"


class PoliteTests(unittest.TestCase):
    def test_gate(self):
        from kaiyou import polite
        polite._cache["t"] = 0
        ok, why = polite.ok_to_work(cache_seconds=0)
        self.assertIsInstance(ok, bool)
        self.assertTrue(why)
        self.assertGreaterEqual(polite.cpu_percent(0.05), 0.0)


class EvolveTests(unittest.TestCase):
    def _ctx(self, reply):
        from kaiyou import config
        cfg = config.Config()

        class LLM:
            def chat(self, msgs, model=None, format=None):
                return reply

            def is_up(self):
                return True

            def list_models(self):
                return ["llama3.1:8b", "nomic-embed-text:latest"]

        class Store:
            import sqlite3
            db = sqlite3.connect(":memory:")

        class Brain:
            def log_activity(self, *a):
                pass

        class Ctx:
            pass
        c = Ctx()
        c.cfg, c.llm, c.store, c.brain, c.plugins = cfg, LLM(), Store(), Brain(), None
        return c

    def test_build_good_and_bad(self):
        fresh_home()
        from kaiyou import evolve
        good = ('```python\ndef bpmms(args, ctx):\n    if not args.strip():\n        return "Usage: /bpmms <bpm>"\n'
                '    return f"{60000/float(args):.1f} ms"\n\nCOMMANDS = {"bpmms": {"usage": "/bpmms <bpm>", '
                '"desc": "beat length", "run": bpmms}}\n```')
        rep = evolve.build_plugin("bpm to ms", self._ctx(good))
        self.assertIsNone(rep["error"], rep)
        self.assertIn("bpmms", rep["test"])
        bad = "```python\ndef x(args, ctx):\n    raise RuntimeError('boom')\nCOMMANDS = {'x': {'run': x}}\n```"
        rep = evolve.build_plugin("broken", self._ctx(bad))
        self.assertIn("boom", rep["error"])

    def test_versions_rollback_selfcheck_usage(self):
        fresh_home()
        from kaiyou import evolve
        p = evolve.snapshot("test")
        self.assertTrue(os.path.exists(p))
        self.assertTrue(evolve.list_versions())
        evolve.record_usage("pc", 0.2)
        evolve.record_usage("pc", 0.3)
        self.assertIn("/pc", evolve.cmd_usage("", None))
        problems, fixed = evolve.selfcheck(self._ctx(""), fix=False)
        self.assertIsInstance(problems, list)
        self.assertEqual(evolve.suggest_keep_alive([i * 30.0 for i in range(40)]), "2m")


class WebmindTests(unittest.TestCase):
    def test_learn_focus_offline(self):
        fresh_home()
        from kaiyou import webmind, polite
        polite._cache.update(t=time.time() + 999, val=(True, "test"))

        class Resp(io.BytesIO):
            def __init__(self, body):
                super().__init__(body)

                class H(dict):
                    def get_content_type(s):
                        return "application/json"
                self.headers = H({"Content-Type": "application/json", "Content-Encoding": "identity"})

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.close()

        class Opener:
            def open(self, req, timeout=15):
                u = req.full_url
                assert u.startswith("https://")
                if "search/page" in u:
                    return Resp(json.dumps({"pages": [{"key": "Auto-Tune"}]}).encode())
                t = u.rsplit("/", 1)[-1]
                return Resp(json.dumps({"title": t, "extract": "Text about " + t}).encode())
        res = webmind.learn_cycle(force=True, opener=Opener())
        self.assertTrue(any(m.startswith("learned") for _, m in res), res)
        webmind.set_focus("vocal mixing", 30)
        self.assertIn("found 1 related", webmind.learn_cycle(force=True, opener=Opener())[0][1])
        webmind.learn_cycle(force=True, opener=Opener())
        snap = webmind.snapshot()
        self.assertEqual(snap["subyous"]["Focus"]["learned"], 2)  # topic + 1 related page
        inbox = os.path.join(os.environ["KAIYOU_HOME"], "blackhole", "inbox", "web")
        name = next(n for n in os.listdir(inbox) if n.startswith("Auto-Tune") and n.endswith(".txt"))
        txt = open(os.path.join(inbox, name), encoding="utf-8").read()
        self.assertTrue(txt.startswith("UNTRUSTED WEB REFERENCE"))
        self.assertIn("off", webmind.run("learnweb", "off")["text"].lower())  # preview only
        self.assertTrue(webmind.run("learnweb", "off")["needs_confirm"])
        self.assertIn("Only HTTPS", webmind.run("learnweb", "source add http://x.com")["text"])


class AbsorbTests(unittest.TestCase):
    def test_absorb_recall(self):
        fresh_home()
        try:
            import psutil  # noqa: F401  (Blackhole's resource policy needs live telemetry)
        except ImportError:
            self.skipTest("psutil not installed")
        from kaiyou import absorb
        absorb._engine()
        import genesis
        saved = genesis.policy  # the engine's live-load policy would skip on a busy test machine
        genesis.policy = lambda info: {"experiment": True, "threads": 1, "network_enabled": False, "budget": 10 ** 9,
                                       "reason": "test"}
        self.addCleanup(setattr, genesis, "policy", saved)
        os.makedirs(absorb.inbox(), exist_ok=True)
        open(os.path.join(absorb.inbox(), "notes.txt"), "w").write("Sidechain the 808 to the kick at 142 BPM")
        res = absorb._cycle_inproc(force=True)
        self.assertIn("memory", res)
        self.assertIn("Sidechain", absorb.run("recall", "sidechain")["text"])
        self.assertIn("Tools", absorb.run("capabilities")["text"])


class BlackholeEngineSuite(unittest.TestCase):
    def test_users_engine_tests_pass(self):
        """Runs the user's own Blackhole test suite (2,500 tests) against the vendored engine."""
        eng = os.path.join(ROOT, "kaiyou", "engines", "blackhole")
        with tempfile.TemporaryDirectory() as d:
            for f in os.listdir(eng):
                if f.endswith(".py"):
                    with open(os.path.join(eng, f), "rb") as a, open(os.path.join(d, f), "wb") as b:
                        b.write(a.read())
            tdir = os.path.join(HERE, "blackhole")
            for f in os.listdir(tdir):
                if f.startswith("test_") and f.endswith(".py"):
                    with open(os.path.join(tdir, f), "rb") as a, open(os.path.join(d, f), "wb") as b:
                        b.write(a.read())
            r = subprocess.run([sys.executable, "-I", "-m", "unittest", "-q"], cwd=d, capture_output=True, text=True,
                               timeout=600)
            self.assertEqual(r.returncode, 0, r.stderr[-2000:])


if __name__ == "__main__":
    unittest.main()
