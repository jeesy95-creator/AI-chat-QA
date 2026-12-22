"""Defect status transitions: OPEN -> IN_PROGRESS -> FIXED -> RETEST -> CLOSED (+ RETEST -> IN_PROGRESS)."""

from __future__ import annotations

from datetime import timedelta

import pytest
from pydantic import ValidationError

from character_qa.schemas import ALLOWED_TRANSITIONS, DefectRecord, DefectStatus, DefectTransitionError, RetestResult
from tests.conftest import NOW, SPEC_ID

S = DefectStatus
T = [NOW + timedelta(hours=h) for h in range(10)]


def _new() -> DefectRecord:
    return DefectRecord(defect_id="def-1", primary_metric_id="PRS-02", evaluation_ids=["eval-1"], severity="MAJOR",
                        description="일반 RP에서 상태창 누락", reproduction_steps=["일반 RP 입력"])


def _retest(verdict: str, at, eid: str | None = "eval-rt") -> RetestResult:
    return RetestResult(test_case_id="TC-PRS02-STATUS", test_case_version="0.1", specification_id=SPEC_ID,
                        specification_version="1.0-test", verdict=verdict, evaluation_id=eid, retested_at=at)


def _to_retest() -> DefectRecord:
    return _new().transition(S.IN_PROGRESS, T[1]).transition(S.FIXED, T[2]).transition(S.RETEST, T[3])


def test_transition_table():
    assert ALLOWED_TRANSITIONS[S.OPEN] == {S.IN_PROGRESS}
    assert ALLOWED_TRANSITIONS[S.RETEST] == {S.CLOSED, S.IN_PROGRESS}
    assert ALLOWED_TRANSITIONS[S.CLOSED] == frozenset()


def test_happy_path_to_closed():
    d = _to_retest().transition(S.CLOSED, T[5], retest=_retest("PASS", T[4]))
    assert d.status is S.CLOSED
    assert [c.to_status for c in d.status_history] == [S.OPEN, S.IN_PROGRESS, S.FIXED, S.RETEST, S.CLOSED]
    assert d.status_history[0].from_status is None


def test_failed_retest_returns_to_in_progress_then_closes():
    d = _to_retest().transition(S.IN_PROGRESS, T[5], retest=_retest("FAIL", T[4], "eval-rt1"))
    d = d.transition(S.FIXED, T[6]).transition(S.RETEST, T[7])
    d = d.transition(S.CLOSED, T[9], retest=_retest("PASS", T[8], "eval-rt2"))
    assert d.status is S.CLOSED and len(d.retest_results) == 2


@pytest.mark.parametrize("path", [
    [S.FIXED], [S.CLOSED], [S.RETEST],
    [S.IN_PROGRESS, S.CLOSED], [S.IN_PROGRESS, S.RETEST], [S.IN_PROGRESS, S.OPEN],
    [S.IN_PROGRESS, S.FIXED, S.CLOSED], [S.IN_PROGRESS, S.FIXED, S.IN_PROGRESS],
])
def test_illegal_transitions(path):
    d = _new()
    with pytest.raises(DefectTransitionError):
        for i, st in enumerate(path):
            d = d.transition(st, T[i + 1])


def test_close_requires_passing_retest():
    with pytest.raises(DefectTransitionError, match="PASS retest"):
        _to_retest().transition(S.CLOSED, T[5])
    with pytest.raises(DefectTransitionError, match="PASS retest"):
        _to_retest().transition(S.CLOSED, T[5], retest=_retest("FAIL", T[4]))
    with pytest.raises(DefectTransitionError, match="PASS retest"):
        _to_retest().transition(S.CLOSED, T[5], retest=_retest("NOT_RUN", T[4], None))


def test_retest_before_entering_retest_does_not_count():
    with pytest.raises(DefectTransitionError, match="PASS retest"):
        _to_retest().transition(S.CLOSED, T[5], retest=_retest("PASS", T[2]))


def test_reopen_to_in_progress_requires_failing_retest():
    with pytest.raises(DefectTransitionError, match="FAIL/PARTIAL"):
        _to_retest().transition(S.IN_PROGRESS, T[5], retest=_retest("PASS", T[4]))


def test_closed_is_terminal():
    d = _to_retest().transition(S.CLOSED, T[5], retest=_retest("PASS", T[4]))
    with pytest.raises(DefectTransitionError, match="illegal"):
        d.transition(S.IN_PROGRESS, T[6])


def test_status_without_history_rejected():
    with pytest.raises(ValidationError, match="requires a status_history"):
        DefectRecord.model_validate({**_new().model_dump(), "status": "CLOSED"})


def test_status_must_match_history():
    data = _new().transition(S.IN_PROGRESS, T[1]).model_dump()
    data["status"] = "FIXED"
    with pytest.raises(ValidationError, match="does not match last"):
        DefectRecord.model_validate(data)


def test_history_must_start_open_and_be_chained():
    data = _new().transition(S.IN_PROGRESS, T[1]).model_dump()
    data["status_history"][0]["to_status"] = "IN_PROGRESS"
    with pytest.raises(ValidationError, match="must start"):
        DefectRecord.model_validate(data)
    data = _new().transition(S.IN_PROGRESS, T[1]).model_dump()
    data["status_history"][1]["from_status"] = "FIXED"
    with pytest.raises(ValidationError, match="broken"):
        DefectRecord.model_validate(data)


def test_history_timestamps_non_decreasing():
    data = _new().transition(S.IN_PROGRESS, T[1]).transition(S.FIXED, T[2]).model_dump()
    data["status_history"][2]["changed_at"] = T[0] - timedelta(hours=1)
    with pytest.raises(ValidationError, match="non-decreasing"):
        DefectRecord.model_validate(data)


def test_retest_evaluation_is_not_an_occurrence():
    with pytest.raises(DefectTransitionError, match="must not also be listed"):
        _to_retest().transition(S.CLOSED, T[5], retest=_retest("PASS", T[4], "eval-1"))


def test_transition_does_not_mutate_original():
    d = _new()
    d.transition(S.IN_PROGRESS, T[1])
    assert d.status is S.OPEN and d.status_history == []
