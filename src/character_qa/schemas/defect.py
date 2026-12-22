"""DefectRecord: one *unique* defect, with its occurrences and lifecycle tracked separately.

Unique defects = number of DefectRecord objects. Occurrences = ``recurrence_count``
(how often it was observed). Both are reported by :func:`summarize_defects` and
never merged into one number.

Lifecycle (enforced on ``status_history``)::

    OPEN -> IN_PROGRESS -> FIXED -> RETEST -> CLOSED
                 ^                    |
                 +---- retest failed -+

* RETEST -> CLOSED needs a PASS retest recorded while in RETEST.
* RETEST -> IN_PROGRESS needs a FAIL / PARTIAL retest recorded while in RETEST.
* CLOSED is terminal; a recurrence after closing is a new DefectRecord (open item).
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime

from pydantic import AwareDatetime, Field, model_validator

from character_qa.schemas.common import (
    IdStr,
    MetricIdStr,
    NonEmptyStr,
    QABaseModel,
    RootCauseHypothesis,
)
from character_qa.schemas.enums import DefectStatus, Severity, Verdict

S = DefectStatus
ALLOWED_TRANSITIONS: dict[DefectStatus, frozenset[DefectStatus]] = {
    S.OPEN: frozenset({S.IN_PROGRESS}),
    S.IN_PROGRESS: frozenset({S.FIXED}),
    S.FIXED: frozenset({S.RETEST}),
    S.RETEST: frozenset({S.CLOSED, S.IN_PROGRESS}),
    S.CLOSED: frozenset(),
}


class DefectTransitionError(ValueError):
    """An illegal defect status change was requested."""


class RetestResult(QABaseModel):
    """Outcome of re-running a test after a fix. A PASS/FAIL/PARTIAL must link its evaluation."""

    test_case_id: IdStr
    test_case_version: NonEmptyStr
    specification_id: IdStr
    specification_version: NonEmptyStr
    verdict: Verdict
    evaluation_id: IdStr | None = None
    retested_at: AwareDatetime
    note: str | None = None

    @model_validator(mode="after")
    def _check(self) -> RetestResult:
        if self.verdict.is_assessed and self.evaluation_id is None:
            raise ValueError(f"a retest verdict of {self.verdict.value} must link the evaluation_id that produced it")
        return self


class StatusChange(QABaseModel):
    """One lifecycle step. The first entry has ``from_status=None`` and ``to_status=OPEN``."""

    from_status: DefectStatus | None
    to_status: DefectStatus
    changed_at: AwareDatetime
    note: str | None = None


def _retest_in_window(retests: list[RetestResult], start: datetime, end: datetime) -> RetestResult | None:
    """Latest retest recorded in [start, end]."""
    inside = [r for r in retests if start <= r.retested_at <= end]
    return max(inside, key=lambda r: r.retested_at) if inside else None


class DefectRecord(QABaseModel):
    """A discovered defect and its fix history.

    ``description`` states the observed violation (fact). Causes go only into
    ``root_cause_hypothesis`` (inference). ``status_history`` empty means a
    record that was never moved, which is only valid while ``status`` is OPEN.
    """

    defect_id: IdStr
    primary_metric_id: MetricIdStr
    secondary_metric_ids: list[MetricIdStr] = Field(default_factory=list)
    evaluation_ids: list[IdStr] = Field(min_length=1)
    severity: Severity
    description: NonEmptyStr
    reproduction_steps: list[NonEmptyStr] = Field(min_length=1)
    root_cause_hypothesis: RootCauseHypothesis | None = None
    proposed_fix: str | None = None
    status: DefectStatus = DefectStatus.OPEN
    status_history: list[StatusChange] = Field(default_factory=list)
    recurrence_count: int = Field(default=1, ge=1)
    retest_results: list[RetestResult] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> DefectRecord:
        if self.primary_metric_id in self.secondary_metric_ids:
            raise ValueError("primary_metric_id must not also appear in secondary_metric_ids")
        if len(set(self.secondary_metric_ids)) != len(self.secondary_metric_ids):
            raise ValueError("secondary_metric_ids contains duplicates")
        if len(set(self.evaluation_ids)) != len(self.evaluation_ids):
            raise ValueError("evaluation_ids contains duplicates")
        retest_eval_ids = {r.evaluation_id for r in self.retest_results if r.evaluation_id}
        overlap = retest_eval_ids & set(self.evaluation_ids)
        if overlap:
            raise ValueError(f"retest evaluations {sorted(overlap)} must not also be listed as defect occurrences")
        self._check_history()
        return self

    def _check_history(self) -> None:
        h = self.status_history
        if not h:
            if self.status is not DefectStatus.OPEN:
                raise ValueError(f"status {self.status.value} requires a status_history leading to it")
            return
        if h[0].from_status is not None or h[0].to_status is not DefectStatus.OPEN:
            raise ValueError("status_history must start with from_status=null, to_status=OPEN")
        entered_retest: datetime | None = None
        for prev, cur in zip(h, h[1:]):
            if cur.from_status is not prev.to_status:
                raise ValueError(f"status_history is broken: {prev.to_status.value} is followed by a change from {cur.from_status}")
            if cur.changed_at < prev.changed_at:
                raise ValueError("status_history timestamps must be non-decreasing")
            src, dst = prev.to_status, cur.to_status
            if dst not in ALLOWED_TRANSITIONS[src]:
                raise ValueError(f"illegal defect transition {src.value} -> {dst.value}")
            if dst is DefectStatus.RETEST:
                entered_retest = cur.changed_at
            if src is DefectStatus.RETEST:
                assert entered_retest is not None
                r = _retest_in_window(self.retest_results, entered_retest, cur.changed_at)
                if dst is DefectStatus.CLOSED and (r is None or r.verdict is not Verdict.PASS):
                    raise ValueError("RETEST -> CLOSED requires a PASS retest result recorded during RETEST")
                if dst is DefectStatus.IN_PROGRESS and (r is None or r.verdict not in (Verdict.FAIL, Verdict.PARTIAL)):
                    raise ValueError("RETEST -> IN_PROGRESS requires a FAIL/PARTIAL retest result recorded during RETEST")
        if h[-1].to_status is not self.status:
            raise ValueError(f"status {self.status.value} does not match last status_history entry {h[-1].to_status.value}")

    def transition(self, to_status: DefectStatus, changed_at: datetime, note: str | None = None,
                   retest: RetestResult | None = None) -> DefectRecord:
        """Return a copy moved to ``to_status`` (optionally recording a retest first).

        Raises :class:`DefectTransitionError` if the move is not allowed.
        """
        history = list(self.status_history) or [
            StatusChange(from_status=None, to_status=DefectStatus.OPEN, changed_at=changed_at, note="implicit initial state")
        ]
        data = self.model_dump()
        data["status"] = to_status
        data["status_history"] = [c.model_dump() for c in history] + [
            {"from_status": self.status, "to_status": to_status, "changed_at": changed_at, "note": note}
        ]
        if retest is not None:
            data["retest_results"] = data["retest_results"] + [retest.model_dump()]
        try:
            return DefectRecord.model_validate(data)
        except ValueError as e:
            raise DefectTransitionError(f"cannot move defect {self.defect_id} {self.status.value} -> {to_status.value}: {e}") from e


class DefectCounts(QABaseModel):
    """Unique defects and total occurrences, deliberately separate."""

    unique_defects: int
    total_occurrences: int
    unique_by_status: dict[str, int]
    unique_by_severity: dict[str, int]


def summarize_defects(defects: list[DefectRecord]) -> DefectCounts:
    """Count unique defects and their summed occurrences without conflating them."""
    return DefectCounts(
        unique_defects=len(defects),
        total_occurrences=sum(d.recurrence_count for d in defects),
        unique_by_status=dict(Counter(d.status.value for d in defects)),
        unique_by_severity=dict(Counter(d.severity.value for d in defects)),
    )
