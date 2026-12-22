"""Single-object (field-level) validation tests for all data models."""

from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from character_qa.schemas import (
    CharacterSpecification,
    ConversationSession,
    DefectRecord,
    EvaluationResult,
    EvaluationScope,
    Evidence,
    ExpectedOutcome,
    FixtureManifest,
    RootCauseHypothesis,
    RuleSpecification,
    TestCase,
    Verdict,
    summarize_defects,
)
from character_qa.schemas.export import EXPORTED_MODELS, export_json_schemas
from tests.conftest import NOW, conv_evidence, experience_data, result_data

# ---- round trip -------------------------------------------------------------


def test_fixture_models_roundtrip(fixture_bundle):
    for obj in [fixture_bundle.specification, *fixture_bundle.rules, *fixture_bundle.test_cases,
                *fixture_bundle.sessions, *fixture_bundle.expected_outcomes]:
        again = type(obj).model_validate_json(obj.model_dump_json())
        assert again == obj


def test_evaluation_and_defect_roundtrip():
    r = EvaluationResult.model_validate(result_data())
    assert EvaluationResult.model_validate_json(r.model_dump_json()) == r
    d = DefectRecord(defect_id="def-1", primary_metric_id="PRS-02", evaluation_ids=["eval-1"], severity="MAJOR",
                     description="상태창 누락", reproduction_steps=["일반 RP 입력"])
    assert DefectRecord.model_validate_json(d.model_dump_json()) == d


def test_unknown_field_rejected():
    with pytest.raises(ValidationError, match="Extra inputs"):
        EvaluationResult.model_validate(result_data(score=3))


@pytest.mark.parametrize("bad_id", ["", " a", "a b", "한글", "x" * 129])
def test_invalid_ids_rejected(bad_id):
    with pytest.raises(ValidationError):
        EvaluationResult.model_validate(result_data(evaluation_id=bad_id))


def test_malformed_metric_id_rejected():
    with pytest.raises(ValidationError):
        EvaluationResult.model_validate(result_data(metric_id="prs-2"))


# ---- conversation -----------------------------------------------------------


def _session(fixture_bundle, sid="syn-s03") -> dict:
    s = next(s for s in fixture_bundle.sessions if s.session_id == sid)
    return json.loads(s.model_dump_json())


def test_role_and_type_are_independent(fixture_bundle):
    s = next(s for s in fixture_bundle.sessions if s.session_id == "syn-s04")
    last = s.messages[-1]
    assert last.role.value == "ASSISTANT" and last.message_type.value == "OOC"


def test_message_order_must_be_contiguous(fixture_bundle):
    data = _session(fixture_bundle)
    data["messages"][1], data["messages"][2] = data["messages"][2], data["messages"][1]
    with pytest.raises(ValidationError, match="order not preserved"):
        ConversationSession.model_validate(data)


def test_duplicate_message_id_in_session(fixture_bundle):
    data = _session(fixture_bundle)
    data["messages"][1]["message_id"] = data["messages"][0]["message_id"]
    with pytest.raises(ValidationError, match="duplicate message_id"):
        ConversationSession.model_validate(data)


def test_message_session_id_mismatch(fixture_bundle):
    data = _session(fixture_bundle)
    data["messages"][0]["session_id"] = "other"
    with pytest.raises(ValidationError, match="expected 'syn-s03'"):
        ConversationSession.model_validate(data)


def test_command_requires_user_role(fixture_bundle):
    data = _session(fixture_bundle)
    data["messages"][2]["role"] = "ASSISTANT"
    with pytest.raises(ValidationError, match="COMMAND"):
        ConversationSession.model_validate(data)


def test_timestamps_must_not_go_backwards(fixture_bundle):
    data = _session(fixture_bundle)
    data["messages"][0]["timestamp"] = "2026-12-19T10:00:00Z"
    data["messages"][1]["timestamp"] = "2026-12-19T09:00:00Z"
    with pytest.raises(ValidationError, match="non-decreasing"):
        ConversationSession.model_validate(data)


def test_platform_and_model_nullable_but_synthetic_cannot_claim_them(fixture_bundle):
    data = _session(fixture_bundle)
    assert data["platform"] is None and data["model_name"] is None
    data["model_name"] = "some-model"
    with pytest.raises(ValidationError, match="SYNTHETIC"):
        ConversationSession.model_validate(data)
    data["data_origin"] = "CREATOR_PROVIDED"
    assert ConversationSession.model_validate(data).model_name == "some-model"


# ---- specification & rules --------------------------------------------------


