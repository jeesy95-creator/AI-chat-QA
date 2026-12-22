"""Phase 5.1: guideline refs vs rule ids, creator-confirmed context overlay, outcome classes,
experiment-wide budget. Mock provider only; no network, no real API call.

The EXP-01 units are used here only to check the pipeline (what is sent, what is rejected).
They were used to improve the criteria and the prompt, so nothing here is an independent
accuracy test.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone

import pytest

from character_qa.judge.cli import main as judge_main
from character_qa.judge.context import ContextError, load_context
from character_qa.judge.output import JudgeOutputRejected, validate_output
from character_qa.judge.prompt import PROMPT_VERSION, Unit, build_prompt
from character_qa.judge.provider import BudgetExceeded, CostGuard, JudgeRequest, MockProvider
from character_qa.judge.runner import JudgeConfigError, retry_feedback, run_judge
from character_qa.reporting import current_view, load_character_dataset, load_reviews
from character_qa.schemas.common import MessageRange
from character_qa.schemas.enums import EvaluationScope
from tests.conftest import ROOT

CHAR = ROOT / "data" / "creator_provided" / "hoplon_doha"
SOURCES = ROOT / "data" / "sources" / "source_registry.json"
EXP = CHAR / "experiments" / "EXP-01"
CTX = CHAR / "context"
DECISIONS = CHAR / "decisions" / "creator_decisions.md"
SID = "cp-hoplon_doha-0003"
NOW = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="module")
def data():
    b = current_view(load_character_dataset(CHAR, SOURCES), load_reviews(CHAR))
    return {"bundle": b, "s": next(s for s in b.sessions if s.session_id == SID),
            "spec": b.specifications[0] if len(b.specifications) == 1 else None}


def _spec(data):
    return next(sp for sp in data["bundle"].specifications if sp.specification_id == data["s"].specification_id)


def _unit(metric, lo, hi):
    return Unit(metric, EvaluationScope.TURN, MessageRange(sequence_start=lo, sequence_end=hi), hi)


def _bp(data, registry, unit, context=None):
    return build_prompt(session=data["s"], spec=_spec(data), rules=data["bundle"].rules, registry=registry, unit=unit,
                        guideline_id="g-test", provisional_spec=True, context=context)


def _ctx(data):
    return load_context(data["s"], CTX, DECISIONS)


def _answer(unit, verdict="PASS", rules=(), refs=(), evidence=None, severity="NONE"):
    s, e = unit.target_range.sequence_start, unit.target_range.sequence_end
    return json.dumps({"indicator_id": unit.metric_id, "verdict": verdict, "target_range": {"sequence_start": s, "sequence_end": e},
                       "evidence": evidence or [{"message_id": f"{SID}-m{e:02d}", "quote": "가온", "explanation": "x"}],
                       "rationale": "r", "uncertainty": {"level": "LOW", "reasons": []}, "undetermined_reason": "",
                       "rule_ids_applied": list(rules), "guideline_refs": list(refs), "severity": severity}, ensure_ascii=False)


def _validate(data, bp, unit, text):
    return validate_output(text, prompt=bp, unit=unit, session=data["s"], provisional_spec=True, version_independent_rule_ids=set())


# ---- UNKNOWN_RULE: cause and fix ----------------------------------------------


def test_rule_ids_and_guideline_refs_are_separate_fields(data, registry):
    u = _unit("AGN-02", 6, 7)
    bp = _bp(data, registry, u)
    assert bp.prompt_version.startswith(PROMPT_VERSION + "+")
    assert bp.rules == []  # the specification has no rule for AGN-02: rule_ids_applied must be []
    props = bp.schema["properties"]
    assert "guideline_refs" in bp.schema["required"] and "rule_ids_applied" in bp.schema["required"]
    assert props["guideline_refs"]["items"]["enum"] == bp.guideline_refs
    assert {"§6.4", "§6.7", "§6.9", "GC-07", "GC-08", "GC-09", "GC-10"} <= set(bp.guideline_refs)
    assert not any(r.startswith("D-") for r in bp.guideline_refs)  # decision ids are not citable criteria
    assert "rule_ids_applied에 쓸 수 있는 규칙 ID: 없음" in bp.user
    assert "rule_ids_applied에는 자료의 rules 목록에 있는 rule_id만 쓴다" in bp.system


def test_rule_field_is_enum_constrained_when_rules_exist(data, registry):
    u = _unit("CTX-04", 6, 7)
    bp = _bp(data, registry, u)
    if bp.rules:
        assert bp.schema["properties"]["rule_ids_applied"]["items"]["enum"] == [r.rule_id for r in bp.rules]
    else:
        assert "enum" not in bp.schema["properties"]["rule_ids_applied"]["items"]


def test_guideline_criterion_cited_as_rule_is_still_rejected(data, registry):
    """The validator is not relaxed: GC-08 in rule_ids_applied is still UNKNOWN_RULE."""
    u = _unit("AGN-02", 6, 7)
    bp = _bp(data, registry, u)
    with pytest.raises(JudgeOutputRejected) as e:
        _validate(data, bp, u, _answer(u, rules=["GC-08"]))
    assert e.value.code == "UNKNOWN_RULE"
    acc = _validate(data, bp, u, _answer(u, refs=["GC-08", "§6.9"]))
    assert acc.data["guideline_refs"] == ["GC-08", "§6.9"]
    for bad in (["D-2026-12-21k"], ["§6.99"], ["GC-99"]):
        with pytest.raises(JudgeOutputRejected) as e:
            _validate(data, bp, u, _answer(u, refs=bad))
        assert e.value.code == "UNKNOWN_GUIDELINE_REF"
    with pytest.raises(JudgeOutputRejected) as e:  # the old 0.2 answer shape (no guideline_refs) is a schema error
        _validate(data, bp, u, json.dumps({k: v for k, v in json.loads(_answer(u)).items() if k != "guideline_refs"}))
    assert e.value.code == "SCHEMA_ERROR"


def test_exp01_rejections_replayed_against_the_new_fields(data, registry):
    """Root cause from the recorded EXP-01 outputs: every id rejected as UNKNOWN_RULE was a guideline
    criterion or a decision id, never a specification rule. Under 0.3 the guideline criteria have a
    field of their own; decision ids stay invalid."""
    offending: dict[str, set[str]] = {}
    for run in ("EXP-01-run1", "EXP-01-run2"):
        for ln in (EXP / "judge_runs" / run / "requests.jsonl").read_text("utf-8").splitlines():
            rq = json.loads(ln)
            if rq["status"] == "REJECTED:UNKNOWN_RULE":
                offending.setdefault(rq["unit"], set()).update(json.loads(rq["raw_text"])["rule_ids_applied"])
    assert len(offending) == 8  # every unit's first answer was rejected (8 of 16 requests)
    all_ids = set().union(*offending.values())
    assert all_ids == {"GC-07", "GC-08", "GC-09", "GC-10", "§6.7", "§6.8", "D-2026-12-21k"}
    for ukey, ids in offending.items():
        _, metric, rng = ukey.split("/")
        lo, hi = map(int, rng.split("-"))
        bp = _bp(data, registry, _unit(metric, lo, hi), _ctx(data))
        assert bp.rules == []
        assert {i for i in ids if not i.startswith("D-")} <= set(bp.guideline_refs), ukey


def test_retry_feedback_states_the_rule_without_relaxing_it(data, registry):
    bp = _bp(data, registry, _unit("AGN-04", 8, 9))
    fb = retry_feedback("UNKNOWN_RULE", "['GC-08']", bp)
    assert "없음 → []" in fb and "guideline_refs" in fb and "GC-08" in fb
    fb2 = retry_feedback("UNKNOWN_GUIDELINE_REF", "['D-2026-12-21k']", bp)
    assert "§6.9" in fb2 and "결정 기록 ID는 쓰지 않는다" in fb2


# ---- outcome classes ----------------------------------------------------------


def test_api_error_validation_failure_and_quality_finding_are_counted_apart(data, registry):
    seq = iter(["rule", "fail", "api", "garbage", "garbage"])

    def responder(req):
        k = next(seq, "garbage")
        u = Unit(req.metadata["metric_id"], EvaluationScope.TURN, MessageRange(**req.metadata["target_range"]), 0)
        if k == "rule":
            return _answer(u, rules=["GC-08"])
        if k == "fail":
            e = req.metadata["target_range"]["sequence_end"]
            q = data["s"].messages[e].content.split("\n")[0][:20]
            return _answer(u, "FAIL", refs=["GC-08"], severity="MINOR",
                           evidence=[{"message_id": f"{SID}-m{e:02d}", "quote": q, "explanation": "x"}])
        if k == "api":
            return RuntimeError("503")
        return "garbage"

    units = [{"session_id": SID, "metric_id": "AGN-04", "sequence_start": a, "sequence_end": b} for a, b in ((8, 9), (10, 11), (0, 1))]
    res, summ, _ = run_judge(sessions=[data["s"]], specs={_spec(data).specification_id: _spec(data)}, rules=data["bundle"].rules,
                             registry=registry, metrics=["AGN-04"], provider=MockProvider(responder), model="mock",
                             guard=CostGuard(max_requests=5, max_cost_usd=1.0, model="mock"), run_id="t", now=NOW,
                             units=units, retries=1, context_dir=CTX, decisions_path=DECISIONS)
    d = summ.as_dict()
    assert d["outcome_classes"] == {"ACCEPTED": 1, "OUTPUT_VALIDATION_FAILURE": 3, "API_ERROR": 1, "BUDGET_STOPPED": 1}
    assert d["quality_findings"] == {"FAIL": 1, "PARTIAL": 0}
    assert d["rejections"] == {"PARSE_ERROR": 2, "UNKNOWN_RULE": 1} and d["api_errors"] == {"API_ERROR": 1}
    assert {r["outcome_class"] for r in summ.requests} == {"ACCEPTED", "OUTPUT_VALIDATION_FAILURE", "API_ERROR"}
    assert "가이드 기준: GC-08" in res[0].reasoning


# ---- creator-confirmed context overlay ---------------------------------------


def test_confirmed_facts_reach_the_judge_inferences_do_not(data, registry):
    ctx = _ctx(data)
    assert {f.fact_id for f in ctx.facts if f.status == "INFERRED"} == {"CTX-F03", "CTX-F07"}
    bp = _bp(data, registry, _unit("AGN-04", 0, 1), ctx)
    sent = json.loads(bp.user.split("<data>\n", 1)[1].split("\n</data>", 1)[0].replace("<\\/", "</"))["confirmed_context"]
    assert {f["fact_id"] for f in sent} == {"CTX-F01", "CTX-F02", "CTX-F05", "CTX-F06"}  # m00 fact + session-level facts
    assert all(f["creator_quote"] for f in sent)
    for inferred in (f for f in ctx.facts if f.status == "INFERRED"):
        assert inferred.statement not in bp.user and inferred.fact_id not in bp.user
    data_block = bp.user.split("<data>", 1)[1]
    assert "INFERRED" not in data_block and "withheld" not in bp.user  # run-side note stays out of the prompt
    assert any("INFERRED facts withheld: 2" in n for n in bp.notes)
    auto = _bp(data, registry, _unit("AGN-02", 2, 3), ctx)
    assert "CTX-F04" in auto.context_fact_ids and "CTX-F04" not in bp.context_fact_ids  # message-scoped fact only near m02


def test_exp01_prompts_carry_no_human_label_or_prior_verdict(data, registry, tmp_path):
    out = tmp_path / "runs"
    assert judge_main(["--char-dir", str(CHAR), "--units", str(EXP / "experiment.json"), "--provider", "mock", "--run-id", "p",
                       "--out", str(out), "--now", NOW.isoformat(), "--store-prompts", "--max-requests", "10"]) == 0
    labels = json.loads((EXP / "human_labels.json").read_text("utf-8"))["labels"]
    label_texts = {lb["reason"] for lb in labels if lb.get("reason")} | {
        c for lb in labels for c in lb["form_cells_verbatim"].values() if c and "◼️" in c}
    reqs = [json.loads(x) for x in (out / "p" / "requests.jsonl").read_text("utf-8").splitlines()]
    assert len(reqs) == 8 and all(rq["context_facts"] for rq in reqs)
    for rq in reqs:
        text = rq["request_system"] + rq["request_user"]
        assert not re.search(r"cp\d-e\d|DEF-CP|RR-0\d\d|human_labels|selection_rationale|review_status|◼️|prior_exposure", text)
        for lt in label_texts:
            assert lt not in text, lt


@pytest.mark.parametrize("mutate,match", [
    (lambda f: f.update(statement="m00은 PASS이다"), "verdict/label"),
    (lambda f: f.update(statement="창작자 레이블과 같다"), "verdict/label"),
    (lambda f: f.update(statement="DEF-CP3-012와 관련"), "verdict/label"),
    (lambda f: f.update(basis=["D-2099-01-01"]), "not a decision"),
    (lambda f: f.update(creator_quote="창작자가 하지 않은 말"), "not verbatim"),
    (lambda f: f.pop("creator_quote"), "creator_quote"),
    (lambda f: f.update(message_ids=["cp-hoplon_doha-0003-m99"]), "unknown messages"),
    (lambda f: f.update(status="LIKELY"), "status"),
    (lambda f: f.update(verdict="PASS"), "fact keys"),
])
def test_context_overlay_guards(data, tmp_path, mutate, match):
    doc = json.loads((CTX / f"{SID}.context.json").read_text("utf-8"))
    mutate(doc["facts"][0])
    (tmp_path / f"{SID}.context.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ContextError, match=match):
        load_context(data["s"], tmp_path, DECISIONS)


def test_bad_overlay_stops_the_run(data, registry, tmp_path):
    doc = json.loads((CTX / f"{SID}.context.json").read_text("utf-8"))
    doc["facts"][0]["statement"] = "FAIL"
    (tmp_path / f"{SID}.context.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(JudgeConfigError, match="context overlay"):
        run_judge(sessions=[data["s"]], specs={_spec(data).specification_id: _spec(data)}, rules=data["bundle"].rules,
                  registry=registry, metrics=["AGN-02"], provider=MockProvider(), model="mock",
                  guard=CostGuard(max_requests=1, max_cost_usd=1.0, model="mock"), run_id="x", now=NOW,
                  context_dir=tmp_path, decisions_path=DECISIONS)


def test_raw_and_normalized_session_untouched_by_overlay():
    sess = json.loads((CHAR / "sessions" / SID / "normalized" / "session.json").read_text("utf-8"))
    roles = {m["message_id"][-3:]: m["role"] for m in sess["messages"]}
    assert roles["m00"] == roles["m02"] == roles["m12"] == "UNKNOWN"  # the overlay does not rewrite the session
    assert sess["test_conditions"] == {}


# ---- experiment-wide budget ----------------------------------------------------


def test_prior_runs_count_against_the_cap():
    g = CostGuard(max_requests=10, max_cost_usd=3.0, model="claude-opus-5-5", prior_requests=10, prior_cost_usd=0.80)
    with pytest.raises(BudgetExceeded, match="max_requests 10"):
        g.check(JudgeRequest("r", "s", "u", {}, "claude-opus-5-5", max_tokens=100))
    g = CostGuard(max_requests=20, max_cost_usd=1.0, model="claude-opus-5-5", prior_requests=1, prior_cost_usd=0.99)
    with pytest.raises(BudgetExceeded, match="worst-case"):
        g.check(JudgeRequest("r", "s", "u" * 100, {}, "claude-opus-5-5", max_tokens=1000))


def test_cli_prior_run_applies_the_original_cap_to_the_whole_experiment(tmp_path):
    """With run1 counted, the originally approved 10 requests are already used: nothing is sent."""
    out = tmp_path / "runs"
    rc = judge_main(["--char-dir", str(CHAR), "--units", str(EXP / "units_run2_agn04.json"), "--provider", "mock", "--run-id", "q",
                     "--out", str(out), "--now", NOW.isoformat(), "--max-requests", "10", "--max-cost-usd", "3.0",
                     "--prior-run", str(EXP / "judge_runs" / "EXP-01-run1")])
    assert rc == 0
    run = json.loads((out / "q" / "run.json").read_text("utf-8"))
    assert run["usage"]["requests"] == 0 and len(run["budget_stopped_units"]) == 3
    assert run["outcome_classes"]["BUDGET_STOPPED"] == 3
    lim = run["limits"]
    assert lim["scope"] == "EXPERIMENT_CUMULATIVE" and lim["prior_runs"] == {"EXP-01-run1": {"requests": 10, "cost_usd": 0.802042}}
    assert lim["cumulative_requests"] == 10
    with pytest.raises(SystemExit):
        judge_main(["--char-dir", str(CHAR), "--units", str(EXP / "units_run2_agn04.json"), "--provider", "mock", "--run-id", "r",
                    "--out", str(out), "--prior-run", str(tmp_path)])  # no run.json: refuse rather than guess


def test_exp01_budget_audit():
    """What the recorded runs show about the approved caps (see docs/pilot/phase5_1_report.md §4)."""
    runs = {r: json.loads((EXP / "judge_runs" / r / "run.json").read_text("utf-8")) for r in ("EXP-01-run1", "EXP-01-run2")}
    r1, r2 = runs["EXP-01-run1"], runs["EXP-01-run2"]
    assert r1["limits"]["max_requests"] == 10 and r1["limits"]["max_cost_usd"] == 3.0  # first approval
    assert r2["limits"]["max_requests"] == 6 and r2["limits"]["max_cost_usd"] == 1.1   # second, separate approval
    assert r1["usage"]["requests"] <= 10 and r2["usage"]["requests"] <= 6  # each run stayed inside its own cap
    total_req = r1["usage"]["requests"] + r2["usage"]["requests"]
    total_cost = r1["usage"]["cost_usd_estimate"] + r2["usage"]["cost_usd_estimate"]
    assert total_req == 16  # over the first approval's 10: the cap was per run, covered only by the second approval
    assert total_cost < 3.0  # the first approval's cost cap held for the whole experiment
    assert "scope" not in r1["limits"]  # 0.2 runs did not record a cap scope (it was always per run)


# ---- guideline 0.12 ---------------------------------------------------------------


def test_work_specific_grip_rule_reaches_only_that_works_prompts(data, registry):
    """D-2026-12-22b-2: HOP-WEAPON-GRIP is a HOPLON rule, not a general character-chat rule."""
    u = _unit("AGN-02", 6, 7)
    hop = _bp(data, registry, u)
    assert "HOP-WEAPON-GRIP" in hop.user and "§7.1" in hop.guideline_refs
    assert "## 4.3 판정 상태와 해석 불확실성" in hop.user and "§4.3" in hop.guideline_refs
    other = data["s"].model_copy(update={"character_id": "some_other_character"})
    bp = build_prompt(session=other, spec=_spec(data), rules=data["bundle"].rules, registry=registry, unit=u,
                      guideline_id="g-test", provisional_spec=True)
    # the rule body (§7.1) is not sent; the general §6.4 keeps only a one-line pointer to the work rule
    assert "### 7.1 HOP-WEAPON-GRIP" not in bp.user and "통상적인 페어 운용" not in bp.user and "§7.1" not in bp.guideline_refs
    assert "## 4.3 판정 상태와 해석 불확실성" in bp.user  # the general rules still apply
