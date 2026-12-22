"""JSON / JSONL persistence helpers and the synthetic fixture loader."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel, TypeAdapter, ValidationError

from character_qa.schemas.common import DATA_SCHEMA_VERSION, READABLE_DATA_SCHEMA_VERSIONS
from character_qa.schemas.conversation import ConversationSession
from character_qa.schemas.fixture import ExpectedOutcome, FixtureBundle, FixtureManifest
from character_qa.schemas.sources import DeployedPrompt, SourceRegistry
from character_qa.schemas.specification import CharacterSpecification, RuleSpecification
from character_qa.schemas.test_case import TestCase

M = TypeVar("M", bound=BaseModel)


class DataLoadError(ValueError):
    """A data file could not be read or did not match its schema (message names file and line)."""


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise DataLoadError(f"File not found: {path}") from None


def load_json(path: Path | str, model: type[M]) -> M:
    """Load one JSON file into ``model``."""
    p = Path(path)
    try:
        return model.model_validate_json(_read(p))
    except ValidationError as e:
        raise DataLoadError(f"{p}: invalid {model.__name__}:\n{e}") from e


def load_json_list(path: Path | str, model: type[M]) -> list[M]:
    """Load a JSON file containing an array of ``model`` objects."""
    p = Path(path)
    try:
        return TypeAdapter(list[model]).validate_json(_read(p))  # type: ignore[valid-type]
    except ValidationError as e:
        raise DataLoadError(f"{p}: invalid list of {model.__name__}:\n{e}") from e


def load_jsonl(path: Path | str, model: type[M]) -> list[M]:
    """Load a JSONL file (one object per non-empty line)."""
    p = Path(path)
    items: list[M] = []
    for lineno, line in enumerate(_read(p).splitlines(), start=1):
        if not line.strip():
            continue
        try:
            items.append(model.model_validate_json(line))
        except ValidationError as e:
            raise DataLoadError(f"{p}:{lineno}: invalid {model.__name__}:\n{e}") from e
        except json.JSONDecodeError as e:  # pragma: no cover - pydantic wraps this
            raise DataLoadError(f"{p}:{lineno}: not valid JSON: {e}") from e
    return items


def dump_json(obj: BaseModel | list[BaseModel], path: Path | str) -> None:
    """Write a model (or list of models) as pretty UTF-8 JSON."""
    def dump(o: BaseModel) -> Any:
        return o.model_dump(mode="json", by_alias=True)

    data = [dump(o) for o in obj] if isinstance(obj, list) else dump(obj)
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def dump_json_raw(data: Any, path: Path | str) -> None:
    """Write already-JSON-compatible data (dicts/lists) as pretty UTF-8 JSON."""
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def dump_jsonl(items: list[BaseModel], path: Path | str) -> None:
    """Write models as JSONL, one compact object per line."""
    lines = (json.dumps(i.model_dump(mode="json", by_alias=True), ensure_ascii=False) for i in items)
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_fixture(directory: Path | str) -> FixtureBundle:
    """Load a synthetic fixture directory (data schema v0.2 or v0.3; no implicit migration).

    v0.3 only adds optional fields, so a v0.2 directory is read as-is. v0.1 needs
    the explicit migration.

    Expected files: manifest.json, specification.json, rules.json, test_cases.json,
    sessions.jsonl, expected_outcomes.json.
    """
    d = Path(directory)
    try:
        raw_manifest = json.loads(_read(d / "manifest.json"))
    except json.JSONDecodeError as e:
        raise DataLoadError(f"{d / 'manifest.json'}: not valid JSON: {e}") from e
    version = raw_manifest.get("schema_version", "0.1")
    if version not in READABLE_DATA_SCHEMA_VERSIONS:
        raise DataLoadError(
            f"{d}: fixture uses data schema v{version}, this code reads "
            f"v{' / v'.join(READABLE_DATA_SCHEMA_VERSIONS)} (current v{DATA_SCHEMA_VERSION}). "
            "Migrate it explicitly with `character-qa-migrate` (see character_qa.migration)."
        )
    return FixtureBundle(
        manifest=load_json(d / "manifest.json", FixtureManifest),
        specification=load_json(d / "specification.json", CharacterSpecification),
        rules=load_json_list(d / "rules.json", RuleSpecification),
        test_cases=load_json_list(d / "test_cases.json", TestCase),
        sessions=load_jsonl(d / "sessions.jsonl", ConversationSession),
        expected_outcomes=load_json_list(d / "expected_outcomes.json", ExpectedOutcome),
    )


def load_source_registry(path: Path | str) -> SourceRegistry:
    """Load ``source_registry.json`` (data schema v0.3)."""
    reg = load_json(path, SourceRegistry)
    if reg.schema_version not in READABLE_DATA_SCHEMA_VERSIONS:
        raise DataLoadError(f"{path}: unsupported schema_version {reg.schema_version!r}")
    return reg


def load_deployed_prompts(directory: Path | str) -> list[DeployedPrompt]:
    """Load every ``*.json`` DeployedPrompt record in ``directory`` (sorted by file name)."""
    return [load_json(p, DeployedPrompt) for p in sorted(Path(directory).glob("*.json"))]
