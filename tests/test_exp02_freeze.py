"""EXP-02 (Phase 5.3 independent evaluation): criteria, prompt and tooling are frozen before
any new log is received. If this test fails, something that defines the independent
experiment changed: record a new freeze (and drop any log that motivated the change from
the independent test set) instead of editing the hashes here."""

from __future__ import annotations

import hashlib
import json

from character_qa.judge import prompt as P
from tests.conftest import ROOT

FREEZE = ROOT / "data" / "creator_provided" / "hoplon_doha" / "experiments" / "EXP-02" / "criteria_freeze.json"


def test_frozen_files_unchanged():
    doc = json.loads(FREEZE.read_text("utf-8"))
    changed = [f for f, h in doc["files"].items() if hashlib.sha256((ROOT / f).read_bytes()).hexdigest() != h]
    assert changed == []


def test_frozen_guideline_is_the_active_one_and_prompt_version_matches():
    doc = json.loads(FREEZE.read_text("utf-8"))
    reg = json.loads((ROOT / "data" / "sources" / "source_registry.json").read_text("utf-8"))
    active = [s for s in reg["sources"] if s["layer"] == "ANNOTATION_GUIDELINE" and s["status"] == "ACTIVE"]
    assert [s["source_id"] for s in active] == [doc["guideline"]["source_id"]] == ["qa-annotation-guideline-0.12.1"]
    assert active[0]["sha256"] == doc["guideline"]["sha256"]
    tmpl = hashlib.sha256((P.SYSTEM_PROMPT + json.dumps(P.output_schema("X", ["x"], True, True, ["r"], ["§x"]), sort_keys=True)).encode()).hexdigest()[:10]
    assert doc["judge_prompt"]["prompt_version"] == f"{P.PROMPT_VERSION}+{tmpl}" and P.PROMPT_VERSION == "judge-prompt-0.4"
    assert doc["planned_judge_settings"]["human_labels_to_judge"] is False and doc["planned_judge_settings"]["fallbacks"] is False


def test_no_exp02_data_before_logs_arrive():
    """Nothing is generated before real logs are received: the experiment holds only the freeze record."""
    assert sorted(p.name for p in FREEZE.parent.iterdir()) == ["criteria_freeze.json"]
