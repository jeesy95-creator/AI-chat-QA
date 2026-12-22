"""Evidence and EvaluationResult.

Single-object rules live here (field combinations that must hold regardless of
other data). Rules that need other objects (does the message exist? is the rule
binary? does the registry allow this method?) live in ``character_qa.validation``.
"""

from __future__ import annotations

from pydantic import AwareDatetime, Field, model_validator

from character_qa.schemas.common import (
    IdStr,
    MessageRange,
    MetricIdStr,
    NonEmptyStr,
    QABaseModel,
    RootCauseHypothesis,
)
from character_qa.schemas.enums import (
    EvaluationMethod,
    EvaluationScope,
    EvaluatorKind,
    EvidenceSourceType,
    ReviewStatus,
    Severity,
    Verdict,
)


class ReferenceRange(QABaseModel):
    """*Evidence* scope: where the evidence sits (message range and/or text locator).

    Independent of the *evaluation* scope (:attr:`EvaluationResult.target_range`):
    a TURN judgement may cite earlier messages as context.
    """

    sequence_start: int | None = Field(default=None, ge=0)
    sequence_end: int | None = Field(default=None, ge=0)
    text_locator: str | None = None  # e.g. "§3 line 12" in a specification text

    @model_validator(mode="after")
    def _check(self) -> ReferenceRange:
        if (self.sequence_start is None) != (self.sequence_end is None):
            raise ValueError("sequence_start and sequence_end must be given together")
        if self.sequence_start is not None and self.sequence_start > self.sequence_end:  # type: ignore[operator]
            raise ValueError("sequence_start must be <= sequence_end")
        return self


class Evidence(QABaseModel):
    """One piece of evidence behind a judgement.

    ``source_id`` is the session id (CONVERSATION_LOG), the rule/reference id
    (SPECIFICATION) or the id of the attached snapshot/screenshot.
    ``absence_observed=True`` records an omission (e.g. a required status window
    is missing): there is no quote, so ``message_ids`` must pin the exact response.
    """

    evidence_id: IdStr
    source_type: EvidenceSourceType
    source_id: IdStr
    message_ids: list[IdStr] = Field(default_factory=list)
    reference_range: ReferenceRange | None = None
    quote: NonEmptyStr | None = None
    absence_observed: bool = False
    explanation: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Evidence:
        if len(set(self.message_ids)) != len(self.message_ids):
            raise ValueError("message_ids contains duplicates")
        t = self.source_type
        if self.absence_observed:
            if self.quote is not None:
                raise ValueError("absence_observed evidence cannot carry a quote")
            if not self.explanation or not self.explanation.strip():
                raise ValueError("absence_observed evidence requires an explanation of what is missing")
        if t is EvidenceSourceType.CONVERSATION_LOG:
            if not self.message_ids:
                raise ValueError("CONVERSATION_LOG evidence requires message_ids")
            if self.quote is None and not self.absence_observed:
                raise ValueError("CONVERSATION_LOG evidence requires a quote, or absence_observed=True")
        elif t is EvidenceSourceType.SPECIFICATION:
            if self.quote is None:
                raise ValueError("SPECIFICATION evidence requires the quoted original text")
            if self.absence_observed:
                raise ValueError("absence_observed applies only to CONVERSATION_LOG / STATE_SNAPSHOT / SCREENSHOT evidence")
        elif not (self.explanation and self.explanation.strip()):
            raise ValueError(f"{t.value} evidence requires an explanation")
        return self

    @property
    def is_observation(self) -> bool:
        """True if it shows what actually happened (anything but setting text)."""
        return self.source_type is not EvidenceSourceType.SPECIFICATION


class Evaluator(QABaseModel):
    """Who/what produced the result; includes prompt version for LLM evaluators."""

    kind: EvaluatorKind
    name: NonEmptyStr
    version: str | None = None
    prompt_version: str | None = None  # LLM evaluators only
    criteria_version: str | None = None  # evaluation-guide / rubric version

    @model_validator(mode="after")
    def _check(self) -> Evaluator:
        if self.prompt_version is not None and self.kind is not EvaluatorKind.LLM:
            raise ValueError("prompt_version is only meaningful for LLM evaluators")
        return self


_ASSESSED = (Verdict.PASS, Verdict.PARTIAL, Verdict.FAIL)
_EXPERIENCE_ALLOWED_VERDICTS = (
    Verdict.UNDETERMINED,
    Verdict.NOT_APPLICABLE,
    Verdict.NOT_OBSERVED,
    Verdict.NOT_RUN,
)


