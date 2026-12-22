"""Pre-registered unit selection (unit-selection-1) and the 0.12.1 relocation. Existing sessions are used
only to exercise the tool; they are not EXP-02 data."""

from __future__ import annotations

import json

import pytest

from character_qa.judge.experiment import main as exp_main
from character_qa.judge.selection import RULE_ID, SelectionError, candidate_turns, select_units
from character_qa.reporting import load_character_dataset
from tests.conftest import ROOT

CHAR = ROOT / "data" / "creator_provided" / "hoplon_doha"


@pytest.fixture(scope="module")
def sessions():
    b = load_character_dataset(CHAR, ROOT / "data" / "sources" / "source_registry.json")
    return {s.session_id: s for s in b.sessions}


def test_candidates_are_structural_and_include_auto_progress_turns(sessions, registry):
    s3 = sessions["cp-hoplon_doha-0003"]
    c = candidate_turns(s3, ["AGN-02", "AGN-04"], registry)
    assert c == [(0, 1), (2, 3), (4, 5), (6, 7), (8, 9), (10, 11), (12, 13)]  # every model RP response, auto-progress included
    with pytest.raises(SelectionError, match="TURN"):
        candidate_turns(s3, ["NAR-05"], registry)  # TRANSITION metrics are outside the rule


def test_selection_is_seeded_and_ignores_text(sessions, registry):
    ss = [sessions["cp-hoplon_doha-0001"], sessions["cp-hoplon_doha-0003"]]
    a = select_units(ss, ["AGN-02", "AGN-04"], registry, turns_per_session=5, seed="s1", experiment_id="T")
    b = select_units(ss, ["AGN-04", "AGN-02"], registry, turns_per_session=5, seed="s1", experiment_id="T")
    assert a["units"] == b["units"] and a["selection"]["rule"] == RULE_ID
    assert len(a["units"]) == 20 and {u["metric_id"] for u in a["units"]} == {"AGN-02", "AGN-04"}
    # rewriting every message text does not change the selection: the rule never reads content
    blank = [s.model_copy(update={"messages": [m.model_copy(update={"content": "x"}) for m in s.messages]}) for s in ss]
    c = select_units(blank, ["AGN-02", "AGN-04"], registry, turns_per_session=5, seed="s1", experiment_id="T")
    assert c["units"] == a["units"]
    d = select_units(ss, ["AGN-02", "AGN-04"], registry, turns_per_session=5, seed="s2", experiment_id="T")
    assert d["units"] != a["units"]


def test_shortfall_is_topped_up_by_rule(sessions, registry):
    ss = [sessions["cp-hoplon_doha-0001"], sessions["cp-hoplon_doha-0003"]]
    n = {s.session_id: len(candidate_turns(s, ["AGN-02"], registry)) for s in ss}
    big = max(n.values())
    doc = select_units(ss, ["AGN-02"], registry, turns_per_session=big, seed="s1", experiment_id="T")
    sel = doc["selection"]
    assert sum(len(v) for v in sel["selected_turns"].values()) == min(big * 2, sum(n.values()))
    assert sel["unfilled"] == max(0, big * 2 - sum(n.values()))
    assert len(sel["topup"]) == big * 2 - sum(min(big, v) for v in n.values()) - sel["unfilled"]


def test_cli_never_overwrites(tmp_path, capsys):
    out = tmp_path / "units.json"
    args = ["select-units", "--char-dir", str(CHAR), "--session", "cp-hoplon_doha-0003", "--metrics", "AGN-02,AGN-04",
            "--turns-per-session", "3", "--seed", "t", "--experiment-id", "T", "--out", str(out)]
    assert exp_main(args) == 0
    doc = json.loads(out.read_text("utf-8"))
    assert len(doc["units"]) == 6 and doc["selection"]["session_sha256"]["cp-hoplon_doha-0003"]
    assert exp_main(args) == 1  # refuses to overwrite


def test_guideline_0121_moved_hoplon_rules_without_changing_them():
    old = (ROOT / "docs" / "annotation" / "archive" / "annotation_guideline_0.12.md").read_text("utf-8")
    new = (ROOT / "docs" / "annotation" / "annotation_guideline.md").read_text("utf-8")
    row = lambda text, gid: next(ln for ln in text.splitlines() if ln.startswith(f"| {gid} |"))  # noqa: E731
    assert row(new, "GC-10") == row(old, "GC-10")
    assert row(new, "GC-09") == row(old, "GC-09").replace("§6.4 무기 파지 절차로 AGN-02를 판정한다", "§7.1 HOP-WEAPON-GRIP으로 AGN-02를 판정한다")
    general = new.split("## 7. HOPLON")[0].split("## 1. 목적과 범위")[1]
    for word in ("텔룸", "윌더", "각인 채널", "무기형 도하", "| GC-09", "| GC-10"):
        assert word not in general, word
    assert new.index("### 7.2 HOP-WEAPON-OPS") > new.index("## 7. HOPLON")


def test_human_labels_may_say_not_observed():
    """Guideline 0.12 §4.3: a selected turn with no opportunity for the metric is NOT_OBSERVED (needed by unit-selection-1)."""
    from character_qa.judge.experiment import HUMAN_VERDICTS
    assert "NOT_OBSERVED" in HUMAN_VERDICTS and "NOT_RUN" not in HUMAN_VERDICTS  # NOT_RUN is a run state, not a label
