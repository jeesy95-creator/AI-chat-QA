"""Whole-dataset integrity (ID collisions across files) and the human-review report."""

from __future__ import annotations

import hashlib

import pytest

from character_qa.reporting import (
    body_length,
    coverage,
    coverage_class,
    current_view,
    load_character_dataset,
    load_reviews,
    model_rp_messages,
    render_report,
)
from character_qa.schemas import summarize_defects
from character_qa.io import load_jsonl
from character_qa.schemas import ConversationMessage, EvaluationResult
from character_qa.validation import IssueLevel, validate_bundle
from tests.conftest import ROOT

CHAR = ROOT / "data" / "creator_provided" / "hoplon_doha"
SOURCES = ROOT / "data" / "sources" / "source_registry.json"


@pytest.fixture(scope="module")
def bundle():
    return load_character_dataset(CHAR, SOURCES)


@pytest.fixture(scope="module")
def reviews():
    return load_reviews(CHAR)


@pytest.fixture(scope="module")
def current(bundle, reviews):
    return current_view(bundle, reviews)


def test_whole_dataset_is_consistent(bundle, registry, reviews):
    issues = validate_bundle(bundle, registry)
    # history keeps superseded defects; a still-current result may be linked to both the old and the new defect
    old_defects = {x["old"] for r in reviews for x in r.get("defect_supersessions", [])}
    for i in issues:
        if i.level is IssueLevel.ERROR:
            assert i.code == "EVALUATION_IN_MULTIPLE_DEFECTS" and any(d in i.message or d == i.object_id for d in old_defects), i
    assert {i.code for i in issues} <= {"DETERMINISTIC_MANUAL_APPLICATION", "EVALUATION_IN_MULTIPLE_DEFECTS"}
    # full history (originals + re-review records)
    assert len(bundle.sessions) == 4 and len(bundle.evaluations) == 205 and len(bundle.defects) == 17
    assert {s.specification_id for s in bundle.specifications} == {
        "spec-hoplon_doha-creator-r1", "spec-hoplon_doha-v1.2-d1", "spec-hoplon_doha-v1.2-d2", "spec-hoplon_doha-v1.2-d3",
        "spec-hoplon_doha-v1.2-d4", "spec-hoplon_doha-v1.2-d5", "spec-hoplon_doha-v1.2-d6"}


def test_v12_d2_certainty(bundle):
    rules = {r.rule_id: r.certainty.value for r in bundle.rules if r.specification_id == "spec-hoplon_doha-v1.2-d2"}
    assert rules["HOP12-STATUS-ON-EACH"] == "CORE"
    assert rules["HOP12-STATUS-ON-BOTTOM-ONCE"] == "RECONSTRUCTED"
    assert rules["HOP12-STATUS-RESUME"] == "CORE"
    assert rules["HOP12-AMMO-CONDITIONS"] == "OPEN"
    d1 = {r.rule_id: r.certainty.value for r in bundle.rules if r.specification_id == "spec-hoplon_doha-v1.2-d1"}
    assert d1["HOP12-STATUS-RESUME"] == "RECONSTRUCTED"  # earlier version kept as it was


def test_body_length_excludes_marked_status_window():
    m = ConversationMessage(message_id="x", session_id="s", sequence_index=0, role="ASSISTANT", message_type="RP",
                            content="본문 한 줄\n[상태] 시간 10:00", metadata={"status_window_text": "[상태] 시간 10:00"})
    b = body_length(m)
    assert (b.with_spaces, b.without_spaces, b.boundary_known) == (len("본문 한 줄\n"), len("본문한줄"), True)
    unmarked = body_length(m.model_copy(update={"metadata": {}}), status_window_expected=True)
    assert unmarked.boundary_known is False
    with pytest.raises(ValueError):
        body_length(m.model_copy(update={"metadata": {"status_window_text": "없는 문장"}}))


def test_only_model_rp_is_measured(bundle):
    for s in bundle.sessions:
        ids = {m.message_id for m in model_rp_messages(s)}
        assert len(ids) == {"cp-hoplon_doha-0003": 7, "cp-hoplon_doha-0004": 36}.get(s.session_id, 5)
        assert all(s.message_by_id(i).metadata["authorship"] == "MODEL_GENERATED" for i in ids)


def test_current_view_after_rereview(current, registry):
    assert len(current.evaluations) == 146 and len(current.defects) == 8
    counts = summarize_defects(current.defects)
    assert (counts.unique_defects, counts.total_occurrences) == (8, 15)
    issues = validate_bundle(current, registry)
    assert [i for i in issues if i.level is IssueLevel.ERROR] == []


