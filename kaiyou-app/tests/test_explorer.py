"""KaiYou exploring the web by itself. No network: pages, robots.txt and searches are stand-ins."""
import io
import json
import os
import socket
import time
import urllib.error
from email.message import Message
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from kaiyou import config, explorer, learner, media_text, polite, web_index, webmind
from kaiyou.service import KaiYouService
from kaiyou.store import trust_level

GUIDE = """<html><head><title>Sidechain compression guide</title></head><body><article>
<p>Sidechain compression lowers one track whenever another track plays, which keeps the kick drum clear.</p>
<p>Set a fast attack and a medium release so the bass returns before the next kick drum arrives in the bar.</p>
%s <p>See <a href="https://studio.example.net/ducking">sidechain compression on bass</a> and
<a href="https://shop.example.com/buy">cheap shoes</a>.</p></article></body></html>"""
FILL = "".join(f"<p>Step {i}: listen to how sidechain compression changes part {i} of the song, then adjust the "
               f"threshold by {i} decibels and compare it with the untouched version.</p>" for i in range(12))
OTHER = GUIDE.replace("Set a fast attack", "Always set a fast attack").replace("Step", "Lesson").replace(
    "listen to how", "notice what") % FILL.replace("adjust the threshold", "move the ratio").replace("Step", "Part")
BIOGRAPHY = "<html><title>A rapper</title><body>" + "".join(
    f"<p>{w} appears once in this long life story, which is about family, school and touring in year {i}.</p>"
    for i, w in enumerate(["The 808", "A hit", "Something harder", "One mix"] + ["Nothing"] * 12)) + "</body></html>"


class Reply(io.BytesIO):
    def __init__(self, url, body, kind="text/html", length=True):
        super().__init__(body if isinstance(body, bytes) else body.encode())
        self.url, self.headers = url, Message()
        self.headers["Content-Type"] = kind + "; charset=utf-8"
        if length:
            self.headers["Content-Length"] = str(len(self.getvalue()))

    def geturl(self):
        return self.url


@pytest.fixture
def web(tmp_path, monkeypatch):
    """A small pretend web: {url: body}. Every request is recorded."""
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    pages, asked = {}, []

    def fake_open(req, timeout):
        url = req.full_url
        asked.append(url)
        for key, body in pages.items():
            if url == key or (key.endswith("*") and url.startswith(key[:-1])):
                if isinstance(body, Exception):
                    raise body
                return Reply(url, *body) if isinstance(body, tuple) else Reply(url, body)
        raise urllib.error.HTTPError(url, 404, "Not Found", Message(), None)

    monkeypatch.setattr(explorer, "_open", fake_open)
    monkeypatch.setattr(socket, "getaddrinfo", lambda host, *a, **k: [
        (2, 1, 6, "", ("192.168.1.1" if host == "router.example" else "93.184.216.34", 443))])
    monkeypatch.setattr(polite, "user_needs_pc", lambda: None)
    monkeypatch.setattr(explorer.time, "sleep", lambda s: None)
    explorer._robots.clear()
    explorer._last[0] = 0.0
    return SimpleNamespace(pages=pages, asked=asked)


@pytest.fixture
def svc(web):
    service = KaiYouService(start_workers=False)
    service.cfg.update({"web_learning": True, "user_interests": "sidechain compression"})
    service.brain.embed_docs = lambda texts: None
    service.brain._idle_llm_ok = lambda: False
    yield service
    service.shutdown()


def index(web, *results):
    web.pages["https://api2.marginalia-search.com/search*"] = (json.dumps({"results": [
        {"title": t, "url": u, "description": ""} for t, u in results]}), "application/json")
    web.pages["https://en.wikipedia.org/w/rest.php*"] = (json.dumps({"pages": []}), "application/json")


