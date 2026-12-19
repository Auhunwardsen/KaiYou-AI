"""Versioned, JSON-compatible contracts for local suite application exchange."""

import re


VERSION = 1
_IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9._-]{0,127}\Z")
_RESERVED_NAMES = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$", *(
    f"{prefix}{digit}" for prefix in ("COM", "LPT") for digit in "123456789\u00b9\u00b2\u00b3"
)}


class ContractError(ValueError):
    """A document cannot be used with the shared suite contract."""

    def __init__(self, field, reason):
        self.field = field
        self.reason = reason
        super().__init__(f"{field}: {reason}")


def _fields(value, field, names):
    if type(value) is not dict or value.keys() != set(names.split()):
        raise ContractError(field, "expected fields " + names)


def _version(value, field):
    if type(value) is not int or value != VERSION:
        raise ContractError(field, "unsupported schema version")


def _identifier(value, field):
    if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
        raise ContractError(field, "expected a lowercase identifier")


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ContractError(field, "expected non-empty text")


def _identifiers(values, field):
    if type(values) is not list:
        raise ContractError(field, "expected an array of identifiers")
    seen = set()
    for value in values:
        _identifier(value, field)
        if value in seen:
            raise ContractError(field, "duplicate identifier")
        seen.add(value)


def _path(value, field):
    _text(value, field)
    for part in value.split("/"):
        if (not part or part in {".", ".."} or part.endswith((" ", "."))
                or part.split(".", 1)[0].rstrip().upper() in _RESERVED_NAMES
                or any(ord(char) < 32 or char in '\\:<>"|?*' for char in part)):
            raise ContractError(field, "expected a portable project-relative path")


def validate_application(application):
    """Validate an app discovery descriptor and the API versions it supports."""
    field = "application"
    _fields(application, field, "schema_version id api_versions capabilities")
    _version(application["schema_version"], field + ".schema_version")
    _identifier(application["id"], field + ".id")
    _identifiers(application["capabilities"], field + ".capabilities")
    versions = application["api_versions"]
    if (type(versions) is not list or not versions
            or any(type(version) is not int or version < 1 for version in versions)
            or len(set(versions)) != len(versions)):
        raise ContractError(field + ".api_versions", "expected unique positive integer versions")


def negotiate_api(producer, consumer):
    """Return the highest shared API version, or raise ContractError."""
    validate_application(producer)
    validate_application(consumer)
    shared = set(producer["api_versions"]).intersection(consumer["api_versions"])
    if not shared:
        raise ContractError("api_versions", "applications have no shared API version")
    return max(shared)


def validate_asset(asset):
    """Validate an asset record and its provenance."""
    field = "asset"
    _fields(asset, field, "id kind path provenance")
    _identifier(asset["id"], field + ".id")
    _identifier(asset["kind"], field + ".kind")
    _path(asset["path"], field + ".path")
    provenance = asset["provenance"]
    field += ".provenance"
    _fields(provenance, field, "application operation")
    _identifier(provenance["application"], field + ".application")
    _identifier(provenance["operation"], field + ".operation")


def validate_project(project):
    """Validate a project manifest and the integrity of its asset registry."""
    field = "project"
    _fields(project, field, "schema_version id title assets")
    _version(project["schema_version"], field + ".schema_version")
    _identifier(project["id"], field + ".id")
    _text(project["title"], field + ".title")
    assets = project["assets"]
    if type(assets) is not list:
        raise ContractError("project.assets", "expected an array of assets")
    identifiers, paths = set(), set()
    for asset in assets:
        validate_asset(asset)
        identifier, path = asset["id"], asset["path"].casefold()
        if identifier in identifiers or path in paths:
            raise ContractError("project.assets", "duplicate asset identifier or path")
        identifiers.add(identifier)
        paths.add(path)


def validate_event(event):
    """Validate a versioned asset registration notification."""
    field = "event"
    _fields(event, field, "schema_version id type project_id source asset_id")
    _version(event["schema_version"], field + ".schema_version")
    for key in ("id", "project_id", "source", "asset_id"):
        _identifier(event[key], field + "." + key)
    if event["type"] != "asset.registered":
        raise ContractError(field + ".type", "unsupported event type")


def resolve_asset_event(project, event):
    """Return the registered asset from a validated notification and manifest."""
    validate_event(event)
    validate_project(project)
    if event["project_id"] != project["id"]:
        raise ContractError("event.project_id", "project identifier does not match")
    for asset in project["assets"]:
        if asset["id"] == event["asset_id"]:
            if asset["provenance"]["application"] != event["source"]:
                raise ContractError("event.source", "notification source does not match asset provenance")
            return {**asset, "provenance": asset["provenance"].copy()}
    raise ContractError("event.asset_id", "asset is missing from the project")