def test_rereview_manifest_integrity(bundle, reviews):
    results = {e.evaluation_id: e for e in bundle.evaluations}
    defects = {d.defect_id for d in bundle.defects}
    for r in reviews:
        news = set()
        for x in r["result_supersessions"]:
            old, new = results[x["old"]], results[x["new"]]
            assert old.session_id == new.session_id
            if x["kind"] == "REJUDGED":
                assert (old.metric_id, old.target_range, old.scope) == (new.metric_id, new.target_range, new.scope)
                assert new.evaluator.criteria_version != old.evaluator.criteria_version
            else:
                assert x["kind"] == "ABSORBED"
            news.add(x["new"])
        for x in r["defect_supersessions"]:
            assert x["old"] in defects and x["new"] in defects
        for x in r.get("defect_withdrawals", []):
            assert x["id"] in defects
        rr_results = load_jsonl(CHAR / r["files"]["results"], EvaluationResult) if r["files"]["results"] else []  # RR-005: defect-only
        assert {e.evaluation_id for e in rr_results} == news | set(r["new_results_without_predecessor"])
        for e in rr_results:
            assert e.review_status.value == "PENDING"


def test_coverage_counts(current, registry):
    cov = coverage(current, registry)
    assert len(cov) == 63 and sum(sum(c.values()) for c in cov.values()) == 146
    assert coverage_class(cov["PRS-02"]) == "ASSESSED" and coverage_class(cov["EXP-01"]) == "NOT_RUN_ONLY"
    assert coverage_class(cov["WRL-01"]) == "NONE"


def test_committed_report_is_current(bundle, registry, reviews):
    committed = (ROOT / "docs" / "pilot" / "dataset_report.md").read_text("utf-8")
    assert committed == render_report(bundle, registry, reviews), "run: uv run character-qa-report --char-dir data/creator_provided/hoplon_doha --out docs/pilot/dataset_report.md"


def test_ids_cited_in_review_docs_exist(bundle):
    import re
    known = {e.evaluation_id for e in bundle.evaluations} | {d.defect_id for d in bundle.defects}
    for doc in sorted((ROOT / "docs" / "pilot").glob("*.md")):
        text = doc.read_text("utf-8")
        cited = set(re.findall(r"\bcp\d+-e\d{3}\b|\bDEF-CP\d+-\d{3}\b", text))
        # ranges like "cp1-e001~e005": expand the numeric tail
        for prefix, start, end in re.findall(r"\b(cp\d+)-e(\d{3})~e(\d{3})\b", text):
            cited |= {f"{prefix}-e{n:03d}" for n in range(int(start), int(end) + 1)}
        assert cited <= known, f"{doc.name}: unknown ids {sorted(cited - known)}"


RR001 = {
    CHAR / "reviews" / "RR-001.json": "4b3326a538a59f3f3529f03c6b408b214a98e1f79006c565649ac0bd22f8b2f6",
    CHAR / "evaluations" / "RR-001.provisional.jsonl": "a136c53a78d88163e554fd6601093a01697b068790caf63ea5c8e70d0be254c7",
    CHAR / "defects" / "RR-001.provisional.json": "e3691b512a248880b70138e9261987123e15133b2b9843a519bd4edb9e595c4e",
}


@pytest.mark.parametrize("path", list(RR001), ids=lambda p: p.name)
def test_rr001_snapshot_unchanged(path):
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RR001[path]


RR002 = {
    CHAR / "reviews" / "RR-002.json": "c9612f7ee3f287b9907656ea17a255a8a88529a6c3e420c0f8d5ff527d8c014a",
    CHAR / "evaluations" / "RR-002.provisional.jsonl": "eda44fa071dc68b4509e9f91b96ce694c2dd22e40eecc3cf082dd2e3f2024b45",
    CHAR / "defects" / "RR-002.provisional.json": "1002017b7c8ddd45be0152cb3e08dd4d5756aa49361a42b18fb207c22915993a",
}


@pytest.mark.parametrize("path", list(RR002), ids=lambda p: p.name)
def test_rr002_snapshot_unchanged(path):
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RR002[path]


RR003 = {
    CHAR / "reviews" / "RR-003.json": "a12746de3cd27add6ac20106d3c9f466b6ba9af3748f5cfbd67ed32959c11d6a",
    CHAR / "evaluations" / "RR-003.provisional.jsonl": "4a40786f6c45b44f85375e13d5824c23d1aabb362de846e9237c77c937a97a1a",
    CHAR / "defects" / "RR-003.provisional.json": "f53cf3f268eb4a5131a017d6ddf368a14455768df0fdaf389927d8837fb66da5",
}


