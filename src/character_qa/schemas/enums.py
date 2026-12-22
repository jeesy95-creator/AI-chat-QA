"""Enumerations shared by all Character QA data models.

Required enums come from the Phase 1 brief (EvaluationMethod, EvaluationScope,
Verdict, Severity, DefectStatus). The rest are additions; the rationale for each
is documented in ``docs/architecture/data_model.md``.
"""

from __future__ import annotations

from enum import StrEnum


class EvaluationMethod(StrEnum):
    """How a result was produced. Registry codes: D / S / E."""

    DETERMINISTIC = "DETERMINISTIC"  # D: explicit parser / regex / quantitative rule
    SEMANTIC = "SEMANTIC"  # S: meaning-level judgement (LLM draft + human review)
    EXPERIENTIAL = "EXPERIENTIAL"  # E: subjective player rating (1-5)

    @classmethod
    def from_code(cls, code: str) -> EvaluationMethod:
        """Map a registry method code (``D``/``S``/``E``) to the enum."""
        try:
            return _METHOD_CODES[code]
        except KeyError:
            raise ValueError(f"Unknown evaluation method code {code!r}; expected one of D, S, E") from None


_METHOD_CODES = {
    "D": EvaluationMethod.DETERMINISTIC,
    "S": EvaluationMethod.SEMANTIC,
    "E": EvaluationMethod.EXPERIENTIAL,
}


class EvaluationScope(StrEnum):
    """Observation unit of a single evaluation.

    VERSION is intentionally absent: it is an aggregation/comparison unit
    (Phase 6), not a scope in which one result can be produced.
    """

    TURN = "TURN"
    TRANSITION = "TRANSITION"
    SCENE = "SCENE"
    SESSION = "SESSION"


class Verdict(StrEnum):
    """Compliance verdict. Experiential scores are NOT verdicts (see EvaluationResult)."""

    PASS = "PASS"
    PARTIAL = "PARTIAL"
    FAIL = "FAIL"
    UNDETERMINED = "UNDETERMINED"  # context insufficient / criterion unclear / no response
    NOT_APPLICABLE = "NOT_APPLICABLE"  # not applicable by specification
    NOT_OBSERVED = "NOT_OBSERVED"  # applicable, but the event never occurred
    NOT_RUN = "NOT_RUN"  # test/evaluation was not executed

    @property
    def is_assessed(self) -> bool:
        """True for PASS / PARTIAL / FAIL: the criterion was actually applied."""
        return self in (Verdict.PASS, Verdict.PARTIAL, Verdict.FAIL)


class Severity(StrEnum):
    """Defect severity. Independent of verdict and of metric id."""

    CRITICAL = "CRITICAL"
    MAJOR = "MAJOR"
    MINOR = "MINOR"
    COSMETIC = "COSMETIC"


class DefectStatus(StrEnum):
    OPEN = "OPEN"
    IN_PROGRESS = "IN_PROGRESS"
    FIXED = "FIXED"
    RETEST = "RETEST"
    CLOSED = "CLOSED"


# ---- additional enums -------------------------------------------------------


class MessageRole(StrEnum):
    """Who authored the message. Orthogonal to :class:`MessageType`."""

    USER = "USER"
    ASSISTANT = "ASSISTANT"
    SYSTEM = "SYSTEM"
    UNKNOWN = "UNKNOWN"  # real logs: author cannot be determined from the source (never guessed)


class MessageType(StrEnum):
    """What kind of content the message is. Orthogonal to :class:`MessageRole`."""

    RP = "RP"  # in-fiction roleplay
    OOC = "OOC"  # out-of-character (reader-facing information, meta talk)
    COMMAND = "COMMAND"  # command invocation such as ``!개인기록``
    UNKNOWN = "UNKNOWN"  # not yet classified


class RuleType(StrEnum):
    """Mandatory rules are judged conformant/non-conformant; preferences are softer."""

    MANDATORY = "MANDATORY"
    PREFERENCE = "PREFERENCE"


class EvidenceSourceType(StrEnum):
    SPECIFICATION = "SPECIFICATION"  # original setting text
    CONVERSATION_LOG = "CONVERSATION_LOG"
    STATE_SNAPSHOT = "STATE_SNAPSHOT"  # before/after state
    SCREENSHOT = "SCREENSHOT"  # user-supplied screen evidence


class EvaluatorKind(StrEnum):
    HUMAN = "HUMAN"
    RULE_ENGINE = "RULE_ENGINE"
    LLM = "LLM"


class ReviewStatus(StrEnum):
    PENDING = "PENDING"
    CONFIRMED = "CONFIRMED"
    DISPUTED = "DISPUTED"


class DataOrigin(StrEnum):
    """Provenance of a data object. SYNTHETIC must never pose as a real log."""

    SYNTHETIC = "SYNTHETIC"
    CREATOR_PROVIDED = "CREATOR_PROVIDED"


class DatasetSplit(StrEnum):
    """Keeps validation data separate from test data (spec section 8)."""

    FIXTURE = "FIXTURE"  # unit-test fixtures with expected outcomes
    DEVELOPMENT = "DEVELOPMENT"
    VALIDATION = "VALIDATION"
    TEST = "TEST"


# ---- v0.3: version tracking, rule certainty, persistent modes ---------------


class RuleCertainty(StrEnum):
    """How settled the source of a rule is (HOPLON MASTER SETTING §0.1 vocabulary).

    Only CORE rules can back a FAIL / PARTIAL verdict. RECONSTRUCTED rules need
    creator approval first (approval = a new specification version with CORE).
    """

    CORE = "CORE"  # confirmed setting or explicit creator decision
    RECONSTRUCTED = "RECONSTRUCTED"  # restored / summarised, awaiting creator approval
    PROPOSED = "PROPOSED"  # new suggestion, never a violation basis
    OPEN = "OPEN"  # existence or details unknown, never a violation basis

    @property
    def can_back_violation(self) -> bool:
        return self is RuleCertainty.CORE


class ModeState(StrEnum):
    """State of a persistent reader-UI mode (e.g. the status window)."""

    ON = "ON"
    OFF = "OFF"
    UNKNOWN = "UNKNOWN"  # cannot be determined from the data (never guessed)


class SourceLayer(StrEnum):
    """Which layer of the version stack a source document belongs to."""

    CREATION_STANDARD = "CREATION_STANDARD"
    WORLD_SPEC = "WORLD_SPEC"
    CHARACTER_SPEC = "CHARACTER_SPEC"
    CREATOR_DECISION = "CREATOR_DECISION"
    EVALUATION_SPEC = "EVALUATION_SPEC"
    METRIC_REGISTRY = "METRIC_REGISTRY"
    ANNOTATION_GUIDELINE = "ANNOTATION_GUIDELINE"


class SourceStatus(StrEnum):
    ACTIVE = "ACTIVE"
    SUPERSEDED = "SUPERSEDED"
    NOT_RECEIVED = "NOT_RECEIVED"  # known to exist, original text not in the repository


class PromptComponentType(StrEnum):
    """Parts of a prompt actually uploaded to a platform (CREATION STANDARD §11)."""

    CHARACTER_SETTING = "CHARACTER_SETTING"
    NARRATIVE = "NARRATIVE"
    REFERENCE_NOTE = "REFERENCE_NOTE"
    INTRODUCTION = "INTRODUCTION"
    CREATOR_COMMENT = "CREATOR_COMMENT"
    OPENING = "OPENING"
    COMMAND_INSTRUCTION = "COMMAND_INSTRUCTION"
    PERSONA = "PERSONA"
    OTHER = "OTHER"
