"""Metric registry loader.

Loads ``configs/metric_registry.json`` (a copy of CHARACTER_QA_METRIC_REGISTRY_v0.1.json)
into validated models. The registry is the single source of truth for metric ids,
scopes and allowed evaluation methods; this module never edits its content.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from enum import StrEnum
from pathlib import Path
from typing import Any

from pydantic import Field, ValidationError, field_validator, model_validator

from character_qa.schemas.common import MetricIdStr, NonEmptyStr, QABaseModel
from character_qa.schemas.enums import EvaluationMethod, EvaluationScope

DEFAULT_REGISTRY_PATH = Path(__file__).resolve().parents[3] / "configs" / "metric_registry.json"


class RegistryError(ValueError):
    """The registry file is missing, unreadable or internally inconsistent."""


class UnknownMetricError(KeyError):
    """A metric id is not defined in the registry."""

    def __str__(self) -> str:  # KeyError would repr() the message
        return str(self.args[0])


class JudgmentType(StrEnum):
    CONFORMANCE = "conformance"  # PASS / PARTIAL / FAIL ...
    ORDINAL_EXPERIENCE = "ordinal_experience"  # 1-5 score


class MetricDefinition(QABaseModel):
    """One metric. Field ``evaluation_procedure`` is the registry's ``evaluation_method``
    text (a procedure description); renamed to avoid confusion with :class:`EvaluationMethod`.
    """

    model_config = QABaseModel.model_config | {"populate_by_name": True}

    id: MetricIdStr
    label_ko: NonEmptyStr
    scope: EvaluationScope
    methods: list[EvaluationMethod] = Field(alias="method", min_length=1)
    operational_definition: NonEmptyStr
    evaluation_procedure: NonEmptyStr = Field(alias="evaluation_method")
    required_evidence: NonEmptyStr
    judgment_type: JudgmentType

    @field_validator("methods", mode="before")
    @classmethod
    def _codes(cls, value: Any) -> Any:
        if isinstance(value, list):
            return [EvaluationMethod.from_code(v) if isinstance(v, str) and len(v) == 1 else v for v in value]
        return value

    @model_validator(mode="after")
    def _check(self) -> MetricDefinition:
        if len(set(self.methods)) != len(self.methods):
            raise ValueError("duplicate method codes")
        if self.judgment_type is JudgmentType.ORDINAL_EXPERIENCE and EvaluationMethod.EXPERIENTIAL not in self.methods:
            raise ValueError("an ordinal_experience metric must allow the E (experiential) method")
        return self

    @property
    def domain_id(self) -> str:
        return self.id.split("-")[0]


class DomainDefinition(QABaseModel):
    id: NonEmptyStr
    name: NonEmptyStr
    label_ko: NonEmptyStr
    metrics: list[MetricDefinition] = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> DomainDefinition:
        for m in self.metrics:
            if m.domain_id != self.id:
                raise ValueError(f"metric {m.id} is listed under domain {self.id}")
        return self


class MetricRegistry(QABaseModel):
    """The whole registry (domains and metrics) plus lookup helpers."""

    schema_status: str
    version: NonEmptyStr
    metric_count: int
    methods: dict[str, str]
    domains: list[DomainDefinition] = Field(min_length=1)

    @model_validator(mode="after")
    def _check(self) -> MetricRegistry:
        domain_ids = [d.id for d in self.domains]
        if len(set(domain_ids)) != len(domain_ids):
            raise ValueError("duplicate domain id")
        ids = [m.id for d in self.domains for m in d.metrics]
        if len(set(ids)) != len(ids):
            dup = sorted({i for i in ids if ids.count(i) > 1})
            raise ValueError(f"duplicate metric id: {dup}")
        if self.metric_count != len(ids):
            raise ValueError(f"metric_count declares {self.metric_count} but {len(ids)} metrics are defined")
        if set(self.methods) != {"D", "S", "E"}:
            raise ValueError(f"methods must define exactly D, S, E; got {sorted(self.methods)}")
        return self

    def iter_metrics(self) -> Iterator[MetricDefinition]:
        for d in self.domains:
            yield from d.metrics

    @property
    def metric_ids(self) -> frozenset[str]:
        return frozenset(m.id for m in self.iter_metrics())

    @property
    def domain_ids(self) -> list[str]:
        return [d.id for d in self.domains]

    def __contains__(self, metric_id: object) -> bool:
        return metric_id in self.metric_ids

    def get(self, metric_id: str) -> MetricDefinition:
        """Return the metric or raise :class:`UnknownMetricError` with a clear message."""
        for m in self.iter_metrics():
            if m.id == metric_id:
                return m
        raise UnknownMetricError(
            f"Unknown metric_id {metric_id!r}; it is not defined in registry v{self.version} "
            f"({self.metric_count} metrics across domains {', '.join(self.domain_ids)})"
        )


def load_registry(path: Path | str | None = None) -> MetricRegistry:
    """Load and validate the metric registry.

    Raises :class:`RegistryError` with the offending path and reason on any failure.
    """
    p = Path(path) if path is not None else DEFAULT_REGISTRY_PATH
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise RegistryError(f"Metric registry file not found: {p}") from None
    except json.JSONDecodeError as e:
        raise RegistryError(f"Metric registry {p} is not valid JSON: {e}") from e
    try:
        return MetricRegistry.model_validate(raw)
    except ValidationError as e:
        raise RegistryError(f"Metric registry {p} failed validation:\n{e}") from e