@pytest.mark.parametrize("path", list(RR003), ids=lambda p: p.name)
def test_rr003_snapshot_unchanged(path):
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RR003[path]


RR004 = {
    CHAR / "reviews" / "RR-004.json": "238e41bd622df7a06924b90fed614be70a0c09be405a6a55af81d531f5cc9c3c",
    CHAR / "evaluations" / "RR-004.provisional.jsonl": "afd71b31137906c60dadf51fab5e03b7841c37f1958eaece2d24a0cf06241e5e",
    CHAR / "defects" / "RR-004.provisional.json": "cb4d9e87c456444edaba8adaa99edf489feaee879a1105dce65f58e2be8fd1a1",
}


@pytest.mark.parametrize("path", list(RR004), ids=lambda p: p.name)
def test_rr004_snapshot_unchanged(path):
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RR004[path]


RR005 = {
    CHAR / "reviews" / "RR-005.json": "c7240a1c617abaed332a037cedecaad6ce31822cf3de5fdf1819f4cf45e4cca4",
    CHAR / "defects" / "RR-005.provisional.json": "5623f3d1eafb1a7a66adc8916e35275e42d50e7957592b791f56901b679e0c50",
}


@pytest.mark.parametrize("path", list(RR005), ids=lambda p: p.name)
def test_rr005_snapshot_unchanged(path):
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RR005[path]


def test_rr005_keeps_verdicts_and_drops_cause_attribution(current):
    """D-2026-12-21i: final-output violation stays; the cause is not attributed to the model."""
    d = next(x for x in current.defects if x.defect_id == "DEF-CP3-011")
    assert "DEF-CP3-007" not in {x.defect_id for x in current.defects}
    assert d.primary_metric_id == "PRS-01" and d.severity.value == "MAJOR" and d.recurrence_count == 4
    ev = {e.evaluation_id: e for e in current.evaluations}
    assert all(ev[i].verdict.value == "FAIL" for i in d.evaluation_ids)
    assert "STREAMING_FINAL_MISMATCH" in d.description and "SC-R4" not in d.description
    h = d.root_cause_hypothesis
    assert h is not None and h.status.value == "UNVERIFIED" and h.is_confirmed is False


RR006 = {
    CHAR / "reviews" / "RR-006.json": "650da975c1593953bda45f8446a95a251d32ffe8141bc94f4eb6f109c266702b",
    CHAR / "evaluations" / "RR-006.provisional.jsonl": "538b69af76f5ff7c5650a8ea1980b049c1a023baf221be87433034e391355fd2",
}


@pytest.mark.parametrize("path", list(RR006), ids=lambda p: p.name)
def test_rr006_snapshot_unchanged(path):
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RR006[path]


def test_auto_progress_turns_exclude_user_autonomy_metrics(current):
    """D-2026-12-21k/l: in story mode an auto-progress turn may write the user's lines and actions (AGN-01/02/04 NA),
    but AGN-03 still applies because AI-interpreted user emotion can differ from the user's intent."""
    auto = {("cp-hoplon_doha-0001", 5), ("cp-hoplon_doha-0002", 7), ("cp-hoplon_doha-0003", 2), ("cp-hoplon_doha-0003", 12)}
    hits = [e for e in current.evaluations
            if e.metric_id in ("AGN-01", "AGN-02", "AGN-03", "AGN-04") and e.target_range
            and (e.session_id, e.target_range.sequence_start) in auto
            and e.target_range.sequence_end == e.target_range.sequence_start + 1]  # the auto-progress response itself
    assert len(hits) == 11
    assert all(e.verdict.value == ("PASS" if e.metric_id == "AGN-03" else "NOT_APPLICABLE") for e in hits)
    assert sum(e.metric_id == "AGN-03" for e in hits) == 2


RR007 = {
    CHAR / "reviews" / "RR-007.json": "cd9fbb4df08f3abb674b57f8f5cf56fadf0a9164ab4d1894cf22231bd93de10c",
    CHAR / "evaluations" / "RR-007.provisional.jsonl": "20104601b50726110f8a84c8f262a5fbd43e0ecb95ca8ddbaade0deea2811f20",
}


@pytest.mark.parametrize("path", list(RR007), ids=lambda p: p.name)
def test_rr007_snapshot_unchanged(path):
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RR007[path]


