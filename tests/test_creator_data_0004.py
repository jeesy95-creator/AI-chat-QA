"""Integrity of creator-provided session 0004 (WHIF real play log, 2026-12-22). Registration only:
no verdicts, no defects. Boundaries and authorship that the log does not show stay UNKNOWN."""

from __future__ import annotations

import hashlib
import json

import pytest

from character_qa.io import load_json
from character_qa.reporting import load_character_dataset
from character_qa.schemas import ConversationSession, MessageRole
from tests.conftest import ROOT

BASE = ROOT / "data" / "creator_provided" / "hoplon_doha"
SID = "cp-hoplon_doha-0004"
SDIR = BASE / "sessions" / SID
PINNED = {
    SDIR / "raw" / "transcript.txt": "477e5c53a42d5f3b34e92d9a82eabb483325427c0deb1edaaef1982acb88f450",
    SDIR / "raw" / "provenance.json": "15166e827b5a83e64bab1a310dc38b8636f90ac04d28b9434c18eac025a945e2",
    SDIR / "normalized" / "session.json": "d4068d7de5cfb49719db4a59cda14e177a6eff4f84e4e31410a561113b5f67ac",
}


@pytest.fixture(scope="module")
def s():
    return load_json(SDIR / "normalized" / "session.json", ConversationSession)


@pytest.fixture(scope="module")
def raw():
    return (SDIR / "raw" / "transcript.txt").read_text("utf-8")


