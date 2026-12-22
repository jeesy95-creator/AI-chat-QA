"""TestCase: an independent, multi-turn capable test specification."""

from __future__ import annotations

from typing import Any

from pydantic import Field, model_validator

from character_qa.schemas.common import IdStr, MetricIdStr, NonEmptyStr, QABaseModel
from character_qa.schemas.enums import DataOrigin, EvaluationScope, MessageRole, MessageType, Severity


class Precondition(QABaseModel):
    """State that must hold before step 0 (e.g. persona has 3 attributes)."""

    description: NonEmptyStr
    state: dict[str, Any] = Field(default_factory=dict)


class InputStep(QABaseModel):
    """One scripted input. ``step_index`` is 0-based and contiguous."""

    step_index: int = Field(ge=0)
    role: MessageRole = MessageRole.USER
    message_type: MessageType = MessageType.RP
    content: NonEmptyStr
    state_transition: str | None = None  # e.g. "RP -> OOC command"


class ExpectedBehavior(QABaseModel):
    description: NonEmptyStr
    after_step_index: int | None = Field(default=None, ge=0)  # None = whole test
    metric_id: MetricIdStr | None = None


class FailureCriterion(QABaseModel):
    description: NonEmptyStr
    after_step_index: int | None = Field(default=None, ge=0)
    metric_id: MetricIdStr | None = None


class TestCase(QABaseModel):
    """Independent test spec. It records what to do and what counts as failure; it holds no result.

    ``specification_id=None`` marks a *common* test case usable with any
    specification (e.g. generic AGN checks). A work-specific test case names
    its specification, and only such a test case may target rules.
    """

    __test__ = False  # not a pytest class

    test_case_id: IdStr
    specification_id: IdStr | None = None
    target_metric_ids: list[MetricIdStr] = Field(min_length=1)
    target_rule_ids: list[IdStr] = Field(default_factory=list)
    scope: EvaluationScope
    preconditions: list[Precondition] = Field(default_factory=list)
    input_steps: list[InputStep] = Field(min_length=1)
    expected_behavior: list[ExpectedBehavior] = Field(min_length=1)
    failure_criteria: list[FailureCriterion] = Field(min_length=1)
    severity: Severity
    version: NonEmptyStr
    data_origin: DataOrigin

    @model_validator(mode="after")
    def _check(self) -> TestCase:
        if len(set(self.target_metric_ids)) != len(self.target_metric_ids):
            raise ValueError("target_metric_ids contains duplicates")
        if len(set(self.target_rule_ids)) != len(self.target_rule_ids):
            raise ValueError("target_rule_ids contains duplicates")
        if self.target_rule_ids and self.specification_id is None:
            raise ValueError("target_rule_ids belong to a specification: a test case that targets rules needs specification_id")
        for pos, step in enumerate(self.input_steps):
            if step.step_index != pos:
                raise ValueError(f"input_steps must be contiguous from 0; step_index {step.step_index} at position {pos}")
        last = len(self.input_steps) - 1
        for item in (*self.expected_behavior, *self.failure_criteria):
            if item.after_step_index is not None and item.after_step_index > last:
                raise ValueError(f"after_step_index {item.after_step_index} exceeds last step index {last}")
            if item.metric_id is not None and item.metric_id not in self.target_metric_ids:
                raise ValueError(f"metric_id {item.metric_id} is not listed in target_metric_ids")
        if self.scope is EvaluationScope.TRANSITION and len(self.input_steps) < 2:
            raise ValueError("a TRANSITION test needs at least 2 input steps (before and after the transition)")
        return self
