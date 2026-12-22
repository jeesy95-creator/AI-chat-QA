"""Rule executor: deterministic checks -> EvaluationResult (PENDING) + run summary.

Verdict mapping (per judged unit):

====================================  ==================
mode requirement not met              NOT_APPLICABLE
mode state UNKNOWN                    UNDETERMINED
condition FALSE                       NOT_APPLICABLE
condition UNKNOWN                     UNDETERMINED
assertion TRUE                        PASS
assertion UNKNOWN                     UNDETERMINED
assertion FALSE                       FAIL, unless downgraded to UNDETERMINED because
                                      the rule is a PREFERENCE (target range), its
                                      certainty is not CORE, or the session's
                                      specification pin is provisional
====================================  ==================

PARTIAL is never produced (deterministic checks are binary). Rules without a
deterministic check, or whose metric unit the MVP does not iterate (SCENE,
SESSION), are reported as NOT_RUN. A rule that never had an observation
opportunity in a session (no unit reached condition TRUE/UNKNOWN) is reported as
NOT_OBSERVED. Neither produces a result record.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from character_qa.engine import ENGINE_NAME, ENGINE_VERSION
from character_qa.engine.annotations import SessionAnnotation, load_annotations
from character_qa.engine.features import extract_features
from character_qa.engine.semantics import MISSING, UNKNOWN, RuleTypeError, Trace, Truth, evaluate
from character_qa.engine.state import MessageState, compute_states
from character_qa.registry import MetricRegistry
from character_qa.schemas.common import MessageRange
from character_qa.schemas.conversation import ConversationMessage, ConversationSession
from character_qa.schemas.enums import (
    EvaluationMethod,
    EvaluationScope,
    EvaluatorKind,
    EvidenceSourceType,
    MessageRole,
    ReviewStatus,
    RuleCertainty,
    RuleType,
    Verdict,
)
from character_qa.schemas.evaluation import EvaluationResult, Evaluator, Evidence
from character_qa.schemas.specification import CharacterSpecification, RuleSpecification


@dataclass
class RunSummary:
    run_id: str
    verdicts: Counter = field(default_factory=Counter)
    by_rule: dict[str, Counter] = field(default_factory=dict)
    undetermined_reasons: Counter = field(default_factory=Counter)
    not_run: list[dict] = field(default_factory=list)
    not_observed: list[dict] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)
    sessions: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "run_id": self.run_id, "engine": f"{ENGINE_NAME} {ENGINE_VERSION}", "sessions": self.sessions,
            "verdicts": dict(sorted(self.verdicts.items())),
            "by_rule": {k: dict(sorted(v.items())) for k, v in sorted(self.by_rule.items())},
            "undetermined_reasons": dict(sorted(self.undetermined_reasons.items())),
            "not_run": self.not_run, "not_observed": self.not_observed, "errors": self.errors,
        }


def _sentinel(v: Any) -> Any:
    return UNKNOWN if v == "UNKNOWN" and isinstance(v, str) else v


def _msg_dict(m: ConversationMessage | None) -> Any:
    if m is None:
        return MISSING
    return {"message_id": m.message_id, "role": m.role.value, "message_type": m.message_type.value,
            "content": m.content, "sequence_index": m.sequence_index, "metadata": m.metadata}


def build_context(session: ConversationSession, spec: CharacterSpecification, i: int, st: MessageState,
                  feats: dict[str, Any]) -> dict[str, Any]:
    m = session.messages[i]
    return {
        "message": _msg_dict(m),
        "previous_message": _msg_dict(session.messages[i - 1] if i > 0 else None),
        "session": {"platform": session.platform, "model_name": session.model_name, "metadata": session.metadata},
        "persona": session.user_persona.model_dump() if session.user_persona else MISSING,
        "spec": {name: sec.structured for name, sec in spec.sections().items()},
        "state": {},
        "features": feats,
        "context": {
            "mode": {k: _sentinel(v) for k, v in st.mode.items()},
            "form_at_start": _sentinel(st.form_at_start), "form_at_end": _sentinel(st.form_at_end),
            "previous_response_type": st.previous_response_type,
            "previous_command": st.previous_command, "previous_command_kind": st.previous_command_kind,
            "previous_command_registered": st.previous_command_registered,
            "menu_selection": st.menu_selection, "menu_pending_before": st.menu_pending_before,
        },
    }


def _is_model_output(m: ConversationMessage) -> bool:
    return m.role is MessageRole.ASSISTANT and m.metadata.get("authorship", "MODEL_GENERATED") == "MODEL_GENERATED"


def _turn_start(session: ConversationSession, i: int) -> int:
    return i - 1 if i > 0 and session.messages[i - 1].role is not MessageRole.ASSISTANT else i


def _units(session: ConversationSession, rule: RuleSpecification, scope: EvaluationScope) -> list[tuple[int, MessageRange]]:
    roles = set(rule.scope.message_roles)
    types = set(rule.scope.message_types)
    out = []
    last_assistant = None
    for i, m in enumerate(session.messages):
        if m.role is not MessageRole.ASSISTANT:
            continue
        prev_a, last_assistant = last_assistant, i
        if not _is_model_output(m) or (roles and m.role not in roles) or (types and m.message_type not in types):
            continue
        if scope is EvaluationScope.TURN:
            out.append((i, MessageRange(sequence_start=_turn_start(session, i), sequence_end=i)))
        elif scope is EvaluationScope.TRANSITION and prev_a is not None:
            out.append((i, MessageRange(sequence_start=_turn_start(session, prev_a), sequence_end=i)))
    return out


def _render(v: Any) -> str:
    if v is UNKNOWN:
        return "UNKNOWN"
    if v is MISSING:
        return "MISSING"
    if isinstance(v, str):
        return repr(v if len(v) <= 40 else v[:40] + "…")
    if isinstance(v, (dict, list)):
        return f"<{type(v).__name__}>"
    return repr(v)


def _quote_for(m: ConversationMessage, feats: dict[str, Any], trace: Trace, verdict: Verdict) -> Evidence | dict:
    keys = " ".join(trace.observed)
    if "features.dialogue" in keys:
        segs = feats["dialogue"]["segments"]
        pick = next((s for s in segs if s.get("result") == "MISMATCH"), None) if verdict is Verdict.FAIL else None
        pick = pick or next((s for s in segs if s.get("result") in ("MATCH", "UNKNOWN", "MISMATCH")), None)
        if pick:
            return {"quote": pick["text"], "explanation": f"대사 구간 kind={pick['kind']}, form={pick['form']}, expected={pick['expected']}, speaker={pick['speaker']}, result={pick['result']}"}
    if "features.status_window" in keys:
        sw = feats["status_window"]
        if sw["count"] == 0:
            return {"absence": f"상태창 0회 (출처: {sw['source']})."}
        if sw["spans"]:
            s, e = sw["spans"][0]
            return {"quote": m.content[s:min(e, s + 200)], "explanation": f"상태창 {sw['count']}회, 최하단={sw['at_bottom']} (출처: {sw['source']})"}
    first = next((ln.strip() for ln in m.content.split("\n") if ln.strip()), m.content.strip())
    return {"quote": first[:80], "explanation": "대상 메시지 첫 줄"}


def evaluate_session(session: ConversationSession, spec: CharacterSpecification, rules: list[RuleSpecification],
                     registry: MetricRegistry, *, run_id: str, now: datetime, annotations_dir=None,
                     criteria_version: str, summary: RunSummary, start_index: int = 0) -> list[EvaluationResult]:
    ann: SessionAnnotation = load_annotations(session, annotations_dir)
    states = compute_states(session, spec, ann)
    feats = [extract_features(m, spec, ann, states[i]) for i, m in enumerate(session.messages)]
    for i, f in enumerate(feats):
        for err in f["extraction_errors"]:
            summary.errors.append({"session": session.session_id, "message": session.messages[i].message_id, "code": "REGEX_INPUT_TOO_LONG", "detail": err})
    provisional = (ann.applied_spec_status or ("PROVISIONAL" if session.metadata.get("specification_pin_basis") else "CONFIRMED")) == "PROVISIONAL"
    evaluator = Evaluator(kind=EvaluatorKind.RULE_ENGINE, name=ENGINE_NAME, version=ENGINE_VERSION, criteria_version=criteria_version)
    results: list[EvaluationResult] = []
    n = start_index
    for rule in rules:
        if rule.specification_id != spec.specification_id:
            continue
        rk = f"{rule.rule_id}@{session.session_id}"
        if rule.deterministic is None:
            summary.not_run.append({"rule": rk, "reason": "NO_DETERMINISTIC_CHECK"})
            continue
        metric = registry.get(rule.metric_id)
        if EvaluationMethod.DETERMINISTIC not in metric.methods:
            summary.not_run.append({"rule": rk, "reason": "METRIC_DOES_NOT_ALLOW_D"})
            continue
        if metric.scope not in (EvaluationScope.TURN, EvaluationScope.TRANSITION):
            summary.not_run.append({"rule": rk, "reason": f"UNIT_{metric.scope.value}_NOT_SUPPORTED_IN_MVP"})
            continue
        opportunity = False
        for i, target in _units(session, rule, metric.scope):
            m = session.messages[i]
            st = states[i]
            ctx = build_context(session, spec, i, st, feats[i])
            trace = Trace()
            reasons: list[str] = []
            notes: list[str] = []
            verdict: Verdict
            try:
                cond = evaluate(rule.deterministic.condition, ctx, trace)
                mode_state = None
                if rule.mode_requirement is not None:
                    mode_state = st.mode.get(rule.mode_requirement.mode_id, "UNKNOWN")
                    trace.observed[f"context.mode.{rule.mode_requirement.mode_id}"] = mode_state
                if cond is Truth.FALSE:
                    verdict = Verdict.NOT_APPLICABLE
                    notes.append("condition FALSE")
                elif mode_state == "UNKNOWN":
                    verdict, opportunity = Verdict.UNDETERMINED, True
                    reasons.append("MODE_UNKNOWN")
                elif mode_state is not None and mode_state != rule.mode_requirement.state.value:  # type: ignore[union-attr]
                    verdict = Verdict.NOT_APPLICABLE
                    notes.append(f"모드 조건 불충족({rule.mode_requirement.mode_id}={mode_state})")  # type: ignore[union-attr]
                elif cond is Truth.UNKNOWN:
                    verdict, opportunity = Verdict.UNDETERMINED, True
                    reasons.append("CONDITION_UNKNOWN")
                else:
                    opportunity = True
                    a = evaluate(rule.deterministic.assertion, ctx, trace)
                    if a is Truth.TRUE:
                        verdict = Verdict.PASS
                    elif a is Truth.UNKNOWN:
                        verdict = Verdict.UNDETERMINED
                        reasons.append("FEATURE_UNKNOWN")
                    else:
                        verdict = Verdict.FAIL
                        if rule.rule_type is RuleType.PREFERENCE:
                            reasons.append("PREFERENCE_TARGET_DEVIATION")
                        if rule.certainty is not RuleCertainty.CORE:
                            reasons.append(f"NON_CORE_RULE_{rule.certainty.value if rule.certainty else 'UNRECORDED'}")
                        if provisional and rule.rule_id not in ann.version_independent_rule_ids:
                            reasons.append("PROVISIONAL_SPEC_PIN")
                        if reasons:
                            notes.append("단언 FALSE이나 위반 근거로 쓰지 않음")
                            verdict = Verdict.UNDETERMINED
                if trace.regex_errors:
                    reasons.append("REGEX_INPUT_TOO_LONG")
                    summary.errors.extend({"session": session.session_id, "message": m.message_id, "code": "REGEX_INPUT_TOO_LONG", "detail": e} for e in trace.regex_errors)
            except RuleTypeError as e:
                summary.errors.append({"session": session.session_id, "rule": rule.rule_id, "message": m.message_id, "code": "RULE_TYPE_ERROR", "detail": str(e)})
                continue
            if verdict is Verdict.UNDETERMINED:
                for r in reasons:
                    summary.undetermined_reasons[r] += 1
                for fld in trace.unknown_fields:
                    summary.undetermined_reasons[f"UNKNOWN:{fld}"] += 1
            observed = {k: _render(v) for k, v in trace.observed.items()}
            q = _quote_for(m, feats[i], trace, verdict)
            n += 1
            evs = []
            if "absence" in q:
                evs.append(Evidence(evidence_id=f"eng-{run_id}-ev{n:04d}a", source_type=EvidenceSourceType.CONVERSATION_LOG,
                                    source_id=session.session_id, message_ids=[m.message_id], absence_observed=True, explanation=q["absence"]))
            else:
                evs.append(Evidence(evidence_id=f"eng-{run_id}-ev{n:04d}a", source_type=EvidenceSourceType.CONVERSATION_LOG,
                                    source_id=session.session_id, message_ids=[m.message_id], quote=q["quote"], explanation=q["explanation"]))
            ctx_used = {k: v for k, v in observed.items() if k.startswith("context.")}
            if ctx_used or st.sources:
                evs.append(Evidence(evidence_id=f"eng-{run_id}-ev{n:04d}b", source_type=EvidenceSourceType.STATE_SNAPSHOT,
                                    source_id=session.session_id, message_ids=[m.message_id],
                                    explanation=f"파생 상태 {ctx_used or '{}'}; 주석 출처 {st.sources or ['없음']}; 형태 {st.form_at_start}→{st.form_at_end}"))
            reasoning = (f"[{ENGINE_NAME} {ENGINE_VERSION}] {rule.rule_id} ({rule.metric_id}, {rule.certainty.value if rule.certainty else 'certainty 미기록'}, {rule.rule_type.value}): "
                         f"{rule.deterministic.description} | 관측: {observed} | "
                         f"판정 {verdict.value}" + (f" | 사유: {', '.join(reasons)}" if reasons else "") + (f" | {'; '.join(notes)}" if notes else "")
                         + ((" | 명세 임시 연결(버전 무관 규칙으로 지정되어 위반 근거로 사용)" if rule.rule_id in ann.version_independent_rule_ids
                             else " | 명세 임시 연결") if provisional else ""))
            results.append(EvaluationResult(
                evaluation_id=f"eng-{run_id}-{n:04d}", character_id=session.character_id,
                specification_id=spec.specification_id, specification_version=spec.specification_version,
                session_id=session.session_id, metric_id=rule.metric_id, rule_ids=[rule.rule_id], scope=metric.scope,
                target_range=target, evaluation_method=EvaluationMethod.DETERMINISTIC, verdict=verdict,
                severity=rule.severity if verdict is Verdict.FAIL else None, evidence=evs, reasoning=reasoning,
                evaluator=evaluator, evaluated_at=now, taxonomy_version=registry.version, review_status=ReviewStatus.PENDING))
            summary.verdicts[verdict.value] += 1
            summary.by_rule.setdefault(rule.rule_id, Counter())[verdict.value] += 1
        if not opportunity:
            summary.not_observed.append({"rule": rk, "reason": "NO_UNIT_WITH_CONDITION_TRUE_OR_UNKNOWN"})
    return results