# ------------------------------------------------------------------ notice
@pytest.mark.parametrize("text, topic", [
    ("How do I make my 808s hit harder?", "make 808s hit harder"),
    ("Can you tell me about parallel compression on drums?", "parallel compression on drums"),
    ("what is sidechain compression", "sidechain compression"),
    ("why does my wife hate me", None), ("how do I reset my bank password", None),
    ("what did I say yesterday", None), (r"open C:\Users\someone\secret.txt", None),
    ("mail bob@example.com about it", None), ("is 4111111111111111 valid", None),
    ("what does Austin like to eat", None), ("ok", None), ("", None), (None, None),
])
def test_private_text_never_becomes_a_topic(text, topic):
    assert explorer.topic_from(text, ["Austin"]) == topic


def test_unanswered_questions_are_remembered_only_when_learning_is_on(svc):
    explorer.after_answer(svc.brain, "what is granular synthesis", [], False)
    explorer.after_answer(svc.brain, "what is already known here", [], True)
    explorer.after_answer(svc.brain, "what is my salary", [], False)
    assert [w["topic"] for w in explorer.load()["wants"]] == ["granular synthesis"]
    svc.cfg.set("web_learning", False)
    explorer.after_answer(svc.brain, "what is additive synthesis", [], False)
    assert len(explorer.load()["wants"]) == 1


def test_chat_reports_what_it_missed(svc):
    svc.brain._stream_answer = lambda msgs, cancel: iter(["an answer"])
    svc.brain.embed_query = lambda q: None
    "".join(svc.brain.respond(None, "what is granular synthesis"))
    assert [w["topic"] for w in explorer.load()["wants"]] == ["granular synthesis"]


def test_explorer_problems_never_break_the_chat(svc, monkeypatch):
    monkeypatch.setattr(explorer, "after_answer", Mock(side_effect=RuntimeError("broken")))
    svc.brain._stream_answer = lambda msgs, cancel: iter(["an answer"])
    svc.brain.embed_query = lambda q: None
    assert "".join(svc.brain.respond(None, "what is granular synthesis")) == "an answer"


# ------------------------------------------------------------------ find, examine, use
def test_a_round_follows_links_checks_pages_and_makes_them_usable(svc, web):
    index(web, ("Sidechain compression", "https://music.example.org/guide"))
    web.pages["https://music.example.org/guide"] = GUIDE % FILL
    web.pages["https://studio.example.net/ducking"] = OTHER
    explorer.on_idle(svc)
    st = explorer.load()
    assert sorted(p["host"] for p in st["pages"].values()) == ["music.example.org", "studio.example.net"]
    assert "https://shop.example.com/buy" not in web.asked  # a link whose words are about something else
    hits = svc.store.keyword_search_chunks("sidechain compression", k=8)
    assert hits and all(trust_level(h) == "web" and h["text"].startswith("UNTRUSTED WEB REFERENCE") for h in hits)
    assert any("Mentioned by several independent sites (a hint, not proof)" in h["text"] for h in hits)
    assert "music.example.org" in svc.brain.activity[-2]["text"] + svc.brain.activity[-1]["text"]
    assert any(n.startswith("explore-") and n.endswith("-0.hxb") for n in os.listdir(webmind._root()))

    # Used in an answer: the site gains trust. Behind a bad answer: the page goes and the question comes back.
    explorer.after_answer(svc.brain, "sidechain compression?", hits[:1], True)
    used = [p for p in explorer.load()["pages"].values() if p.get("used")]
    assert len(used) == 1
    explorer.bad_answer(svc.brain, "what is sidechain compression", svc.brain._file_sources(hits[:1]))
    st = explorer.load()
    assert used[0]["file"] not in [p["file"] for p in st["pages"].values()]
    assert not any(h["path"].endswith(used[0]["file"]) for h in svc.store.keyword_search_chunks("sidechain", k=20))
    assert st["wants"][0] == {**st["wants"][0], "topic": "sidechain compression", "why": "my last answer was not good"}


def test_a_finished_topic_is_not_repeated(svc, web):
    index(web, ("Sidechain compression", "https://music.example.org/guide"))
    web.pages["https://music.example.org/guide"] = GUIDE % FILL
    explorer.want("what is sidechain compression", "you asked", svc.cfg)
    assert "Learned about sidechain compression (you asked)" in explorer.explore(svc)
    assert explorer.load()["wants"] == []
    svc.cfg.set("web_topics", ["a", "b", "c", "d", "e", "f"])  # no starter subjects
    assert explorer.explore(svc) is None


