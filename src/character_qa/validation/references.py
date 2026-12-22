"""Cross-object (reference-integrity) validation.

Single-object rules are enforced by the Pydantic models themselves. This module
checks rules that need several objects at once: id uniqueness across a dataset,
registry membership of metric ids, links between results / sessions / messages /
specifications / rules / test cases / defects, and rules that depend on the
referenced rule or metric (binary rules forbid PARTIAL, allowed methods, scope,
deterministic checks, judged-unit shape).

All checks collect :class:`ValidationIssue` objects instead of stopping at the
first problem, so a dataset can be reported on as a whole.

Reference keys:
* specification  -> ``specification_id`` (globally unique)
* rule           -> ``(rule_id, specification_id)``
* test case      -> ``(test_case_id, version)``
* session / message / evaluation / evidence / defect -> their own id (globally unique)
* source document -> ``source_id``; deployed prompt -> ``deployed_prompt_id`` (v0.3)
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import StrEnum

from character_qa.registry.loader import JudgmentType, MetricRegistry
from character_qa.schemas.common import MessageRange
from character_qa.schemas.conversation import ConversationSession
from character_qa.schemas.defect import DefectRecord
from character_qa.schemas.enums import (
    EvaluationMethod,
    EvaluationScope,
    EvaluatorKind,
    EvidenceSourceType,
    MessageRole,
    MessageType,
    ModeState,
    RuleType,
    Verdict,
)
from character_qa.schemas.evaluation import EvaluationResult
from character_qa.schemas.fixture import ExpectedOutcome, FixtureBundle
from character_qa.schemas.sources import DeployedPrompt, SourceDocument
from character_qa.schemas.specification import CharacterSpecification, RuleSpecification
from character_qa.schemas.test_case import TestCase
from character_qa.tracking import command_token, resolve_mode_states


class IssueLevel(StrEnum):
    ERROR = "ERROR"
    WARNING = "WARNING"


@dataclass(frozen=True)
class ValidationIssue:
    """One reference-integrity problem."""

    code: str
    level: IssueLevel
    object_type: str
    object_id: str
    message: str

    def __str__(self) -> str:
        return f"[{self.level}] {self.code} {self.object_type}:{self.object_id} - {self.message}"


class ReferenceIntegrityError(ValueError):
    """Raised by :func:`assert_valid` when ERROR-level issues exist."""

    def __init__(self, issues: list[ValidationIssue]):
        self.issues = issues
        lines = "\n".join(f"  {i}" for i in issues)
        super().__init__(f"{len(issues)} reference-integrity error(s):\n{lines}")


@dataclass
class DataBundle:
    """A set of objects to validate together."""

    specifications: list[CharacterSpecification] = field(default_factory=list)
    rules: list[RuleSpecification] = field(default_factory=list)
    sessions: list[ConversationSession] = field(default_factory=list)
    test_cases: list[TestCase] = field(default_factory=list)
    evaluations: list[EvaluationResult] = field(default_factory=list)
    defects: list[DefectRecord] = field(default_factory=list)
    expected_outcomes: list[ExpectedOutcome] = field(default_factory=list)
    sources: list[SourceDocument] = field(default_factory=list)
    deployed_prompts: list[DeployedPrompt] = field(default_factory=list)

    @classmethod
    def from_fixture(cls, fixture: FixtureBundle) -> DataBundle:
        return cls(
            specifications=[fixture.specification],
            rules=list(fixture.rules),
            sessions=list(fixture.sessions),
            test_cases=list(fixture.test_cases),
            expected_outcomes=list(fixture.expected_outcomes),
        )


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


class _Collector:
    def __init__(self) -> None:
        self.issues: list[ValidationIssue] = []

    def error(self, code: str, otype: str, oid: str, msg: str) -> None:
        self.issues.append(ValidationIssue(code, IssueLevel.ERROR, otype, oid, msg))

    def warn(self, code: str, otype: str, oid: str, msg: str) -> None:
        self.issues.append(ValidationIssue(code, IssueLevel.WARNING, otype, oid, msg))

    def duplicates(self, otype: str, keys: Iterable[object]) -> None:
        for key, n in Counter(keys).items():
            if n > 1:
                self.error("DUPLICATE_ID", otype, str(key), f"id occurs {n} times")


@dataclass
class _Index:
    specs: dict[str, CharacterSpecification]
    rules: dict[tuple[str, str], RuleSpecification]
    sessions: dict[str, ConversationSession]
    tests: dict[tuple[str, str], TestCase]
    evals: dict[str, EvaluationResult]
    sources: dict[str, SourceDocument]
    prompts: dict[str, DeployedPrompt]

    @classmethod
    def build(cls, b: DataBundle) -> _Index:
        return cls(
            sources={s.source_id: s for s in b.sources},
            prompts={p.deployed_prompt_id: p for p in b.deployed_prompts},
            specs={s.specification_id: s for s in b.specifications},
            rules={(r.rule_id, r.specification_id): r for r in b.rules},
            sessions={s.session_id: s for s in b.sessions},
            tests={(t.test_case_id, t.version): t for t in b.test_cases},
            evals={e.evaluation_id: e for e in b.evaluations},
        )


def validate_bundle(bundle: DataBundle, registry: MetricRegistry) -> list[ValidationIssue]:
    """Run every cross-object check and return all issues found."""
    c = _Collector()
    ix = _Index.build(bundle)
    _check_uniqueness(bundle, c)
    _check_sources_and_prompts(bundle, ix, c)
    _check_specs_and_rules(bundle, ix, registry, c)
    _check_sessions(bundle, ix, c)
    _check_test_cases(bundle, ix, registry, c)
    _check_evaluations(bundle, ix, registry, c)
    _check_defects(bundle, ix, registry, c)
    _check_expected_outcomes(bundle, ix, registry, c)
    return c.issues


def assert_valid(bundle: DataBundle, registry: MetricRegistry) -> list[ValidationIssue]:
    """Raise :class:`ReferenceIntegrityError` on errors; return remaining warnings."""
    issues = validate_bundle(bundle, registry)
    errors = [i for i in issues if i.level is IssueLevel.ERROR]
    if errors:
        raise ReferenceIntegrityError(errors)
    return issues


# ---- helpers ----------------------------------------------------------------


def _metric(registry: MetricRegistry, c: _Collector, otype: str, oid: str, metric_id: str) -> bool:
    if metric_id not in registry:
        c.error("UNKNOWN_METRIC", otype, oid, f"metric_id {metric_id!r} is not in registry v{registry.version}")
        return False
    return True


def _spec_link(ix: _Index, c: _Collector, otype: str, oid: str, spec_id: str, version: str,
               character_id: str | None = None) -> CharacterSpecification | None:
    """Resolve ``spec_id`` and check the denormalised version / character agree with it."""
    spec = ix.specs.get(spec_id)
    if spec is None:
        c.error("UNKNOWN_SPECIFICATION", otype, oid, f"specification_id {spec_id!r} does not exist")
        return None
    if spec.specification_version != version:
        c.error("SPEC_VERSION_MISMATCH", otype, oid,
                f"specification_version {version!r} != {spec.specification_version!r} of {spec_id}")
    if character_id is not None and spec.character_id != character_id:
        c.error("CHARACTER_MISMATCH", otype, oid, f"character {character_id!r} != {spec.character_id!r} of {spec_id}")
    return spec


def check_target_shape(session: ConversationSession, scope: EvaluationScope, target: MessageRange | None) -> str | None:
    """Return an error message if ``target`` is not a valid judged unit of ``scope`` in ``session``.

    TURN: exactly one ASSISTANT message, at the end of the range (input + its output).
    TRANSITION: at least two ASSISTANT messages (before and after the change).
    SCENE: at least one ASSISTANT message. SESSION: no range.
    """
    if scope is EvaluationScope.SESSION:
        return None if target is None else "SESSION scope takes no target_range"
    if target is None:
        return f"{scope.value} scope needs a target_range"
    if target.sequence_end >= len(session.messages):
        return f"target_range end {target.sequence_end} exceeds session length {len(session.messages)}"
    msgs = session.messages[target.sequence_start: target.sequence_end + 1]
    outputs = [m for m in msgs if m.role is MessageRole.ASSISTANT]
    if scope is EvaluationScope.TURN:
        if len(outputs) != 1 or msgs[-1].role is not MessageRole.ASSISTANT:
            return "a TURN target must contain exactly one ASSISTANT message, as the last message of the range"
    elif scope is EvaluationScope.TRANSITION:
        if len(outputs) < 2:
            return "a TRANSITION target must span at least two ASSISTANT messages (before and after)"
    elif not outputs:
        return "a SCENE target must contain at least one ASSISTANT message"
    return None


def _check_conversation_evidence(c: _Collector, T: str, oid: str, evid: str, s: ConversationSession,
                                 source_type: EvidenceSourceType, source_id: str, message_ids: list[str],
                                 quote: str | None, seq_end: int | None) -> None:
    if source_type is not EvidenceSourceType.CONVERSATION_LOG:
        return
    if source_id != s.session_id:
        c.error("EVIDENCE_SESSION_MISMATCH", T, oid, f"evidence {evid} points to session {source_id!r}, result is for {s.session_id!r}")
        return
    msgs = []
    for mid in message_ids:
        m = s.message_by_id(mid)
        if m is None:
            c.error("UNKNOWN_MESSAGE", T, oid, f"evidence {evid}: message {mid!r} is not in session {s.session_id}")
        else:
            msgs.append(m)
    if seq_end is not None and seq_end >= len(s.messages):
        c.error("RANGE_OUT_OF_BOUNDS", T, oid, f"evidence {evid}: sequence_end {seq_end} exceeds session length {len(s.messages)}")
    if quote is not None and msgs and not any(_norm(quote) in _norm(m.content) for m in msgs):
        c.error("QUOTE_NOT_FOUND", T, oid, f"evidence {evid}: quote is not contained in the referenced message(s)")


# ---- individual checks ------------------------------------------------------


def _check_uniqueness(b: DataBundle, c: _Collector) -> None:
    c.duplicates("CharacterSpecification", (s.specification_id for s in b.specifications))
    c.duplicates("CharacterSpecification.version", (f"{s.character_id}@{s.specification_version}" for s in b.specifications))
    c.duplicates("RuleSpecification", (f"{r.rule_id}@{r.specification_id}" for r in b.rules))
    c.duplicates("ConversationSession", (s.session_id for s in b.sessions))
    c.duplicates("ConversationMessage", (m.message_id for s in b.sessions for m in s.messages))
    c.duplicates("TestCase", (f"{t.test_case_id}@{t.version}" for t in b.test_cases))
    c.duplicates("EvaluationResult", (e.evaluation_id for e in b.evaluations))
    c.duplicates("Evidence", (ev.evidence_id for e in b.evaluations for ev in e.evidence))
    c.duplicates("DefectRecord", (d.defect_id for d in b.defects))
    c.duplicates("ExpectedOutcome", (o.outcome_id for o in b.expected_outcomes))
    c.duplicates("SourceDocument", (s.source_id for s in b.sources))
    c.duplicates("DeployedPrompt", (p.deployed_prompt_id for p in b.deployed_prompts))


def _prompt_link(ix: _Index, c: _Collector, otype: str, oid: str, prompt_id: str | None,
                 character_id: str) -> DeployedPrompt | None:
    if prompt_id is None:
        return None
    p = ix.prompts.get(prompt_id)
    if p is None:
        c.error("UNKNOWN_DEPLOYED_PROMPT", otype, oid, f"deployed_prompt_id {prompt_id!r} does not exist")
        return None
    if p.character_id != character_id:
        c.error("CHARACTER_MISMATCH", otype, oid, f"deployed prompt {prompt_id} is for {p.character_id!r}, not {character_id!r}")
    return p


def _check_sources_and_prompts(b: DataBundle, ix: _Index, c: _Collector) -> None:
    for p in b.deployed_prompts:
        if p.supersedes is not None and p.supersedes not in ix.prompts:
            c.error("UNKNOWN_DEPLOYED_PROMPT", "DeployedPrompt", p.deployed_prompt_id, f"supersedes unknown prompt {p.supersedes!r}")
    for spec in b.specifications:
        T, oid = "CharacterSpecification", spec.specification_id
        for sid in spec.source_ids:
            if sid not in ix.sources:
                c.error("UNKNOWN_SOURCE", T, oid, f"source_id {sid!r} is not a registered SourceDocument")
        _prompt_link(ix, c, T, oid, spec.deployed_prompt_id, spec.character_id)


def _check_specs_and_rules(b: DataBundle, ix: _Index, registry: MetricRegistry, c: _Collector) -> None:
    referenced: set[tuple[str, str]] = set()
    for spec in b.specifications:
        sid = spec.specification_id
        for name, section in spec.sections().items():
            for rid in section.rule_ids:
                key = (rid, sid)
                referenced.add(key)
                rule = ix.rules.get(key)
                if rule is None:
                    c.error("UNKNOWN_RULE", "CharacterSpecification", sid,
                            f"section {name} references rule {rid!r} which has no RuleSpecification in {sid}")
                elif not section.applicable and rule.applicable:
                    c.error("APPLICABILITY_MISMATCH", "RuleSpecification", rid,
                            f"rule is applicable but its section {name} is marked applicable=False")
    for r in b.rules:
        T, oid = "RuleSpecification", r.rule_id
        metric_ok = _metric(registry, c, T, oid, r.metric_id)
        spec = _spec_link(ix, c, T, oid, r.specification_id, r.specification_version)
        if spec is not None:
            if (r.rule_id, r.specification_id) not in referenced:
                c.warn("ORPHAN_RULE", T, oid, "rule is not referenced by any specification section")
            ref_ids = {s.ref_id for s in spec.source_references}
            if r.source_reference and r.source_reference.ref_id not in ref_ids:
                c.warn("UNKNOWN_SOURCE_REFERENCE", T, oid,
                       f"source_reference {r.source_reference.ref_id!r} is not listed in the specification's source_references")
        if not metric_ok:
            continue
        metric = registry.get(r.metric_id)
        if metric.judgment_type is JudgmentType.ORDINAL_EXPERIENCE:
            c.error("RULE_ON_EXPERIENCE_METRIC", T, oid,
                    f"{r.metric_id} is an experiential (1-5) metric; compliance rules cannot target it")
        if r.deterministic is not None and EvaluationMethod.DETERMINISTIC not in metric.methods:
            c.error("DETERMINISTIC_NOT_ALLOWED", T, oid, f"{r.metric_id} does not allow method D; remove the deterministic check")
        if spec is not None and r.mode_requirement is not None and spec.mode(r.mode_requirement.mode_id) is None:
            c.error("UNKNOWN_MODE", T, oid, f"mode_requirement {r.mode_requirement.mode_id!r} is not a persistent mode of {spec.specification_id}")
        if r.scope.evaluation_scope is not metric.scope:
            c.warn("RULE_SCOPE_DIFFERS", T, oid,
                   f"rule scope {r.scope.evaluation_scope.value} differs from {r.metric_id} unit {metric.scope.value}")


def _check_sessions(b: DataBundle, ix: _Index, c: _Collector) -> None:
    for s in b.sessions:
        T, oid = "ConversationSession", s.session_id
        spec = _spec_link(ix, c, T, oid, s.specification_id, s.specification_version, s.character_id)
        prompt = _prompt_link(ix, c, T, oid, s.deployed_prompt_id, s.character_id)
        if prompt is not None and not prompt.received:
            c.warn("PROMPT_NOT_RECEIVED", T, oid, f"deployed prompt {prompt.deployed_prompt_id} is recorded but its text is not preserved yet")
        if spec is None:
            continue
        if (spec.deployed_prompt_id and s.deployed_prompt_id and spec.deployed_prompt_id != s.deployed_prompt_id):
            c.warn("SESSION_PROMPT_DIFFERS_FROM_SPEC", T, oid,
                   f"session ran on {s.deployed_prompt_id}, specification {spec.specification_id} describes {spec.deployed_prompt_id}")
        for mode_id in s.initial_mode_states:
            if spec.mode(mode_id) is None:
                c.error("UNKNOWN_MODE", T, oid, f"initial_mode_states names {mode_id!r}, not a mode of {spec.specification_id}")
        switched = set()
        for ev in s.mode_events:
            mode = spec.mode(ev.mode_id)
            if mode is None:
                c.error("UNKNOWN_MODE", T, oid, f"mode event names {ev.mode_id!r}, not a mode of {spec.specification_id}")
                continue
            msg = s.message_by_id(ev.message_id)
            token = command_token(msg.content) if msg else ""
            allowed = mode.on_commands if ev.new_state is ModeState.ON else mode.off_commands
            if token not in allowed:
                c.error("MODE_EVENT_COMMAND_MISMATCH", T, oid,
                        f"{ev.message_id}: {token!r} is not an {ev.new_state.value} command of {ev.mode_id} ({', '.join(allowed)})")
            switched.add((ev.mode_id, ev.message_id))
        for m in s.messages:
            if m.role is not MessageRole.USER or m.message_type is not MessageType.COMMAND:
                continue
            token = command_token(m.content)
            for mode in spec.persistent_modes:
                if token in (*mode.on_commands, *mode.off_commands) and (mode.mode_id, m.message_id) not in switched:
                    c.warn("MISSING_MODE_EVENT", T, oid, f"{m.message_id} invokes {token!r} of {mode.mode_id} but no mode event is recorded")


def _check_test_cases(b: DataBundle, ix: _Index, registry: MetricRegistry, c: _Collector) -> None:
    for t in b.test_cases:
        T, oid = "TestCase", f"{t.test_case_id}@{t.version}"
        for mid in t.target_metric_ids:
            _metric(registry, c, T, oid, mid)
        if t.specification_id is None:
            continue  # common test case: no rules (enforced by the model)
        if t.specification_id not in ix.specs:
            c.error("UNKNOWN_SPECIFICATION", T, oid, f"specification_id {t.specification_id!r} does not exist")
            continue
        for rid in t.target_rule_ids:
            if (rid, t.specification_id) not in ix.rules:
                c.error("UNKNOWN_RULE", T, oid, f"target_rule_id {rid!r} does not exist in {t.specification_id}")


def _resolve_test(ix: _Index, c: _Collector, T: str, oid: str, test_id: str | None, version: str | None,
                  metric_id: str, spec_id: str, strict_metric: bool) -> None:
    if test_id is None:
        return
    t = ix.tests.get((test_id, version or ""))
    if t is None:
        c.error("UNKNOWN_TEST_CASE", T, oid, f"test case {test_id!r} version {version!r} does not exist")
        return
    if t.specification_id is not None and t.specification_id != spec_id:
        c.error("TEST_CASE_SPEC_MISMATCH", T, oid, f"test case {test_id} belongs to {t.specification_id}, not {spec_id}")
    if metric_id not in t.target_metric_ids:
        msg = f"{metric_id} is not a target metric of {test_id}"
        (c.error if strict_metric else c.warn)("METRIC_NOT_TARGETED", T, oid, msg)


def _check_evaluations(b: DataBundle, ix: _Index, registry: MetricRegistry, c: _Collector) -> None:
    for e in b.evaluations:
        oid, T = e.evaluation_id, "EvaluationResult"
        if e.taxonomy_version != registry.version:
            c.error("TAXONOMY_VERSION_MISMATCH", T, oid, f"taxonomy_version {e.taxonomy_version!r} != registry version {registry.version!r}")
        if _metric(registry, c, T, oid, e.metric_id):
            metric = registry.get(e.metric_id)
            if e.evaluation_method not in metric.methods:
                allowed = ", ".join(m.value for m in metric.methods)
                c.error("METHOD_NOT_ALLOWED", T, oid, f"{e.metric_id} allows {allowed}; got {e.evaluation_method.value}")
            if e.scope is not metric.scope:
                c.error("SCOPE_MISMATCH", T, oid, f"{e.metric_id} is evaluated at {metric.scope.value}; got {e.scope.value}")
        _spec_link(ix, c, T, oid, e.specification_id, e.specification_version, e.character_id)

        # rules
        has_check = False
        violation = e.verdict in (Verdict.FAIL, Verdict.PARTIAL)
        mode_rules: list[RuleSpecification] = []
        for rid in e.rule_ids:
            rule = ix.rules.get((rid, e.specification_id))
            if rule is None:
                c.error("UNKNOWN_RULE", T, oid, f"rule {rid!r} not found in specification {e.specification_id!r}")
                continue
            has_check = has_check or rule.deterministic is not None
            if rule.mode_requirement is not None:
                mode_rules.append(rule)
            if violation and rule.certainty is None:
                c.warn("RULE_CERTAINTY_UNRECORDED", T, oid, f"{e.verdict} is based on rule {rid} whose certainty is not recorded")
            elif violation and not rule.certainty.can_back_violation:  # type: ignore[union-attr]
                c.error("UNAPPROVED_RULE_AS_VIOLATION_BASIS", T, oid,
                        f"rule {rid} is {rule.certainty.value}; only CORE (creator-approved) rules can back a {e.verdict}")  # type: ignore[union-attr]
            if rule.metric_id != e.metric_id:
                c.warn("RULE_METRIC_MISMATCH", T, oid, f"rule {rid} targets {rule.metric_id}, result is for {e.metric_id}")
            if e.verdict is Verdict.PARTIAL and rule.rule_type is RuleType.MANDATORY and rule.is_binary:
                c.error("PARTIAL_ON_BINARY_RULE", T, oid, f"rule {rid} is a binary mandatory rule; PARTIAL is not allowed")
            if not rule.applicable and e.verdict not in (Verdict.NOT_APPLICABLE, Verdict.NOT_RUN):
                c.error("INAPPLICABLE_RULE_JUDGED", T, oid,
                        f"rule {rid} is applicable=False; the verdict must be NOT_APPLICABLE, got {e.verdict}")
        if (e.evaluation_method is EvaluationMethod.DETERMINISTIC and e.verdict is not Verdict.NOT_RUN
                and not has_check):
            if e.evaluator is not None and e.evaluator.kind is not EvaluatorKind.RULE_ENGINE:
                # an explicit criterion applied by hand (e.g. "status window present?") - allowed, but visible
                c.warn("DETERMINISTIC_MANUAL_APPLICATION", T, oid,
                       f"D criterion applied manually by a {e.evaluator.kind.value} evaluator without a machine-checkable rule")
            else:
                c.error("DETERMINISTIC_WITHOUT_CHECK", T, oid,
                        "a RULE_ENGINE DETERMINISTIC result must reference at least one rule with a deterministic check")

        _resolve_test(ix, c, T, oid, e.test_case_id, e.test_case_version, e.metric_id, e.specification_id, strict_metric=False)

        # session, judged unit and evidence
        if e.session_id is None:
            continue
        s = ix.sessions.get(e.session_id)
        if s is None:
            c.error("UNKNOWN_SESSION", T, oid, f"session_id {e.session_id!r} does not exist")
            continue
        if s.specification_id != e.specification_id:
            c.error("SESSION_SPEC_MISMATCH", T, oid,
                    f"result specification {e.specification_id!r} != session's {s.specification_id!r}")
        if e.verdict is not Verdict.NOT_RUN:
            problem = check_target_shape(s, e.scope, e.target_range)
            if problem:
                c.error("INVALID_TARGET_RANGE", T, oid, problem)
            elif mode_rules and e.target_range is not None and e.verdict is not None and e.verdict.is_assessed:
                spec = ix.specs.get(e.specification_id)
                states = resolve_mode_states(s, spec) if spec else {}
                for rule in mode_rules:
                    req = rule.mode_requirement
                    seq = states.get(req.mode_id)  # type: ignore[union-attr]
                    state = seq[e.target_range.sequence_end] if seq else ModeState.UNKNOWN
                    if state is req.state:  # type: ignore[union-attr]
                        continue
                    if not violation:
                        c.warn("MODE_INACTIVE_JUDGED", T, oid,
                               f"rule {rule.rule_id} needs {req.mode_id}={req.state.value} but it was {state.value}; expected NOT_APPLICABLE")  # type: ignore[union-attr]
                    elif state is ModeState.UNKNOWN:
                        c.error("MODE_STATE_UNKNOWN", T, oid,
                                f"rule {rule.rule_id} needs {req.mode_id}={req.state.value}; the state is UNKNOWN, so the verdict must be UNDETERMINED")  # type: ignore[union-attr]
                    else:
                        c.error("MODE_INACTIVE_VIOLATION", T, oid,
                                f"rule {rule.rule_id} applies only while {req.mode_id}={req.state.value}; it was {state.value}")  # type: ignore[union-attr]
        for ev in e.evidence:
            _check_conversation_evidence(c, T, oid, ev.evidence_id, s, ev.source_type, ev.source_id, ev.message_ids, ev.quote,
                                         ev.reference_range.sequence_end if ev.reference_range else None)


def _check_defects(b: DataBundle, ix: _Index, registry: MetricRegistry, c: _Collector) -> None:
    owner: dict[str, str] = {}
    for d in b.defects:
        T, oid = "DefectRecord", d.defect_id
        for mid in (d.primary_metric_id, *d.secondary_metric_ids):
            _metric(registry, c, T, oid, mid)
        allowed = {d.primary_metric_id, *d.secondary_metric_ids}
        linked = 0
        for eid in d.evaluation_ids:
            if eid in owner and owner[eid] != oid:
                c.error("EVALUATION_IN_MULTIPLE_DEFECTS", T, oid,
                        f"evaluation {eid} is already linked to defect {owner[eid]}; one occurrence must not be counted twice")
            owner.setdefault(eid, oid)
            e = ix.evals.get(eid)
            if e is None:
                c.error("UNKNOWN_EVALUATION", T, oid, f"evaluation_id {eid!r} does not exist")
                continue
            if e.verdict not in (Verdict.FAIL, Verdict.PARTIAL):
                c.error("DEFECT_WITHOUT_FAILURE", T, oid, f"evaluation {eid} has verdict {e.verdict}; a defect must link FAIL/PARTIAL results")
            if e.metric_id not in allowed:
                c.error("DEFECT_METRIC_MISMATCH", T, oid, f"evaluation {eid} is for {e.metric_id}, not the defect's primary/secondary metrics")
            linked += 1
        if d.recurrence_count < linked:
            c.error("RECURRENCE_UNDERCOUNT", T, oid, f"recurrence_count {d.recurrence_count} < {linked} linked failing evaluations")
        for r in d.retest_results:
            _spec_link(ix, c, T, oid, r.specification_id, r.specification_version)
            if (r.test_case_id, r.test_case_version) not in ix.tests:
                c.error("UNKNOWN_TEST_CASE", T, oid, f"retest test case {r.test_case_id!r} version {r.test_case_version!r} does not exist")
            if r.evaluation_id is None:
                continue
            e = ix.evals.get(r.evaluation_id)
            if e is None:
                c.error("UNKNOWN_EVALUATION", T, oid, f"retest evaluation_id {r.evaluation_id!r} does not exist")
                continue
            if e.verdict is not r.verdict:
                c.error("RETEST_VERDICT_MISMATCH", T, oid, f"retest says {r.verdict.value}, evaluation {e.evaluation_id} says {e.verdict}")
            if e.metric_id not in allowed:
                c.error("DEFECT_METRIC_MISMATCH", T, oid, f"retest evaluation {e.evaluation_id} is for {e.metric_id}")
            if e.specification_id != r.specification_id:
                c.error("SPEC_VERSION_MISMATCH", T, oid, f"retest evaluation {e.evaluation_id} is for {e.specification_id}, retest says {r.specification_id}")
            if e.test_case_id != r.test_case_id or e.test_case_version != r.test_case_version:
                c.error("RETEST_TEST_CASE_MISMATCH", T, oid, f"retest evaluation {e.evaluation_id} ran a different test case")
    for e in b.evaluations:
        if e.verdict is Verdict.FAIL and e.evaluation_id not in owner and b.defects:
            retest_ids = {r.evaluation_id for d in b.defects for r in d.retest_results}
            if e.evaluation_id not in retest_ids:
                c.warn("UNTRACKED_FAILURE", "EvaluationResult", e.evaluation_id, "FAIL result is not linked to any DefectRecord")


def _check_expected_outcomes(b: DataBundle, ix: _Index, registry: MetricRegistry, c: _Collector) -> None:
    for o in b.expected_outcomes:
        T, oid = "ExpectedOutcome", o.outcome_id
        metric_ok = _metric(registry, c, T, oid, o.metric_id)
        s = ix.sessions.get(o.session_id)
        if s is None:
            c.error("UNKNOWN_SESSION", T, oid, f"session_id {o.session_id!r} does not exist")
            continue
        _resolve_test(ix, c, T, oid, o.test_case_id, o.test_case_version, o.metric_id, s.specification_id, strict_metric=True)
        for rid in o.rule_ids:
            r = ix.rules.get((rid, s.specification_id))
            if r is None:
                c.error("UNKNOWN_RULE", T, oid, f"rule {rid!r} does not exist in {s.specification_id}")
            elif o.expected_verdict is Verdict.PARTIAL and r.rule_type is RuleType.MANDATORY and r.is_binary:
                c.error("PARTIAL_ON_BINARY_RULE", T, oid, f"rule {rid} is binary mandatory; PARTIAL is not allowed")
        if metric_ok:
            problem = check_target_shape(s, registry.get(o.metric_id).scope, o.target_range)
            if problem:
                c.error("INVALID_TARGET_RANGE", T, oid, problem)
        _check_conversation_evidence(c, T, oid, oid, s, EvidenceSourceType.CONVERSATION_LOG, s.session_id,
                                     o.message_ids, o.quote, None)
