"""Synthetic fixture bundle.

A fixture pairs a synthetic session with an *expected label*. An
:class:`ExpectedOutcome` is NOT an :class:`EvaluationResult`: nothing was
evaluated, the label was authored together with the synthetic log. It can only be
used to test evaluators; it must never be counted as an evaluation or a PASS.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from character_qa.schemas.common import IdStr, MessageRange, MetricIdStr, NonEmptyStr, QABaseModel
from character_qa.schemas.conversation import ConversationSession
from character_qa.schemas.enums import DataOrigin, Severity, Verdict
from character_qa.schemas.specification import CharacterSpecification, RuleSpecification
from character_qa.schemas.test_case import TestCase


class ExpectedOutcome(QABaseModel):
    """Author-assigned expected label for a synthetic session (a test oracle)."""

    outcome_id: IdStr
    session_id: IdStr
    test_case_id: IdStr
    test_case_version: NonEmptyStr
    metric_id: MetricIdStr
    target_range: MessageRange | None = None  # judged unit; null for SESSION metrics
    rule_ids: list[IdStr] = Field(default_factory=list)
    expected_verdict: Verdict
    expected_severity: Severity | None = None
    message_ids: list[IdStr] = Field(min_length=1)
    quote: NonEmptyStr | None = None
    absence_expected: bool = False
    rationale: NonEmptyStr
    kind: Literal["EXPECTED_LABEL_NOT_EVALUATION"] = "EXPECTED_LABEL_NOT_EVALUATION"

    @model_validator(mode="after")
    def _check(self) -> ExpectedOutcome:
        if self.expected_verdict in (Verdict.FAIL, Verdict.PARTIAL) and self.expected_severity is None:
            raise ValueError("an expected FAIL/PARTIAL needs expected_severity")
        if self.quote is None and not self.absence_expected:
            raise ValueError("give a quote, or set absence_expected=True for an omission")
        if self.quote is not None and self.absence_expected:
            raise ValueError("absence_expected cannot be combined with a quote")
        return self


class FixtureManifest(QABaseModel):
    """Metadata of a fixture directory."""

    schema_version: Literal["0.2", "0.3"]  # required: a missing value means legacy v0.1 data
    fixture_id: IdStr
    description: NonEmptyStr
    data_origin: DataOrigin
    notice: NonEmptyStr

    @model_validator(mode="after")
    def _check(self) -> FixtureManifest:
        if self.data_origin is not DataOrigin.SYNTHETIC:
            raise ValueError("fixtures must be SYNTHETIC")
        return self


class FixtureBundle(QABaseModel):
    """Everything in one synthetic fixture directory, loaded into memory."""

    manifest: FixtureManifest
    specification: CharacterSpecification
    rules: list[RuleSpecification]
    test_cases: list[TestCase]
    sessions: list[ConversationSession]
    expected_outcomes: list[ExpectedOutcome]

    @model_validator(mode="after")
    def _check(self) -> FixtureBundle:
        for s in self.sessions:
            if s.data_origin is not DataOrigin.SYNTHETIC:
                raise ValueError(f"session {s.session_id!r} in a fixture must be SYNTHETIC")
        for t in self.test_cases:
            if t.data_origin is not DataOrigin.SYNTHETIC:
                raise ValueError(f"test case {t.test_case_id!r} in a fixture must be SYNTHETIC")
        spec_id = self.specification.specification_id
        for s in self.sessions:
            if s.specification_id != spec_id:
                raise ValueError(f"session {s.session_id!r} references {s.specification_id!r}, fixture specification is {spec_id!r}")
        return self
