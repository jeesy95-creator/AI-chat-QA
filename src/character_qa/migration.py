"""Explicit data migration: fixture directories from data schema v0.1 to v0.2.

Policy
------
* Migrations are explicit and never run implicitly by loaders. Loading v0.1 data
  with v0.2 models fails with a message pointing here.
* Source files are never modified; the result goes to a new, empty directory.
* Information that cannot be converted mechanically must be supplied in a
  :class:`MigrationConfig` (new ids, deterministic checks, judged ranges) or
  explicitly dropped (``drop_unconvertible_structured``). Every change and every
  dropped value is listed in the returned :class:`MigrationReport`.
* Only fixture directories are migratable. No v0.1 EvaluationResult or
  DefectRecord data exists, so those objects have no migration path; v0.1
  records of those types must be re-created.

v0.1 -> v0.2 changes
--------------------
manifest            + schema_version "0.2"
specification       + specification_id
rules               + specification_id; condition/constraint ``structured`` removed;
                    + deterministic (from config)
sessions            + specification_id (matched on character_id + specification_version)
test_cases          + specification_id (spec id, or null for ids in common_test_case_ids)
expected_outcomes   + test_case_version (resolved from test_cases); + target_range (from config)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import Field

from character_qa.schemas.common import IdStr, MessageRange, QABaseModel
from character_qa.schemas.expression import DeterministicCheck

FIXTURE_FILES = ("manifest.json", "specification.json", "rules.json", "test_cases.json", "sessions.jsonl", "expected_outcomes.json")


class MigrationError(ValueError):
    """The source cannot be migrated without more explicit input."""


class MigrationConfig(QABaseModel):
    """Explicit inputs a v0.1 -> v0.2 migration needs."""

    from_version: Literal["0.1"] = "0.1"
    to_version: Literal["0.2"] = "0.2"
    specification_id: IdStr
    deterministic_checks: dict[str, DeterministicCheck] = Field(default_factory=dict)
    expected_target_ranges: dict[str, MessageRange] = Field(default_factory=dict)
    common_test_case_ids: list[IdStr] = Field(default_factory=list)
    drop_unconvertible_structured: bool = False


class MigrationReport(QABaseModel):
    from_version: str
    to_version: str
    changes: list[str] = Field(default_factory=list)
    dropped: dict[str, Any] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)


def detect_fixture_schema_version(directory: Path | str) -> str:
    """'0.1' if the manifest has no schema_version, otherwise its value."""
    manifest = json.loads((Path(directory) / "manifest.json").read_text("utf-8"))
    return str(manifest.get("schema_version", "0.1"))


def _read_json(p: Path) -> Any:
    return json.loads(p.read_text("utf-8"))


def _read_jsonl(p: Path) -> list[Any]:
    return [json.loads(line) for line in p.read_text("utf-8").splitlines() if line.strip()]


def migrate_fixture_v0_1_to_v0_2(raw: dict[str, Any], config: MigrationConfig) -> tuple[dict[str, Any], MigrationReport]:
    """Pure transformation of raw (JSON-decoded) fixture content. Does not touch disk."""
    rep = MigrationReport(from_version="0.1", to_version="0.2")
    out = json.loads(json.dumps(raw))  # deep copy
    sid = config.specification_id

    if "schema_version" in out["manifest"]:
        raise MigrationError(f"source already declares schema_version {out['manifest']['schema_version']!r}")
    out["manifest"] = {"schema_version": "0.2", **out["manifest"]}
    rep.changes.append("manifest: schema_version=0.2")

    spec = out["specification"]
    if "specification_id" in spec:
        raise MigrationError("specification already has specification_id; source is not v0.1")
    out["specification"] = {"specification_id": sid, **spec}
    key = (spec["character_id"], spec["specification_version"])
    rep.changes.append(f"specification: specification_id={sid}")

    rule_ids = {r["rule_id"] for r in out["rules"]}
    unknown = set(config.deterministic_checks) - rule_ids
    if unknown:
        raise MigrationError(f"deterministic_checks name unknown rules: {sorted(unknown)}")
    unconvertible: dict[str, Any] = {}
    for r in out["rules"]:
        if r["specification_version"] != key[1]:
            raise MigrationError(f"rule {r['rule_id']} has specification_version {r['specification_version']!r}, spec has {key[1]!r}")
        r["specification_id"] = sid
        legacy = {}
        for clause in ("condition", "constraint"):
            if r.get(clause) is not None:
                payload = r[clause].pop("structured", {})
                if payload:
                    legacy[clause] = payload
        check = config.deterministic_checks.get(r["rule_id"])
        if check is not None:
            r["deterministic"] = check.model_dump(mode="json", by_alias=True, exclude_none=True)
            rep.changes.append(f"rule {r['rule_id']}: deterministic check added"
                               + (f" (replaces legacy structured {legacy})" if legacy else ""))
            if legacy:
                rep.dropped[f"rule:{r['rule_id']}:structured"] = legacy
        elif legacy:
            unconvertible[r["rule_id"]] = legacy
    if unconvertible:
        if not config.drop_unconvertible_structured:
            raise MigrationError(
                "free-form 'structured' payloads cannot be converted automatically for rules "
                f"{sorted(unconvertible)}; provide deterministic_checks for them or set drop_unconvertible_structured=true"
            )
        for rid, legacy in unconvertible.items():
            rep.dropped[f"rule:{rid}:structured"] = legacy
            rep.warnings.append(f"rule {rid}: legacy structured payload dropped without replacement")
    rep.changes.append(f"rules: specification_id added to {len(out['rules'])} rules; RuleClause.structured removed")

    for s in out["sessions"]:
        if (s["character_id"], s["specification_version"]) != key:
            raise MigrationError(f"session {s['session_id']} does not match specification {key}")
        s["specification_id"] = sid
    rep.changes.append(f"sessions: specification_id added to {len(out['sessions'])} sessions")

    versions: dict[str, set[str]] = {}
    for t in out["test_cases"]:
        versions.setdefault(t["test_case_id"], set()).add(t["version"])
        if t["test_case_id"] in config.common_test_case_ids:
            if t.get("target_rule_ids"):
                raise MigrationError(f"test case {t['test_case_id']} targets rules and cannot be common")
            t["specification_id"] = None
        else:
            t["specification_id"] = sid
    rep.changes.append(f"test_cases: specification_id set ({len(config.common_test_case_ids)} common)")

    for o in out["expected_outcomes"]:
        vs = versions.get(o["test_case_id"], set())
        if len(vs) != 1:
            raise MigrationError(f"expected outcome {o['outcome_id']}: cannot resolve a single version of {o['test_case_id']} ({sorted(vs)})")
        o["test_case_version"] = next(iter(vs))
        rng = config.expected_target_ranges.get(o["outcome_id"])
        if rng is not None:
            o["target_range"] = rng.model_dump()
        else:
            rep.warnings.append(f"expected outcome {o['outcome_id']}: no target_range given (valid only for SESSION metrics)")
    rep.changes.append("expected_outcomes: test_case_version resolved, target_range set from config")
    return out, rep


def migrate_fixture_dir(src: Path | str, dst: Path | str, config: MigrationConfig) -> MigrationReport:
    """Migrate a v0.1 fixture directory into a new directory and validate the result."""
    from character_qa.io import dump_json_raw, load_fixture  # local import avoids a cycle

    src, dst = Path(src), Path(dst)
    if src.resolve() == dst.resolve():
        raise MigrationError("in-place migration is not allowed; choose a new destination directory")
    if dst.exists() and any(dst.iterdir()):
        raise MigrationError(f"destination {dst} is not empty")
    version = detect_fixture_schema_version(src)
    if version != "0.1":
        raise MigrationError(f"source {src} is schema {version}, expected 0.1")
    raw = {
        "manifest": _read_json(src / "manifest.json"),
        "specification": _read_json(src / "specification.json"),
        "rules": _read_json(src / "rules.json"),
        "test_cases": _read_json(src / "test_cases.json"),
        "sessions": _read_jsonl(src / "sessions.jsonl"),
        "expected_outcomes": _read_json(src / "expected_outcomes.json"),
    }
    out, report = migrate_fixture_v0_1_to_v0_2(raw, config)
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("manifest", "specification", "rules", "test_cases", "expected_outcomes"):
        dump_json_raw(out[name], dst / f"{name}.json")
    (dst / "sessions.jsonl").write_text(
        "\n".join(json.dumps(s, ensure_ascii=False) for s in out["sessions"]) + "\n", encoding="utf-8")
    load_fixture(dst)  # schema-validate the result; raises DataLoadError on problems
    return report


def main(argv: list[str] | None = None) -> int:
    """CLI: ``character-qa-migrate --src OLD --dst NEW --config CONFIG.json``."""
    parser = argparse.ArgumentParser(description="Migrate a v0.1 fixture directory to data schema v0.2.")
    parser.add_argument("--src", type=Path, required=True)
    parser.add_argument("--dst", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    args = parser.parse_args(argv)
    config = MigrationConfig.model_validate_json(args.config.read_text("utf-8"))
    report = migrate_fixture_dir(args.src, args.dst, config)
    print(report.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