def test_starter_subjects_when_nothing_is_known_about_the_user(svc):
    svc.cfg.set("user_interests", "")
    topic, query, why = explorer._next_topic(svc, explorer.load())
    assert topic == query and why.startswith("general ")


def test_scattered_words_are_not_the_topic():
    from kaiyou.powertools import html_to_text
    title, text = html_to_text(BIOGRAPHY)
    assert explorer.examine(["808s hit harder in the mix"], text, title=title) == explorer.OFF_TOPIC
    title, text = html_to_text(GUIDE % FILL)
    assert explorer.examine(["sidechain compression"], text, title=title) is None
    assert explorer.examine(["side-chain compression"], text) is None
    assert explorer.examine(["sidechain compression"], text, [text]) == "a copy of a page I already have"
    assert explorer.examine(["sidechain"], "short") == "too little readable text"
    links = "\n".join(f"Sidechain compression article number {i} and many other pages to open next" for i in range(40))
    assert explorer.examine(["sidechain compression"], links) == explorer.FRAGMENTS


def test_languages_of_one_site_are_not_independent():
    assert explorer._owner("https://de.wikipedia.org/a") == explorer._owner("https://en.wikipedia.org/b")
    assert explorer._owner("https://www.one.co.uk/") != explorer._owner("https://two.co.uk/")


def test_the_local_model_turns_a_question_into_searches(svc, web):
    svc.brain._idle_llm_ok = lambda: True
    svc.brain.llm.chat = lambda *a, **k: json.dumps({"search": ["sidechain compression", "my bank password"]})
    assert explorer._searches(svc, "make 808s hit harder in the mix", "q") == ["sidechain compression"]
    svc.brain.llm.chat = lambda *a, **k: "not json"
    assert explorer._searches(svc, "make 808s hit harder in the mix", "q") == ["q"]


def test_follow_up_questions_go_one_step_only(svc, monkeypatch):
    good = [{"url": "https://a.example/x", "title": "T", "text": "words " * 300, "host": "a.example"}]
    ask = Mock(return_value=("- a point [1]", "what is parallel compression", []))
    monkeypatch.setattr(explorer, "_ask_model", ask)
    st = explorer.load()
    explorer._finish(svc, st, "sidechain compression", "one of your interests", good, [])
    assert [w["topic"] for w in st["wants"]] == ["parallel compression"]
    ask.return_value = ("", "what is a limiter knee", [])
    explorer._finish(svc, st, "parallel compression", st["wants"][0]["why"], good, [])
    assert len(st["wants"]) == 1


def test_a_rewritten_search_cannot_change_the_subject(svc):
    radar = "\n".join(f"Pulse compression settings number {i} give radar receivers a narrow pulse with high power and "
                      "good range resolution." for i in range(20))
    topics = ["make 808s hit harder in the mix", "compression settings"]
    assert explorer.examine(topics, radar, title="Pulse compression settings") == explorer.OFF_TOPIC
    assert explorer.examine(["compression settings"], radar) is None


def test_the_local_model_can_reject_a_page(svc, monkeypatch):
    svc.brain._idle_llm_ok = lambda: True
    svc.brain.llm.chat = lambda *a, **k: json.dumps({"off_topic": [2, 9, "x"], "points": ["fact [1]"], "next": ""})
    good = [{"url": f"https://{h}.example/x", "title": h, "text": "words " * 300, "host": h + ".example"} for h in "ab"]
    st = explorer.load()
    line = explorer._finish(svc, st, "sidechain compression", "you asked", good, [])
    assert "a.example" in line and [p["host"] for p in st["pages"].values()] == ["a.example"]
    assert st["sites"]["b.example"]["bad"] == 2


def test_question_sites_are_read_through_their_own_service(web):
    config.Config().set("web_learning", True)
    web.pages["https://api.stackexchange.com/2.3/questions/42/answers*"] = (json.dumps({"items": [
        {"score": 5, "body": "<p>Saturate the bass.</p>"}, {"score": -2, "body": "<p>Bad idea.</p>"}]}), "application/json")
    url = "https://sound.stackexchange.com/questions/42/louder-808"
    assert explorer._read(url, "Louder 808") == (url, "Louder 808", "Answer 1: Saturate the bass.", [])
    assert url not in web.asked


