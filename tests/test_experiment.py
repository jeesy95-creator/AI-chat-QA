"""Phase 5.1 pilot tooling: experiment units, blind form, label freezing, human-vs-LLM comparison.

All "human labels" here are TEST-ONLY values written into tmp directories. They are not
real creator labels and never touch the dataset.
"""

from __future__ import annotations

import json
import re
import shutil
from types import SimpleNamespace

import pytest

from character_qa.judge.cli import main as judge_main
from character_qa.judge.experiment import ExperimentError, compare, freeze_labels, render_md
from character_qa.judge.prompt import PROMPT_VERSION
from character_qa.judge.provider import AnthropicProvider
from tests.conftest import ROOT

CHAR = ROOT / "data" / "creator_provided" / "hoplon_doha"
EXP = CHAR / "experiments" / "EXP-01"
SID = "cp-hoplon_doha-0003"
NOW = "2026-12-21T12:00:00+00:00"


@pytest.fixture()
def sandbox(tmp_path):
    """Copy of the experiment + session in a tmp char dir (the real experiment dir is never written)."""
    char = tmp_path / "char"
    (char / "sessions" / SID / "normalized").mkdir(parents=True)
    shutil.copy(CHAR / "sessions" / SID / "normalized" / "session.json", char / "sessions" / SID / "normalized" / "session.json")
    exp = char / "experiments" / "EXP-01"
    exp.mkdir(parents=True)
    for name in ("experiment.json", "human_eval_form.md", "human_labels.template.json"):
        shutil.copy(EXP / name, exp / name)
    return char, exp


def _test_labels(exp, verdicts):
    t = json.loads((exp / "human_labels.template.json").read_text("utf-8"))
    t["labeler"] = {"name": "TEST-ONLY", "role": "TEST"}
    for lb in t["labels"]:
        v = verdicts.get(lb["unit_id"], "PASS")
        lb.update(verdict=v, severity="MINOR" if v in ("FAIL", "PARTIAL") else None, evidence=[], confidence="LOW", prior_exposure="UNKNOWN")
    (exp / "human_labels.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")


def test_experiment_definition_matches_constraints():
    exp = json.loads((EXP / "experiment.json").read_text("utf-8"))
    assert exp["judge"]["fallbacks"] is False and exp["judge"]["model"] == "claude-opus-5-5"
    assert exp["limits"] == {"max_requests": 10, "max_cost_usd": 3.0}
    assert len(exp["units"]) == 8 and {u["metric_id"] for u in exp["units"]} == {"AGN-02", "AGN-04"}
    assert {u["session_id"] for u in exp["units"]} == {SID}
    assert exp["status"] == "AWAITING_CREATOR_APPROVAL" and "PENDING" in exp["data"]["external_api_permission"]


def test_blind_form_hides_verdicts_and_categories():
    form = (EXP / "human_eval_form.md").read_text("utf-8")
    assert not re.search(r"PENDING|DEF-CP|RR-0\d\d|cp\d-e\d|VIOLATION_CANDIDATE|NORMAL_CANDIDATE|BOUNDARY", form)
    for u in json.loads((EXP / "experiment.json").read_text("utf-8"))["units"]:
        assert f"### {u['unit_id']} — {u['metric_id']}" in form
    hidden = json.loads((EXP / "selection_rationale.HIDDEN.json").read_text("utf-8"))
    assert set(hidden["units"]) == {f"U{i:02d}" for i in range(1, 9)}


def test_judge_prompt_excludes_prior_results_and_labels(sandbox, tmp_path):
    out = tmp_path / "runs"
    assert judge_main(["--char-dir", str(CHAR), "--units", str(EXP / "experiment.json"), "--provider", "mock", "--run-id", "p",
                       "--out", str(out), "--now", NOW, "--store-prompts", "--max-requests", "10"]) == 0
    reqs = [json.loads(x) for x in (out / "p" / "requests.jsonl").read_text("utf-8").splitlines()]
    assert len(reqs) == 8
    for rq in reqs:
        text = rq["request_system"] + rq["request_user"]
        assert not re.search(r"cp\d-e\d|DEF-CP|RR-0\d\d|human_labels|selection_rationale|review_status", text)
        assert rq["prompt_version"].startswith(PROMPT_VERSION + "+")
    assert len({rq["prompt_version"] for rq in reqs}) == 1  # same prompt version for every unit


