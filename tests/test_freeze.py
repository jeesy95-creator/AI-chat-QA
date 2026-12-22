"""Dataset freeze preparation: chat grouping, split guard, gold/pending separation, hash pinning."""

from __future__ import annotations

import json

import pytest

from character_qa.freeze import FreezeError, build_freeze_manifest, check_groups, load_chat_groups, verify_freeze
from tests.conftest import ROOT

CHAR = ROOT / "data" / "creator_provided" / "hoplon_doha"
GROUPS = CHAR / "dataset" / "chat_groups.json"
SOURCES = ROOT / "data" / "sources" / "source_registry.json"


def _build(**kw):
    return build_freeze_manifest(freeze_id="F-TEST", char_dir=CHAR, repo_root=ROOT, sources_path=SOURCES, groups_path=GROUPS, **kw)


def test_every_session_in_exactly_one_group():
    groups = load_chat_groups(GROUPS)
    owner = check_groups(groups, {"cp-hoplon_doha-0001", "cp-hoplon_doha-0002", "cp-hoplon_doha-0003", "cp-hoplon_doha-0004"})
    assert owner["cp-hoplon_doha-0002"] == owner["cp-hoplon_doha-0003"]  # same chat (D-2026-12-21c-4, f)
    assert owner["cp-hoplon_doha-0001"] != owner["cp-hoplon_doha-0002"]
    with pytest.raises(FreezeError, match="without a chat group"):
        check_groups(groups, set(owner) | {"cp-hoplon_doha-9999"})


def test_manifest_separates_gold_and_pending():
    m = _build()
    assert m["counts"]["gold_results"] == 0  # nothing human-confirmed yet
    assert m["counts"]["pending_results"] == 146 and m["counts"]["pending_defects"] == 8
    assert set(m["session_splits"].values()) == {None}
    assert m["versions"]["annotation_guideline"] == "qa-annotation-guideline-0.12.1"
    assert m["versions"]["reviews_applied"] == ["RR-001", "RR-002", "RR-003", "RR-004", "RR-005", "RR-006", "RR-007", "RR-008", "RR-009", "RR-010"]
    assert verify_freeze(m, ROOT) == []


def test_split_assigned_per_group_only():
    m = _build(splits={"CG-002": "VALIDATION"})
    assert m["session_splits"]["cp-hoplon_doha-0002"] == m["session_splits"]["cp-hoplon_doha-0003"] == "VALIDATION"
    with pytest.raises(FreezeError, match="UNCONFIRMED"):
        _build(splits={"CG-001": "TEST"})
    assert _build(splits={"CG-001": "DEVELOPMENT"})["session_splits"]["cp-hoplon_doha-0001"] == "DEVELOPMENT"
    with pytest.raises(FreezeError, match="unknown split"):
        _build(splits={"CG-002": "GOLD"})


def test_verify_detects_tampering():
    m = _build()
    some = next(iter(m["files"]))
    tampered = json.loads(json.dumps(m))
    tampered["files"][some] = "0" * 64
    assert verify_freeze(tampered, ROOT) == [f"changed: {some}"]


def test_cli_writes_once_and_verifies(tmp_path):
    from character_qa.freeze import main
    out = tmp_path / "F-X.json"
    args = ["--freeze-id", "F-X", "--char-dir", str(CHAR), "--groups", str(GROUPS), "--sources", str(SOURCES),
            "--repo-root", str(ROOT), "--out", str(out)]
    assert main(args) == 0 and out.exists()
    with pytest.raises(FreezeError, match="never overwritten"):
        main(args)
    assert main(["--verify", str(out), "--repo-root", str(ROOT)]) == 0
