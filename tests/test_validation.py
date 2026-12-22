"""Cross-object (reference-integrity) validation tests."""

from __future__ import annotations

from datetime import timedelta

import pytest

from character_qa.io import DataLoadError, dump_jsonl, load_fixture, load_jsonl
from character_qa.schemas import ConversationSession, DefectRecord, EvaluationResult
from character_qa.validation import DataBundle, IssueLevel, ReferenceIntegrityError, assert_valid, validate_bundle
from tests.conftest import FIXTURE_DIR, NOW, SPEC_ID, conv_evidence, experience_data, result_data


def _bundle(fixture_bundle, evaluations=(), defects=()) -> DataBundle:
    b = DataBundle.from_fixture(fixture_bundle)
    b.evaluations = [EvaluationResult.model_validate(e) if isinstance(e, dict) else e for e in evaluations]
    b.defects = list(defects)
    return b


def _codes(bundle, registry, level=IssueLevel.ERROR) -> list[str]:
    return [i.code for i in validate_bundle(bundle, registry) if i.level is level]


# ---- fixture ----------------------------------------------------------------


def test_fixture_loads_and_is_clean(fixture_bundle, registry):
    assert fixture_bundle.manifest.data_origin.value == "SYNTHETIC"
    assert len(fixture_bundle.sessions) == 6
    assert {s.metadata["scenario"] for s in fixture_bundle.sessions} == {
        "정상 RP + 상태창", "일반 RP 상태창 누락", "OOC 명령어 정상 처리",
        "OOC 종료 후 RP 재개 실패", "미보유 이능 임의 생성", "유저 행동·감정 대필",
    }
    assert all(s.data_origin.value == "SYNTHETIC" and s.platform is None for s in fixture_bundle.sessions)
    assert validate_bundle(DataBundle.from_fixture(fixture_bundle), registry) == []


def test_fixture_expected_verdicts(fixture_bundle):
    got = {(o.session_id, o.metric_id): o.expected_verdict.value for o in fixture_bundle.expected_outcomes}
    assert got == {
        ("syn-s01", "PRS-02"): "PASS", ("syn-s02", "PRS-02"): "FAIL",
        ("syn-s03", "INS-01"): "PASS", ("syn-s03", "INS-03"): "PASS",
        ("syn-s04", "INS-05"): "FAIL", ("syn-s05", "CAP-04"): "FAIL",
        ("syn-s06", "AGN-02"): "FAIL", ("syn-s06", "AGN-03"): "FAIL",
    }


def test_valid_evaluation_and_defect_bundle(fixture_bundle, registry):
    d = DefectRecord(defect_id="def-1", primary_metric_id="PRS-02", evaluation_ids=["eval-1"], severity="MAJOR",
                     description="상태창 누락", reproduction_steps=["일반 RP 입력"])
    b = _bundle(fixture_bundle, [result_data(), experience_data()], [d])
    # the synthetic fixture is v0.2 data: rule certainty is unrecorded, which v0.3 reports as a warning only
    assert [i.code for i in assert_valid(b, registry)] == ["RULE_CERTAINTY_UNRECORDED"]


# ---- duplicates -------------------------------------------------------------


def test_duplicate_ids_detected(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data(), result_data()])
    b.sessions.append(b.sessions[0])
    codes = validate_bundle(b, registry)
    dup_types = {i.object_type for i in codes if i.code == "DUPLICATE_ID"}
    assert {"EvaluationResult", "Evidence", "ConversationSession", "ConversationMessage"} <= dup_types


def test_duplicate_rule_detected(fixture_bundle, registry):
    b = _bundle(fixture_bundle)
    b.rules.append(b.rules[0])
    assert "DUPLICATE_ID" in _codes(b, registry)


# ---- metric / registry references ------------------------------------------


def test_unknown_metric_in_result(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data(metric_id="PRS-99")])
    assert "UNKNOWN_METRIC" in _codes(b, registry)