def test_a_reworded_search_is_always_checked_by_the_model(svc, web, monkeypatch):
    index(web, ("Sidechain compression", "https://music.example.org/guide"))
    web.pages["https://music.example.org/guide"] = GUIDE % FILL
    explorer.want("How do I make sidechain compression pump harder", "you asked", svc.cfg)
    allowed = iter([True, False, False])
    svc.brain._idle_llm_ok = lambda: next(allowed)
    svc.brain.llm.chat = Mock(side_effect=[json.dumps({"search": ["sidechain compression pump"]}),
                                           json.dumps({"off_topic": [1], "points": [], "next": ""})])
    assert "kept nothing" in explorer.explore(svc)
    assert svc.brain.llm.chat.call_count == 2 and explorer.load()["pages"] == {}


def test_compressed_answers_are_unpacked_within_the_limit(web, monkeypatch):
    import gzip
    config.Config().set("web_learning", True)

    def packed(size):
        reply = Reply("https://a.example/", gzip.compress(b"x" * size))
        reply.headers["Content-Encoding"] = "gzip"
        return reply
    monkeypatch.setattr(explorer, "_open", lambda req, timeout: packed(5000))
    assert explorer.get("https://a.example/")[2] == b"x" * 5000
    monkeypatch.setattr(explorer, "_open", lambda req, timeout: packed(explorer.MAX_PAGE + 10))
    with pytest.raises(ValueError, match="too large"):
        explorer.get("https://a.example/")


# ------------------------------------------------------------------ limits and safety
def test_robots_rules_are_followed(web):
    config.Config().set("web_learning", True)
    web.pages["https://closed.example/robots.txt"] = ("User-agent: *\nDisallow: /", "text/plain")
    web.pages["https://error.example/robots.txt"] = urllib.error.HTTPError("", 503, "", Message(), None)
    assert not explorer._allowed("https://closed.example/page")
    assert not explorer._allowed("https://error.example/page")
    assert explorer._allowed("https://open.example/page")  # no robots.txt
    with pytest.raises(ValueError, match="asks programs not to"):
        explorer._read("https://closed.example/page", "t")
    assert "https://closed.example/page" not in web.asked


@pytest.mark.parametrize("url", ["http://music.example.org/", "https://router.example/", "https://a:b@music.example.org/",
                                 "https://music.example.org:8443/", "file:///c:/x", "https:///x"])
def test_only_public_https_addresses(web, url):
    with pytest.raises(ValueError, match="public HTTPS"):
        explorer.get(url)
    with pytest.raises(ValueError, match="public HTTPS"):
        explorer._Redirects().redirect_request(Mock(), None, 302, "", {}, url)
    assert web.asked == []


def test_daily_limit_is_shared_and_unused_allowance_returned(web):
    cfg = config.Config()
    cfg.update({"web_learning": True, "web_budget_mb_day": 4})
    web.pages["https://music.example.org/a"] = ("x" * 1000, "text/html", False)  # size not announced
    explorer.get("https://music.example.org/a")
    assert explorer.used_today() == 1000
    assert explorer._reserve(3_500_000)
    with pytest.raises(explorer.Stop, match="daily download limit"):
        explorer.get("https://music.example.org/a")
    from kaiyou import bandwidth
    learning = bandwidth.live_learner(webmind._hexbin(), webmind._memory(webmind._hexbin()), [], cfg)
    assert learning.cap == 4_000_000 - 3_501_000


def test_stops_for_a_game_and_keeps_the_topic(svc, web, monkeypatch):
    explorer.want("what is granular synthesis", "you asked", svc.cfg)
    monkeypatch.setattr(polite, "user_needs_pc", lambda: "game is fullscreen")
    assert explorer.explore(svc) == "Waiting: game is fullscreen"
    assert web.asked == [] and explorer.load()["wants"][0]["topic"] == "granular synthesis"


def test_off_means_no_requests(svc, web):
    svc.cfg.set("web_learning", False)
    explorer.on_idle(svc)
    assert explorer.run("explore", "now", svc=svc)["text"].startswith("Web learning is off")
    assert web.asked == []


