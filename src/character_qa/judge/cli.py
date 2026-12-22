"""``character-qa-judge``: semantic (S) evaluation with an LLM judge. All results are PENDING.

Modes:
* ``--dry-run``: build every prompt, report units, characters and a worst-case cost bound; no calls, no files
* ``--provider mock``: full pipeline without network (default responder answers UNDETERMINED)
* ``--provider anthropic --confirm-real``: real API calls, capped by ``--max-requests`` and ``--max-cost-usd``
* ``--prior-run DIR`` (repeatable): earlier runs of the same experiment count against the caps,
  so an approved request / cost limit holds for the whole experiment, not per run

Outputs (never overwritten) in ``<out>/<run_id>/``: ``results.jsonl``, ``requests.jsonl``
(per-request usage, cost, latency, status, raw response), ``run.json`` (summary), and
``comparison.json`` when ``--compare-engine-run`` is given.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from character_qa.io import dump_jsonl, load_fixture, load_jsonl
from character_qa.judge.compare import compare
from character_qa.judge.prompt import load_support
from character_qa.judge.provider import AnthropicProvider, CostGuard, MockProvider, load_pricing, rough_token_estimate
from character_qa.judge.runner import JudgeConfigError, run_judge
from character_qa.registry import load_registry
from character_qa.reporting import current_view, load_character_dataset, load_reviews
from character_qa.schemas.common import ID_PATTERN
from character_qa.schemas.evaluation import EvaluationResult
from character_qa.validation import DataBundle, IssueLevel, validate_bundle

DEFAULT_MODEL = "claude-opus-5-5"


def _load(char_dir, fixture, sources):
    if fixture:
        fx = load_fixture(fixture)
        return DataBundle.from_fixture(fx), None
    hist = load_character_dataset(char_dir, sources)
    return current_view(hist, load_reviews(char_dir)), Path(char_dir) / "annotations"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="character-qa-judge", description="LLM-as-a-Judge semantic evaluation (results are PENDING).")
    src = p.add_mutually_exclusive_group(required=True)
    src.add_argument("--char-dir", type=Path)
    src.add_argument("--fixture", type=Path)
    p.add_argument("--sources", type=Path, default=Path("data/sources/source_registry.json"))
    p.add_argument("--session", action="append", default=[])
    p.add_argument("--metrics", default=None, help="comma-separated metric ids (default: all Phase 4 MVP metrics)")
    p.add_argument("--provider", choices=("mock", "anthropic"), default="mock")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--effort", default="high", choices=("low", "medium", "high", "xhigh", "max"))
    p.add_argument("--no-fallbacks", action="store_true", help="anthropic: do not allow a server-side fallback model")
    p.add_argument("--max-requests", type=int, default=20)
    p.add_argument("--max-cost-usd", type=float, default=2.0)
    p.add_argument("--max-tokens", type=int, default=16000)
    p.add_argument("--retries", type=int, default=1, help="re-asks after a rejected output (each counts against the budget)")
    p.add_argument("--context-messages", type=int, default=4)
    p.add_argument("--confirm-real", action="store_true", help="required for --provider anthropic (real, billed calls)")
    p.add_argument("--run-id", required=True)
    p.add_argument("--now", default=None)
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--compare-engine-run", type=Path, default=None, help="engine run dir with results.jsonl for D/S comparison")
    p.add_argument("--units", type=Path, default=None, help="experiment file with an explicit unit list (experiment.json)")
    p.add_argument("--store-prompts", action="store_true", help="also record the full request text (system, user, schema) per request")
    p.add_argument("--prior-run", action="append", type=Path, default=[],
                   help="earlier run dir of the same experiment; its requests and cost count against --max-requests / --max-cost-usd")
    a = p.parse_args(argv)
    if not re.match(ID_PATTERN, f"llm-{a.run_id}-0001"):
        p.error("run_id must be letters, digits, . _ : -")
    if a.provider == "anthropic" and not a.dry_run and not a.confirm_real:
        p.error("--provider anthropic makes billed API calls: add --confirm-real (and check --max-requests / --max-cost-usd)")
    now = (datetime.fromisoformat(a.now) if a.now else datetime.now(timezone.utc)).replace(microsecond=0)
    registry = load_registry()
    base, ann_dir = _load(a.char_dir, a.fixture, a.sources if a.char_dir else None)
    exp_units = None
    if a.units:
        exp = json.loads(a.units.read_text("utf-8"))
        exp_units = exp["units"]
        if not a.metrics:
            a.metrics = ",".join(sorted({u["metric_id"] for u in exp_units}))
        if not a.session:
            a.session = sorted({u["session_id"] for u in exp_units})
    metrics = [m for m in (a.metrics or "").split(",") if m] or sorted(load_support()["metrics"])
    sessions = [s for s in sorted(base.sessions, key=lambda s: s.session_id) if not a.session or s.session_id in a.session]
    if not sessions:
        p.error("no session matches --session")
    gl = next((s for s in base.sources if s.layer.value == "ANNOTATION_GUIDELINE" and s.status.value == "ACTIVE"), None)
    guideline_id = gl.source_id if gl else "annotation_guideline (unregistered)"
    model = "mock" if a.provider == "mock" else a.model
    provider = MockProvider() if a.provider == "mock" else (None if a.dry_run else AnthropicProvider(fallbacks=not a.no_fallbacks))
    prior = {}
    for d in a.prior_run:
        rj = d / "run.json"
        if not rj.is_file():
            p.error(f"--prior-run {d}: no run.json (cannot account for its usage)")
        u = json.loads(rj.read_text("utf-8"))["usage"]
        prior[d.name] = {"requests": u["requests"], "cost_usd": u["cost_usd_estimate"]}
    prior_req = sum(v["requests"] for v in prior.values())
    prior_cost = round(sum(v["cost_usd"] for v in prior.values()), 6)
    guard = CostGuard(max_requests=a.max_requests, max_cost_usd=a.max_cost_usd, model=model,
                      prior_requests=prior_req, prior_cost_usd=prior_cost)
    preflight = None
    if a.provider == "anthropic" and not a.dry_run:
        preflight = provider.preflight(model)
        if not preflight["ok"]:
            print(f"error: model preflight failed: {preflight}", file=sys.stderr)
            return 1
    try:
        results, summary, previews = run_judge(
            sessions=sessions, specs={s.specification_id: s for s in base.specifications}, rules=base.rules, registry=registry,
            metrics=metrics, provider=provider or MockProvider(), model=model, guard=guard, run_id=a.run_id, now=now,
            annotations_dir=ann_dir, guideline_id=guideline_id, context_messages=a.context_messages, retries=a.retries,
            effort=a.effort if a.provider == "anthropic" else None, max_tokens=a.max_tokens, dry_run=a.dry_run,
            units=exp_units, store_prompts=a.store_prompts,
            context_dir=(Path(a.char_dir) / "context") if a.char_dir else None,
            decisions_path=(Path(a.char_dir) / "decisions" / "creator_decisions.md") if a.char_dir else None)
    except JudgeConfigError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if a.dry_run:
        price = load_pricing().get(a.model if a.provider == "anthropic" else "mock", {"input": 0, "output": 0})
        tokens_in = sum(rough_token_estimate("x" * pv["chars"]) for pv in previews)
        worst = (tokens_in * price["input"] + len(previews) * a.max_tokens * price["output"]) / 1_000_000
        out = {"run_id": a.run_id, "units": len(previews), "prechecked_undetermined": summary.prechecked,
               "budget": {"max_requests": a.max_requests, "max_cost_usd": a.max_cost_usd, "prior_runs": prior,
                          "remaining_requests": a.max_requests - prior_req, "remaining_cost_usd": round(a.max_cost_usd - prior_cost, 6)},
               "not_planned": len(summary.not_planned), "estimated_input_tokens": tokens_in,
               "worst_case_cost_usd": round(worst, 4), "model_for_estimate": a.model if a.provider == "anthropic" else "mock",
               "units_by_metric": {m: sum(1 for pv in previews if f"/{m}/" in pv["unit"]) for m in metrics},
               "note": "추정치: 입력 토큰은 글자 수 기반 근사, 출력은 max_tokens 전부를 쓴다고 가정한 상한."}
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    check = DataBundle(specifications=base.specifications, rules=base.rules, sessions=base.sessions, test_cases=base.test_cases,
                       evaluations=list(base.evaluations) + results, defects=base.defects, sources=base.sources,
                       deployed_prompts=base.deployed_prompts)
    errors = [i for i in validate_bundle(check, registry) if i.level is IssueLevel.ERROR and i.object_id.startswith(f"llm-{a.run_id}-")]
    if errors:
        print("error: generated results fail reference validation:\n" + "\n".join(map(str, errors)), file=sys.stderr)
        return 1
    root = a.out or ((a.char_dir or a.fixture) / "judge_runs")
    target = root / a.run_id
    if target.exists():
        print(f"error: {target} exists; runs are never overwritten", file=sys.stderr)
        return 3
    target.mkdir(parents=True)
    dump_jsonl(results, target / "results.jsonl")
    (target / "requests.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in summary.requests), encoding="utf-8")
    run_doc = summary.as_dict() | {"created_at": now.isoformat(), "guideline": guideline_id, "result_count": len(results),
                                   "metrics": metrics, "sessions": [s.session_id for s in sessions],
                                   "preflight": preflight,
                                   "limits": {"max_requests": a.max_requests, "max_cost_usd": a.max_cost_usd, "retries": a.retries,
                                              "scope": "EXPERIMENT_CUMULATIVE" if prior else "RUN",
                                              "prior_runs": prior,
                                              "cumulative_requests": guard.requests, "cumulative_cost_usd": round(guard.spent_usd, 6)},
                                   "settings": {"effort": a.effort if a.provider == "anthropic" else None, "max_tokens": a.max_tokens,
                                                "fallbacks": (not a.no_fallbacks) if a.provider == "anthropic" else None,
                                                "context_messages": a.context_messages, "units_file": str(a.units) if a.units else None},
                                   "note": "모든 결과는 PENDING이다. API 오류·응답 거부·예산 중단은 캐릭터 품질 결함이 아니다. "
                                           "같은 계열 LLM이 만든 기존 PENDING 결과와 일치해도 독립적 정확도 검증이 아니다."}
    (target / "run.json").write_text(json.dumps(run_doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if a.compare_engine_run:
        eng = load_jsonl(a.compare_engine_run / "results.jsonl", EvaluationResult)
        cmp = compare({f"D:{a.compare_engine_run.name}": eng, f"S:{a.run_id}": results, "PENDING:dataset": list(base.evaluations)})
        (target / "comparison.json").write_text(json.dumps(cmp, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: run_doc[k] for k in ("run_id", "provider", "model", "planned_units", "verdicts", "rejections", "api_errors", "usage")},
                     ensure_ascii=False, indent=2))
    print(target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
