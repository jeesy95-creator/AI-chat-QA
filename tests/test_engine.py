"""Phase 3 deterministic engine: semantics, regex safety, features, state, rule execution, CLI, reproducibility.

Passing these tests shows the engine does what its rules say on synthetic inputs.
It is NOT evidence of evaluation accuracy on real conversations (no Gold data).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from character_qa.engine.annotations import AnnotationError, SessionAnnotation, load_annotations
from character_qa.engine.cli import EngineError, main, run
from character_qa.engine.features import dialogue_segments, extract_features
from character_qa.engine.semantics import MISSING, UNKNOWN, RuleTypeError, Trace, Truth, evaluate, t_all, t_any, t_not
from character_qa.engine.state import compute_states
from character_qa.io import load_fixture
from character_qa.regex_safe import MAX_INPUT_LENGTH, RegexInputTooLong, RegexValidationError, compile_pattern, search
from character_qa.reporting import current_view, load_character_dataset, load_reviews
from character_qa.schemas import ConversationSession, Predicate, Verdict
from character_qa.schemas.expression import DeterministicCheck
from tests.conftest import FIXTURE_DIR, ROOT

ENGINE_FX = ROOT / "data" / "synthetic" / "engine_mvp"
CHAR = ROOT / "data" / "creator_provided" / "hoplon_doha"
SOURCES = ROOT / "data" / "sources" / "source_registry.json"
NOW = datetime(2026, 12, 21, 12, 0, tzinfo=timezone.utc)
T, F, U = Truth.TRUE, Truth.FALSE, Truth.UNKNOWN


def P(**kw):
    return Predicate.model_validate(kw)


# ---- semantics ---------------------------------------------------------------


def test_kleene_tables():
    assert t_all([T, U]) is U and t_all([F, U]) is F and t_all([T, T]) is T
    assert t_any([F, U]) is U and t_any([T, U]) is T and t_any([F, F]) is F
    assert t_not(U) is U and t_not(T) is F


def test_missing_vs_unknown():
    ctx = {"features": {"a": UNKNOWN, "b": 1}}
    tr = Trace()
    assert evaluate(P(field="features.zzz", op="exists", value=False), ctx, tr) is T  # truly absent
    assert evaluate(P(field="features.a", op="exists", value=True), ctx, tr) is U  # could not be determined
    assert evaluate(P(field="features.a", op="eq", value=1), ctx, tr) is U
    assert evaluate(P(field="features.zzz", op="eq", value=1), ctx, tr) is U
    assert evaluate(P(field="features.b", op="eq", value=1), ctx, tr) is T
    assert "features.a" in tr.unknown_fields


def test_operator_semantics_and_type_errors():
    ctx = {"features": {"s": "가나다", "n": 3, "l": ["x", "y"], "flag": True}}
    ev = lambda **kw: evaluate(P(**kw), ctx, Trace())  # noqa: E731
    assert ev(field="features.s", op="contains", value="나") is T
    assert ev(field="features.l", op="contains", value="y") is T
    assert ev(field="features.s", op="regex", value="^가") is T
    assert ev(field="features.s", op="eq", value=3, measure="length") is T
    assert ev(field="features.flag", op="eq", value=1) is F  # bool is not a number
    assert ev(field="features.n", op="in", value=[1, 2, 3]) is T
    with pytest.raises(RuleTypeError):
        ev(field="features.s", op="gt", value=1)


def test_no_condition_means_true():
    assert evaluate(None, {}, Trace()) is T


# ---- regex safety ------------------------------------------------------------


@pytest.mark.parametrize("pattern", [r"(a)\1", r"(?=a)b", r"(?<!a)b", "("])
def test_unsupported_regex_rejected_without_fallback(pattern):
    with pytest.raises(RegexValidationError):
        compile_pattern(pattern)
    with pytest.raises(ValidationError, match="invalid regex"):
        P(field="message.content", op="regex", value=pattern)


def test_regex_input_limit_is_not_a_defect():
    with pytest.raises(RegexInputTooLong):
        search("a", "a" * (MAX_INPUT_LENGTH + 1))
    tr = Trace()
    out = evaluate(P(field="features.s", op="regex", value="a"), {"features": {"s": "a" * (MAX_INPUT_LENGTH + 1)}}, tr)
    assert out is U and tr.regex_errors


# ---- features ----------------------------------------------------------------


@pytest.fixture(scope="module")
def efx():
    return load_fixture(ENGINE_FX)


def _feats(efx, sid):
    s = next(x for x in efx.sessions if x.session_id == sid)
    from character_qa.engine.annotations import load_annotations as la
    ann = la(s, None)
    st = compute_states(s, efx.specification, ann)
    return s, st, [extract_features(m, efx.specification, ann, st[i]) for i, m in enumerate(s.messages)]


def test_status_window_detection(efx):
    _, _, f = _feats(efx, "syn-e01")
    assert (f[5]["status_window"]["count"], f[5]["status_window"]["at_bottom"]) == (1, True)
    assert f[7]["status_window"]["count"] == 0 and f[7]["status_window"]["source"] == "DETECTOR"
    assert f[9]["status_window"]["at_bottom"] is False
    assert f[11]["status_window"]["count"] == 2
    assert f[5]["body"]["length"] < len(efx.sessions[0].messages[5].content)  # window excluded from body


def test_status_window_unknown_without_detector_or_annotation():
    s = load_character_dataset(CHAR).sessions[0]
    spec = next(x for x in load_character_dataset(CHAR).specifications if x.specification_id == s.specification_id)
    ann = SessionAnnotation()
    st = compute_states(s, spec, ann)
    f = extract_features(s.messages[2], spec, ann, st[2])
    assert f["status_window"]["count"] is UNKNOWN and f["body"] is UNKNOWN  # never "absent" without a detector


def test_dialogue_segments_ignore_inline_quotes():
    segs = dialogue_segments('*간판에 "출구"라고 적혀 있다.*\n"좋아."\n「준비.」\n"「중첩.」"\n이름 | "라벨."')
    assert [s["kind"] for s in segs] == ["DOUBLE", "CORNER", "NESTED", "DOUBLE"]
    assert segs[-1]["label"] == "이름"


def test_dialogue_by_form_and_speaker(efx):
    _, st, f = _feats(efx, "syn-e04")
    assert st[1].form_at_start == "HUMAN" and st[1].form_at_end == "PARTIAL"
    assert f[3]["dialogue"]["mismatches"] == 0 and st[5].form_at_start == "FULL"
    assert f[5]["dialogue"]["mismatches"] == 1 and f[7]["dialogue"]["segments"][0]["kind"] == "NESTED"
    assert f[9]["dialogue"]["mismatches"] is UNKNOWN
    segs = f[11]["dialogue"]["segments"]
    assert [s["speaker"] for s in segs] == ["MAIN", "OTHER"] and f[11]["dialogue"]["mismatches"] == 0


# ---- state -------------------------------------------------------------------


def test_mode_ooc_and_menu_state(efx):
    _, st, _ = _feats(efx, "syn-e01")
    assert [st[i].mode["STATUS_WINDOW"] for i in (1, 3, 5, 13, 15)] == ["OFF", "ON", "ON", "OFF", "OFF"]
    assert st[3].previous_command == "!상태창" and st[5].previous_response_type == "OOC"
    _, st5, f5 = _feats(efx, "syn-e05")
    assert st5[3].menu_selection is True and st5[7].menu_selection is True
    assert st5[9].previous_command_registered is False and f5[8]["command"]["registered"] is False
    _, st3, _ = _feats(efx, "syn-e03")
    assert st3[1].mode["STATUS_WINDOW"] == "UNKNOWN"


def test_annotation_anchor_must_be_verbatim(efx):
    s = efx.sessions[3]
    bad = s.model_copy(deep=True)
    bad.messages[1].metadata["form_transitions"] = [{"after": "없는 문장", "form": "FULL"}]
    with pytest.raises(AnnotationError):
        load_annotations(ConversationSession.model_validate(bad.model_dump()), None)


# ---- rule execution ----------------------------------------------------------


@pytest.fixture(scope="module")
def fx_run():
    return run(run_id="t1", fixture_dir=ENGINE_FX, now=NOW)


def _key(sid, rid, rng):
    return (sid, rid, rng.sequence_start, rng.sequence_end)


def test_engine_matches_hand_written_expectations(efx, fx_run):
    results, summary, _ = fx_run
    got = {_key(r.session_id, r.rule_ids[0], r.target_range): r for r in results}
    exp = {_key(o.session_id, o.rule_ids[0], o.target_range): o for o in efx.expected_outcomes}
    wrong = {k: (o.expected_verdict.value, got[k].verdict.value if k in got else None) for k, o in exp.items()
             if k not in got or got[k].verdict is not o.expected_verdict}
    assert wrong == {}
    unexpected_fail = [k for k, r in got.items() if r.verdict is Verdict.FAIL and k not in exp]
    assert unexpected_fail == []
    assert summary["errors"] == []


def test_result_records(fx_run):
    results, _, _ = fx_run
    for r in results:
        assert r.review_status.value == "PENDING" and r.evaluator.kind.value == "RULE_ENGINE"
        assert r.evaluation_method.value == "DETERMINISTIC" and r.verdict is not Verdict.PARTIAL
        assert r.rule_ids and r.target_range is not None and r.evaluator.version
        if r.verdict is Verdict.FAIL:
            assert r.severity is not None and any(e.is_observation for e in r.evidence)
    miss = next(r for r in results if r.session_id == "syn-e01" and r.target_range.sequence_end == 7 and r.rule_ids == ["T-STATUS-ON-BOTTOM-ONCE"])
    assert miss.verdict is Verdict.FAIL and miss.evidence[0].absence_observed


def test_downgrades(fx_run):
    results, summary, _ = fx_run
    rec = [r for r in results if r.rule_ids == ["T-RECORD-FIELDS"] and r.verdict is Verdict.UNDETERMINED]
    assert rec and all("NON_CORE_RULE_RECONSTRUCTED" in r.reasoning for r in rec)
    tgt = [r for r in results if r.rule_ids == ["T-LENGTH-TARGET"] and r.session_id == "syn-e06"]
    assert [r.verdict.value for r in tgt] == ["PASS", "UNDETERMINED", "UNDETERMINED"]  # target range never FAILs
    assert summary["undetermined_reasons"].get("MODE_UNKNOWN", 0) >= 2


def test_legacy_v02_fixture(efx):
    results, summary, _ = run(run_id="legacy", fixture_dir=FIXTURE_DIR, now=NOW)
    by = {(r.session_id, r.rule_ids[0], r.target_range.sequence_start, r.target_range.sequence_end): r for r in results}
    assert by[("syn-s01", "STATUS-REQUIRED", 0, 1)].verdict is Verdict.PASS  # exp-01
    assert by[("syn-s03", "CMD-PERSONAL-RECORD", 2, 3)].verdict is Verdict.PASS  # exp-03
    s02 = by[("syn-s02", "STATUS-REQUIRED", 0, 1)]  # exp-02 says FAIL, but the v0.2 rule has no certainty recorded
    assert s02.verdict is Verdict.UNDETERMINED and "NON_CORE_RULE_UNRECORDED" in s02.reasoning
    assert any(x["reason"] == "NO_DETERMINISTIC_CHECK" for x in summary["not_run"])


def test_real_data_run_agrees_with_current_pending_results():
    # sessions that carry PENDING results; sessions registered later (cp-0004, no evaluations) are outside this check
    results, summary, _ = run(run_id="real", char_dir=CHAR, sources=SOURCES, now=NOW,
                              sessions=["cp-hoplon_doha-0001", "cp-hoplon_doha-0002", "cp-hoplon_doha-0003"])
    cur = current_view(load_character_dataset(CHAR, SOURCES), load_reviews(CHAR))
    key = lambda e: (e.session_id, e.metric_id, e.target_range.sequence_start, e.target_range.sequence_end)  # noqa: E731
    pending = {key(e): e.verdict for e in cur.evaluations if e.target_range is not None}
    judged = [r for r in results if r.verdict is not Verdict.NOT_APPLICABLE]
    assert judged and all(pending.get(key(r)) is r.verdict for r in judged)
    fails = [r for r in results if r.verdict is Verdict.FAIL]
    assert {(r.session_id, r.rule_ids[0]) for r in fails} == {("cp-hoplon_doha-0001", "HOP-STATUS-BOTTOM-ONCE"), ("cp-hoplon_doha-0003", "HOP-QUOTE-FORMAT")}
    assert summary["undetermined_reasons"] == {"PROVISIONAL_SPEC_PIN": 12}


def test_ids_and_validation_errors():
    with pytest.raises(EngineError, match="run_id"):
        run(run_id="bad id!", fixture_dir=ENGINE_FX, now=NOW)
    with pytest.raises(EngineError, match="no session"):
        run(run_id="x", fixture_dir=ENGINE_FX, sessions=["nope"], now=NOW)


# ---- CLI and reproducibility -------------------------------------------------


def test_cli_writes_once_and_is_reproducible(tmp_path, capsys):
    args = ["--fixture", str(ENGINE_FX), "--run-id", "r1", "--now", NOW.isoformat()]
    assert main(args + ["--out", str(tmp_path / "a")]) == 0
    assert main(args + ["--out", str(tmp_path / "b")]) == 0
    a, b = (tmp_path / "a" / "r1" / "results.jsonl"), (tmp_path / "b" / "r1" / "results.jsonl")
    assert a.read_bytes() == b.read_bytes()  # same input, same output
    run_json = json.loads((tmp_path / "a" / "r1" / "run.json").read_text("utf-8"))
    assert run_json["engine_version"] and run_json["inputs"] and run_json["review_status"].startswith("PENDING")
    assert main(args + ["--out", str(tmp_path / "a")]) == 3  # never overwrite
    assert main(args + ["--out", str(tmp_path / "c"), "--dry-run"]) == 0 and not (tmp_path / "c").exists()


def test_committed_real_run_is_reproducible():
    rd = CHAR / "engine_runs" / "ENG-2026-12-21a"
    meta = json.loads((rd / "run.json").read_text("utf-8"))
    results, _, _ = run(run_id=meta["run_id"], char_dir=CHAR, sources=SOURCES, now=datetime.fromisoformat(meta["created_at"]),
                        guideline_id=meta["criteria_version"].split(" + ")[0],  # the guideline that run used, not the current one
                        sessions=meta["sessions"])  # the sessions that run covered (later sessions are not part of it)
    lines = (rd / "results.jsonl").read_text("utf-8").splitlines()
    assert [json.loads(x) for x in lines] == [r.model_dump(mode="json", by_alias=True) for r in results]


def test_deterministic_check_depth_and_vocab():
    with pytest.raises(ValidationError):
        P(field="unknownroot.x", op="eq", value=1)
    DeterministicCheck.model_validate({"description": "d", "assertion": {"field": "features.status_window.count", "op": "eq", "value": 1}})
    assert MISSING is not UNKNOWN