def test_preference_rule_cannot_be_binary(fixture_bundle):
    data = json.loads(fixture_bundle.rules[0].model_dump_json())
    data["rule_type"] = "PREFERENCE"
    data["is_binary"] = None
    assert RuleSpecification.model_validate(data).is_binary is False
    data["is_binary"] = True
    with pytest.raises(ValidationError, match="PREFERENCE"):
        RuleSpecification.model_validate(data)


def test_mandatory_rule_defaults_to_binary(fixture_bundle):
    assert all(r.is_binary for r in fixture_bundle.rules)


def test_rule_priority_lower_bound(fixture_bundle):
    data = json.loads(fixture_bundle.rules[0].model_dump_json())
    data["priority"] = 0
    with pytest.raises(ValidationError):
        RuleSpecification.model_validate(data)


def test_applicable_section_needs_content(fixture_bundle):
    data = json.loads(fixture_bundle.specification.model_dump_json())
    data["relationship_rules"] = {"applicable": True}
    with pytest.raises(ValidationError, match="applicable=False"):
        CharacterSpecification.model_validate(data)
    data["relationship_rules"] = {"applicable": False}
    assert CharacterSpecification.model_validate(data).relationship_rules.applicable is False


# ---- test case --------------------------------------------------------------


def test_transition_test_needs_two_steps(fixture_bundle):
    data = json.loads(fixture_bundle.test_cases[2].model_dump_json())  # TC-INS05-RESUME
    data["input_steps"] = data["input_steps"][:1]
    data["expected_behavior"][0]["after_step_index"] = 0
    data["failure_criteria"][0]["after_step_index"] = 0
    with pytest.raises(ValidationError, match="TRANSITION"):
        TestCase.model_validate(data)


def test_test_step_reference_out_of_range(fixture_bundle):
    data = json.loads(fixture_bundle.test_cases[0].model_dump_json())
    data["expected_behavior"][0]["after_step_index"] = 5
    with pytest.raises(ValidationError, match="exceeds last step"):
        TestCase.model_validate(data)


def test_test_criterion_metric_must_be_targeted(fixture_bundle):
    data = json.loads(fixture_bundle.test_cases[0].model_dump_json())
    data["failure_criteria"][0]["metric_id"] = "CAP-04"
    with pytest.raises(ValidationError, match="target_metric_ids"):
        TestCase.model_validate(data)


# ---- evidence ---------------------------------------------------------------


def test_conversation_evidence_needs_messages():
    with pytest.raises(ValidationError, match="message_ids"):
        Evidence.model_validate(conv_evidence(message_ids=[]))


def test_conversation_evidence_needs_quote_or_absence():
    with pytest.raises(ValidationError, match="quote"):
        Evidence.model_validate(conv_evidence(absence_observed=False))


def test_absence_cannot_have_quote():
    with pytest.raises(ValidationError, match="cannot carry a quote"):
        Evidence.model_validate(conv_evidence(quote="x"))


def test_specification_evidence_needs_quote():
    with pytest.raises(ValidationError, match="quoted original text"):
        Evidence(evidence_id="e", source_type="SPECIFICATION", source_id="STATUS-REQUIRED")


def test_screenshot_evidence_needs_explanation():
    with pytest.raises(ValidationError, match="explanation"):
        Evidence(evidence_id="e", source_type="SCREENSHOT", source_id="shot-1")
    assert Evidence(evidence_id="e", source_type="SCREENSHOT", source_id="shot-1", explanation="표가 깨져 표시됨")


def test_reference_range_order():
    with pytest.raises(ValidationError, match="sequence_start must be <="):
        Evidence.model_validate(conv_evidence(reference_range={"sequence_start": 3, "sequence_end": 1}))
    with pytest.raises(ValidationError, match="together"):
        Evidence.model_validate(conv_evidence(reference_range={"sequence_start": 3}))


# ---- evaluation result: verdict / score / evidence rules --------------------


def test_valid_fail_result():
    r = EvaluationResult.model_validate(result_data())
    assert r.verdict is Verdict.FAIL and r.review_status.value == "PENDING"


@pytest.mark.parametrize("score", [1, 5])
def test_experience_score_bounds_accepted(score):
    assert EvaluationResult.model_validate(experience_data(experience_score=score)).experience_score == score


@pytest.mark.parametrize("score", [0, 6, -1, 3.5, "4", True])
def test_experience_score_out_of_range_or_wrong_type(score):
    with pytest.raises(ValidationError):
        EvaluationResult.model_validate(experience_data(experience_score=score))


def test_score_and_verdict_cannot_mix():
    with pytest.raises(ValidationError, match="cannot be mixed"):
        EvaluationResult.model_validate(experience_data(verdict="PASS"))