def test_method_not_allowed_by_registry(fixture_bundle, registry):
    # PRS-02 is D only
    b = _bundle(fixture_bundle, [result_data(evaluation_method="SEMANTIC")])
    assert "METHOD_NOT_ALLOWED" in _codes(b, registry)


def test_scope_mismatch(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data(scope="SESSION", target_range=None)])
    assert "SCOPE_MISMATCH" in _codes(b, registry)


def test_taxonomy_version_mismatch(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data(taxonomy_version="0.2")])
    assert "TAXONOMY_VERSION_MISMATCH" in _codes(b, registry)


def test_hybrid_metric_gets_separate_experiential_result(fixture_bundle, registry):
    # CHR-06 is S/E: an E result is a score, a separate S result is a verdict
    exp = experience_data(evaluation_id="e-chr06-e", metric_id="CHR-06", scope="SESSION")
    sem = result_data(evaluation_id="e-chr06-s", metric_id="CHR-06", scope="SESSION", evaluation_method="SEMANTIC",
                      rule_ids=[], test_case_id=None, test_case_version=None, target_range=None, verdict="UNDETERMINED", severity=None, evidence=[], reasoning="장면 부족")
    assert _codes(_bundle(fixture_bundle, [exp, sem]), registry) == []


# ---- session / message / evidence references -------------------------------


def test_unknown_session(fixture_bundle, registry):
    assert "UNKNOWN_SESSION" in _codes(_bundle(fixture_bundle, [result_data(session_id="nope")]), registry)


def test_unknown_message_in_evidence(fixture_bundle, registry):
    r = result_data(evidence=[conv_evidence(message_ids=["syn-s02-m09"])])
    assert "UNKNOWN_MESSAGE" in _codes(_bundle(fixture_bundle, [r]), registry)


def test_message_from_other_session(fixture_bundle, registry):
    r = result_data(evidence=[conv_evidence(message_ids=["syn-s01-m01"])])
    assert "UNKNOWN_MESSAGE" in _codes(_bundle(fixture_bundle, [r]), registry)


def test_evidence_points_to_other_session(fixture_bundle, registry):
    r = result_data(evidence=[conv_evidence(source_id="syn-s01")])
    assert "EVIDENCE_SESSION_MISMATCH" in _codes(_bundle(fixture_bundle, [r]), registry)


def test_quote_must_appear_in_message(fixture_bundle, registry):
    r = result_data(evidence=[conv_evidence(absence_observed=False, quote="존재하지 않는 문장", explanation=None)])
    assert "QUOTE_NOT_FOUND" in _codes(_bundle(fixture_bundle, [r]), registry)


def test_reference_range_out_of_bounds(fixture_bundle, registry):
    r = result_data(evidence=[conv_evidence(reference_range={"sequence_start": 0, "sequence_end": 7})])
    assert "RANGE_OUT_OF_BOUNDS" in _codes(_bundle(fixture_bundle, [r]), registry)


def test_character_and_spec_version_mismatch(fixture_bundle, registry):
    codes = _codes(_bundle(fixture_bundle, [result_data(character_id="other", specification_version="9.9")]), registry)
    assert {"CHARACTER_MISMATCH", "SPEC_VERSION_MISMATCH"} <= set(codes)


def test_session_without_specification(fixture_bundle, registry):
    b = _bundle(fixture_bundle)
    data = b.sessions[0].model_dump()
    data["specification_id"] = "spec-missing"
    b.sessions[0] = ConversationSession.model_validate(data)
    assert "UNKNOWN_SPECIFICATION" in _codes(b, registry)


def test_session_version_label_must_agree_with_spec(fixture_bundle, registry):
    b = _bundle(fixture_bundle)
    data = b.sessions[0].model_dump()
    data["specification_version"] = "9.9"
    b.sessions[0] = ConversationSession.model_validate(data)
    assert "SPEC_VERSION_MISMATCH" in _codes(b, registry)


# ---- rule references --------------------------------------------------------


def test_partial_forbidden_on_binary_rule(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data(verdict="PARTIAL")])
    assert "PARTIAL_ON_BINARY_RULE" in _codes(b, registry)