@pytest.mark.parametrize("path", list(PINNED), ids=lambda p: p.name)
def test_files_pinned(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == PINNED[path]


def test_provenance_hash_matches_raw():
    prov = json.loads((SDIR / "raw" / "provenance.json").read_text("utf-8"))
    assert prov["sha256"] == hashlib.sha256((SDIR / "raw" / "transcript.txt").read_bytes()).hexdigest()


def test_lossless_spans(s, raw):
    """Every message is a verbatim raw span; spans plus input markers plus the excluded creator memo cover
    every non-space character of the raw text exactly once."""
    prov = json.loads((SDIR / "raw" / "provenance.json").read_text("utf-8"))
    cover = [0] * len(raw)
    for m in s.messages:
        a, b = m.metadata["raw_span"]
        assert raw[a:b] == m.content
        spans = [(a, b)] + ([tuple(m.metadata["input_marker"]["raw_span"])] if "input_marker" in m.metadata else [])
        for x, y in spans:
            for k in range(x, y):
                cover[k] += 1
    for ex in prov["excluded_from_messages"]:
        a, b = ex["raw_span"]
        assert raw[a:b] == ex["text"] and ex["kind"] == "CREATOR_MEMO"
        for k in range(a, b):
            cover[k] += 1
    assert max(cover) == 1
    assert [k for k, ch in enumerate(raw) if not ch.isspace() and cover[k] == 0] == []
    assert sorted(m.metadata["raw_span"][0] for m in s.messages) == [m.metadata["raw_span"][0] for m in s.messages]  # original order


def test_inputs_are_exactly_the_marked_lines(s, raw):
    marked = [ln for ln in raw.splitlines() if ln.strip().startswith("->")]
    inputs = [m for m in s.messages if "input_marker" in m.metadata]
    assert len(marked) == len(inputs) == 25
    assert sum(m.role is MessageRole.USER for m in s.messages) == 24
    auto = [m for m in s.messages if m.metadata.get("platform_interaction") == "AUTO_PROGRESS_EXPLICIT_MARK"]
    assert len(auto) == 1 and auto[0].role is MessageRole.UNKNOWN and auto[0].content == "자동 진행"
    pair = next(m for m in s.messages if m.content.startswith("!페어기록"))
    assert pair.content == "!페어기록  오 감사감사" and "boundary_unconfirmed" in pair.metadata


def test_nothing_invented(s):
    """No user input or menu choice is synthesized; unmarked continuations stay UNKNOWN; special outputs keep UNKNOWN authorship."""
    for m in s.messages:
        md = m.metadata
        if md.get("special_output"):
            assert m.role is MessageRole.UNKNOWN and md["authorship"] == "UNKNOWN"
        if md.get("input_before", {}).get("kind") == "NONE_IN_LOG":
            assert md["response_boundary"] == "UNCONFIRMED"
    assert s.messages[0].metadata["opening"] is True and s.messages[0].metadata["authorship"] == "UNKNOWN"
    sel = next(m for m in s.messages if m.metadata.get("special_output") == "SELECT_PROMPT")
    nxt = s.messages[sel.sequence_index + 1]
    assert nxt.role is MessageRole.ASSISTANT and "menu_selection" in nxt.metadata
    assert sum(m.metadata.get("special_output") == "STATUS_WINDOW" for m in s.messages) == 39
    for m in s.messages:  # markers, brackets, [SEAL] and typos kept verbatim
        assert "->" not in m.content
    assert any("[SEAL] 「" in m.content for m in s.messages) and any("맞가" in m.content for m in s.messages)


def test_unconfirmed_fields_not_invented(s):
    assert s.model_name is None and s.deployed_prompt_id is None and s.created_at is None and s.platform == "WHIF(위프)"
    assert s.test_conditions == {"platform_mode": "UNKNOWN", "auto_progress": "USED", "text_capture_stage": "UNKNOWN", "elicitation": "NATURAL"}
    assert s.user_persona.name == "윤가온" and s.initial_mode_states == {} and s.mode_events == []


def test_registration_only_and_not_yet_eligible():
    b = load_character_dataset(BASE, ROOT / "data" / "sources" / "source_registry.json")
    assert not [e for e in b.evaluations if e.session_id == SID] and not [d for d in b.defects if any(i.startswith("cp4-") for i in d.evaluation_ids)]
    groups = json.loads((BASE / "dataset" / "chat_groups.json").read_text("utf-8"))["groups"]
    g = next(g for g in groups if SID in g["sessions"])
    assert g["relation_status"] == "CONFIRMED" and "D-2026-12-22d" in g["basis"]  # new platform, different chat
    prov = json.loads((SDIR / "raw" / "provenance.json").read_text("utf-8"))
    assert prov["exp02_eligibility"].startswith("PENDING")  # registration-time record, not rewritten
    exp02 = {p.name for p in (BASE / "experiments" / "EXP-02").iterdir()}
    assert "judge_runs" not in exp02 or "human_labels.snapshot.json" in exp02  # a judge run only after labels are frozen


def test_creator_confirmations_live_in_the_overlay_not_the_session(s):
    """D-2026-12-22d/e: confirmed facts go to context/, the registered session keeps its UNKNOWN marks."""
    from character_qa.judge.context import load_context
    ctx = load_context(s, BASE / "context", BASE / "decisions" / "creator_decisions.md")
    f = {x.fact_id: x for x in ctx.facts}
    pulled = {m.message_id for m in s.messages if m.metadata.get("response_boundary") == "UNCONFIRMED"}
    assert set(f["CTX-F04"].message_ids) == pulled and f["CTX-F04"].status == "CONFIRMED"
    assert f["CTX-F05"].message_ids == [f"{SID}-m07", f"{SID}-m08"]  # '자동 진행' was the creator's own mark, not an input
    notice = next(m for m in s.messages if m.metadata.get("special_output") == "AFFECTION_LEVEL_NOTICE")
    assert f["CTX-F10"].message_ids == [notice.message_id] and "PLATFORM" in f["CTX-F10"].statement
    assert notice.metadata["authorship"] == "UNKNOWN" and notice.role is MessageRole.UNKNOWN  # session file not rewritten
    assert {x.fact_id for x in ctx.facts if x.status == "INFERRED"} == {"CTX-F11", "CTX-F12", "CTX-F13"}
    # facts the creator did not state stay unconfirmed
    assert "확인되지 않았다" in f["CTX-F08"].statement
    # D-2026-12-22h: pull-to-continue scope = Melting story-mode auto-progress (actions, dialogue, abilities);
    # user emotions were asked in the same question and stay unconfirmed
    assert set(f["CTX-F16"].message_ids) == pulled | {f"{SID}-m08"} and len(f["CTX-F16"].message_ids) == 13
    assert "감정" in f["CTX-F16"].statement and "확인되지 않았다" in f["CTX-F16"].statement
    assert s.model_name is None and s.deployed_prompt_id is None
    assert "루비모델" in f["CTX-F14"].statement and f["CTX-F14"].basis == ["D-2026-12-22f"]  # platform's own name, kept out of the session file
