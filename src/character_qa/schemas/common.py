"""Shared base model, constrained string types and small value objects."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

DATA_SCHEMA_VERSION = "0.3"
"""Version of the *data* schema (these models). Independent of taxonomy (registry) version."""

READABLE_DATA_SCHEMA_VERSIONS: tuple[str, ...] = ("0.2", "0.3")
"""v0.3 only adds optional fields and new object types, so v0.2 data is read as-is."""

ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:\-]{0,127}$"
METRIC_ID_PATTERN = r"^[A-Z]{3}-\d{2}$"

IdStr = Annotated[str, StringConstraints(pattern=ID_PATTERN)]
"""Opaque identifier: ASCII letters/digits and ``. _ : -``, max 128 chars."""

MetricIdStr = Annotated[str, StringConstraints(pattern=METRIC_ID_PATTERN)]
"""Metric id format only (``CHR-01``). Existence is checked against the registry elsewhere."""

NonEmptyStr = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

Sha256Str = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]
"""Lower-case hex SHA-256 digest of the exact bytes of a preserved file."""


class QABaseModel(BaseModel):
    """Base for all models: unknown fields are errors, assignments are re-validated."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class SourceReference(QABaseModel):
    """Pointer to an original source document (setting text, creation standard...)."""

    ref_id: IdStr
    title: NonEmptyStr
    location: str | None = None  # e.g. section / line range inside the source
    version: str | None = None


class MessageRange(QABaseModel):
    """Inclusive range of ``sequence_index`` values inside one session."""

    sequence_start: int = Field(ge=0)
    sequence_end: int = Field(ge=0)

    @model_validator(mode="after")
    def _check(self) -> MessageRange:
        if self.sequence_start > self.sequence_end:
            raise ValueError("sequence_start must be <= sequence_end")
        return self


class HypothesisStatus(StrEnum):
    """How far a cause hypothesis is supported. There is deliberately no CONFIRMED."""

    UNVERIFIED = "UNVERIFIED"
    SUPPORTED = "SUPPORTED"  # consistent with cited evidence, still not a fact
    REFUTED = "REFUTED"


class RootCauseHypothesis(QABaseModel):
    """An *estimated* cause. Never a confirmed fact, never evidence itself.

    Observed violations live in ``Evidence``; this object only *points* at them
    through ``basis_evidence_ids``. ``is_confirmed`` can only be ``False``.
    """

    statement: NonEmptyStr
    is_confirmed: Literal[False] = False
    status: HypothesisStatus = HypothesisStatus.UNVERIFIED
    basis_evidence_ids: list[IdStr] = Field(default_factory=list)
    rationale: str | None = None  # reasoning from evidence to hypothesis (inference, not observation)

    @model_validator(mode="after")
    def _check(self) -> RootCauseHypothesis:
        if len(set(self.basis_evidence_ids)) != len(self.basis_evidence_ids):
            raise ValueError("basis_evidence_ids contains duplicates")
        if self.status is HypothesisStatus.SUPPORTED and not self.basis_evidence_ids:
            raise ValueError("a SUPPORTED hypothesis must cite basis_evidence_ids")
        return self