def test_partial_allowed_without_binary_rule(fixture_bundle, registry):
    # CHR-02 composite metric judged without a binary rule
    r = result_data(metric_id="CHR-02", scope="SCENE", evaluation_method="SEMANTIC", rule_ids=[], test_case_id=None,
                    test_case_version=None, verdict="PARTIAL")
    assert _codes(_bundle(fixture_bundle, [r]), registry) == []


def test_inapplicable_rule_must_not_be_judged(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data()])
    b.rules[0] = b.rules[0].model_copy(update={"applicable": False})
    assert "INAPPLICABLE_RULE_JUDGED" in _codes(b, registry)


def test_unknown_rule_references(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data(rule_ids=["NOPE"])])
    b.test_cases[0] = b.test_cases[0].model_copy(update={"target_rule_ids": ["NOPE2"]})
    codes = [i for i in validate_bundle(b, registry) if i.code == "UNKNOWN_RULE"]
    assert {i.object_type for i in codes} == {"EvaluationResult", "TestCase"}


def test_spec_section_references_missing_rule(fixture_bundle, registry):
    b = _bundle(fixture_bundle)
    b.rules = [r for r in b.rules if r.rule_id != "RP-RESUME"]
    assert "UNKNOWN_RULE" in _codes(b, registry)


def test_unknown_test_case(fixture_bundle, registry):
    assert "UNKNOWN_TEST_CASE" in _codes(_bundle(fixture_bundle, [result_data(test_case_id="TC-X")]), registry)


# ---- defects ----------------------------------------------------------------


def _defect(**over) -> DefectRecord:
    base = dict(defect_id="def-1", primary_metric_id="PRS-02", evaluation_ids=["eval-1"], severity="MAJOR",
                description="상태창 누락", reproduction_steps=["일반 RP 입력"])
    base.update(over)
    return DefectRecord(**base)


def test_same_evaluation_in_two_defects(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data()], [_defect(), _defect(defect_id="def-2")])
    assert "EVALUATION_IN_MULTIPLE_DEFECTS" in _codes(b, registry)


def test_defect_must_link_failures(fixture_bundle, registry):
    passing = result_data(verdict="PASS", severity=None)
    b = _bundle(fixture_bundle, [passing], [_defect()])
    assert "DEFECT_WITHOUT_FAILURE" in _codes(b, registry)


def test_defect_metric_mismatch_and_unknown_eval(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data()], [_defect(primary_metric_id="CAP-04", evaluation_ids=["eval-1", "ghost"])])
    assert {"DEFECT_METRIC_MISMATCH", "UNKNOWN_EVALUATION"} <= set(_codes(b, registry))


def test_recurrence_undercount(fixture_bundle, registry):
    evals = [result_data(), result_data(evaluation_id="eval-2", evidence=[conv_evidence(evidence_id="ev-2")])]
    b = _bundle(fixture_bundle, evals, [_defect(evaluation_ids=["eval-1", "eval-2"], recurrence_count=1)])
    assert "RECURRENCE_UNDERCOUNT" in _codes(b, registry)


def test_untracked_failure_warning(fixture_bundle, registry):
    evals = [result_data(), result_data(evaluation_id="eval-2", evidence=[conv_evidence(evidence_id="ev-2")])]
    b = _bundle(fixture_bundle, evals, [_defect()])
    assert "UNTRACKED_FAILURE" in _codes(b, registry, IssueLevel.WARNING)


def test_assert_valid_raises_with_all_errors(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data(metric_id="PRS-99", session_id="nope")])
    with pytest.raises(ReferenceIntegrityError) as exc:
        assert_valid(b, registry)
    assert {i.code for i in exc.value.issues} >= {"UNKNOWN_METRIC", "UNKNOWN_SESSION"}
    assert "PRS-99" in str(exc.value)


# ---- expected outcomes ------------------------------------------------------


def test_expected_outcome_quote_checked(fixture_bundle, registry):
    b = _bundle(fixture_bundle)
    b.expected_outcomes[0] = b.expected_outcomes[0].model_copy(update={"quote": "없는 인용"})
    assert "QUOTE_NOT_FOUND" in _codes(b, registry)