def test_invalid_explicit_unit_rejected(tmp_path):
    bad = {"units": [{"session_id": SID, "metric_id": "AGN-02", "sequence_start": 1, "sequence_end": 2}]}  # ends on a user line
    p = tmp_path / "u.json"
    p.write_text(json.dumps(bad), encoding="utf-8")
    assert judge_main(["--char-dir", str(CHAR), "--units", str(p), "--provider", "mock", "--run-id", "b", "--out", str(tmp_path)]) == 1


def test_freeze_labels_validates_and_never_overwrites(sandbox):
    char, exp = sandbox
    _test_labels(exp, {"U05": "FAIL"})
    snap = freeze_labels(exp, char)
    doc = json.loads(snap.read_text("utf-8"))
    assert doc["status"].startswith("PILOT_REFERENCE") and set(doc["hashes"]) >= {"experiment.json", "human_eval_form.md", f"session:{SID}"}
    with pytest.raises(ExperimentError, match="never overwritten"):
        freeze_labels(exp, char)


def test_freeze_rejects_bad_labels(sandbox):
    char, exp = sandbox
    _test_labels(exp, {})
    t = json.loads((exp / "human_labels.json").read_text("utf-8"))
    t["labels"][0]["evidence"] = [{"message_id": f"{SID}-m09", "quote": "원문에 없는 문장"}]
    (exp / "human_labels.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ExperimentError, match="verbatim"):
        freeze_labels(exp, char)
    t["labels"] = t["labels"][1:]
    (exp / "human_labels.json").write_text(json.dumps(t, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ExperimentError, match="cover exactly"):
        freeze_labels(exp, char)


def test_compare_counts_with_mock_run(sandbox, tmp_path):
    char, exp = sandbox
    _test_labels(exp, {"U01": "FAIL", "U05": "FAIL", "U07": "FAIL", "U06": "NOT_APPLICABLE"})
    freeze_labels(exp, char)
    runs = tmp_path / "runs"
    assert judge_main(["--char-dir", str(CHAR), "--units", str(exp / "experiment.json"), "--provider", "mock", "--run-id", "c",
                       "--out", str(runs), "--now", NOW, "--max-requests", "10"]) == 0
    cmp = compare(exp, runs / "c")
    assert cmp["units"] == 8 and cmp["agreement"] == 0  # mock answers UNDETERMINED everywhere
    assert cmp["llm_undetermined_rate"] == 1.0 and cmp["false_positive_on_human_pass"] == 0 and cmp["false_negative_on_human_violation"] == 0
    assert cmp["evidence_quote_valid_rate"] == 1.0 and cmp["api_failure_rate"] == 0 and cmp["caution"]
    assert "| U01 | AGN-04 |" in render_md(cmp)


def test_preflight_with_fake_client():
    ok = SimpleNamespace(models=SimpleNamespace(retrieve=lambda m: SimpleNamespace(id=m, display_name="Claude Opus 5.5")))
    assert AnthropicProvider(client=ok).preflight("claude-opus-5-5")["ok"] is True

    def boom(m):
        raise RuntimeError("no access")
    bad = SimpleNamespace(models=SimpleNamespace(retrieve=boom))
    r = AnthropicProvider(client=bad).preflight("claude-opus-5-5")
    assert r["ok"] is False and r["error"] == "API_ERROR"


def test_blind_form_matches_the_guideline_exp01_ran_with():
    """The form's guideline excerpts and version label are those of the guideline recorded in the
    EXP-01 runs (0.10), now archived. A newer ACTIVE guideline (0.11) never rewrites the frozen form."""
    reg = json.loads((ROOT / "data" / "sources" / "source_registry.json").read_text("utf-8"))
    used = {json.loads((EXP / "judge_runs" / r / "run.json").read_text("utf-8"))["guideline"] for r in ("EXP-01-run1", "EXP-01-run2")}
    assert used == {"qa-annotation-guideline-0.10"}
    src = next(s for s in reg["sources"] if s["source_id"] == "qa-annotation-guideline-0.10")
    assert src["status"] == "SUPERSEDED" and src["path"].startswith("docs/annotation/archive/")
    form = (EXP / "human_eval_form.md").read_text("utf-8")
    assert "평가자 가이드 0.10," in form
    guide = (ROOT / src["path"]).read_text("utf-8")
    sec = re.search(r"## 6\.7 [^\n]*\n.*?\n(?=## 6\.8)", guide, re.S).group(0)
    assert form.count(sec) == 2  # one excerpt per metric block, identical to the 0.10 text
