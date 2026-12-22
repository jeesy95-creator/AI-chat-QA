"""Explicit v0.1 -> v0.2 fixture migration."""

from __future__ import annotations

import json
import shutil

import pytest

from character_qa.io import DataLoadError, load_fixture
from character_qa.migration import (
    MigrationConfig,
    MigrationError,
    detect_fixture_schema_version,
    migrate_fixture_dir,
)
from character_qa.validation import DataBundle, validate_bundle
from tests.conftest import FIXTURE_DIR, LEGACY_FIXTURE_DIR, MIGRATION_CONFIG, SPEC_ID


@pytest.fixture()
def config() -> MigrationConfig:
    return MigrationConfig.model_validate_json(MIGRATION_CONFIG.read_text("utf-8"))


def test_versions_detected():
    assert detect_fixture_schema_version(LEGACY_FIXTURE_DIR) == "0.1"
    assert detect_fixture_schema_version(FIXTURE_DIR) == "0.2"


def test_legacy_fixture_is_not_loaded_implicitly():
    with pytest.raises(DataLoadError, match="character-qa-migrate"):
        load_fixture(LEGACY_FIXTURE_DIR)


def test_migration_reproduces_committed_fixture(tmp_path, config, registry):
    report = migrate_fixture_dir(LEGACY_FIXTURE_DIR, tmp_path / "out", config)
    migrated = load_fixture(tmp_path / "out")
    assert migrated == load_fixture(FIXTURE_DIR)
    assert migrated.specification.specification_id == SPEC_ID
    assert validate_bundle(DataBundle.from_fixture(migrated), registry) == []
    assert "rule:CAP-ATTR-LIMIT:structured" in report.dropped
    assert any("CAP-ATTR-LIMIT" in w for w in report.warnings)


def test_source_is_not_modified(tmp_path, config):
    before = {p.name: p.read_bytes() for p in LEGACY_FIXTURE_DIR.iterdir()}
    migrate_fixture_dir(LEGACY_FIXTURE_DIR, tmp_path / "out", config)
    assert {p.name: p.read_bytes() for p in LEGACY_FIXTURE_DIR.iterdir()} == before


def test_unconvertible_structured_fails_without_explicit_drop(tmp_path, config):
    strict = config.model_copy(update={"drop_unconvertible_structured": False})
    with pytest.raises(MigrationError, match="CAP-ATTR-LIMIT"):
        migrate_fixture_dir(LEGACY_FIXTURE_DIR, tmp_path / "out", strict)


def test_in_place_and_non_empty_destination_rejected(tmp_path, config):
    with pytest.raises(MigrationError, match="in-place"):
        migrate_fixture_dir(LEGACY_FIXTURE_DIR, LEGACY_FIXTURE_DIR, config)
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "x").write_text("x")
    with pytest.raises(MigrationError, match="not empty"):
        migrate_fixture_dir(LEGACY_FIXTURE_DIR, tmp_path / "out", config)


def test_already_migrated_source_rejected(tmp_path, config):
    with pytest.raises(MigrationError, match="expected 0.1"):
        migrate_fixture_dir(FIXTURE_DIR, tmp_path / "out", config)


def test_unknown_rule_in_config_rejected(tmp_path, config):
    bad = config.model_copy(update={"deterministic_checks": {**config.deterministic_checks,
                                                            "NOPE": config.deterministic_checks["STATUS-REQUIRED"]}})
    with pytest.raises(MigrationError, match="unknown rules"):
        migrate_fixture_dir(LEGACY_FIXTURE_DIR, tmp_path / "out", bad)


def test_missing_target_ranges_surface_in_validation(tmp_path, config, registry):
    partial = config.model_copy(update={"expected_target_ranges": {}})
    report = migrate_fixture_dir(LEGACY_FIXTURE_DIR, tmp_path / "out", partial)
    assert len(report.warnings) >= 8
    issues = validate_bundle(DataBundle.from_fixture(load_fixture(tmp_path / "out")), registry)
    assert {i.code for i in issues} == {"INVALID_TARGET_RANGE"}


def test_common_test_case_with_rules_rejected(tmp_path, config):
    bad = config.model_copy(update={"common_test_case_ids": ["TC-PRS02-STATUS"]})
    with pytest.raises(MigrationError, match="cannot be common"):
        migrate_fixture_dir(LEGACY_FIXTURE_DIR, tmp_path / "out", bad)


def test_session_spec_mismatch_rejected(tmp_path, config):
    src = tmp_path / "src"
    shutil.copytree(LEGACY_FIXTURE_DIR, src)
    lines = (src / "sessions.jsonl").read_text("utf-8").splitlines()
    first = json.loads(lines[0])
    first["specification_version"] = "9.9"
    lines[0] = json.dumps(first, ensure_ascii=False)
    (src / "sessions.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    with pytest.raises(MigrationError, match="does not match specification"):
        migrate_fixture_dir(src, tmp_path / "out", config)
