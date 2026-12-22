"""Integrity of the creation-standard → metric registry traceability map.

The map is documentation, not a judgment rule. These tests only guarantee that
it points at real metrics, real gap IDs and the exact standard file it was
written against.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from character_qa.registry import load_registry

ROOT = Path(__file__).resolve().parents[1]
MAP_PATH = ROOT / "configs" / "creation_standard" / "v1.5_metric_map.json"

COVERAGE = {"COVERED", "PARTIAL", "GAP", "OUT_OF_QA_SCOPE"}
REQ_STATUS = {"IMPLEMENTED", "PARTIAL", "NOT_IMPLEMENTED"}


@pytest.fixture(scope="module")
def std_map() -> dict:
    return json.loads(MAP_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def metric_ids() -> set[str]:
    return {m.id for d in load_registry().domains for m in d.metrics}


def test_metric_ids_exist(std_map, metric_ids):
    referenced = {m for c in std_map["clauses"] for m in c["metric_ids"]}
    referenced |= {m for o in std_map["pilot_observation_examples"] for m in o["metric_ids"]}
    assert referenced <= metric_ids, referenced - metric_ids


def test_every_metric_is_traced(std_map, metric_ids):
    referenced = {m for c in std_map["clauses"] for m in c["metric_ids"]}
    assert referenced == metric_ids


def test_clause_ids_unique_and_coverage_valid(std_map):
    ids = [c["clause"] for c in std_map["clauses"]]
    assert len(ids) == len(set(ids))
    for c in std_map["clauses"]:
        assert c["coverage"] in COVERAGE
        if c["coverage"] == "PARTIAL":
            assert c["gap_ids"], f"{c['clause']}: PARTIAL needs gap_ids"
        if c["coverage"] == "OUT_OF_QA_SCOPE":
            assert not c["metric_ids"], c["clause"]
    for r in std_map["framework_requirements"]:
        assert r["status"] in REQ_STATUS


def test_gap_ids_defined(std_map):
    used = {g for c in std_map["clauses"] for g in c["gap_ids"]}
    assert used <= set(std_map["gaps"]), used - set(std_map["gaps"])


def test_registry_version_matches(std_map):
    assert std_map["registry_version"] == load_registry().version


def test_source_hash_matches_standard_file(std_map):
    src = ROOT / std_map["standard"]["source_file"]
    if not src.exists():
        pytest.skip("standard source file not present")
    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    assert digest == std_map["standard"]["sha256"], (
        "제작 표준 원문이 바뀌었다. 추적표를 다시 검토하고 sha256을 갱신하라."
    )
