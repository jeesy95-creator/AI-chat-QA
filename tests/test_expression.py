"""Deterministic rule expression model: representation and validation only (no execution)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from character_qa.schemas import AllOf, DeterministicCheck, Not, Operator, Predicate
from character_qa.schemas.expression import MAX_DEPTH, iter_predicates


def P(**kw):
    return Predicate.model_validate(kw)


def test_exactly_eleven_operators():
    assert {o.value for o in Operator} == {"eq", "ne", "gt", "gte", "lt", "lte", "in", "not_in", "exists", "contains", "regex"}


@pytest.mark.parametrize("pred", [
    {"field": "message.role", "op": "eq", "value": "ASSISTANT"},
    {"field": "message.message_type", "op": "ne", "value": "OOC"},
    {"field": "message.sequence_index", "op": "gt", "value": 0},
    {"field": "message.sequence_index", "op": "gte", "value": 1.5},
    {"field": "message.content", "op": "lt", "value": 500, "measure": "length"},
    {"field": "message.content", "op": "lte", "value": 1, "measure": "count", "measure_arg": "[상태창]"},
    {"field": "message.message_type", "op": "in", "value": ["RP", "OOC"]},
    {"field": "message.message_type", "op": "not_in", "value": ["COMMAND"]},
    {"field": "message.metadata.asset_id", "op": "exists", "value": False},
    {"field": "persona.attributes.wielder_attributes", "op": "contains", "value": "화염"},
    {"field": "message.content", "op": "regex", "value": r"^\[개인기록"},
    {"field": "persona.attributes.wielder_attributes", "op": "lte", "measure": "length",
     "value_ref": "spec.world_rules.structured.max_wielder_attributes"},
    {"field": "state.form", "op": "eq", "value": "FULL_WEAPON"},
])
def test_valid_predicates(pred):
    assert P(**pred).op.value == pred["op"]


@pytest.mark.parametrize("pred, msg", [
    ({"field": "message.content", "op": "like", "value": "x"}, "op"),
    ({"field": "message.content", "op": "eval", "value": "__import__('os')"}, "op"),
    ({"field": "message.content", "op": "gt", "value": "3"}, "numeric value"),
    ({"field": "message.content", "op": "gt", "value": True}, "numeric value"),
    ({"field": "message.content", "op": "eq", "value": None}, "single scalar"),
    ({"field": "message.content", "op": "eq", "value": ["a"]}, "single scalar"),
    ({"field": "message.content", "op": "in", "value": []}, "non-empty list"),
    ({"field": "message.content", "op": "in", "value": "RP"}, "non-empty list"),
    ({"field": "message.content", "op": "in", "value": ["a", "a"]}, "duplicates"),
    ({"field": "message.content", "op": "exists", "value": "yes"}, "true or false"),
    ({"field": "message.content", "op": "regex", "value": "("}, "invalid regex"),
    ({"field": "message.content", "op": "regex", "value": "a" * 301}, "longer than"),
    ({"field": "message.content", "op": "eq", "value": 1, "measure": "count"}, "measure_arg"),
    ({"field": "message.content", "op": "eq", "value": "x", "measure": "count", "measure_arg": "x"}, "number"),
    ({"field": "message.content", "op": "eq", "value": 1, "measure_arg": "x"}, "only used with"),
    ({"field": "message.content", "op": "regex", "value": "x", "measure": "length"}, "not meaningful"),
    ({"field": "message.content", "op": "eq", "value": "x", "value_ref": "message.role"}, "not both"),
    ({"field": "message.content", "op": "regex", "value_ref": "message.role"}, "literal value"),
    ({"field": "os.system", "op": "eq", "value": "x"}, "unknown field root"),
    ({"field": "message.__class__", "op": "eq", "value": "x"}, "unknown field"),
    ({"field": "message.content.upper", "op": "eq", "value": "x"}, "no sub-fields"),
    ({"field": "message", "op": "eq", "value": "x"}, "must name a field"),
    ({"field": "message.content()", "op": "eq", "value": "x"}, "pattern"),
    ({"field": "message.content", "op": "eq", "value": "x", "code": "1+1"}, "Extra inputs"),
])
def test_invalid_predicates(pred, msg):
    with pytest.raises(ValidationError, match=msg):
        P(**pred)


def test_condition_and_assertion_are_separate():
    chk = DeterministicCheck.model_validate({
        "description": "상태창 1회",
        "condition": {"all_of": [{"field": "message.role", "op": "eq", "value": "ASSISTANT"},
                                 {"not": {"field": "message.message_type", "op": "eq", "value": "OOC"}}]},
        "assertion": {"field": "message.content", "op": "eq", "value": 1, "measure": "count", "measure_arg": "[상태창]"},
    })
    assert isinstance(chk.condition, AllOf) and isinstance(chk.condition.all_of[1], Not)
    assert isinstance(chk.assertion, Predicate)
    assert len(list(iter_predicates(chk.condition))) == 2


def test_assertion_required_condition_optional():
    with pytest.raises(ValidationError, match="assertion"):
        DeterministicCheck.model_validate({"description": "x", "condition": {"field": "message.role", "op": "eq", "value": "USER"}})
    assert DeterministicCheck.model_validate(
        {"description": "x", "assertion": {"field": "message.role", "op": "eq", "value": "USER"}}).condition is None


def test_empty_combinator_rejected():
    with pytest.raises(ValidationError):
        DeterministicCheck.model_validate({"description": "x", "assertion": {"all_of": []}})


def test_depth_limit():
    leaf = {"field": "message.role", "op": "eq", "value": "USER"}
    expr = leaf
    for _ in range(MAX_DEPTH):
        expr = {"not": expr}
    with pytest.raises(ValidationError, match="depth"):
        DeterministicCheck.model_validate({"description": "x", "assertion": expr})


def test_roundtrip_uses_not_alias():
    chk = DeterministicCheck.model_validate(
        {"description": "x", "assertion": {"not": {"field": "message.role", "op": "eq", "value": "USER"}}})
    dumped = chk.model_dump(mode="json")
    assert "not" in dumped["assertion"] and "not_" not in dumped["assertion"]
    assert DeterministicCheck.model_validate(dumped) == chk


def test_fixture_rules_carry_checks(fixture_bundle):
    checks = {r.rule_id: r.deterministic for r in fixture_bundle.rules}
    assert checks["STATUS-REQUIRED"] is not None and checks["CMD-PERSONAL-RECORD"] is not None
    assert checks["CAP-ATTR-LIMIT"] is None  # semantic rule: no deterministic form