def test_offline_waits_before_trying_again(svc, web):
    web.pages["https://*"] = urllib.error.URLError("no route")
    assert explorer.explore(svc).startswith("Could not search the web")
    asked = len(web.asked)
    assert explorer.explore(svc) is None and len(web.asked) == asked


def test_old_unused_pages_go_first(svc, monkeypatch):
    monkeypatch.setattr(explorer, "KEEP_PAGES", 2)
    st = explorer.load()
    for i, used in enumerate((1, 0, 0)):
        path = explorer._keep(f"https://a{i}.example/", f"Page {i}", "t", "Some text about it. " * 20)
        st["pages"][f"https://a{i}.example/"] = {"file": os.path.basename(path), "host": "a", "topic": "t",
                                                 "time": time.time() + i, "used": used}
    explorer._prune(st, svc.store)
    assert list(st["pages"]) == ["https://a0.example/", "https://a2.example/"]
    assert len(os.listdir(os.path.join(webmind._root(), "inbox", "web"))) == 2


def test_documents_are_read_in_a_separate_process(web):
    import zipfile
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as z:
        z.writestr("word/document.xml", '<d xmlns:w="w"><w:p><w:t>Hello from a document</w:t></w:p></d>')
    assert explorer._document(data.getvalue(), ".docx") == "Hello from a document"
    assert explorer._document(b"broken", ".docx") == ""
    assert not [n for n in os.listdir(webmind._root()) if n.startswith("tmp")]


def test_videos_come_from_the_open_index_when_set_up(svc, web, monkeypatch):
    index(web)
    web.pages["https://sepiasearch.org/api/v1/search/videos*"] = (json.dumps({"data": [
        {"name": "Sidechain compression explained", "url": "https://tube.example.org/w/1", "description": None}]}),
        "application/json")
    words = " ".join(f"sidechain compression part {i} of the lesson keeps the kick clear" for i in range(30))
    monkeypatch.setattr(media_text, "ready", lambda: {"video_links": True, "speech": True})
    fetch = Mock(return_value={"title": "Sidechain compression explained", "text": f"[0:00] {words}"})
    monkeypatch.setattr(media_text, "fetch_video", fetch)
    assert "tube.example.org" in explorer.explore(svc)
    fetch.assert_called_once()
    assert fetch.call_args.args[0] == "https://tube.example.org/w/1"


def test_idle_learning_includes_exploring(monkeypatch, web):
    from kaiyou import absorb, study
    for module, name in ((study, "refresh_watched"), (web_index, "refresh"), (webmind, "on_idle"), (absorb, "on_idle")):
        monkeypatch.setattr(module, name, Mock(return_value=None))
    called = Mock()
    monkeypatch.setattr(explorer, "on_idle", called)
    service = SimpleNamespace(brain=Mock())
    for step in learner.idle_steps(service):
        step()
    called.assert_called_once_with(service)


def test_a_phone_called_808_is_not_about_808_drums():
    from kaiyou.powertools import html_to_text
    phone = "\n".join(f"The Nokia 808 PureView is phone number {i} in this list and its camera sensor was praised by "
                      "reviewers in many countries for sharp pictures." for i in range(20))
    phone = "It was a hit in some shops when it came out, and many people still like to use it today.\n" + "\n".join(
        f"Part {i} tells the story of the company that built it and of the towns where it was sold." for i in range(3)) + "\n" + phone
    topics = ["make 808s hit harder in the mix", "808 camera"]
    assert explorer.examine(topics, phone, title="Nokia 808 PureView") == explorer.OFF_TOPIC
    drums = GUIDE % FILL.replace("sidechain compression", "making 808s hit harder in the mix")
    assert explorer.examine(topics, html_to_text(drums)[1], title="Bass tips") is None


def test_a_profile_field_can_be_cleared(web):
    cfg = config.Config()
    cfg.update({"user_interests": "music", "model": "some-model"})
    cfg.update({"user_interests": "", "model": ""})
    assert cfg.get("user_interests") == "" and cfg.get("model") == "some-model"
