"""Metric registry loader tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from character_qa.registry import JudgmentType, RegistryError, UnknownMetricError, load_registry
from character_qa.schemas import EvaluationMethod, EvaluationScope
from tests.conftest import ROOT

EXPECTED_DOMAINS = ["CHR", "WRL", "CAP", "REL", "NAR", "AGN", "CTX", "INS", "PRS", "EXP"]


def test_loads_10_domains_63_metrics(registry):
    assert registry.version == "0.1"
    assert registry.domain_ids == EXPECTED_DOMAINS
    assert len(registry.metric_ids) == 63 == registry.metric_count


def test_configs_copy_matches_original_registry():
    original = ROOT / "CHARACTER_QA_METRIC_REGISTRY_v0.1.json"
    if not original.exists():
        pytest.skip("original registry file not present at project root")
    assert json.loads(original.read_text("utf-8")) == json.loads((ROOT / "configs/metric_registry.json").read_text("utf-8"))


def test_metric_fields_preserved(registry):
    m = registry.get("CHR-01")
    assert m.label_ko == "정체성 및 프로필 일치"
    assert m.scope is EvaluationScope.TURN
    assert m.methods == [EvaluationMethod.DETERMINISTIC, EvaluationMethod.SEMANTIC]
    assert m.evaluation_procedure.startswith("캐릭터의 고정 정보")  # registry key "evaluation_method"
    assert m.judgment_type is JudgmentType.CONFORMANCE


def test_experience_metrics_are_ordinal(registry):
    exp = [m for m in registry.iter_metrics() if m.domain_id == "EXP"]
    assert len(exp) == 7
    assert all(m.judgment_type is JudgmentType.ORDINAL_EXPERIENCE for m in exp)
    assert all(m.methods == [EvaluationMethod.EXPERIENTIAL] for m in exp)


def test_unknown_metric_raises_clear_error(registry):
    with pytest.raises(UnknownMetricError, match="XYZ-99"):
        registry.get("XYZ-99")
    assert "XYZ-99" not in registry and "INS-05" in registry


def _write(tmp_path: Path, data: dict) -> Path:
    p = tmp_path / "reg.json"
    p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return p


@pytest.fixture()
def raw_registry() -> dict:
    return json.loads((ROOT / "configs/metric_registry.json").read_text("utf-8"))


def test_missing_file(tmp_path):
    with pytest.raises(RegistryError, match="not found"):
        load_registry(tmp_path / "nope.json")


def test_invalid_json(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{", encoding="utf-8")
    with pytest.raises(RegistryError, match="not valid JSON"):
        load_registry(p)


def test_duplicate_metric_id_detected(tmp_path, raw_registry):
    raw_registry["domains"][0]["metrics"][1]["id"] = "CHR-01"
    with pytest.raises(RegistryError, match="duplicate metric id"):
        load_registry(_write(tmp_path, raw_registry))


def test_metric_count_mismatch_detected(tmp_path, raw_registry):
    raw_registry["metric_count"] = 64
    with pytest.raises(RegistryError, match="metric_count declares 64"):
        load_registry(_write(tmp_path, raw_registry))


def test_metric_in_wrong_domain_detected(tmp_path, raw_registry):
    raw_registry["domains"][0]["metrics"][0]["id"] = "WRL-99"
    with pytest.raises(RegistryError, match="listed under domain CHR"):
        load_registry(_write(tmp_path, raw_registry))


def test_unknown_method_code_detected(tmp_path, raw_registry):
    raw_registry["domains"][0]["metrics"][0]["method"] = ["X"]
    with pytest.raises(RegistryError, match="Unknown evaluation method code"):
        load_registry(_write(tmp_path, raw_registry))


def test_version_scope_rejected_in_registry(tmp_path, raw_registry):
    raw_registry["domains"][0]["metrics"][0]["scope"] = "VERSION"
    with pytest.raises(RegistryError):
        load_registry(_write(tmp_path, raw_registry))
