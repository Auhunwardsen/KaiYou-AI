import json

import pytest

from kaiyou import shared_contracts as contracts


def application(app_id, versions):
    return {"schema_version": 1, "id": app_id, "api_versions": versions, "capabilities": ["midi"]}


def documents():
    asset = {
        "id": "melody",
        "kind": "midi",
        "path": "audio/Melody.mid",
        "provenance": {"application": "fl-companion", "operation": "export"},
    }
    project = {"schema_version": 1, "id": "demo", "title": "Demo", "assets": [asset]}
    event = {
        "schema_version": 1,
        "id": "notice-1",
        "type": "asset.registered",
        "source": "fl-companion",
        "project_id": "demo",
        "asset_id": "melody",
    }
    return project, event


def test_independent_app_descriptors_exchange_a_json_asset():
    producer = application("fl-companion", [1])
    consumer = application("kaiyou", [2, 1])
    assert contracts.negotiate_api(producer, consumer) == 1

    project, event = documents()
    payload = json.dumps([project, event]).encode("utf-8")
    imported_project, imported_event = json.loads(payload)
    asset = contracts.resolve_asset_event(imported_project, imported_event)
    assert asset == project["assets"][0]
    asset["provenance"]["operation"] = "edit"
    assert imported_project["assets"][0]["provenance"]["operation"] == "export"


def test_version_negotiation_reports_incompatibility():
    producer = application("fl-companion", [1, 3])
    assert contracts.negotiate_api(producer, application("kaiyou", [3, 1])) == 3
    with pytest.raises(contracts.ContractError) as error:
        contracts.negotiate_api(producer, application("kaiyou", [2]))
    assert error.value.field == "api_versions"


@pytest.mark.parametrize("versions", [[], [True], [1, 1], [0], "1"])
def test_application_rejects_invalid_api_versions(versions):
    with pytest.raises(contracts.ContractError, match="application.api_versions"):
        contracts.validate_application(application("kaiyou", versions))


@pytest.mark.parametrize("version", [True, 0, 2, "1"])
def test_document_schema_is_separate_from_api_version(version):
    project, event = documents()
    app = application("kaiyou", [1, 2])
    for document, validator in (
        (project, contracts.validate_project),
        (event, contracts.validate_event),
        (app, contracts.validate_application),
    ):
        document["schema_version"] = version
        with pytest.raises(contracts.ContractError, match="unsupported schema version"):
            validator(document)


@pytest.mark.parametrize("path", [
    "/music/song.mid", "../song.mid", "audio/../song.mid", "audio//song.mid",
    r"audio\song.mid", "c:/song.mid", "audio/CON.mid", "audio/name. /song.mid",
])
def test_asset_path_must_be_portable_and_project_relative(path):
    project, _ = documents()
    project["assets"][0]["path"] = path
    with pytest.raises(contracts.ContractError, match="asset.path"):
        contracts.validate_project(project)


@pytest.mark.parametrize("overrides", [{"path": "other.mid"}, {"id": "other", "path": "Audio/melody.MID"}])
def test_project_rejects_duplicate_asset_ids_or_paths(overrides):
    project, _ = documents()
    project["assets"].append({**project["assets"][0], **overrides})
    with pytest.raises(contracts.ContractError, match="duplicate asset identifier or path"):
        contracts.validate_project(project)


@pytest.mark.parametrize(("field", "value"), [
    ("project_id", "other"), ("asset_id", "missing"), ("source", "kaiyou"), ("type", "other"),
])
def test_asset_event_must_match_project_and_asset(field, value):
    project, event = documents()
    event[field] = value
    with pytest.raises(contracts.ContractError) as error:
        contracts.resolve_asset_event(project, event)
    assert error.value.field == f"event.{field}"
