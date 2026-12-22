"""Integrity of creator-provided session 0003 (two consecutive pastes, first weapon-form observations)."""

from __future__ import annotations

import hashlib
import json

import pytest

from character_qa.io import load_json, load_json_list, load_jsonl
from character_qa.schemas import ConversationSession, DefectRecord, EvaluationResult, MessageRole, ReviewStatus, Verdict
from tests.conftest import ROOT

BASE = ROOT / "data" / "creator_provided" / "hoplon_doha"
SID = "cp-hoplon_doha-0003"
SDIR = BASE / "sessions" / SID


@pytest.fixture(scope="module")
def data():
    return {
        "session": load_json(SDIR / "normalized" / "session.json", ConversationSession),
        "evals": load_jsonl(BASE / "evaluations" / f"{SID}.provisional.jsonl", EvaluationResult),
        "defects": load_json_list(BASE / "defects" / f"{SID}.provisional.json", DefectRecord),
    }


def test_both_raw_parts_hashed_and_lossless(data):
    prov = json.loads((SDIR / "raw" / "provenance.json").read_text("utf-8"))
    raws = []
    for part in prov["parts"]:
        b = (SDIR / "raw" / part["file"]).read_bytes()
        assert hashlib.sha256(b).hexdigest() == part["sha256"]
        raws.append(b.decode("utf-8"))
    msgs = data["session"].messages
    split = [msgs[:12], msgs[12:]]
    assert all(m.metadata.get("raw_part") == "transcript_part2.txt" for m in split[1])
    for raw, part_msgs in zip(raws, split):
        cursor = 0
        for m in part_msgs:
            i = raw.index(m.content, cursor)
            assert raw[cursor:i].strip() == "", f"text dropped before {m.message_id}"
            cursor = i + len(m.content)
        assert raw[cursor:].strip() == ""


def test_unconfirmed_not_invented(data):
    s = data["session"]
    assert s.deployed_prompt_id is None and s.platform is None and s.model_name is None and s.created_at is None
    assert s.mode_events == [] and s.test_conditions == {}
    assert [m.message_id[-3:] for m in s.messages if m.role is MessageRole.UNKNOWN] == ["m00", "m02", "m12"]
    for e in data["evals"]:
        if e.target_range is not None:
            assert e.target_range.sequence_end not in (0, 2, 12)


def test_weapon_form_quote_defect(data):
    fails = [e for e in data["evals"] if e.metric_id == "PRS-01" and e.verdict is Verdict.FAIL]
    assert sorted(e.target_range.sequence_end for e in fails) == [7, 9, 11, 13]
    d = next(d for d in data["defects"] if d.primary_metric_id == "PRS-01")
    assert set(d.evaluation_ids) == {e.evaluation_id for e in fails} and d.recurrence_count == 4


def test_auto_turn_agency_left_undetermined(data):
    auto = [e for e in data["evals"] if e.metric_id in ("AGN-02", "AGN-04") and e.target_range
            and e.target_range.sequence_end in (3, 13)]
    assert len(auto) == 4 and all(e.verdict is Verdict.UNDETERMINED for e in auto)


def test_provisional_only(data):
    assert len(data["evals"]) == 59
    for e in data["evals"]:
        assert e.review_status is ReviewStatus.PENDING and e.experience_score is None
    assert all(e.verdict is Verdict.UNDETERMINED for e in data["evals"] if e.metric_id == "PRS-02")
    assert all(d.root_cause_hypothesis is None for d in data["defects"])


PRESERVED = {
    BASE / "evaluations" / f"{SID}.provisional.jsonl": "59bd8a46867eedfd43b9023860be087bdab79c90c89d7ecb25ae1b12be717d23",
    BASE / "defects" / f"{SID}.provisional.json": "3cac6da3cdfb85e6b5ded97210a15871ffd0a2414f7e490de29e29ba2228f3a3",
    SDIR / "normalized" / "session.json": "2adbe178ed3da0140670dd2db172233a77c9d2e76fcc86170ed7fbe99f33a463",
}


@pytest.mark.parametrize("path", list(PRESERVED), ids=lambda p: p.name)
def test_snapshot_unchanged(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == PRESERVED[path]
