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


def test_exp02_holds_only_pre_label_material():
    """D-2026-12-22l: units selected and the blind form built; no human labels, snapshot or judge run yet
    (labels are frozen before any judge run)."""
    names = sorted(p.name for p in FREEZE.parent.iterdir())
    assert set(names) <= {"criteria_freeze.json", "experiment.json", "human_eval_form.md", "human_eval_form.blank.md",
                          "human_labels.template.json", "unit_selection.json", "human_labels.json",
                          "human_labels.snapshot.json", "judge_runs"}
    if "judge_runs" in names:  # a judge run may exist only after the labels were frozen
        assert "human_labels.snapshot.json" in names


def test_frozen_labels_match_files():
    """D-2026-12-22m: labels frozen 2026-12-22 before any judge run; the snapshot hashes still match."""
    snap = json.loads((FREEZE.parent / "human_labels.snapshot.json").read_text("utf-8"))
    for name, h in snap["hashes"].items():
        path = (ROOT / "data" / "creator_provided" / "hoplon_doha" / "sessions" / name.split(":", 1)[1] / "normalized" / "session.json"
                if name.startswith("session:") else FREEZE.parent / name)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == h, name
    labels = snap["labels"]
    assert len(labels) == 30 and all(lb["verdict"] for lb in labels)
    assert all(lb["severity"] for lb in labels if lb["verdict"] in ("FAIL", "PARTIAL"))
    assert {lb["unit_id"] for lb in labels if lb["verdict"] != "PASS"} == {"U05", "U19", "U21", "U25"}


RUN1 = {name: h for name, h in [
    ("run.json", "fe6203ff2f5cc4f538e9e6c2acdedf4768ef668cd3dc94b52d5d5e8ed1dc3372"),
    ("requests.jsonl", "05adff121e4a9f096143caafa49fe1ac9c1f08f2f4e0602759ab01feac243d15"),
    ("results.jsonl", "45d326363a1c8675a61ebc63b1e76b10c0d450842b8e37f59b5d9d74f0eda1b6"),
    ("comparison.json", "b159962f0d2211742c9f9c674dd1a1e3fcd42bd7a4465354085675508ad183e2"),
]}


def test_exp02_run1_preserved_and_consistent():
    """EXP-02-run1 (2026-12-22): outputs pinned; ran on the frozen criteria and units after the labels were frozen."""
    rd = FREEZE.parent / "judge_runs" / "EXP-02-run1"
    for name, h in RUN1.items():
        assert hashlib.sha256((rd / name).read_bytes()).hexdigest() == h, name
    run = json.loads((rd / "run.json").read_text("utf-8"))
    snap = json.loads((FREEZE.parent / "human_labels.snapshot.json").read_text("utf-8"))
    assert run["created_at"] > snap["frozen_at"]
    assert run["guideline"] == "qa-annotation-guideline-0.12.1" and run["settings"]["fallbacks"] is False
    assert run["outcome_classes"] == {"ACCEPTED": 30, "OUTPUT_VALIDATION_FAILURE": 0, "API_ERROR": 0, "BUDGET_STOPPED": 0}
    assert run["usage"]["requests"] <= 40 and run["usage"]["cost_usd_estimate"] <= 6.0
    freeze = json.loads(FREEZE.read_text("utf-8"))
    for ln in (rd / "requests.jsonl").read_text("utf-8").splitlines():
        rq = json.loads(ln)
        assert rq["prompt_version"] == freeze["judge_prompt"]["prompt_version"] and rq["model_served"] == "claude-opus-5-5"
