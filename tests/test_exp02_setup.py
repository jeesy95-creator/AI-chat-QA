"""EXP-02 setup (D-2026-12-22l): cp-0004 alone, 15 turns x AGN-02/AGN-04 = 30 units, pre-registered selection,
blind form with the judge's own criteria excerpts. No API call."""

from __future__ import annotations

import hashlib
import json
import re

import pytest

from character_qa.io import load_json
from character_qa.judge.context import load_context
from character_qa.judge.prompt import Unit, build_prompt
from character_qa.judge.selection import select_units
from character_qa.reporting import current_view, load_character_dataset, load_reviews
from character_qa.schemas import ConversationSession
from character_qa.schemas.common import MessageRange
from character_qa.schemas.enums import EvaluationScope
from tests.conftest import ROOT

CHAR = ROOT / "data" / "creator_provided" / "hoplon_doha"
EXP = CHAR / "experiments" / "EXP-02"
SID = "cp-hoplon_doha-0004"


@pytest.fixture(scope="module")
def sel():
    return json.loads((EXP / "unit_selection.json").read_text("utf-8"))


@pytest.fixture(scope="module")
def exp():
    return json.loads((EXP / "experiment.json").read_text("utf-8"))


def test_selection_reproduces_from_seed_and_session(sel, registry):
    s = load_json(CHAR / "sessions" / SID / "normalized" / "session.json", ConversationSession)
    again = select_units([s], ["AGN-02", "AGN-04"], registry, turns_per_session=15, seed="EXP-02-2026-12-22", experiment_id="EXP-02")
    assert again["units"] == sel["units"]
    assert sel["selection"]["rule"] == "unit-selection-1" and sel["selection"]["seed"] == "EXP-02-2026-12-22"
    assert sel["selection"]["session_sha256"][SID] == hashlib.sha256((CHAR / "sessions" / SID / "normalized" / "session.json").read_bytes()).hexdigest()
    assert len(sel["units"]) == 30 and {u["metric_id"] for u in sel["units"]} == {"AGN-02", "AGN-04"}


def test_experiment_definition(exp, sel):
    assert exp["units"] == sel["units"] and exp["selection"]["sha256"] == hashlib.sha256((EXP / "unit_selection.json").read_bytes()).hexdigest()
    assert exp["data"]["session_id"] == SID and exp["data"]["role"] == "INDEPENDENT_TEST"
    assert set(exp["data"]["development_sessions_not_combined"]) == {f"cp-hoplon_doha-000{i}" for i in (1, 2, 3)}
    assert exp["criteria"]["criteria_freeze_sha256"] == hashlib.sha256((EXP / "criteria_freeze.json").read_bytes()).hexdigest()
    assert exp["judge"]["fallbacks"] is False and exp["limits"] is None  # API run needs separate approval
    assert any("단일 세션" in x for x in exp["limitations"]) and any("1인" in x for x in exp["limitations"])


ANSWER_ROWS = ("판정", "심각도", "가능한 해석", "판단 이유", "증거 (m번호", "확신도", "사전 노출", "기준 메모", "칸")


def _material(text):
    """Form content without answer cells and table formatting (an editor may re-pad tables)."""
    out = []
    for ln in text.split("\n"):
        s = ln.strip()
        if not s or re.fullmatch(r"\|[\s:\-|]+\|", s):
            continue
        if s.startswith("|"):
            cells = [c.strip() for c in s.strip("|").split("|")]
            if cells[0].startswith(ANSWER_ROWS):
                continue
            s = "|".join(cells)
        out.append(s)
    return out


def test_filled_form_changed_only_answer_cells():
    blank = (EXP / "human_eval_form.blank.md").read_text("utf-8")
    filled = (EXP / "human_eval_form.md").read_text("utf-8")
    tmpl = json.loads((EXP / "human_labels.template.json").read_text("utf-8"))
    assert tmpl["form_sha256"] == hashlib.sha256((EXP / "human_eval_form.blank.md").read_bytes()).hexdigest()
    assert _material(filled) == _material(blank)


def test_form_is_blind_and_complete(exp):
    form = (EXP / "human_eval_form.blank.md").read_text("utf-8")
    for u in exp["units"]:
        assert f"#### {u['unit_id']} — {u['metric_id']} (m{u['sequence_start']:02d}–m{u['sequence_end']:02d})" in form
    assert not re.search(r"PENDING|DEF-CP|RR-0\d\d|cp\d-e\d|eng-|llm-|unit_selection|seed|rationale", form)
    s = load_json(CHAR / "sessions" / SID / "normalized" / "session.json", ConversationSession)
    ctx = load_context(s, CHAR / "context", CHAR / "decisions" / "creator_decisions.md")
    for f in ctx.facts:
        if f.status == "INFERRED":
            assert f.statement not in form and f"{f.fact_id}:" not in form
    assert "qa-annotation-guideline-0.12.1" in form and "NOT_OBSERVED" in form and "기준 메모" in form
    tmpl = json.loads((EXP / "human_labels.template.json").read_text("utf-8"))
    assert [lb["unit_id"] for lb in tmpl["labels"]] == [u["unit_id"] for u in exp["units"]]


def test_form_uses_the_judges_criteria_and_context(exp, registry):
    """Human and judge see the same guideline excerpt and the same confirmed context for a unit."""
    form = (EXP / "human_eval_form.blank.md").read_text("utf-8")
    b = current_view(load_character_dataset(CHAR, ROOT / "data" / "sources" / "source_registry.json"), load_reviews(CHAR))
    s = next(x for x in b.sessions if x.session_id == SID)
    spec = next(x for x in b.specifications if x.specification_id == s.specification_id)
    ctx = load_context(s, CHAR / "context", CHAR / "decisions" / "creator_decisions.md")
    for u in exp["units"][:4]:
        unit = Unit(u["metric_id"], EvaluationScope(registry.get(u["metric_id"]).scope.value),
                    MessageRange(sequence_start=u["sequence_start"], sequence_end=u["sequence_end"]), u["sequence_end"])
        bp = build_prompt(session=s, spec=spec, rules=b.rules, registry=registry, unit=unit, guideline_id="g", provisional_spec=True, context=ctx)
        excerpt = bp.user.split("## 평가자 가이드 발췌 (g)\n", 1)[1].split("\n\n## 자료", 1)[0]
        assert excerpt in form
        for fid in bp.context_fact_ids:
            assert f"- {fid}:" in form