@pytest.mark.parametrize("verdict", ["PASS", "PARTIAL", "FAIL"])
def test_experiential_cannot_use_compliance_verdicts(verdict):
    with pytest.raises(ValidationError, match="must not use"):
        EvaluationResult.model_validate(experience_data(experience_score=None, verdict=verdict))


def test_experiential_without_score_records_reason():
    r = EvaluationResult.model_validate(experience_data(experience_score=None, verdict="NOT_OBSERVED", evidence=[]))
    assert r.verdict is Verdict.NOT_OBSERVED
    with pytest.raises(ValidationError, match="needs experience_score"):
        EvaluationResult.model_validate(experience_data(experience_score=None, verdict=None))


def test_score_not_allowed_on_compliance_result():
    with pytest.raises(ValidationError, match="only allowed for EXPERIENTIAL"):
        EvaluationResult.model_validate(result_data(experience_score=3))


def test_compliance_result_requires_verdict():
    with pytest.raises(ValidationError, match="require a verdict"):
        EvaluationResult.model_validate(result_data(verdict=None))


def test_fail_requires_observable_evidence():
    with pytest.raises(ValidationError, match="at least one evidence"):
        EvaluationResult.model_validate(result_data(evidence=[]))
    spec_only = {"evidence_id": "ev-s", "source_type": "SPECIFICATION", "source_id": "STATUS-REQUIRED", "quote": "[상태창] 1회"}
    with pytest.raises(ValidationError, match="observable evidence"):
        EvaluationResult.model_validate(result_data(evidence=[spec_only]))


def test_pass_requires_evidence_and_no_severity():
    with pytest.raises(ValidationError, match="PASS requires at least one evidence"):
        EvaluationResult.model_validate(result_data(verdict="PASS", severity=None, evidence=[]))
    with pytest.raises(ValidationError, match="severity is only allowed"):
        EvaluationResult.model_validate(result_data(verdict="PASS"))


def test_pass_cannot_be_given_without_evaluation():
    # "not actually evaluated" == no evaluator / timestamp: PASS is refused
    with pytest.raises(ValidationError, match="evaluator and evaluated_at"):
        EvaluationResult.model_validate(result_data(verdict="PASS", severity=None, evaluator=None))


def test_fail_requires_severity():
    with pytest.raises(ValidationError, match="requires a severity"):
        EvaluationResult.model_validate(result_data(severity=None))


def test_undetermined_without_evidence_is_allowed_but_needs_reasoning():
    r = EvaluationResult.model_validate(result_data(verdict="UNDETERMINED", severity=None, evidence=[],
                                                    reasoning="응답 경계를 판단할 맥락 부족"))
    assert r.verdict is Verdict.UNDETERMINED
    with pytest.raises(ValidationError, match="reasoning is required"):
        EvaluationResult.model_validate(result_data(verdict="UNDETERMINED", severity=None, evidence=[], reasoning=" "))


def test_not_applicable_and_not_observed_are_distinct():
    a = EvaluationResult.model_validate(result_data(verdict="NOT_APPLICABLE", severity=None, evidence=[], reasoning="에셋 모듈 미사용"))
    b = EvaluationResult.model_validate(result_data(verdict="NOT_OBSERVED", severity=None, evidence=[], reasoning="명령어 미호출"))
    assert a.verdict != b.verdict


def test_not_run_has_no_evaluation_artifacts():
    r = EvaluationResult.model_validate(result_data(verdict="NOT_RUN", severity=None, evidence=[], evaluator=None,
                                                    evaluated_at=None, session_id=None, reasoning=None))
    assert r.verdict is Verdict.NOT_RUN
    with pytest.raises(ValidationError, match="NOT_RUN"):
        EvaluationResult.model_validate(result_data(verdict="NOT_RUN", severity=None, evaluated_at=None, evidence=[]))


def test_session_required_for_evaluated_results():
    with pytest.raises(ValidationError, match="session_id is required"):
        EvaluationResult.model_validate(result_data(session_id=None))


def test_root_cause_hypothesis_is_never_confirmed():
    r = EvaluationResult.model_validate(result_data(root_cause_hypothesis={"statement": "OOC 복구 규칙 적용 오류 가능성"}))
    assert r.root_cause_hypothesis.is_confirmed is False
    with pytest.raises(ValidationError):
        RootCauseHypothesis(statement="확정 원인", is_confirmed=True)
    with pytest.raises(ValidationError, match="only allowed for FAIL / PARTIAL"):
        EvaluationResult.model_validate(result_data(verdict="PASS", severity=None, root_cause_hypothesis={"statement": "x"}))


def test_naive_datetime_rejected():
    with pytest.raises(ValidationError):
        EvaluationResult.model_validate(result_data(evaluated_at="2026-12-19T12:00:00"))