class EvaluationResult(QABaseModel):
    """Result of evaluating one metric in one scope.

    Two mutually exclusive modes, chosen by ``evaluation_method``:

    * DETERMINISTIC / SEMANTIC -> a compliance ``verdict``; ``experience_score`` must be null.
    * EXPERIENTIAL -> a 1-5 ``experience_score`` with ``verdict`` null. If no score
      can be given the verdict records why (UNDETERMINED / NOT_OBSERVED /
      NOT_APPLICABLE / NOT_RUN). PASS / PARTIAL / FAIL are not allowed.

    Hybrid metrics (e.g. CHR-06 S/E) therefore produce two results.

    Evaluation scope vs evidence scope: ``scope`` + ``target_range`` say *which
    unit was judged* (e.g. the TURN at messages 2-3). ``Evidence.message_ids`` /
    ``reference_range`` say *where the supporting material is*, which may lie
    outside the target. ``target_range`` is required for TURN / TRANSITION /
    SCENE and forbidden for SESSION (the whole session is the unit).
    """

    evaluation_id: IdStr
    character_id: IdStr
    specification_id: IdStr
    session_id: IdStr | None = None
    test_case_id: IdStr | None = None
    test_case_version: str | None = None
    metric_id: MetricIdStr
    rule_ids: list[IdStr] = Field(default_factory=list)
    scope: EvaluationScope
    target_range: MessageRange | None = None
    evaluation_method: EvaluationMethod
    verdict: Verdict | None = None
    experience_score: int | None = Field(default=None, ge=1, le=5, strict=True)
    evaluator_preference: str | None = None  # rater taste, kept apart from the score rationale
    severity: Severity | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    reasoning: str | None = None
    root_cause_hypothesis: RootCauseHypothesis | None = None
    evaluator: Evaluator | None = None
    evaluated_at: AwareDatetime | None = None
    taxonomy_version: NonEmptyStr
    specification_version: NonEmptyStr
    review_status: ReviewStatus = ReviewStatus.PENDING

    @model_validator(mode="after")
    def _check(self) -> EvaluationResult:
        ev_ids = [e.evidence_id for e in self.evidence]
        if len(set(ev_ids)) != len(ev_ids):
            raise ValueError("evidence contains duplicate evidence_id")
        if len(set(self.rule_ids)) != len(self.rule_ids):
            raise ValueError("rule_ids contains duplicates")
        if (self.test_case_id is None) != (self.test_case_version is None):
            raise ValueError("test_case_id and test_case_version must be given together")
        if self.scope is EvaluationScope.SESSION and self.target_range is not None:
            raise ValueError("SESSION results judge the whole session; target_range must be null")
        hyp = self.root_cause_hypothesis
        if hyp is not None:
            missing = set(hyp.basis_evidence_ids) - set(ev_ids)
            if missing:
                raise ValueError(f"root_cause_hypothesis cites unknown evidence ids {sorted(missing)}")

        experiential = self.evaluation_method is EvaluationMethod.EXPERIENTIAL
        scored = self.experience_score is not None
        if experiential:
            if scored and self.verdict is not None:
                raise ValueError("experience_score and verdict cannot be mixed: an experiential result with a score must have verdict=null")
            if not scored:
                if self.verdict is None:
                    raise ValueError("an EXPERIENTIAL result needs experience_score (1-5) or a verdict explaining why none is given")
                if self.verdict not in _EXPERIENCE_ALLOWED_VERDICTS:
                    raise ValueError(f"EXPERIENTIAL results must not use {self.verdict.value}; use experience_score instead")
            if self.severity is not None:
                raise ValueError("severity applies to compliance failures, not to experience scores")
        else:
            if scored:
                raise ValueError("experience_score is only allowed for EXPERIENTIAL results")
            if self.evaluator_preference is not None:
                raise ValueError("evaluator_preference is only allowed for EXPERIENTIAL results")
            if self.verdict is None:
                raise ValueError("DETERMINISTIC/SEMANTIC results require a verdict")

        verdict = self.verdict
        if verdict is Verdict.NOT_RUN:
            if self.evaluator is not None or self.evaluated_at is not None or self.evidence:
                raise ValueError("a NOT_RUN result cannot have evaluator, evaluated_at or evidence: nothing was evaluated")
            if self.severity is not None or self.root_cause_hypothesis is not None:
                raise ValueError("a NOT_RUN result cannot have severity or root_cause_hypothesis")
            return self

        # From here on something was actually evaluated (or consciously set aside).
        if self.session_id is None:
            raise ValueError("session_id is required unless the verdict is NOT_RUN")
        if self.scope is not EvaluationScope.SESSION and self.target_range is None:
            raise ValueError(f"{self.scope.value} results need target_range (the judged unit's message range)")
        if self.evaluator is None or self.evaluated_at is None:
            raise ValueError("evaluator and evaluated_at are required for every result except NOT_RUN")
        if not (self.reasoning and self.reasoning.strip()):
            raise ValueError("reasoning is required")

        if scored or verdict in _ASSESSED:
            if not self.evidence:
                label = f"experience_score={self.experience_score}" if scored else verdict.value  # type: ignore[union-attr]
                raise ValueError(f"{label} requires at least one evidence item (observation opportunity and basis)")
        if verdict is Verdict.FAIL and not any(e.is_observation for e in self.evidence):
            raise ValueError("FAIL requires observable evidence (conversation log, state snapshot or screenshot), not only setting text; otherwise use UNDETERMINED")

        if verdict in (Verdict.FAIL, Verdict.PARTIAL):
            if self.severity is None:
                raise ValueError(f"{verdict.value} requires a severity")
        else:
            if self.severity is not None:
                raise ValueError("severity is only allowed for FAIL / PARTIAL")
            if self.root_cause_hypothesis is not None:
                raise ValueError("root_cause_hypothesis is only allowed for FAIL / PARTIAL")
        return self
