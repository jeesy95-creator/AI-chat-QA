"""Integrity of the first creator-provided pilot session (raw vs normalized, provisional evaluations)."""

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
    EvaluatorKind,
    MessageRole,
    ReviewStatus,
    RuleSpecification,
    Verdict,
    summarize_defects,
)
from character_qa.validation import DataBundle, IssueLevel, validate_bundle
from tests.conftest import ROOT

BASE = ROOT / "data" / "creator_provided" / "hoplon_doha"
SID = "cp-hoplon_doha-0001"
SDIR = BASE / "sessions" / SID


@pytest.fixture(scope="module")
def data():
    return {
        "spec": load_json(BASE / "specification" / "specification.json", CharacterSpecification),
        "rules": load_json_list(BASE / "specification" / "rules.json", RuleSpecification),
        "session": load_json(SDIR / "normalized" / "session.json", ConversationSession),
        "evals": load_jsonl(BASE / "evaluations" / f"{SID}.provisional.jsonl", EvaluationResult),
        "defects": load_json_list(BASE / "defects" / "defects.provisional.json", DefectRecord),
    }


def test_reference_integrity(data, registry):
    sources = load_source_registry(ROOT / "data" / "sources" / "source_registry.json").sources
    bundle = DataBundle(specifications=[data["spec"]], rules=data["rules"], sessions=[data["session"]],
                        evaluations=data["evals"], defects=data["defects"], sources=sources)
    issues = validate_bundle(bundle, registry)
    assert [i for i in issues if i.level is IssueLevel.ERROR] == []
    assert {i.code for i in issues} <= {"DETERMINISTIC_MANUAL_APPLICATION"}


def test_raw_is_preserved_and_hashed():
    prov = json.loads((SDIR / "raw" / "provenance.json").read_text("utf-8"))
    assert prov["sha256"] == hashlib.sha256((SDIR / "raw" / "transcript.txt").read_bytes()).hexdigest()
    assert prov["data_origin"] == "CREATOR_PROVIDED"


def test_normalized_is_lossless_split_of_raw(data):
    raw = (SDIR / "raw" / "transcript.txt").read_text("utf-8")
    rest, cursor = raw, 0
    for m in data["session"].messages:
        i = raw.index(m.content, cursor)
        assert raw[cursor:i].strip() == "", f"text dropped before {m.message_id}"
        cursor = i + len(m.content)
    assert raw[cursor:].strip() == ""
    assert rest  # non-empty


def test_unconfirmed_information_not_invented(data):
    s = data["session"]
    assert s.data_origin.value == "CREATOR_PROVIDED"
    assert s.platform is None and s.model_name is None and s.created_at is None
    assert s.dataset_split is None
    assert s.user_persona is not None and s.user_persona.attributes == {} and s.user_persona.description is None
    auto = s.messages[5]
    assert auto.role is MessageRole.UNKNOWN and auto.message_type.value == "UNKNOWN"
    # status-window format not provided: rules may carry machine checks (Phase 3), but no detector pattern is invented
    assert "status_window" not in data["spec"].output_rules.structured


def test_opening_is_creator_authored_and_not_judged(data):
    s = data["session"]
    assert s.messages[0].metadata["authorship"] == "CREATOR_OPENING"
    for e in data["evals"]:
        if e.target_range is not None:
            assert e.target_range.sequence_end != 0, f"{e.evaluation_id} judges the creator opening"


def test_all_results_are_provisional(data):
    for e in data["evals"]:
        assert e.review_status is ReviewStatus.PENDING
        assert e.evaluator is None or e.evaluator.kind is EvaluatorKind.LLM
        assert e.experience_score is None


def test_experience_not_scored(data):
    exp = [e for e in data["evals"] if e.metric_id.startswith("EXP-")]
    assert len(exp) == 7 and all(e.verdict is Verdict.NOT_RUN for e in exp)


def test_status_window_one_defect_five_occurrences(data):
    model_rp = {m.message_id for m in data["session"].messages
                if m.metadata.get("authorship") == "MODEL_GENERATED" and m.message_type.value == "RP"}
    fails = [e for e in data["evals"] if e.metric_id == "PRS-02" and e.verdict is Verdict.FAIL]
    assert len(model_rp) == 5 and len(fails) == 5
    assert {e.evidence[0].message_ids[0] for e in fails} == model_rp
    d = next(d for d in data["defects"] if d.primary_metric_id == "PRS-02")
    assert set(d.evaluation_ids) == {e.evaluation_id for e in fails} and d.recurrence_count == 5
    counts = summarize_defects(data["defects"])
    assert counts.unique_defects == 3 and counts.total_occurrences == 7


def test_no_cause_recorded_as_fact(data):
    for d in data["defects"]:
        assert d.root_cause_hypothesis is None
    for e in data["evals"]:
        assert e.root_cause_hypothesis is None