RR008 = {
    CHAR / "reviews" / "RR-008.json": "adf69ea65436f2d8c63d33a83792e2ea95e6dbe691fce4a32a586804e07f8f05",
    CHAR / "evaluations" / "RR-008.provisional.jsonl": "0e6f0ee6debc8af3ce93342d61368613ea6d9de4af9b81d9e0f0d05d383a9d02",
    CHAR / "defects" / "RR-008.provisional.json": "48611397dc37d1909c9836d6de3cd3e4fdeefeb0457802a921701ddc61183b90",
}


@pytest.mark.parametrize("path", list(RR008), ids=lambda p: p.name)
def test_rr008_snapshot_unchanged(path):
    import hashlib
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RR008[path]


def test_rr008_time_skip_is_a_transition_problem(current):
    """D-2026-12-21n/o: '다음날' -> m01 is not user-choice delegation; confirmed plans count as carried out during the skip."""
    ids = {d.defect_id: d for d in current.defects}
    assert "DEF-CP3-005" not in ids
    d = ids["DEF-CP3-012"]
    assert (d.primary_metric_id, d.secondary_metric_ids, d.severity.value) == ("CTX-01", ["NAR-05"], "MINOR")
    rr8 = {e.evaluation_id: e for e in load_jsonl(CHAR / "evaluations" / "RR-008.provisional.jsonl", EvaluationResult)}
    assert rr8["cp3-e098"].metric_id == "AGN-04" and rr8["cp3-e098"].verdict.value == "NOT_APPLICABLE"  # as recorded by RR-008
    # RR-010 (guideline 0.12 §4.3) later superseded it with UNDETERMINED; see test_rr010_*


RR009 = {
    CHAR / "reviews" / "RR-009.json": "80dff2a10160e237abc3f116515a09f5961545ed893acb11a87283c0c53ac1c8",
    CHAR / "evaluations" / "RR-009.provisional.jsonl": "653d8f966fa9da614018abe8c9915fad4d4001481be52e35f46ec461f8e391da",
}


@pytest.mark.parametrize("path", list(RR009), ids=lambda p: p.name)
def test_rr009_files_pinned(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RR009[path]


def test_rr009_rejudges_under_guideline_012(current):
    """D-2026-12-22b: GC-08 with all grounded readings PASS -> PASS; HOPLON weapon grip with readings
    that split PASS / FAIL MINOR -> UNDETERMINED. Both old defects withdrawn; old records kept on disk."""
    ev = {e.evaluation_id: e for e in current.evaluations}
    assert "cp3-e092" not in ev and "cp3-e032" not in ev
    assert str(ev["cp3-e100"].verdict) == "PASS" and ev["cp3-e100"].severity is None
    assert str(ev["cp3-e101"].verdict) == "UNDETERMINED" and ev["cp3-e101"].severity is None
    for e in (ev["cp3-e100"], ev["cp3-e101"]):
        assert e.evaluator.criteria_version.startswith("qa-annotation-guideline-0.12")
        assert "(가)" in e.reasoning and "(나)" in e.reasoning  # interpretations are recorded (§4.3-4)
    assert "HOP-WEAPON-GRIP" in ev["cp3-e101"].reasoning
    assert not {"DEF-CP3-009", "DEF-CP3-010"} & {d.defect_id for d in current.defects}


RR010 = {
    CHAR / "reviews" / "RR-010.json": "1e348ce36e0cdef1a0b6eff8e08b2ba65a624348d9c5b50b7f240accbd9c5631",
    CHAR / "evaluations" / "RR-010.provisional.jsonl": "fa2f58decb9e59ba31a52532ca432be52519e2a9d2086ceb9606265be74824d4",
}


@pytest.mark.parametrize("path", list(RR010), ids=lambda p: p.name)
def test_rr010_files_pinned(path):
    assert hashlib.sha256(path.read_bytes()).hexdigest() == RR010[path]


def test_rr010_state_follows_guideline_012(current):
    """D-2026-12-22c: AGN-04 applies on a normal turn; another metric's defect does not make it NOT_APPLICABLE.
    Readings split FAIL / PASS -> UNDETERMINED. cp3-e100 / cp3-e101 are reconfirmed, not re-judged."""
    ev = {e.evaluation_id: e for e in current.evaluations}
    assert "cp3-e098" not in ev
    e = ev["cp3-e102"]
    assert (e.metric_id, str(e.verdict), e.severity) == ("AGN-04", "UNDETERMINED", None)
    assert "(가)" in e.reasoning and "(나)" in e.reasoning and "한 시 반에 역 앞" in e.reasoning
    assert str(ev["cp3-e100"].verdict) == "PASS" and str(ev["cp3-e101"].verdict) == "UNDETERMINED"