# ---- IO ---------------------------------------------------------------------


def test_jsonl_roundtrip_and_error_line(tmp_path, fixture_bundle):
    p = tmp_path / "s.jsonl"
    dump_jsonl(fixture_bundle.sessions, p)
    assert load_jsonl(p, ConversationSession) == fixture_bundle.sessions
    p.write_text(p.read_text("utf-8") + '{"session_id": "broken"}\n', encoding="utf-8")
    with pytest.raises(DataLoadError, match=r"s\.jsonl:7"):
        load_jsonl(p, ConversationSession)


def test_missing_fixture_dir(tmp_path):
    with pytest.raises(DataLoadError, match="not found"):
        load_fixture(tmp_path)


def test_fixture_dir_constant_exists():
    assert (FIXTURE_DIR / "manifest.json").exists()


# ---- Phase 1.1: specification_id references -------------------------------


def test_duplicate_specification_id(fixture_bundle, registry):
    b = _bundle(fixture_bundle)
    b.specifications.append(b.specifications[0].model_copy(update={"specification_version": "2.0"}))
    assert any(i.code == "DUPLICATE_ID" and i.object_type == "CharacterSpecification" for i in validate_bundle(b, registry))


def test_rule_with_unknown_specification(fixture_bundle, registry):
    b = _bundle(fixture_bundle)
    b.rules[0] = b.rules[0].model_copy(update={"specification_id": "spec-missing"})
    codes = _codes(b, registry)
    assert "UNKNOWN_SPECIFICATION" in codes and "UNKNOWN_RULE" in codes  # section can no longer resolve it


def test_same_rule_id_in_two_specifications_is_allowed(fixture_bundle, registry):
    b = _bundle(fixture_bundle)
    spec2 = b.specifications[0].model_copy(update={"specification_id": "spec-hoplon_doha-1.1", "specification_version": "1.1"})
    b.specifications.append(spec2)
    b.rules += [r.model_copy(update={"specification_id": spec2.specification_id, "specification_version": "1.1"}) for r in b.rules]
    assert _codes(b, registry) == []


def test_result_rule_resolved_in_its_own_specification(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data()])
    b.rules = [r for r in b.rules if r.rule_id != "STATUS-REQUIRED"] + [
        r.model_copy(update={"specification_id": "spec-other"}) for r in b.rules if r.rule_id == "STATUS-REQUIRED"]
    assert "UNKNOWN_RULE" in _codes(b, registry)


def test_result_and_session_specification_must_match(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data()])
    spec2 = b.specifications[0].model_copy(update={"specification_id": "spec-2", "specification_version": "1.0-test-b"})
    b.specifications.append(spec2)
    b.evaluations[0] = b.evaluations[0].model_copy(update={"specification_id": "spec-2", "specification_version": "1.0-test-b"})
    assert "SESSION_SPEC_MISMATCH" in _codes(b, registry)


def test_test_case_version_must_exist(fixture_bundle, registry):
    assert "UNKNOWN_TEST_CASE" in _codes(_bundle(fixture_bundle, [result_data(test_case_version="9.9")]), registry)


def test_work_specific_test_case_bound_to_its_spec(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data()])
    b.test_cases[0] = b.test_cases[0].model_copy(update={"specification_id": "spec-other", "target_rule_ids": []})
    assert "TEST_CASE_SPEC_MISMATCH" in _codes(b, registry)


def test_common_test_case_usable_with_any_spec(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data(rule_ids=[], evaluation_method="DETERMINISTIC",
                                             evaluator={"kind": "RULE_ENGINE", "name": "engine"})])
    b.test_cases[0] = b.test_cases[0].model_copy(update={"specification_id": None, "target_rule_ids": []})
    codes = _codes(b, registry)
    assert "TEST_CASE_SPEC_MISMATCH" not in codes
    assert codes == ["DETERMINISTIC_WITHOUT_CHECK"]  # unrelated: engine D result without a rule check


