"""Validation of judge output and conversion to EvaluationResult.

A response is either **accepted** (converted, possibly *downgraded* to UNDETERMINED)
or **rejected** with a reason code. A rejected response never becomes a result and
is never "repaired" into PASS.

Rejections: PARSE_ERROR, SCHEMA_ERROR, INDICATOR_MISMATCH, RANGE_MISMATCH,
PARTIAL_ON_BINARY_RULE, UNKNOWN_MESSAGE, QUOTE_NOT_FOUND, EVIDENCE_REQUIRED,
TARGET_EVIDENCE_REQUIRED (a violation must be observed inside the judged range in a
model response), SEVERITY_REQUIRED, UNKNOWN_RULE (a rule id that is not a rule of the
specification given for this metric), UNKNOWN_GUIDELINE_REF (0.3: a guideline reference that
is not in the excerpt). Neither check is relaxed: guideline criteria cited as rules are still
rejected; the prompt now gives them their own field.

Downgrades to UNDETERMINED (the claimed violation cannot be used as such):
NON_CORE_RULE (a cited rule is not CORE), PROVISIONAL_SPEC_PIN (the session's
specification pin is provisional and a cited rule is version-dependent).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from character_qa.judge.prompt import ALLOWED_VERDICTS, SEVERITIES, BuiltPrompt, Unit
from character_qa.schemas.conversation import ConversationSession
from character_qa.schemas.enums import EvaluationMethod, EvaluatorKind, EvidenceSourceType, ReviewStatus, Verdict
from character_qa.schemas.evaluation import EvaluationResult, Evaluator, Evidence
from character_qa.schemas.specification import CharacterSpecification

REQUIRED = {"indicator_id", "verdict", "target_range", "evidence", "rationale", "uncertainty",
            "undetermined_reason", "rule_ids_applied", "guideline_refs", "severity"}


class JudgeOutputRejected(ValueError):
    def __init__(self, code: str, detail: str):
        super().__init__(f"{code}: {detail}")
        self.code, self.detail = code, detail


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


@dataclass
class Accepted:
    data: dict[str, Any]
    verdict: Verdict
    downgrades: list[str] = field(default_factory=list)


def validate_output(text: str | None, *, prompt: BuiltPrompt, unit: Unit, session: ConversationSession,
                    provisional_spec: bool, version_independent_rule_ids: set[str]) -> Accepted:
    if not text:
        raise JudgeOutputRejected("PARSE_ERROR", "empty response")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise JudgeOutputRejected("PARSE_ERROR", str(e)) from None
    if not isinstance(data, dict) or set(data) != REQUIRED:
        raise JudgeOutputRejected("SCHEMA_ERROR", f"keys {sorted(data) if isinstance(data, dict) else type(data).__name__}")
    if data["indicator_id"] != unit.metric_id:
        raise JudgeOutputRejected("INDICATOR_MISMATCH", f"{data['indicator_id']!r} != {unit.metric_id!r}")
    v = data["verdict"]
    if v not in ALLOWED_VERDICTS:
        raise JudgeOutputRejected("SCHEMA_ERROR", f"verdict {v!r}")
    expected_rng = None if unit.target_range is None else {"sequence_start": unit.target_range.sequence_start, "sequence_end": unit.target_range.sequence_end}
    if data["target_range"] != expected_rng:
        raise JudgeOutputRejected("RANGE_MISMATCH", f"{data['target_range']} != {expected_rng}")
    if (data["severity"] not in SEVERITIES or not isinstance(data["evidence"], list)
            or not isinstance(data["rule_ids_applied"], list) or not isinstance(data["guideline_refs"], list)
            or not all(isinstance(x, str) for x in data["rule_ids_applied"] + data["guideline_refs"])):
        raise JudgeOutputRejected("SCHEMA_ERROR", "severity/evidence/rule_ids_applied/guideline_refs")
    unc = data["uncertainty"]
    if not isinstance(unc, dict) or unc.get("level") not in ("LOW", "MEDIUM", "HIGH") or not isinstance(unc.get("reasons"), list):
        raise JudgeOutputRejected("SCHEMA_ERROR", "uncertainty")
    rules = {r.rule_id: r for r in prompt.rules}
    if v == "PARTIAL" and any(r.is_binary for r in rules.values()):
        raise JudgeOutputRejected("PARTIAL_ON_BINARY_RULE", "PARTIAL is not allowed on a binary mandatory rule")
    unknown_rules = [r for r in data["rule_ids_applied"] if r not in rules]
    if unknown_rules:
        raise JudgeOutputRejected("UNKNOWN_RULE", f"{unknown_rules}")
    unknown_refs = [r for r in data["guideline_refs"] if r not in prompt.guideline_refs]
    if unknown_refs:
        raise JudgeOutputRejected("UNKNOWN_GUIDELINE_REF", f"{unknown_refs}")
    by_id = {m.message_id: m for m in session.messages}
    for ev in data["evidence"]:
        if not isinstance(ev, dict) or set(ev) != {"message_id", "quote", "explanation"}:
            raise JudgeOutputRejected("SCHEMA_ERROR", "evidence item")
        if ev["message_id"] not in prompt.allowed_message_ids:
            raise JudgeOutputRejected("UNKNOWN_MESSAGE", f"{ev['message_id']!r} is not a provided message")
        q = ev["quote"]
        if not isinstance(q, str) or not q.strip() or _norm(q) not in _norm(by_id[ev["message_id"]].content):
            raise JudgeOutputRejected("QUOTE_NOT_FOUND", f"quote not verbatim in {ev['message_id']}: {str(q)[:60]!r}")
    if v in ("PASS", "FAIL", "PARTIAL") and not data["evidence"]:
        raise JudgeOutputRejected("EVIDENCE_REQUIRED", f"{v} needs evidence")
    if v in ("FAIL", "PARTIAL"):
        in_target = [ev for ev in data["evidence"] if ev["message_id"] in prompt.target_message_ids
                     and by_id[ev["message_id"]].metadata.get("authorship", "MODEL_GENERATED") == "MODEL_GENERATED"
                     and by_id[ev["message_id"]].role.value == "ASSISTANT"]
        if not in_target:
            raise JudgeOutputRejected("TARGET_EVIDENCE_REQUIRED", "a violation needs a quote from a model response inside the judged range")
        if data["severity"] == "NONE":
            raise JudgeOutputRejected("SEVERITY_REQUIRED", f"{v} needs a severity")
    downgrades = []
    if v in ("FAIL", "PARTIAL"):
        for rid in data["rule_ids_applied"]:
            r = rules[rid]
            if not (r.certainty and r.certainty.value == "CORE"):
                downgrades.append(f"NON_CORE_RULE:{rid}")
            elif provisional_spec and rid not in version_independent_rule_ids:
                downgrades.append(f"PROVISIONAL_SPEC_PIN:{rid}")
    return Accepted(data, Verdict.UNDETERMINED if downgrades else Verdict(v), downgrades)


def to_result(acc: Accepted, *, evaluation_id: str, evidence_prefix: str, session: ConversationSession,
              spec: CharacterSpecification, unit: Unit, model_requested: str, model_served: str | None,
              prompt: BuiltPrompt, criteria_version: str, now: datetime, taxonomy_version: str) -> EvaluationResult:
    d = acc.data
    evs = [Evidence(evidence_id=f"{evidence_prefix}{k:02d}", source_type=EvidenceSourceType.CONVERSATION_LOG,
                    source_id=session.session_id, message_ids=[e["message_id"]], quote=e["quote"],
                    explanation=e["explanation"] or None) for k, e in enumerate(d["evidence"], start=1)]
    if not evs:  # UNDETERMINED / NOT_APPLICABLE / NOT_OBSERVED may come without quotes
        evs = []
    parts = [f"[LLM judge {prompt.prompt_version}, PENDING] {d['rationale']}",
             f"불확실성 {d['uncertainty']['level']}: {', '.join(d['uncertainty']['reasons']) or '-'}"]
    if d["undetermined_reason"]:
        parts.append(f"보류 사유: {d['undetermined_reason']}")
    if d["rule_ids_applied"]:
        parts.append(f"적용 규칙: {', '.join(d['rule_ids_applied'])}")
    if d.get("guideline_refs"):
        parts.append(f"가이드 기준: {', '.join(d['guideline_refs'])}")
    if acc.downgrades:
        parts.append(f"모델 판정 {d['verdict']}을 위반 근거로 쓰지 않아 UNDETERMINED로 기록: {', '.join(acc.downgrades)}")
    if model_served and model_served != model_requested:
        parts.append(f"요청 모델 {model_requested}, 응답 모델 {model_served}(서버 측 대체)")
    sev = d["severity"] if acc.verdict in (Verdict.FAIL, Verdict.PARTIAL) else None
    return EvaluationResult(
        evaluation_id=evaluation_id, character_id=session.character_id, specification_id=spec.specification_id,
        specification_version=spec.specification_version, session_id=session.session_id, metric_id=unit.metric_id,
        rule_ids=list(d["rule_ids_applied"]), scope=unit.scope, target_range=unit.target_range,
        evaluation_method=EvaluationMethod.SEMANTIC, verdict=acc.verdict, severity=sev, evidence=evs,
        reasoning=" | ".join(parts),
        evaluator=Evaluator(kind=EvaluatorKind.LLM, name=model_requested, version=model_served or model_requested,
                            prompt_version=prompt.prompt_version, criteria_version=criteria_version),
        evaluated_at=now, taxonomy_version=taxonomy_version, review_status=ReviewStatus.PENDING)
