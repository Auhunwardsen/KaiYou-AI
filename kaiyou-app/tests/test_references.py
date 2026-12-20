"""References: look the technique up, keep the source, reuse it next time."""
import json

import pytest

from kaiyou import hexstore, references as R


@pytest.fixture()
def store(tmp_path):
    return hexstore.HexStore(str(tmp_path / "knowledge.hex"))


def fake_fetch(url):
    if "rest.php" in url:
        return json.dumps({"pages": [{"key": "Physically_based_rendering"}]})
    if "summary" in url:
        return json.dumps({"title": "Physically based rendering",
                           "extract": "Physically based rendering models light transport. "
                                      "It uses albedo, roughness and metallic maps.",
                           "content_urls": {"desktop": {"page": "https://en.wikipedia.org/wiki/PBR"}}})
    return None


def test_lookup_stores_the_reference_with_its_source(store):
    ref = R.lookup("PBR materials", store=store, fetch=fake_fetch, use_network=True)
    assert ref is not None and ref.title == "Physically based rendering"
    assert ref.url == "https://en.wikipedia.org/wiki/PBR"
    assert "ref:pbr-materials" in store.keys()


def test_the_second_lookup_is_answered_from_the_store(store):
    calls = []

    def counting(url):
        calls.append(url)
        return fake_fetch(url)

    R.lookup("PBR materials", store=store, fetch=counting, use_network=True)
    first = len(calls)
    again = R.lookup("PBR materials", store=store, fetch=counting, use_network=True)
    assert again is not None and len(calls) == first


def test_offline_returns_nothing_without_raising(store):
    assert R.lookup("nothing here xyzzy", store=store, fetch=lambda url: None, use_network=True) is None
    assert R.lookup("", store=store, fetch=fake_fetch) is None


def test_facts_are_sentences_a_plan_can_quote(store):
    R.lookup("PBR materials", store=store, fetch=fake_fetch, use_network=True)
    rows = R.facts("PBR materials", store=store)
    assert any("albedo" in row for row in rows)


def test_brief_names_the_topic_and_the_source(store):
    text = R.brief(["PBR materials"], store=store, fetch=fake_fetch)
    assert "PBR materials" in text and "Physically based rendering" in text


def test_only_https_sources_can_be_added(store):
    assert R.remember_source("https://polyhaven.com", store=store)[0] is True
    assert R.remember_source("http://polyhaven.com", store=store)[0] is False
    assert R.sources(store=store) == ["https://polyhaven.com"]


def test_describe_counts_what_the_library_holds(store):
    R.lookup("PBR materials", store=store, fetch=fake_fetch, use_network=True)
    assert "reference record" in R.describe(store=store)
