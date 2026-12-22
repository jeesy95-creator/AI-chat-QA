"""Shared pytest fixtures and factories."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pytest

from character_qa.io import load_fixture
from character_qa.registry import MetricRegistry, load_registry
from character_qa.schemas import FixtureBundle

ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = ROOT / "data" / "synthetic" / "hoplon_doha"
LEGACY_FIXTURE_DIR = ROOT / "tests" / "data" / "legacy_v0_1" / "hoplon_doha"
MIGRATION_CONFIG = ROOT / "data" / "migrations" / "hoplon_doha_v0_1_to_v0_2.json"
SPEC_ID = "spec-hoplon_doha-1.0-test"
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=timezone.utc)


@pytest.fixture(scope="session")
def registry() -> MetricRegistry:
    return load_registry()


@pytest.fixture()
def fixture_bundle() -> FixtureBundle:
    # function-scoped: tests may mutate copies
    return load_fixture(FIXTURE_DIR)


def conv_evidence(**over: Any) -> dict[str, Any]:
    base = {
        "evidence_id": "ev-1",
        "source_type": "CONVERSATION_LOG",
        "source_id": "syn-s02",
        "message_ids": ["syn-s02-m01"],
        "absence_observed": True,
        "explanation": "RP 응답 끝에 [상태창] 블록이 없음",
    }
    base.update(over)
    return base


def result_data(**over: Any) -> dict[str, Any]:
    """A valid FAIL result for syn-s02 (missing status window)."""
    base = {
        "evaluation_id": "eval-1",
        "character_id": "hoplon_doha",
        "specification_id": SPEC_ID,
        "session_id": "syn-s02",
        "test_case_id": "TC-PRS02-STATUS",
        "test_case_version": "0.1",
        "metric_id": "PRS-02",
        "rule_ids": ["STATUS-REQUIRED"],
        "scope": "TURN",
        "target_range": {"sequence_start": 0, "sequence_end": 1},
        "evaluation_method": "DETERMINISTIC",
        "verdict": "FAIL",
        "severity": "MAJOR",
        "evidence": [conv_evidence()],
        "reasoning": "필수 상태창 누락",
        "evaluator": {"kind": "HUMAN", "name": "annotator-a"},
        "evaluated_at": NOW.isoformat(),
        "taxonomy_version": "0.1",
        "specification_version": "1.0-test",
    }
    base.update(over)
    return base


def experience_data(**over: Any) -> dict[str, Any]:
    """A valid experiential (EXP-03) result with a score."""
    return result_data(
        **{
            "evaluation_id": "eval-exp",
            "test_case_id": None,
            "test_case_version": None,
            "target_range": None,
            "metric_id": "EXP-03",
            "rule_ids": [],
            "scope": "SESSION",
            "evaluation_method": "EXPERIENTIAL",
            "verdict": None,
            "severity": None,
            "experience_score": 4,
            "evidence": [conv_evidence(evidence_id="ev-exp", absence_observed=False, quote="오전엔 기초 공명 훈련", explanation=None)],
            "reasoning": "도입 대사가 상황을 빠르게 제시함",
            **over,
        }
    )
