"""Integrity of creator-provided session 0002 (prompt version unconfirmed, excerpt with truncated start)."""

from __future__ import annotations

import hashlib
import json

import pytest

from character_qa.io import load_json, load_json_list, load_jsonl, load_source_registry
from character_qa.schemas import (
    CharacterSpecification,
    ConversationSession,
    DefectRecord,
    EvaluationResult,
    MessageRole,
    ReviewStatus,
    RuleSpecification,
    Verdict,
)
from character_qa.validation import DataBundle, IssueLevel, validate_bundle
from tests.conftest import ROOT

BASE = ROOT / "data" / "creator_provided" / "hoplon_doha"
SID = "cp-hoplon_doha-0002"
SDIR = BASE / "sessions" / SID


@pytest.fixture(scope="module")
def data():
    return {
        "spec": load_json(BASE / "specification" / "specification.json", CharacterSpecification),
        "rules": load_json_list(BASE / "specification" / "rules.json", RuleSpecification),
        "session": load_json(SDIR / "normalized" / "session.json", ConversationSession),
        "evals": load_jsonl(BASE / "evaluations" / f"{SID}.provisional.jsonl", EvaluationResult),
        "defects": load_json_list(BASE / "defects" / f"{SID}.provisional.json", DefectRecord),
    }


def test_reference_integrity(data, registry):
    sources = load_source_registry(ROOT / "data" / "sources" / "source_registry.json").sources
    bundle = DataBundle(specifications=[data["spec"]], rules=data["rules"], sessions=[data["session"]],
                        evaluations=data["evals"], defects=data["defects"], sources=sources)
    issues = validate_bundle(bundle, registry)
    assert [i for i in issues if i.level is IssueLevel.ERROR] == []
    assert {i.code for i in issues} <= {"DETERMINISTIC_MANUAL_APPLICATION"}


def test_raw_preserved_and_lossless(data):
    raw_bytes = (SDIR / "raw" / "transcript.txt").read_bytes()
    prov = json.loads((SDIR / "raw" / "provenance.json").read_text("utf-8"))
    assert prov["sha256"] == hashlib.sha256(raw_bytes).hexdigest()
    raw, cursor = raw_bytes.decode("utf-8"), 0
    for m in data["session"].messages:
        i = raw.index(m.content, cursor)
        assert raw[cursor:i].strip() == "", f"text dropped before {m.message_id}"
        cursor = i + len(m.content)
    assert raw[cursor:].strip() == ""


def test_prompt_version_not_guessed(data):
    s = data["session"]
    prov = json.loads((SDIR / "raw" / "provenance.json").read_text("utf-8"))
    assert s.deployed_prompt_id is None and prov["prompt_version"]["deployed_prompt_id"] is None
    assert s.platform is None and s.model_name is None and s.created_at is None and s.dataset_split is None
    assert s.test_conditions == {} and s.mode_events == []
    assert "이전 버전" not in s.specification_version  # the pin is creator-r1, not an invented version label
    assert s.metadata["prompt_version_creator_statement"] == prov["prompt_version"]["creator_statement"]


def test_truncated_head_and_auto_progress_not_attributed(data):
    m = data["session"].messages
    assert m[0].role is MessageRole.UNKNOWN and m[0].metadata["truncated_start"] is True
    assert m[7].role is MessageRole.UNKNOWN
    for e in data["evals"]:
        if e.target_range is not None:
            assert e.target_range.sequence_end not in (0, 7), f"{e.evaluation_id} judges an unattributed message"


def test_status_window_undetermined_without_defect(data):
    prs02 = [e for e in data["evals"] if e.metric_id == "PRS-02"]
    assert len(prs02) == 5 and all(e.verdict is Verdict.UNDETERMINED for e in prs02)
    assert not any(d.primary_metric_id == "PRS-02" or "PRS-02" in d.secondary_metric_ids for d in data["defects"])


def test_all_provisional_and_no_experience_score(data):
    assert len(data["evals"]) == 45
    for e in data["evals"]:
        assert e.review_status is ReviewStatus.PENDING and e.experience_score is None
    exp = [e for e in data["evals"] if e.metric_id.startswith("EXP-")]
    assert len(exp) == 7 and all(e.verdict is Verdict.NOT_RUN for e in exp)
    assert all(d.root_cause_hypothesis is None for d in data["defects"])


# snapshot as saved on 2026-12-21 (guideline 0.3); re-reviews create new records, never edit these files
PRESERVED = {
    BASE / "evaluations" / f"{SID}.provisional.jsonl": "d284b445e3f3bf7a36575c3a2dfdbd2f415866556c807313875f2c80186a1a74",
    BASE / "defects" / f"{SID}.provisional.json": "ffc9ab6c7cde5017348e96b3ea27c5ce6ccb7b2898457b7aab3997d0c76ae565",
    SDIR / "normalized" / "session.json": "fab3d5ebeff4b07bda6d6aead9eadb210374d042ca4e097dc0deb14e50d8fb13",
    SDIR / "raw" / "transcript.txt": "2f7f8e65ac5080c343411db926719bd3a9c8256d4f8bce46a8a5edd9aa9b5c7f",
}


@pytest.mark.parametrize("path", list(PRESERVED), ids=lambda p: p.name)
def test_snapshot_unchanged(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == PRESERVED[path]