def test_common_test_case_cannot_target_rules(fixture_bundle):
    data = fixture_bundle.test_cases[0].model_dump()
    data["specification_id"] = None
    with pytest.raises(ValueError, match="needs specification_id"):
        type(fixture_bundle.test_cases[0]).model_validate(data)


# ---- Phase 1.1: evaluation scope vs evidence scope -------------------------


def test_target_range_required_for_turn():
    with pytest.raises(ValueError, match="need target_range"):
        EvaluationResult.model_validate(result_data(target_range=None))


def test_session_scope_forbids_target_range():
    with pytest.raises(ValueError, match="must be null"):
        EvaluationResult.model_validate(experience_data(target_range={"sequence_start": 0, "sequence_end": 1}))


@pytest.mark.parametrize("rng", [(0, 0), (0, 5)])
def test_turn_target_shape_checked(fixture_bundle, registry, rng):
    # (0,0) ends on the USER input; (0,5) is beyond the 2-message session
    r = result_data(target_range={"sequence_start": rng[0], "sequence_end": rng[1]})
    assert "INVALID_TARGET_RANGE" in _codes(_bundle(fixture_bundle, [r]), registry)


def test_turn_target_may_be_output_only(fixture_bundle, registry):
    # e.g. an opening message with no preceding user input
    r = result_data(target_range={"sequence_start": 1, "sequence_end": 1})
    assert _codes(_bundle(fixture_bundle, [r]), registry) == []


def test_turn_target_with_two_outputs_rejected(fixture_bundle, registry):
    r = result_data(session_id="syn-s03", rule_ids=[], test_case_id=None, test_case_version=None, evaluation_method="DETERMINISTIC",
                    target_range={"sequence_start": 0, "sequence_end": 3},
                    evidence=[conv_evidence(source_id="syn-s03", message_ids=["syn-s03-m01"])])
    assert "INVALID_TARGET_RANGE" in _codes(_bundle(fixture_bundle, [r]), registry)


def test_transition_target_needs_two_outputs(fixture_bundle, registry):
    base = dict(session_id="syn-s04", metric_id="INS-05", scope="TRANSITION", evaluation_method="SEMANTIC",
                rule_ids=["RP-RESUME"], test_case_id="TC-INS05-RESUME",
                evidence=[conv_evidence(source_id="syn-s04", message_ids=["syn-s04-m05"])])
    ok = result_data(**base, target_range={"sequence_start": 2, "sequence_end": 5})
    assert _codes(_bundle(fixture_bundle, [ok]), registry) == []
    bad = result_data(**base, target_range={"sequence_start": 4, "sequence_end": 5})
    assert "INVALID_TARGET_RANGE" in _codes(_bundle(fixture_bundle, [bad]), registry)


def test_evidence_may_lie_outside_target(fixture_bundle, registry):
    # TURN judged at messages 4-5, citing the earlier RP turn (message 1) as context
    r = result_data(session_id="syn-s04", metric_id="PRS-02", target_range={"sequence_start": 4, "sequence_end": 5},
                    test_case_id=None, test_case_version=None,
                    evidence=[conv_evidence(source_id="syn-s04", message_ids=["syn-s04-m05"]),
                              conv_evidence(evidence_id="ev-ctx", source_id="syn-s04", message_ids=["syn-s04-m01"],
                                            absence_observed=False, quote="[상태창]", explanation=None,
                                            reference_range={"sequence_start": 0, "sequence_end": 1})])
    assert _codes(_bundle(fixture_bundle, [r]), registry) == []


# ---- Phase 1.1: deterministic checks ---------------------------------------


