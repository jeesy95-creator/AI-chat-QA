"""Structured expression model for deterministic rules (representation + validation only).

A :class:`DeterministicCheck` separates
* ``condition`` - when the rule is active (None = always), and
* ``assertion`` - what must hold when it is active.

Both are trees of :class:`Predicate` leaves combined with ``all_of`` / ``any_of`` /
``not_``. Only the 11 operators in :class:`Operator` exist. Nothing here is ever
executed here: no Python expressions, no ``eval``, no callables. Regex patterns are
compiled with google-re2 at validation time to reject malformed or unsupported
patterns (back-references, look-around). ``character_qa.engine`` executes the trees.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Any, Union

from pydantic import Field, StringConstraints, model_validator

from character_qa.regex_safe import MAX_PATTERN_LENGTH, RegexValidationError, compile_pattern
from character_qa.schemas.common import NonEmptyStr, QABaseModel

MAX_DEPTH = 4
MAX_REGEX_LENGTH = MAX_PATTERN_LENGTH
MAX_IN_VALUES = 100

Scalar = Union[str, int, float, bool]

FIELD_PATH_PATTERN = r"^[a-z_][a-z0-9_]*(\.[A-Za-z0-9_\-]+)*$"
FieldPath = Annotated[str, StringConstraints(pattern=FIELD_PATH_PATTERN, max_length=200)]
"""Dotted path such as ``message.content`` or ``persona.attributes.wielder_attributes``."""

_MESSAGE_FIELDS = {"message_id", "role", "message_type", "content", "sequence_index", "metadata"}

FIELD_ROOTS: dict[str, set[str] | None] = {
    "message": _MESSAGE_FIELDS,  # the message under evaluation
    "previous_message": _MESSAGE_FIELDS,  # message immediately before it
    "session": {"platform", "model_name", "metadata"},
    "persona": {"name", "description", "attributes"},
    "spec": None,  # spec.<section>.structured.<key>... (setting values)
    "state": None,  # test-case precondition / snapshot state
    # v0.3 engine vocabulary (derived, read-only; computed by character_qa.engine, never stored)
    "features": None,  # features of the message under evaluation (status_window, body, dialogue, command...)
    "context": None,  # temporal state at that message (mode, form, previous response type, menu...)
}
"""Allowed roots and their first-level fields (None = any first-level key).

