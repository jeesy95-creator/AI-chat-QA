"""``character-qa-evaluate``: run the deterministic engine on a creator dataset or a synthetic fixture.

Outputs (never overwritten) into ``<out>/<run_id>/``:
* ``results.jsonl`` (or ``results.json``) - EvaluationResult records, all PENDING
* ``run.json`` - summary: verdict counts, UNDETERMINED reasons, NOT_RUN / NOT_OBSERVED
  rules, errors, engine version, input file hashes

Engine results are kept apart from human / LLM results (``engine_runs/``), so the
creator dataset report is not changed by a run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from character_qa.engine import ENGINE_NAME, ENGINE_VERSION
from character_qa.engine.annotations import AnnotationError
from character_qa.engine.executor import RunSummary, evaluate_session
from character_qa.io import dump_json, dump_jsonl, load_fixture
from character_qa.registry import load_registry
from character_qa.reporting import current_view, load_character_dataset, load_reviews
from character_qa.schemas.common import ID_PATTERN
from character_qa.validation import DataBundle, IssueLevel, validate_bundle

ALLOWED_WARNINGS = {"DETERMINISTIC_MANUAL_APPLICATION", "RULE_CERTAINTY_UNRECORDED", "RULE_SCOPE_DIFFERS",
                    "MODE_INACTIVE_JUDGED", "UNTRACKED_FAILURE", "MISSING_MODE_EVENT", "ORPHAN_RULE",
                    "EVALUATION_IN_MULTIPLE_DEFECTS", "PROMPT_NOT_RECEIVED"}


class EngineError(RuntimeError):
    """The run could not be completed; nothing was written."""


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def run(*, run_id: str, char_dir: Path | None = None, fixture_dir: Path | None = None, sources: Path | None = None,
        annotations_dir: Path | None = None, sessions: list[str] | None = None, spec_id: str | None = None,
        rule_ids: list[str] | None = None, now: datetime | None = None,
        guideline_id: str | None = None) -> tuple[list, dict, list[str]]:
    """Execute and validate; return (results, summary dict, input files). Nothing is written.

    ``guideline_id`` pins the guideline named in ``criteria_version`` (default: the ACTIVE one);
    used to reproduce a committed run after the guideline has moved on."""
    import re
    if not re.match(ID_PATTERN, f"eng-{run_id}-0001"):
        raise EngineError(f"run_id {run_id!r} must be letters, digits, . _ : -")
    if (char_dir is None) == (fixture_dir is None):
        raise EngineError("give exactly one of --char-dir / --fixture")
    registry = load_registry()
    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    inputs: list[Path] = []
    if fixture_dir is not None:
        fx = load_fixture(fixture_dir)
        base = DataBundle.from_fixture(fx)
        inputs = sorted(p for p in Path(fixture_dir).glob("*") if p.is_file())
        annotations_dir = annotations_dir  # fixtures carry annotations in message metadata
    else:
        hist = load_character_dataset(char_dir, sources)
        base = current_view(hist, load_reviews(char_dir))
        annotations_dir = annotations_dir or (Path(char_dir) / "annotations")
        inputs = sorted(p for p in Path(char_dir).glob("sessions/*/normalized/session.json"))
        inputs += sorted(Path(char_dir).glob("specification/**/*.json"))
        if annotations_dir and Path(annotations_dir).is_dir():
            inputs += sorted(Path(annotations_dir).glob("*.json"))
    specs = {s.specification_id: s for s in base.specifications}
    chosen = [s for s in sorted(base.sessions, key=lambda s: s.session_id)
              if (not sessions or s.session_id in sessions) and (spec_id is None or s.specification_id == spec_id)]
    if not chosen:
        raise EngineError("no session matches the given --session / --spec filters")
    rules = [r for r in base.rules if not rule_ids or r.rule_id in rule_ids]
    summary = RunSummary(run_id=run_id, sessions=[s.session_id for s in chosen])
    results = []
    criteria = None
    gl = next((s for s in base.sources if s.layer.value == "ANNOTATION_GUIDELINE"
               and (s.source_id == guideline_id if guideline_id else s.status.value == "ACTIVE")), None)
    if guideline_id and gl is None:
        raise EngineError(f"guideline {guideline_id!r} is not in the source registry")
    for s in chosen:
        spec = specs[s.specification_id]
        rules_file_hash = hashlib.sha256(json.dumps([r.model_dump(mode="json") for r in rules if r.specification_id == spec.specification_id],
                                                    sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]
        criteria = f"{gl.source_id if gl else 'no-guideline'} + {spec.specification_id} rules#{rules_file_hash}"
        try:
            results += evaluate_session(s, spec, rules, registry, run_id=run_id, now=now, annotations_dir=annotations_dir,
                                        criteria_version=criteria, summary=summary, start_index=len(results))
        except AnnotationError as e:
            raise EngineError(f"annotation error: {e}") from e
    check = DataBundle(specifications=base.specifications, rules=base.rules, sessions=base.sessions, test_cases=base.test_cases,
                       evaluations=list(base.evaluations) + results, defects=base.defects, sources=base.sources,
                       deployed_prompts=base.deployed_prompts)
    issues = [i for i in validate_bundle(check, registry) if i.object_id.startswith(f"eng-{run_id}-")]
    errors = [i for i in issues if i.level is IssueLevel.ERROR]
    if errors:
        raise EngineError("generated results fail reference validation:\n" + "\n".join(map(str, errors)))
    out = summary.as_dict()
    out.update({
        "created_at": now.isoformat(), "engine_version": ENGINE_VERSION, "engine_name": ENGINE_NAME,
        "taxonomy_version": registry.version, "criteria_version": criteria,
        "result_count": len(results), "review_status": "PENDING (all results)",
        "validation_warnings": sorted({i.code for i in issues}),
        "note": "합성 테스트 통과나 엔진 판정은 평가 정확도의 증명이 아니다. 모든 결과는 PENDING이며 Gold가 아니다.",
    })
    return results, out, [p.as_posix() for p in inputs]


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="character-qa-evaluate", description="Run deterministic QA checks (results are PENDING).")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--char-dir", type=Path, help="creator dataset directory (e.g. data/creator_provided/hoplon_doha)")
    src.add_argument("--fixture", type=Path, help="synthetic fixture directory")
    p.add_argument("--sources", type=Path, default=Path("data/sources/source_registry.json"))
    p.add_argument("--annotations", type=Path, default=None, help="overlay directory (default: <char-dir>/annotations)")
    p.add_argument("--session", action="append", default=[], help="limit to session id (repeatable)")
    p.add_argument("--spec", default=None, help="only sessions pinned to this specification_id")
    p.add_argument("--rules", default=None, help="comma-separated rule ids")
    p.add_argument("--run-id", required=True)
    p.add_argument("--now", default=None, help="ISO timestamp with offset (for reproducible runs)")
    p.add_argument("--out", type=Path, default=None, help="output root (default: <char-dir or fixture>/engine_runs)")
    p.add_argument("--format", choices=("jsonl", "json"), default="jsonl")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    now = datetime.fromisoformat(a.now) if a.now else None
    if now is not None and now.tzinfo is None:
        p.error("--now needs a timezone offset")
    try:
        results, summary, inputs = run(run_id=a.run_id, char_dir=a.char_dir, fixture_dir=a.fixture,
                                       sources=a.sources if a.char_dir else None, annotations_dir=a.annotations,
                                       sessions=a.session or None, spec_id=a.spec,
                                       rule_ids=[r for r in (a.rules or "").split(",") if r] or None, now=now)
    except EngineError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(json.dumps({k: summary[k] for k in ("run_id", "sessions", "verdicts", "undetermined_reasons", "result_count")},
                     ensure_ascii=False, indent=2))
    if summary["errors"]:
        print(f"errors: {len(summary['errors'])} (see run.json)", file=sys.stderr)
    if a.dry_run:
        return 0
    root = a.out or ((a.char_dir or a.fixture) / "engine_runs")
    target = root / a.run_id
    if target.exists():
        print(f"error: {target} exists; runs are never overwritten (use a new --run-id)", file=sys.stderr)
        return 3
    target.mkdir(parents=True)
    if a.format == "jsonl":
        dump_jsonl(results, target / "results.jsonl")
    else:
        dump_json(results, target / "results.json")
    summary["inputs"] = {f: _sha(Path(f)) for f in inputs}
    (target / "run.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