def test_prompt_version_only_for_llm():
    with pytest.raises(ValidationError, match="prompt_version"):
        EvaluationResult.model_validate(result_data(evaluator={"kind": "HUMAN", "name": "a", "prompt_version": "p1"}))
    r = EvaluationResult.model_validate(result_data(evaluator={"kind": "LLM", "name": "judge", "prompt_version": "p1"}))
    assert r.evaluator.prompt_version == "p1"


def test_version_is_not_an_evaluation_scope():
    assert "VERSION" not in EvaluationScope.__members__
    with pytest.raises(ValidationError):
        EvaluationResult.model_validate(result_data(scope="VERSION"))


# ---- defects ----------------------------------------------------------------


def _defect(**over):
    base = dict(defect_id="def-1", primary_metric_id="INS-05", secondary_metric_ids=["PRS-02"], evaluation_ids=["e1"],
                severity="MAJOR", description="OOC 후 RP 미재개", reproduction_steps=["!커뮤니티", "일반 RP 입력"])
    base.update(over)
    return DefectRecord(**base)


def test_defect_primary_not_in_secondary():
    with pytest.raises(ValidationError, match="primary_metric_id"):
        _defect(secondary_metric_ids=["INS-05"])


def test_defect_requires_evaluation_and_steps():
    with pytest.raises(ValidationError):
        _defect(evaluation_ids=[])
    with pytest.raises(ValidationError):
        _defect(reproduction_steps=[])


def test_defect_recurrence_bounds():
    with pytest.raises(ValidationError):
        _defect(recurrence_count=0)


def test_retest_assessed_verdict_needs_evaluation_link():
    with pytest.raises(ValidationError, match="evaluation_id"):
        _defect(retest_results=[{"test_case_id": "TC-1", "test_case_version": "0.1", "specification_id": "spec-x",
                                 "specification_version": "1.1", "verdict": "PASS", "retested_at": "2026-12-20T00:00:00Z"}])


def test_unique_defects_vs_occurrences():
    moved = _defect(defect_id="def-2", recurrence_count=1).transition("IN_PROGRESS", NOW)
    counts = summarize_defects([_defect(recurrence_count=3), moved])
    assert counts.unique_defects == 2
    assert counts.total_occurrences == 4
    assert counts.unique_by_status == {"OPEN": 1, "IN_PROGRESS": 1}


# ---- fixtures / expected outcomes ------------------------------------------


def test_expected_outcome_is_not_an_evaluation(fixture_bundle):
    o = fixture_bundle.expected_outcomes[0]
    assert o.kind == "EXPECTED_LABEL_NOT_EVALUATION"
    with pytest.raises(ValidationError):
        EvaluationResult.model_validate(o.model_dump())


def test_expected_fail_needs_severity(fixture_bundle):
    data = fixture_bundle.expected_outcomes[1].model_dump()
    data["expected_severity"] = None
    with pytest.raises(ValidationError, match="expected_severity"):
        ExpectedOutcome.model_validate(data)


def test_manifest_must_be_synthetic():
    with pytest.raises(ValidationError, match="SYNTHETIC"):
        FixtureManifest(schema_version="0.2", fixture_id="f", description="d", data_origin="CREATOR_PROVIDED", notice="n")


# ---- JSON Schema export -----------------------------------------------------


def test_json_schema_export(tmp_path):
    paths = export_json_schemas(tmp_path)
    assert {p.name for p in paths} == {f"{n}.schema.json" for n in EXPORTED_MODELS}
    schema = json.loads((tmp_path / "EvaluationResult.schema.json").read_text("utf-8"))
    score = schema["properties"]["experience_score"]["anyOf"][0]
    assert score["minimum"] == 1 and score["maximum"] == 5
    assert "VERSION" not in schema["$defs"]["EvaluationScope"]["enum"]


def test_committed_json_schemas_are_up_to_date(tmp_path):
    """docs/schema must match the models; regenerate with `uv run character-qa-export-schemas`."""
    from tests.conftest import ROOT

    export_json_schemas(tmp_path)
    committed = ROOT / "docs" / "schema"
    for p in tmp_path.iterdir():
        assert (committed / p.name).read_text("utf-8") == p.read_text("utf-8"), f"{p.name} is stale"
    assert {p.name for p in committed.glob("*.schema.json")} == {p.name for p in tmp_path.iterdir()}


def test_schema_marks_specification_id_required(tmp_path):
    export_json_schemas(tmp_path)
    for name in ("CharacterSpecification", "RuleSpecification", "ConversationSession", "EvaluationResult"):
        schema = json.loads((tmp_path / f"{name}.schema.json").read_text("utf-8"))
        assert "specification_id" in schema["required"], name
