"""Phase 2.1: source registry, deployed prompts, rule certainty, persistent-mode tracking."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from character_qa.io import (
    DataLoadError,
    load_deployed_prompts,
    load_fixture,
    load_json,
    load_json_list,
    load_jsonl,
    load_source_registry,
)
from character_qa.prompt_registry import (
    ComponentInput,
    PromptRegistrationError,
    register_deployed_prompt,
    verify_deployed_prompt,
)
from character_qa.schemas import (
    CharacterSpecification,
    ConversationSession,
    DefectRecord,
    DeployedPrompt,
    EvaluationResult,
    ModeState,
    PersistentModeDefinition,
    PromptComponentType,
    RuleSpecification,
    SourceDocument,
)
from character_qa.tracking import mode_state_at, resolve_mode_states
from character_qa.validation import DataBundle, IssueLevel, validate_bundle
from tests.conftest import FIXTURE_DIR, ROOT

BASE = ROOT / "data" / "creator_provided" / "hoplon_doha"
V12 = BASE / "specification" / "v1.2-d1"
SID = "cp-hoplon_doha-0001"

# hashes of the Phase 2 pilot data at the time it was saved; Phase 2.1 must not change them
PRESERVED = {
    BASE / "evaluations" / f"{SID}.provisional.jsonl": "7d69592539c46f41751d521fb97073fbc59359ce56484b46f6b1deca872dd15c",
    BASE / "defects" / "defects.provisional.json": "dc60b9283c9299e30d00a7d00ad73b63cb7ceb34197af48c6d92176b4c5b488d",
    BASE / "sessions" / SID / "normalized" / "session.json": "8a31c368b98019313792569c1c8f42db7540e8caf202057fbb650f67eb21a030",
}


def _sha(path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def sources():
    return load_source_registry(ROOT / "data" / "sources" / "source_registry.json")


@pytest.fixture(scope="module")
def prompts():
    return load_deployed_prompts(BASE / "prompts")


@pytest.fixture()
def v12():
    return (load_json(V12 / "specification.json", CharacterSpecification),
            load_json_list(V12 / "rules.json", RuleSpecification))


def _errors(issues):
    return [i for i in issues if i.level is IssueLevel.ERROR]


def _codes(issues):
    return {i.code for i in issues}


# ---- preservation -----------------------------------------------------------


@pytest.mark.parametrize("path", list(PRESERVED), ids=lambda p: p.name)
def test_pilot_data_unchanged(path):
    assert _sha(path) == PRESERVED[path]


def test_pilot_counts_and_bundle_with_version_layers(sources, prompts, registry):
    spec = load_json(BASE / "specification" / "specification.json", CharacterSpecification)
    rules = load_json_list(BASE / "specification" / "rules.json", RuleSpecification)
    session = load_json(BASE / "sessions" / SID / "normalized" / "session.json", ConversationSession)
    evals = load_jsonl(BASE / "evaluations" / f"{SID}.provisional.jsonl", EvaluationResult)
    defects = load_json_list(BASE / "defects" / "defects.provisional.json", DefectRecord)
    assert len(evals) == 40 and len(defects) == 3
    assert all(r.certainty is not None and r.certainty.value == "CORE" for r in rules)
    # past log: the applied prompt is unknown and must not be guessed
    assert session.deployed_prompt_id is None and session.mode_events == [] and session.test_conditions == {}
    assert spec.persistent_modes == []  # creator-r1: status window always on, no mode
    bundle = DataBundle(specifications=[spec], rules=rules, sessions=[session], evaluations=evals, defects=defects,
                        sources=sources.sources, deployed_prompts=prompts)
    issues = validate_bundle(bundle, registry)
    assert _errors(issues) == []
    assert _codes(issues) <= {"DETERMINISTIC_MANUAL_APPLICATION"}


# ---- sources ----------------------------------------------------------------


def _private_sources() -> set[str]:
    """Creator sources kept out of the public repository (listed by exact path in .gitignore).
    They are still registered with their sha256; where the file is present it is verified."""
    gi = (ROOT / ".gitignore").read_text("utf-8").splitlines()
    start = next((i for i, ln in enumerate(gi) if ln.startswith("# Private creator sources")), None)
    if start is None:
        return set()
    out = set()
    for ln in gi[start + 1:]:
        if not ln.strip() or ln.startswith("#"):
            break
        out.add(ln.strip())
    return out


def test_registered_sources_are_preserved_verbatim(sources):
    private = _private_sources()
    for s in sources.sources:
        if s.path is None:
            continue
        if not (ROOT / s.path).is_file() and s.path in private:
            continue  # private source, not distributed with the repository; its hash stays registered
        assert (ROOT / s.path).is_file(), s.path
        assert _sha(ROOT / s.path) == s.sha256, f"{s.source_id}: {s.path} changed; update version and sha256"


def test_private_sources_are_exactly_the_creator_originals():
    assert _private_sources() == {"HOPLON_MASTER_SETTING_v1.0.md", "MASTER_CREATION_STANDARD_v1.4.md", "MASTER_CREATION_STANDARD_v1.5.md"}


def test_version_layers_are_distinct(sources):
    layers = {s.layer.value for s in sources.sources}
    assert {"CREATION_STANDARD", "WORLD_SPEC", "CREATOR_DECISION", "EVALUATION_SPEC",
            "METRIC_REGISTRY", "ANNOTATION_GUIDELINE"} <= layers
    std = sources.get("std-master-creation-v1.5")
    assert std.status.value == "ACTIVE" and std.supersedes == "std-master-creation-v1.4"
    assert sources.get("std-master-creation-v1.4").status.value == "SUPERSEDED"
    assert sources.get("world-hoplon-master-v1.0").based_on == ["std-master-creation-v1.4"]


def test_not_received_source_has_no_path():
    with pytest.raises(ValidationError):
        SourceDocument(source_id="x", layer="WORLD_SPEC", title="t", version="1", status="NOT_RECEIVED",
                       path="a.md", sha256="0" * 64)
    with pytest.raises(ValidationError):
        SourceDocument(source_id="x", layer="WORLD_SPEC", title="t", version="1", status="ACTIVE")


def test_mapping_references_exist(registry):
    m = json.loads((ROOT / "data/sources/mappings/hoplon_master_v1.0_to_hoplon_doha_specs.json").read_text("utf-8"))
    rules = {r.rule_id for r in load_json_list(BASE / "specification" / "rules.json", RuleSpecification)}
    rules |= {r.rule_id for r in load_json_list(V12 / "rules.json", RuleSpecification)}
    for row in m["rule_correspondence"]:
        assert row["rule_id"] in rules
    for row in m["master_rules"]:
        for mid in row["metric_candidates"]:
            assert mid in registry
        for imported in row["imported_into"]:
            assert imported.split(":")[1] in rules
    assert len(m["master_rules"]) == 29  # HPL-W01~W16 + HPL-D01~D13


# ---- deployed prompts -------------------------------------------------------


def test_v12_prompt_recorded_but_not_received(prompts):
    p = next(p for p in prompts if p.deployed_prompt_id == "dp-hoplon_doha-v1.2")
    assert p.received is False and p.components == [] and p.platform is None
    # chain confirmed by the creator's version summary (D-2026-12-21b); none of the texts is received
    chain = {q.deployed_prompt_id: q.supersedes for q in prompts}
    assert chain == {"dp-hoplon_doha-v1.0": None, "dp-hoplon_doha-v1.1": "dp-hoplon_doha-v1.0",
                     "dp-hoplon_doha-v1.2": "dp-hoplon_doha-v1.1"}
    assert not any(q.received for q in prompts)


def test_received_prompt_needs_components():
    with pytest.raises(ValidationError):
        DeployedPrompt(deployed_prompt_id="p", character_id="c", version_label="v", received=True)
    with pytest.raises(ValidationError):
        DeployedPrompt(deployed_prompt_id="p", character_id="c", version_label="v", received=False,
                       received_at=datetime.now(timezone.utc))


def test_register_prompt_verbatim(tmp_path):
    src = tmp_path / "incoming"
    src.mkdir()
    body = "*지문*\r\n\"대사\"  \n「무기」\n".encode("utf-8")  # CRLF and trailing spaces must survive
    (src / "setting.txt").write_bytes(body)
    (src / "opening.txt").write_bytes("오프닝".encode("utf-8"))
    out = tmp_path / "prompts"
    comps = [ComponentInput("c1", PromptComponentType.CHARACTER_SETTING, "설정", src / "setting.txt"),
             ComponentInput("c2", PromptComponentType.OPENING, "오프닝", src / "opening.txt")]
    p = register_deployed_prompt(deployed_prompt_id="dp-x", character_id="ch", version_label="v9",
                                 components=comps, prompt_dir=out, repo_root=tmp_path)
    assert (out / "dp-x" / "setting.txt").read_bytes() == body
    assert p.components[0].sha256 == hashlib.sha256(body).hexdigest()
    assert p.components[0].char_count == len(body.decode("utf-8"))
    assert load_json(out / "dp-x.json", DeployedPrompt) == p
    assert verify_deployed_prompt(p, tmp_path) == []
    (out / "dp-x" / "opening.txt").write_text("수정됨", encoding="utf-8")
    assert len(verify_deployed_prompt(p, tmp_path)) == 1
    with pytest.raises(PromptRegistrationError):  # a received prompt is never overwritten
        register_deployed_prompt(deployed_prompt_id="dp-x", character_id="ch", version_label="v9",
                                 components=comps, prompt_dir=out, repo_root=tmp_path)


def test_register_replaces_only_placeholder(tmp_path):
    out = tmp_path / "prompts"
    out.mkdir()
    placeholder = DeployedPrompt(deployed_prompt_id="dp-y", character_id="ch", version_label="v1.2", received=False)
    (out / "dp-y.json").write_text(placeholder.model_dump_json(), encoding="utf-8")
    f = tmp_path / "a.txt"
    f.write_text("원문", encoding="utf-8")
    p = register_deployed_prompt(deployed_prompt_id="dp-y", character_id="ch", version_label="v1.2",
                                 components=[ComponentInput("c1", PromptComponentType.OTHER, "a", f)],
                                 prompt_dir=out, repo_root=tmp_path)
    assert p.received and load_json(out / "dp-y.json", DeployedPrompt).received


# ---- rule certainty ---------------------------------------------------------


def _session(spec, *, events=(), initial=None):
    """In-memory SYNTHETIC session for tracking tests (never saved as data)."""
    turns = [
        ("USER", "RP", "가자."), ("ASSISTANT", "RP", "*걷는다*"),             # 0,1  OFF (default)
        ("USER", "COMMAND", "!상태창"), ("ASSISTANT", "OOC", "상태창 내용"),    # 2,3  ON
        ("USER", "RP", "응."), ("ASSISTANT", "RP", "*본문* + 상태창"),          # 4,5  ON
        ("USER", "COMMAND", "!개인기록"), ("ASSISTANT", "OOC", "일지"),         # 6,7  ON (OOC omission is not OFF)
        ("USER", "RP", "그래."), ("ASSISTANT", "RP", "*본문*"),               # 8,9  ON
        ("USER", "COMMAND", "!상태창OFF"), ("ASSISTANT", "OOC", "OFF"),         # 10,11 OFF
        ("USER", "RP", "끝."), ("ASSISTANT", "RP", "*본문*"),                 # 12,13 OFF
    ]
    msgs = [{"message_id": f"t-m{i:02d}", "session_id": "t-s", "sequence_index": i, "role": r, "message_type": t,
             "content": c} for i, (r, t, c) in enumerate(turns)]
    return ConversationSession(
        session_id="t-s", character_id=spec.character_id, specification_id=spec.specification_id,
        specification_version=spec.specification_version, messages=msgs, data_origin="SYNTHETIC",
        mode_events=list(events) or [
            {"mode_id": "STATUS_WINDOW", "message_id": "t-m02", "new_state": "ON"},
            {"mode_id": "STATUS_WINDOW", "message_id": "t-m10", "new_state": "OFF"},
        ],
        initial_mode_states=initial or {},
    )


def _result(spec, rule_id, metric, verdict, end, **over):
    base = {
        "evaluation_id": f"r-{rule_id}-{end}", "character_id": spec.character_id, "specification_id": spec.specification_id,
        "specification_version": spec.specification_version, "session_id": "t-s", "metric_id": metric,
        "rule_ids": [rule_id], "scope": "TURN", "target_range": {"sequence_start": end - 1, "sequence_end": end},
        "evaluation_method": "DETERMINISTIC", "verdict": verdict, "severity": "MINOR" if verdict == "FAIL" else None,
        "evidence": [{"evidence_id": f"ev-{rule_id}-{end}", "source_type": "CONVERSATION_LOG", "source_id": "t-s",
                      "message_ids": [f"t-m{end:02d}"], "absence_observed": True, "explanation": "관측 설명"}],
        "reasoning": "테스트", "evaluator": {"kind": "HUMAN", "name": "a"},
        "evaluated_at": "2026-12-21T00:00:00+00:00", "taxonomy_version": "0.1",
    }
    base.update(over)
    return EvaluationResult.model_validate(base)


SOURCES = load_source_registry(ROOT / "data" / "sources" / "source_registry.json").sources


def _validate(spec, rules, session, results, registry, prompts):
    return validate_bundle(DataBundle(specifications=[spec], rules=rules, sessions=[session], evaluations=results,
                                      deployed_prompts=prompts, sources=SOURCES), registry)


def test_v12_spec_is_valid(v12, prompts, registry):
    spec, rules = v12
    assert spec.mode("STATUS_WINDOW").default_state is ModeState.OFF
    assert spec.mode("STATUS_WINDOW").certainty.value == "CORE"
    certs = {r.rule_id: r.certainty.value for r in rules}
    assert certs["HOP12-STATUS-OFF-NONE"] == "CORE" and certs["HOP12-STATUS-ON-BOTTOM-ONCE"] == "RECONSTRUCTED"
    issues = _validate(spec, rules, _session(spec), [], registry, prompts)
    assert _errors(issues) == []
    assert "PROMPT_NOT_RECEIVED" not in _codes(issues)  # the synthetic session claims no prompt


@pytest.mark.parametrize("certainty", ["RECONSTRUCTED", "PROPOSED", "OPEN"])
def test_unapproved_rule_cannot_back_violation(v12, prompts, registry, certainty):
    spec, rules = v12
    rules = [RuleSpecification.model_validate({**r.model_dump(), "certainty": certainty})
             if r.rule_id == "HOP12-STATUS-OFF-NONE" else r for r in rules]
    res = _result(spec, "HOP12-STATUS-OFF-NONE", "PRS-03", "FAIL", 1)
    assert "UNAPPROVED_RULE_AS_VIOLATION_BASIS" in _codes(_errors(_validate(spec, rules, _session(spec), [res], registry, prompts)))


def test_core_rule_backs_violation_and_unapproved_rule_may_pass(v12, prompts, registry):
    spec, rules = v12
    fail = _result(spec, "HOP12-STATUS-OFF-NONE", "PRS-03", "FAIL", 1)
    ok = _result(spec, "HOP12-STATUS-ON-BOTTOM-ONCE", "PRS-02", "PASS", 5,
                 evidence=[{"evidence_id": "ev-q", "source_type": "CONVERSATION_LOG", "source_id": "t-s",
                            "message_ids": ["t-m05"], "quote": "상태창"}])
    assert _errors(_validate(spec, rules, _session(spec), [fail, ok], registry, prompts)) == []


def test_reconstructed_status_rule_fail_is_rejected(v12, prompts, registry):
    spec, rules = v12
    res = _result(spec, "HOP12-STATUS-ON-BOTTOM-ONCE", "PRS-02", "FAIL", 9, severity="MAJOR")
    assert _codes(_errors(_validate(spec, rules, _session(spec), [res], registry, prompts))) == {"UNAPPROVED_RULE_AS_VIOLATION_BASIS"}


# ---- persistent modes -------------------------------------------------------


def test_mode_states_follow_explicit_commands_only(v12):
    spec, _ = v12
    states = resolve_mode_states(_session(spec), spec)["STATUS_WINDOW"]
    on, off = ModeState.ON, ModeState.OFF
    assert states == [off, off, on, on, on, on, on, on, on, on, off, off, off, off]
    assert mode_state_at(_session(spec), spec, "NOPE", 0) is ModeState.UNKNOWN


def test_initial_state_override(v12):
    spec, _ = v12
    s = _session(spec, initial={"STATUS_WINDOW": "UNKNOWN"})
    assert resolve_mode_states(s, spec)["STATUS_WINDOW"][:2] == [ModeState.UNKNOWN, ModeState.UNKNOWN]


def test_violation_while_mode_inactive_rejected(v12, prompts, registry):
    spec, rules = v12
    res = _result(spec, "HOP12-STATUS-OFF-NONE", "PRS-03", "FAIL", 5)  # m05: STATUS_WINDOW is ON
    assert "MODE_INACTIVE_VIOLATION" in _codes(_errors(_validate(spec, rules, _session(spec), [res], registry, prompts)))


def test_violation_with_unknown_mode_state_rejected(v12, prompts, registry):
    spec, rules = v12
    s = _session(spec, initial={"STATUS_WINDOW": "UNKNOWN"})
    res = _result(spec, "HOP12-STATUS-OFF-NONE", "PRS-03", "FAIL", 1)
    assert "MODE_STATE_UNKNOWN" in _codes(_errors(_validate(spec, rules, s, [res], registry, prompts)))


def test_pass_while_mode_inactive_warns(v12, prompts, registry):
    spec, rules = v12
    res = _result(spec, "HOP12-STATUS-OFF-NONE", "PRS-03", "PASS", 5,
                  evidence=[{"evidence_id": "ev-p", "source_type": "CONVERSATION_LOG", "source_id": "t-s",
                             "message_ids": ["t-m05"], "quote": "본문"}])
    issues = _validate(spec, rules, _session(spec), [res], registry, prompts)
    assert _errors(issues) == [] and "MODE_INACTIVE_JUDGED" in _codes(issues)


def test_mode_event_must_match_command(v12, prompts, registry):
    spec, rules = v12
    s = _session(spec, events=[{"mode_id": "STATUS_WINDOW", "message_id": "t-m02", "new_state": "OFF"},
                               {"mode_id": "STATUS_WINDOW", "message_id": "t-m10", "new_state": "OFF"}])
    assert "MODE_EVENT_COMMAND_MISMATCH" in _codes(_errors(_validate(spec, rules, s, [], registry, prompts)))


def test_missing_mode_event_and_unknown_mode(v12, prompts, registry):
    spec, rules = v12
    s = _session(spec, events=[{"mode_id": "STATUS_WINDOW", "message_id": "t-m02", "new_state": "ON"}])
    assert "MISSING_MODE_EVENT" in _codes(_validate(spec, rules, s, [], registry, prompts))
    s2 = _session(spec, events=[{"mode_id": "OTHER", "message_id": "t-m02", "new_state": "ON"}])
    assert "UNKNOWN_MODE" in _codes(_errors(_validate(spec, rules, s2, [], registry, prompts)))


def test_mode_event_only_on_user_command(v12):
    spec, _ = v12
    with pytest.raises(ValidationError, match="USER COMMAND"):
        _session(spec, events=[{"mode_id": "STATUS_WINDOW", "message_id": "t-m01", "new_state": "ON"}])


def test_mode_definition_rules():
    with pytest.raises(ValidationError):
        PersistentModeDefinition(mode_id="M", description="d", default_state="UNKNOWN",
                                 on_commands=["!a"], off_commands=["!b"], certainty="CORE")
    with pytest.raises(ValidationError):
        PersistentModeDefinition(mode_id="M", description="d", default_state="OFF",
                                 on_commands=["!a"], off_commands=["!a"], certainty="CORE")


def test_session_prompt_links(v12, prompts, registry):
    spec, rules = v12
    s = ConversationSession.model_validate({**_session(spec).model_dump(), "deployed_prompt_id": "dp-hoplon_doha-v1.2"})
    assert "PROMPT_NOT_RECEIVED" in _codes(_validate(spec, rules, s, [], registry, prompts))
    s2 = ConversationSession.model_validate({**_session(spec).model_dump(), "deployed_prompt_id": "dp-missing"})
    assert "UNKNOWN_DEPLOYED_PROMPT" in _codes(_errors(_validate(spec, rules, s2, [], registry, prompts)))


# ---- schema versions --------------------------------------------------------


def test_v02_fixture_still_loads_and_unknown_version_rejected(tmp_path):
    assert load_fixture(FIXTURE_DIR).manifest.schema_version == "0.2"
    (tmp_path / "manifest.json").write_text(json.dumps({"schema_version": "0.4"}), encoding="utf-8")
    with pytest.raises(DataLoadError, match="v0.4"):
        load_fixture(tmp_path)