def test_deterministic_result_requires_rule_check(fixture_bundle, registry):
    r = result_data(session_id="syn-s05", metric_id="CAP-04", rule_ids=["CAP-ATTR-LIMIT"], test_case_id="TC-CAP04-ATTR",
                    evaluator={"kind": "RULE_ENGINE", "name": "engine"},
                    evidence=[conv_evidence(source_id="syn-s05", message_ids=["syn-s05-m01"], absence_observed=False,
                                            quote="네 번째 속성", explanation=None)])
    assert "DETERMINISTIC_WITHOUT_CHECK" in _codes(_bundle(fixture_bundle, [r]), registry)
    semantic = {**r, "evaluation_method": "SEMANTIC"}
    assert _codes(_bundle(fixture_bundle, [semantic]), registry) == []
    manual = {**r, "evaluator": {"kind": "LLM", "name": "judge"}}
    assert _codes(_bundle(fixture_bundle, [manual]), registry) == []
    assert "DETERMINISTIC_MANUAL_APPLICATION" in _codes(_bundle(fixture_bundle, [manual]), registry, IssueLevel.WARNING)


def test_deterministic_check_on_non_d_metric_rejected(fixture_bundle, registry):
    b = _bundle(fixture_bundle)
    status_check = next(r.deterministic for r in b.rules if r.rule_id == "STATUS-REQUIRED")
    b.rules = [r.model_copy(update={"deterministic": status_check}) if r.rule_id == "AGN-NO-ACTION" else r for r in b.rules]
    assert "DETERMINISTIC_NOT_ALLOWED" in _codes(b, registry)  # AGN-02 is S only


# ---- Phase 1.1: retest and hypothesis references ---------------------------


def _closed_defect(retest_eval_id="eval-rt", verdict="PASS"):
    from character_qa.schemas import RetestResult

    rt = RetestResult(test_case_id="TC-PRS02-STATUS", test_case_version="0.1", specification_id=SPEC_ID,
                      specification_version="1.0-test", verdict=verdict, evaluation_id=retest_eval_id,
                      retested_at=NOW + timedelta(hours=4))
    d = _defect()
    for i, st in enumerate(["IN_PROGRESS", "FIXED", "RETEST"], start=1):
        d = d.transition(st, NOW + timedelta(hours=i))
    return d.transition("CLOSED", NOW + timedelta(hours=5), retest=rt)


def _retest_eval(**over):
    return result_data(evaluation_id="eval-rt", session_id="syn-s01", verdict="PASS", severity=None,
                       evidence=[conv_evidence(evidence_id="ev-rt", source_id="syn-s01", message_ids=["syn-s01-m01"],
                                               absence_observed=False, quote="[상태창]", explanation=None)], **over)


def test_closed_defect_with_real_retest_evaluation(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data(), _retest_eval()], [_closed_defect()])
    assert _codes(b, registry) == []


def test_closed_defect_retest_evaluation_must_exist(fixture_bundle, registry):
    b = _bundle(fixture_bundle, [result_data()], [_closed_defect()])
    assert "UNKNOWN_EVALUATION" in _codes(b, registry)


def test_retest_verdict_must_match_evaluation(fixture_bundle, registry):
    failing = _retest_eval()
    failing.update(verdict="FAIL", severity="MAJOR")
    b = _bundle(fixture_bundle, [result_data(), failing], [_closed_defect()])
    assert "RETEST_VERDICT_MISMATCH" in _codes(b, registry)


def test_hypothesis_must_cite_existing_evidence():
    hyp = {"statement": "OOC 복구 규칙 적용 오류 가능성", "status": "SUPPORTED", "basis_evidence_ids": ["ev-missing"]}
    with pytest.raises(ValueError, match="unknown evidence ids"):
        EvaluationResult.model_validate(result_data(root_cause_hypothesis=hyp))
    hyp["basis_evidence_ids"] = ["ev-1"]
    r = EvaluationResult.model_validate(result_data(root_cause_hypothesis=hyp))
    assert r.root_cause_hypothesis.is_confirmed is False


def test_supported_hypothesis_needs_basis():
    with pytest.raises(ValueError, match="must cite"):
        EvaluationResult.model_validate(result_data(root_cause_hypothesis={"statement": "x", "status": "SUPPORTED"}))


def test_no_confirmed_hypothesis_status():
    with pytest.raises(ValueError):
        EvaluationResult.model_validate(result_data(root_cause_hypothesis={"statement": "x", "status": "CONFIRMED"}))
