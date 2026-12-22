"""Export JSON Schema files for all top-level data models."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from pydantic import BaseModel

from character_qa.schemas.conversation import ConversationMessage, ConversationSession
from character_qa.schemas.defect import DefectRecord
from character_qa.schemas.evaluation import EvaluationResult, Evidence
from character_qa.schemas.expression import DeterministicCheck
from character_qa.schemas.fixture import ExpectedOutcome, FixtureManifest
from character_qa.schemas.sources import DeployedPrompt, SourceRegistry
from character_qa.schemas.specification import CharacterSpecification, RuleSpecification
from character_qa.schemas.test_case import TestCase

EXPORTED_MODELS: dict[str, type[BaseModel]] = {
    "CharacterSpecification": CharacterSpecification,
    "RuleSpecification": RuleSpecification,
    "DeterministicCheck": DeterministicCheck,
    "ConversationSession": ConversationSession,
    "ConversationMessage": ConversationMessage,
    "TestCase": TestCase,
    "EvaluationResult": EvaluationResult,
    "Evidence": Evidence,
    "DefectRecord": DefectRecord,
    "ExpectedOutcome": ExpectedOutcome,
    "FixtureManifest": FixtureManifest,
    "SourceRegistry": SourceRegistry,
    "DeployedPrompt": DeployedPrompt,
}


def export_json_schemas(out_dir: Path) -> list[Path]:
    """Write ``<Model>.schema.json`` for each exported model and return the paths.

    Schemas use validation mode, ``by_alias`` (``not`` rather than ``not_``).
    JSON Schema can express field-level constraints only. Cross-field and
    cross-object rules (see ``character_qa.validation``) are not representable.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name, model in EXPORTED_MODELS.items():
        path = out_dir / f"{name}.schema.json"
        schema = model.model_json_schema()
        path.write_text(json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.append(path)
    return written


def main(argv: list[str] | None = None) -> int:
    """CLI entry point: ``character-qa-export-schemas [--out docs/schema]``."""
    parser = argparse.ArgumentParser(description="Export JSON Schemas of Character QA data models.")
    parser.add_argument("--out", type=Path, default=Path("docs/schema"))
    args = parser.parse_args(argv)
    for path in export_json_schemas(args.out):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
