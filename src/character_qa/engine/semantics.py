"""Execution semantics of the deterministic expression model (3-valued, Kleene).

Every predicate yields TRUE, FALSE or UNKNOWN. UNKNOWN means "no basis to decide"
and is never turned into PASS or FAIL by the engine.

Field resolution:
* a missing key / missing previous message   -> MISSING
* a feature that could not be determined      -> UNKNOWN (the :data:`UNKNOWN` sentinel)
``exists`` is TRUE/FALSE on MISSING, UNKNOWN on UNKNOWN; every other operator is
UNKNOWN on either. Type mismatches raise :class:`RuleTypeError` (a rule-authoring
error, reported in the run summary, never a verdict).

Combination: ``all_of`` FALSE if any FALSE, else UNKNOWN if any UNKNOWN, else TRUE;
``any_of`` dual; ``not`` keeps UNKNOWN.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from character_qa.regex_safe import RegexInputTooLong, search
from character_qa.schemas.expression import AllOf, AnyOf, Expression, Measure, Not, Operator, Predicate


class _Unknown:
    _inst = None

    def __new__(cls):
        if cls._inst is None:
            cls._inst = super().__new__(cls)
        return cls._inst

    def __repr__(self) -> str:
        return "UNKNOWN"

    def __bool__(self) -> bool:  # pragma: no cover - guard against accidental truthiness
        raise TypeError("UNKNOWN has no truth value")


class _Missing(_Unknown.__base__):  # type: ignore[misc]
    def __repr__(self) -> str:
        return "MISSING"


UNKNOWN = _Unknown()
MISSING = _Missing()


class Truth(StrEnum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"


class RuleTypeError(ValueError):
    """A predicate is not applicable to the value type it met (rule authoring error)."""


@dataclass
class Trace:
    """What was looked at while evaluating one expression (for evidence and reasons)."""

    observed: dict[str, Any] = field(default_factory=dict)
    unknown_fields: list[str] = field(default_factory=list)
    regex_errors: list[str] = field(default_factory=list)


def t_all(values: list[Truth]) -> Truth:
    if Truth.FALSE in values:
        return Truth.FALSE
    return Truth.UNKNOWN if Truth.UNKNOWN in values else Truth.TRUE


def t_any(values: list[Truth]) -> Truth:
    if Truth.TRUE in values:
        return Truth.TRUE
    return Truth.UNKNOWN if Truth.UNKNOWN in values else Truth.FALSE


def t_not(value: Truth) -> Truth:
    return {Truth.TRUE: Truth.FALSE, Truth.FALSE: Truth.TRUE}.get(value, Truth.UNKNOWN)


def _truth(b: bool) -> Truth:
    return Truth.TRUE if b else Truth.FALSE


def resolve(ctx: dict[str, Any], path: str) -> Any:
    cur: Any = ctx
    for part in path.split("."):
        if cur is UNKNOWN:
            return UNKNOWN
        if cur is MISSING or cur is None:
            return MISSING
        if isinstance(cur, dict):
            if part not in cur:
                return MISSING
            cur = cur[part]
        else:
            return MISSING
    return cur


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _measure(p: Predicate, v: Any) -> Any:
    if p.measure is Measure.VALUE:
        return v
    if p.measure is Measure.LENGTH:
        if isinstance(v, (str, list)):
            return len(v)
        raise RuleTypeError(f"{p.field}: measure length needs a string or list, got {type(v).__name__}")
    if not isinstance(v, str):
        raise RuleTypeError(f"{p.field}: measure count needs a string, got {type(v).__name__}")
    return v.count(p.measure_arg or "")


def eval_predicate(p: Predicate, ctx: dict[str, Any], trace: Trace) -> Truth:
    raw = resolve(ctx, p.field)
    trace.observed[p.field] = raw
    if p.op is Operator.EXISTS:
        if raw is UNKNOWN:
            trace.unknown_fields.append(p.field)
            return Truth.UNKNOWN
        return _truth((raw is not MISSING) == bool(p.value))
    if raw is UNKNOWN or raw is MISSING:
        trace.unknown_fields.append(p.field)
        return Truth.UNKNOWN
    v = _measure(p, raw)
    if p.value_ref is not None:
        ref = resolve(ctx, p.value_ref)
        trace.observed[p.value_ref] = ref
        if ref is UNKNOWN or ref is MISSING:
            trace.unknown_fields.append(p.value_ref)
            return Truth.UNKNOWN
        target: Any = ref
    else:
        target = p.value
    op = p.op
    if op in (Operator.GT, Operator.GTE, Operator.LT, Operator.LTE):
        if not (_is_num(v) and _is_num(target)):
            raise RuleTypeError(f"{p.field}: {op.value} compares numbers, got {type(v).__name__} / {type(target).__name__}")
        return _truth({Operator.GT: v > target, Operator.GTE: v >= target, Operator.LT: v < target, Operator.LTE: v <= target}[op])
    if op is Operator.EQ:
        return _truth(v == target and type(v) is type(target) or (_is_num(v) and _is_num(target) and v == target))
    if op is Operator.NE:
        return t_not(_truth(v == target and type(v) is type(target) or (_is_num(v) and _is_num(target) and v == target)))
    if op in (Operator.IN, Operator.NOT_IN):
        if not isinstance(target, list):
            raise RuleTypeError(f"{p.field}: {op.value} needs a list")
        hit = v in target
        return _truth(hit if op is Operator.IN else not hit)
    if op is Operator.CONTAINS:
        if isinstance(v, str):
            if not isinstance(target, str):
                raise RuleTypeError(f"{p.field}: contains on a string needs a string")
            return _truth(target in v)
        if isinstance(v, list):
            return _truth(target in v)
        raise RuleTypeError(f"{p.field}: contains needs a string or list, got {type(v).__name__}")
    if op is Operator.REGEX:
        if not isinstance(v, str):
            raise RuleTypeError(f"{p.field}: regex needs a string, got {type(v).__name__}")
        try:
            return _truth(search(str(target), v, multiline=True) is not None)
        except RegexInputTooLong as e:
            trace.regex_errors.append(f"{p.field}: {e}")
            return Truth.UNKNOWN
    raise RuleTypeError(f"unsupported operator {op}")  # pragma: no cover


def evaluate(expr: Expression | None, ctx: dict[str, Any], trace: Trace) -> Truth:
    """Evaluate an expression tree; None (no condition) is TRUE."""
    if expr is None:
        return Truth.TRUE
    if isinstance(expr, Predicate):
        return eval_predicate(expr, ctx, trace)
    if isinstance(expr, AllOf):
        return t_all([evaluate(e, ctx, trace) for e in expr.all_of])
    if isinstance(expr, AnyOf):
        return t_any([evaluate(e, ctx, trace) for e in expr.any_of])
    if isinstance(expr, Not):
        return t_not(evaluate(expr.not_, ctx, trace))
    raise TypeError(f"unknown expression node {type(expr).__name__}")  # pragma: no cover
