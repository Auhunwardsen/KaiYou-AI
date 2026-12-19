from unittest.mock import Mock

import pytest

from kaiyou import powertools
from kaiyou.service import KaiYouService


@pytest.fixture
def service(tmp_path, monkeypatch):
    monkeypatch.setenv("KAIYOU_HOME", str(tmp_path))
    monkeypatch.setattr("kaiyou.service.setup_logging", lambda: None)
    svc = KaiYouService(start_workers=False)
    svc.llm = svc.brain.llm = Mock()
    web = Mock(side_effect=AssertionError("local research must stay offline"))
    monkeypatch.setattr(powertools, "_search", web)
    monkeypatch.setattr(powertools, "_read_page", web)
    try:
        yield svc
        assert not web.called
        assert not svc.llm.mock_calls
    finally:
        svc.shutdown()


def chat(service, prompt):
    events = list(service.chat(None, prompt))
    assert events[-1]["type"] == "done"
    return "".join(event["text"] for event in events if event["type"] == "token")


def test_local_research_cites_indexed_markdown_and_text_without_reopening_source(service, tmp_path):
    private = tmp_path / "private"
    service.store.replace_file_chunks(str(private / "Video.md"), 1, [
        "# Rendering\n\nChoose NVENC encoding for the GPU preset.",
        "NVENC is also available in the recording profile.",
    ])
    service.store.replace_file_chunks(str(private / "Quickstart.MARKDOWN"), 1, [
        "## NVENC troubleshooting\n\nInstall the supported driver.",
    ])
    service.store.replace_file_chunks(str(private / "Notes.txt"), 1, ["NVENC secret TXT text."])
    answer = chat(service, "/research LOCAL\tNVENC")
    assert "Video.md" in answer
    assert "section Rendering" in answer
    assert "passage 2" in answer
    assert "Quickstart.MARKDOWN" in answer
    assert "section NVENC troubleshooting" in answer
    assert "Choose NVENC encoding" in answer
    assert "Notes.txt" in answer
    assert "NVENC secret TXT text" in answer
    assert str(private) not in answer


def test_local_research_usage_and_no_match_stay_offline(service):
    assert "Usage: `/research local" in chat(service, "/research local")
    assert "No matching note passages" in chat(service, "/research local NVENC")
    assert "current profile" in powertools.run("research", "local NVENC")["text"]