Paths below ``metadata`` / ``attributes`` / ``spec`` / ``state`` are free-form keys.
"""


class Operator(StrEnum):
    EQ = "eq"
    NE = "ne"
    GT = "gt"
    GTE = "gte"
    LT = "lt"
    LTE = "lte"
    IN = "in"
    NOT_IN = "not_in"
    EXISTS = "exists"
    CONTAINS = "contains"
    REGEX = "regex"


class Measure(StrEnum):
    """What is compared. Pure, side-effect-free projections of the field value."""

    VALUE = "value"  # the field value itself
    LENGTH = "length"  # len() of a string or list
    COUNT = "count"  # non-overlapping occurrences of the literal ``measure_arg`` in a string


_NUMERIC_OPS = {Operator.GT, Operator.GTE, Operator.LT, Operator.LTE}


def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def validate_field_path(path: str) -> None:
    """Raise ValueError if ``path`` is outside the supported field vocabulary."""
    parts = path.split(".")
    root = parts[0]
    if root not in FIELD_ROOTS:
        raise ValueError(f"unknown field root {root!r}; allowed: {', '.join(FIELD_ROOTS)}")
    allowed = FIELD_ROOTS[root]
    if len(parts) < 2:
        raise ValueError(f"field path {path!r} must name a field below {root!r}")
    if allowed is not None and parts[1] not in allowed:
        raise ValueError(f"unknown field {parts[1]!r} for {root!r}; allowed: {', '.join(sorted(allowed))}")
    if allowed is not None and parts[1] not in {"metadata", "attributes"} and len(parts) > 2:
        raise ValueError(f"field {root}.{parts[1]} has no sub-fields")


class Predicate(QABaseModel):
    """``<measure>(field) <op> value`` or ``... <op> <value_ref field>``."""

    field: FieldPath
    op: Operator
    value: Scalar | list[Scalar] | None = None
    value_ref: FieldPath | None = None  # compare against another field instead of a literal
    measure: Measure = Measure.VALUE
    measure_arg: str | None = None

    @model_validator(mode="after")
    def _check(self) -> Predicate:
        validate_field_path(self.field)
        if self.value_ref is not None:
            validate_field_path(self.value_ref)
            if self.value is not None:
                raise ValueError("give either value or value_ref, not both")
            if self.op in (Operator.EXISTS, Operator.REGEX):
                raise ValueError(f"operator {self.op.value} needs a literal value, not value_ref")

        # measure
        if self.measure is Measure.COUNT:
            if not self.measure_arg:
                raise ValueError("measure 'count' requires a non-empty measure_arg (literal substring)")
        elif self.measure_arg is not None:
            raise ValueError(f"measure_arg is only used with measure 'count', not {self.measure.value!r}")
        if self.measure is not Measure.VALUE and self.op in (Operator.EXISTS, Operator.CONTAINS, Operator.REGEX):
            raise ValueError(f"operator {self.op.value} is not meaningful on a numeric measure ({self.measure.value})")

        if self.value_ref is not None:
            return self
        v, op = self.value, self.op
        numeric_measure = self.measure is not Measure.VALUE
        if op is Operator.EXISTS:
            if not isinstance(v, bool):
                raise ValueError("operator exists requires value true or false")
        elif op in _NUMERIC_OPS:
            if not _is_number(v):
                raise ValueError(f"operator {op.value} requires a numeric value")
        elif op in (Operator.EQ, Operator.NE):
            if v is None or isinstance(v, list):
                raise ValueError(f"operator {op.value} requires a single scalar value")
            if numeric_measure and not _is_number(v):
                raise ValueError(f"measure {self.measure.value} yields a number; compare it with a number")
        elif op in (Operator.IN, Operator.NOT_IN):
            if not isinstance(v, list) or not v:
                raise ValueError(f"operator {op.value} requires a non-empty list")
            if len(v) > MAX_IN_VALUES:
                raise ValueError(f"operator {op.value} accepts at most {MAX_IN_VALUES} values")
            if len({(type(x), x) for x in v}) != len(v):
                raise ValueError(f"operator {op.value} list contains duplicates")
            if numeric_measure and not all(_is_number(x) for x in v):
                raise ValueError(f"measure {self.measure.value} yields a number; list must be numeric")
        elif op is Operator.CONTAINS:
            if v is None or isinstance(v, list):
                raise ValueError("operator contains requires a single scalar (substring or list member)")
        elif op is Operator.REGEX:
            if not isinstance(v, str) or not v:
                raise ValueError("operator regex requires a non-empty pattern string")
            if len(v) > MAX_REGEX_LENGTH:
                raise ValueError(f"regex pattern longer than {MAX_REGEX_LENGTH} characters")
            try:
                compile_pattern(v)
            except RegexValidationError as e:
                raise ValueError(f"invalid regex pattern: {e}") from None
        return self


class AllOf(QABaseModel):
    all_of: list[Expression] = Field(min_length=1)


class AnyOf(QABaseModel):
    any_of: list[Expression] = Field(min_length=1)


class Not(QABaseModel):
    not_: Expression = Field(alias="not")

    model_config = QABaseModel.model_config | {"populate_by_name": True, "serialize_by_alias": True}


Expression = Union[Predicate, AllOf, AnyOf, Not]


def expression_depth(expr: Expression) -> int:
    """Nesting depth of an expression tree (a bare predicate has depth 1)."""
    if isinstance(expr, Predicate):
        return 1
    if isinstance(expr, AllOf):
        return 1 + max(expression_depth(e) for e in expr.all_of)
    if isinstance(expr, AnyOf):
        return 1 + max(expression_depth(e) for e in expr.any_of)
    return 1 + expression_depth(expr.not_)


def iter_predicates(expr: Expression):
    """Yield every predicate leaf of an expression tree."""
    if isinstance(expr, Predicate):
        yield expr
    elif isinstance(expr, AllOf):
        for e in expr.all_of:
            yield from iter_predicates(e)
    elif isinstance(expr, AnyOf):
        for e in expr.any_of:
            yield from iter_predicates(e)
    else:
        yield from iter_predicates(expr.not_)


class DeterministicCheck(QABaseModel):
    """Machine-checkable form of a rule: ``condition`` (when) and ``assertion`` (must hold).

    Which messages a check iterates over is taken from the rule's ``scope``;
    executing checks is explicitly out of scope for Phase 1.1 (Phase 3).
    """

    description: NonEmptyStr
    condition: Expression | None = None
    assertion: Expression

    @model_validator(mode="after")
    def _check(self) -> DeterministicCheck:
        for name, expr in (("condition", self.condition), ("assertion", self.assertion)):
            if expr is not None and expression_depth(expr) > MAX_DEPTH:
                raise ValueError(f"{name} nesting depth exceeds {MAX_DEPTH}")
        return self


AllOf.model_rebuild()
AnyOf.model_rebuild()
Not.model_rebuild()
DeterministicCheck.model_rebuild()
