"""Judge run: plan (metric x unit), build prompts, call the provider under a cost guard,
validate, convert. API problems, rejected outputs and budget stops are reported
separately from verdicts; none of them is a character-quality finding.

Unit planning (deterministic, no scene segmentation in the MVP):
* TURN: every model-generated ASSISTANT RP response (range = previous input .. response)
* TRANSITION: consecutive model responses; INS-03 / INS-05 only where the earlier one is OOC
* SCENE: one unit covering the whole session (scene boundaries are not inferred)
* SESSION: the whole session, no range

Every request gets one outcome class, so the three kinds of failure are never mixed:
API_ERROR (the provider failed), OUTPUT_VALIDATION_FAILURE (the answer was rejected by the
validator), BUDGET_STOPPED (not sent), ACCEPTED. Quality findings (FAIL / PARTIAL verdicts)
are counted only among ACCEPTED outputs.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from character_qa.engine.annotations import load_annotations
from character_qa.judge.context import ContextError, load_context
from character_qa.judge.output import JudgeOutputRejected, to_result, validate_output
from character_qa.judge.prompt import Unit, build_prompt, load_support
from character_qa.judge.provider import BudgetExceeded, CostGuard, JudgeRequest, Provider
from character_qa.registry import MetricRegistry
from character_qa.schemas.common import MessageRange
from character_qa.schemas.conversation import ConversationSession
from character_qa.schemas.enums import EvaluationMethod, EvaluationScope, MessageRole, MessageType
from character_qa.schemas.evaluation import EvaluationResult
from character_qa.schemas.specification import CharacterSpecification, RuleSpecification

EXPERIENCE_PREFIX = "EXP-"
OUTCOME_CLASSES = ("ACCEPTED", "OUTPUT_VALIDATION_FAILURE", "API_ERROR", "BUDGET_STOPPED")


def retry_feedback(code: str, detail: str, bp) -> str:
    """Tell the judge what was wrong and what is allowed. The rule is restated, never relaxed."""
    head = f"\n\n## 이전 응답 거부\n이전 응답은 검증에서 거부되었다({code}: {detail}). "
    if code == "UNKNOWN_RULE":
        allowed = ", ".join(r.rule_id for r in bp.rules) or "없음 → []"
        return head + (f"rule_ids_applied에는 자료 rules의 rule_id만 쓸 수 있다({allowed}). "
                       f"가이드 기준(절 번호·GC ID)은 guideline_refs에 쓴다({', '.join(bp.guideline_refs)}). 결정 기록 ID는 쓰지 않는다.")
    if code == "UNKNOWN_GUIDELINE_REF":
        return head + f"guideline_refs에는 다음 값만 쓸 수 있다: {', '.join(bp.guideline_refs)}. 결정 기록 ID는 쓰지 않는다."
    return head + "형식과 인용 규칙을 지켜 다시 판정하라. 인용은 제공된 메시지 원문에 있는 문자열만 쓴다."


class JudgeConfigError(ValueError):
    pass


def _model_out(m) -> bool:
    return m.role is MessageRole.ASSISTANT and m.metadata.get("authorship", "MODEL_GENERATED") == "MODEL_GENERATED"


def _turn_start(s: ConversationSession, i: int) -> int:
    return i - 1 if i > 0 and s.messages[i - 1].role is not MessageRole.ASSISTANT else i


def plan_units(session: ConversationSession, metric_id: str, registry: MetricRegistry) -> list[Unit]:
    metric = registry.get(metric_id)
    outs = [i for i, m in enumerate(session.messages) if _model_out(m)]
    if not outs:
        return []
    if metric.scope is EvaluationScope.TURN:
        return [Unit(metric_id, metric.scope, MessageRange(sequence_start=_turn_start(session, i), sequence_end=i), i)
                for i in outs if session.messages[i].message_type is MessageType.RP]
    if metric.scope is EvaluationScope.TRANSITION:
        units = []
        for a, b in zip(outs, outs[1:]):
            if metric_id in ("INS-03", "INS-05") and session.messages[a].message_type is not MessageType.OOC:
                continue
            units.append(Unit(metric_id, metric.scope, MessageRange(sequence_start=_turn_start(session, a), sequence_end=b), b))
        return units
    if metric.scope is EvaluationScope.SCENE:
        return [Unit(metric_id, metric.scope, MessageRange(sequence_start=_turn_start(session, outs[0]), sequence_end=outs[-1]), outs[-1])]
    return [Unit(metric_id, metric.scope, None, outs[-1])]


def _unprovided(text: str) -> bool:
    return not text.strip() or text.strip().startswith("UNPROVIDED")


@dataclass
class JudgeRunSummary:
    run_id: str
    provider: str
    model: str
    planned: int = 0
    requests: list[dict] = field(default_factory=list)
    verdicts: Counter = field(default_factory=Counter)
    rejections: Counter = field(default_factory=Counter)
    api_errors: Counter = field(default_factory=Counter)
    prechecked: list[dict] = field(default_factory=list)
    not_planned: list[dict] = field(default_factory=list)
    budget_stopped: list[str] = field(default_factory=list)
    downgrades: Counter = field(default_factory=Counter)
    outcome_classes: Counter = field(default_factory=Counter)

    def totals(self) -> dict[str, Any]:
        t = Counter()
        for r in self.requests:
            for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens", "latency_ms"):
                t[k] += r.get(k, 0)
        cost = sum(r["cost_usd"] for r in self.requests if r["cost_usd"] == r["cost_usd"])
        return {"requests": len(self.requests), **dict(t), "cost_usd_estimate": round(cost, 6)}

    def as_dict(self) -> dict[str, Any]:
        return {"run_id": self.run_id, "provider": self.provider, "model": self.model, "planned_units": self.planned,
                "verdicts": dict(sorted(self.verdicts.items())), "rejections": dict(sorted(self.rejections.items())),
                "api_errors": dict(sorted(self.api_errors.items())), "downgrades": dict(sorted(self.downgrades.items())),
                "prechecked_undetermined": self.prechecked, "not_planned": self.not_planned,
                "budget_stopped_units": self.budget_stopped, "usage": self.totals(),
                "outcome_classes": {k: self.outcome_classes.get(k, 0) for k in OUTCOME_CLASSES},
                "quality_findings": {k: self.verdicts.get(k, 0) for k in ("FAIL", "PARTIAL")},
                "outcome_note": ("API_ERROR(제공자 실패)·OUTPUT_VALIDATION_FAILURE(출력 검증 거부)·BUDGET_STOPPED(미전송)는 "
                                 "캐릭터 품질 결함이 아니다. quality_findings는 수용된 출력의 FAIL·PARTIAL 판정 수이며 PENDING이다.")}


def run_judge(*, sessions: list[ConversationSession], specs: dict[str, CharacterSpecification], rules: list[RuleSpecification],
              registry: MetricRegistry, metrics: list[str], provider: Provider, model: str, guard: CostGuard,
              run_id: str, now: datetime, annotations_dir=None, guideline_id: str = "", context_messages: int = 4,
              retries: int = 1, effort: str | None = "high", max_tokens: int = 16000,
              dry_run: bool = False, units: list[dict] | None = None, store_prompts: bool = False,
              context_dir=None, decisions_path=None) -> tuple[list[EvaluationResult], JudgeRunSummary, list[dict]]:
    support = load_support()
    for mid in metrics:
        if mid.startswith(EXPERIENCE_PREFIX):
            raise JudgeConfigError(f"{mid}: 경험 지표(E)는 인간이 직접 평가한다. LLM은 점수를 만들지 않는다")
        if mid not in support["metrics"]:
            raise JudgeConfigError(f"{mid} is not in the Phase 4 MVP set: {sorted(support['metrics'])}")
        if EvaluationMethod.SEMANTIC not in registry.get(mid).methods:
            raise JudgeConfigError(f"{mid} does not allow method S")
    summary = JudgeRunSummary(run_id=run_id, provider=provider.name, model=model)
    results: list[EvaluationResult] = []
    previews: list[dict] = []
    n = 0
    for s in sessions:
        spec = specs[s.specification_id]
        ann = load_annotations(s, annotations_dir)
        try:
            ctx = load_context(s, context_dir, decisions_path)
        except ContextError as e:
            raise JudgeConfigError(f"context overlay: {e}") from e
        provisional = (ann.applied_spec_status or ("PROVISIONAL" if s.metadata.get("specification_pin_basis") else "CONFIRMED")) == "PROVISIONAL"
        for mid in metrics:
            cfg = support["metrics"][mid]
            if units is not None:  # explicit experiment units: [{"session_id", "metric_id", "sequence_start", "sequence_end"}]
                scope = registry.get(mid).scope
                chosen = [u for u in units if u["session_id"] == s.session_id and u["metric_id"] == mid]
                planned = {(x.target_range.sequence_start, x.target_range.sequence_end) if x.target_range else None: x
                           for x in plan_units(s, mid, registry)}
                unit_list = []
                for u in chosen:
                    rng = MessageRange(sequence_start=u["sequence_start"], sequence_end=u["sequence_end"])
                    from character_qa.validation.references import check_target_shape
                    problem = check_target_shape(s, scope, rng)
                    if problem:
                        raise JudgeConfigError(f"unit {u}: {problem}")
                    anchor = planned.get((rng.sequence_start, rng.sequence_end))
                    unit_list.append(anchor or Unit(mid, scope, rng, rng.sequence_end))
            else:
                unit_list = plan_units(s, mid, registry)
            units_for_metric = unit_list
            if not units_for_metric:
                summary.not_planned.append({"session": s.session_id, "metric": mid, "reason": "NO_OPPORTUNITY"})
                continue
            metric_rules = [r for r in rules if r.specification_id == spec.specification_id and r.metric_id == mid]
            if cfg["requires_spec"] and not metric_rules and all(_unprovided(getattr(spec, sec).text) for sec in cfg["spec_sections"]):
                summary.prechecked.append({"session": s.session_id, "metric": mid, "units": len(units_for_metric),
                                           "reason": f"SPEC_NOT_PROVIDED: {', '.join(cfg['spec_sections'])} 미제공, 규칙 없음"})
                continue
            for unit in units_for_metric:
                summary.planned += 1
                bp = build_prompt(session=s, spec=spec, rules=rules, registry=registry, unit=unit, context_messages=context_messages,
                                  support=support, guideline_id=guideline_id, provisional_spec=provisional, context=ctx)
                anchor = s.messages[unit.anchor_index]
                first_line = next((ln.strip() for ln in anchor.content.split("\n") if ln.strip()), anchor.content.strip())[:60]
                rng = None if unit.target_range is None else {"sequence_start": unit.target_range.sequence_start, "sequence_end": unit.target_range.sequence_end}
                ukey = f"{s.session_id}/{mid}/{rng['sequence_start'] if rng else 'S'}-{rng['sequence_end'] if rng else 'S'}"
                if dry_run:
                    previews.append({"unit": ukey, "prompt_sha256": bp.sha256, "chars": len(bp.system) + len(bp.user),
                                     "allowed_message_ids": bp.allowed_message_ids, "rules": [r.rule_id for r in bp.rules],
                                     "guideline_refs": bp.guideline_refs, "context_facts": bp.context_fact_ids})
                    continue
                feedback = ""
                for attempt in range(retries + 1):
                    req = JudgeRequest(request_id=f"{run_id}:{ukey}:{attempt}", system=bp.system, user=bp.user + feedback,
                                       output_schema=bp.schema, model=model, max_tokens=max_tokens, effort=effort,
                                       prompt_version=bp.prompt_version,
                                       metadata={"metric_id": mid, "target_range": rng, "anchor_message_id": anchor.message_id,
                                                 "anchor_quote": first_line, "session_id": s.session_id})
                    try:
                        guard.check(req)
                    except BudgetExceeded as e:
                        summary.budget_stopped.append(f"{ukey} ({e})")
                        summary.outcome_classes["BUDGET_STOPPED"] += 1
                        break
                    resp = provider.complete(req)
                    guard.record(resp)
                    rec = {"request_id": req.request_id, "unit": ukey, "attempt": attempt, "prompt_sha256": bp.sha256,
                           "prompt_version": bp.prompt_version, "model_requested": model, "model_served": resp.model_served,
                           "effort": effort, "max_tokens": max_tokens, "stop_reason": resp.stop_reason,
                           "input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens,
                           "cache_read_input_tokens": resp.usage.cache_read_input_tokens,
                           "cache_creation_input_tokens": resp.usage.cache_creation_input_tokens,
                           "latency_ms": resp.latency_ms, "cost_usd": resp.cost_usd,
                           "provider_request_id": resp.provider_request_id, "raw_text": resp.text,
                           "context_facts": bp.context_fact_ids}
                    if store_prompts:
                        rec["request_system"] = req.system
                        rec["request_user"] = req.user
                        rec["request_schema"] = req.output_schema
                    if resp.error:
                        rec["status"] = f"API_ERROR:{resp.error}"
                        rec["outcome_class"] = "API_ERROR"
                        summary.outcome_classes["API_ERROR"] += 1
                        rec["error_detail"] = resp.error_detail
                        summary.api_errors[resp.error] += 1
                        summary.requests.append(rec)
                        if resp.error in ("AUTH", "PERMISSION", "NOT_FOUND", "BAD_REQUEST", "REFUSAL"):
                            break  # not retryable at this level (SDK already retried transient errors)
                        continue
                    try:
                        acc = validate_output(resp.text, prompt=bp, unit=unit, session=s, provisional_spec=provisional,
                                              version_independent_rule_ids=ann.version_independent_rule_ids)
                    except JudgeOutputRejected as e:
                        rec["status"] = f"REJECTED:{e.code}"
                        rec["outcome_class"] = "OUTPUT_VALIDATION_FAILURE"
                        summary.outcome_classes["OUTPUT_VALIDATION_FAILURE"] += 1
                        rec["error_detail"] = e.detail
                        summary.rejections[e.code] += 1
                        summary.requests.append(rec)
                        feedback = retry_feedback(e.code, e.detail, bp)
                        continue
                    n += 1
                    res = to_result(acc, evaluation_id=f"llm-{run_id}-{n:04d}", evidence_prefix=f"llm-{run_id}-{n:04d}-ev",
                                    session=s, spec=spec, unit=unit, model_requested=model, model_served=resp.model_served,
                                    prompt=bp, criteria_version=guideline_id, now=now, taxonomy_version=registry.version)
                    results.append(res)
                    rec["status"] = "ACCEPTED"
                    rec["outcome_class"] = "ACCEPTED"
                    summary.outcome_classes["ACCEPTED"] += 1
                    rec["evaluation_id"] = res.evaluation_id
                    summary.requests.append(rec)
                    summary.verdicts[res.verdict.value] += 1
                    for d in acc.downgrades:
                        summary.downgrades[d.split(":")[0]] += 1
                    break
    return results, summary, previews
