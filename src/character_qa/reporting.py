"""Dataset loading, coverage counts and RP body-length statistics for human review.

Nothing here judges a response. It loads what is on disk, counts existing
(PENDING) results per metric and measures text length as the annotation guide
§6.5 prescribes. No score, weight or pass rate is computed.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from character_qa.io import load_deployed_prompts, load_json, load_json_list, load_jsonl, load_source_registry
from character_qa.registry import MetricRegistry, load_registry
from character_qa.schemas.conversation import ConversationMessage, ConversationSession
from character_qa.schemas.defect import DefectRecord, summarize_defects
from character_qa.schemas.enums import MessageRole, MessageType, Verdict
from character_qa.schemas.evaluation import EvaluationResult
from character_qa.schemas.specification import CharacterSpecification, RuleSpecification
from character_qa.validation import DataBundle

VERDICT_ORDER = ("PASS", "PARTIAL", "FAIL", "UNDETERMINED", "NOT_APPLICABLE", "NOT_OBSERVED", "NOT_RUN")


def load_character_dataset(char_dir: Path | str, sources_path: Path | str | None = None) -> DataBundle:
    """Load every creator-provided object of one character directory into one bundle.

    Layout: ``specification/`` (and its version sub-directories) with
    ``specification.json`` + ``rules.json``; ``sessions/*/normalized/session.json``;
    ``evaluations/*.jsonl``; ``defects/*.json``; ``prompts/*.json``.
    """
    d = Path(char_dir)
    specs: list[CharacterSpecification] = []
    rules: list[RuleSpecification] = []
    for spec_file in sorted(d.glob("specification/**/specification.json")):
        specs.append(load_json(spec_file, CharacterSpecification))
        rules_file = spec_file.with_name("rules.json")
        if rules_file.exists():
            rules.extend(load_json_list(rules_file, RuleSpecification))
    sessions = [load_json(p, ConversationSession) for p in sorted(d.glob("sessions/*/normalized/session.json"))]
    evals = [e for p in sorted(d.glob("evaluations/*.jsonl")) for e in load_jsonl(p, EvaluationResult)]
    defects = [x for p in sorted(d.glob("defects/*.json")) for x in load_json_list(p, DefectRecord)]
    prompts = load_deployed_prompts(d / "prompts") if (d / "prompts").is_dir() else []
    sources = load_source_registry(sources_path).sources if sources_path else []
    return DataBundle(specifications=specs, rules=rules, sessions=sessions, evaluations=evals, defects=defects,
                      deployed_prompts=prompts, sources=sources)


def load_reviews(char_dir: Path | str) -> list[dict]:
    """Re-review manifests (``reviews/RR-*.json``) in id order.

    A re-review never edits earlier records: it adds new results/defects and lists
    which old ids they supersede. This function only reads those lists.
    """
    return [json.loads(p.read_text("utf-8")) for p in sorted(Path(char_dir).glob("reviews/RR-*.json"))]


def superseded_ids(reviews: list[dict]) -> tuple[set[str], set[str]]:
    """(superseded evaluation ids, superseded or withdrawn defect ids) over all reviews."""
    results = {x["old"] for r in reviews for x in r.get("result_supersessions", [])}
    defects = {x["old"] for r in reviews for x in r.get("defect_supersessions", [])}
    defects |= {x["id"] for r in reviews for x in r.get("defect_withdrawals", [])}
    return results, defects


def current_view(bundle: DataBundle, reviews: list[dict]) -> DataBundle:
    """The bundle without superseded results and defects (history stays on disk)."""
    old_e, old_d = superseded_ids(reviews)
    return DataBundle(
        specifications=bundle.specifications, rules=bundle.rules, sessions=bundle.sessions,
        evaluations=[e for e in bundle.evaluations if e.evaluation_id not in old_e],
        defects=[d for d in bundle.defects if d.defect_id not in old_d],
        test_cases=bundle.test_cases, expected_outcomes=bundle.expected_outcomes,
        sources=bundle.sources, deployed_prompts=bundle.deployed_prompts,
    )


@dataclass(frozen=True)
class BodyLength:
    message_id: str
    with_spaces: int
    without_spaces: int
    boundary_known: bool  # False when a status window may be inside the text but was not marked


def body_length(message: ConversationMessage, status_window_expected: bool = False) -> BodyLength:
    """Length of the RP body: the message minus ``metadata['status_window_text']`` (guide §6.5)."""
    text = message.content
    marked = message.metadata.get("status_window_text")
    if isinstance(marked, str) and marked:
        if marked not in text:
            raise ValueError(f"{message.message_id}: status_window_text is not a verbatim part of the message")
        text = text.replace(marked, "", 1)
    return BodyLength(message.message_id, len(text), len("".join(text.split())),
                      boundary_known=bool(marked) or not status_window_expected)


def model_rp_messages(session: ConversationSession) -> list[ConversationMessage]:
    """Model-generated normal RP responses (creator openings and unattributed lines excluded)."""
    return [m for m in session.messages
            if m.role is MessageRole.ASSISTANT and m.message_type is MessageType.RP
            and m.metadata.get("authorship", "MODEL_GENERATED") == "MODEL_GENERATED"]


def verdict_counts(results: list[EvaluationResult]) -> Counter[str]:
    return Counter(str(r.verdict) if r.verdict is not None else "SCORE" for r in results)


def coverage(bundle: DataBundle, registry: MetricRegistry) -> dict[str, Counter[str]]:
    """``{metric_id: Counter(verdict -> n)}`` for all 63 metrics (empty Counter = never evaluated)."""
    cov: dict[str, Counter[str]] = {m.id: Counter() for d in registry.domains for m in d.metrics}
    for e in bundle.evaluations:
        cov[e.metric_id][str(e.verdict) if e.verdict is not None else "SCORE"] += 1
    return cov


def coverage_class(c: Counter[str]) -> str:
    if any(c[v] for v in ("PASS", "PARTIAL", "FAIL", "SCORE")):
        return "ASSESSED"
    if c["UNDETERMINED"]:
        return "UNDETERMINED_ONLY"
    if c:
        return "NOT_RUN_ONLY" if set(c) <= {"NOT_RUN"} else "NO_OPPORTUNITY"
    return "NONE"


def _fmt_counts(c: Counter[str]) -> str:
    return " / ".join(f"{v} {c[v]}" for v in (*VERDICT_ORDER, "SCORE") if c[v]) or "—"


def render_report(bundle: DataBundle, registry: MetricRegistry, reviews: list[dict] | None = None) -> str:
    """Markdown report on the *current* view: per-session counts, body lengths, defects, coverage."""
    reviews = reviews or []
    history = bundle
    bundle = current_view(bundle, reviews)
    out = ["# 데이터셋 보고 (자동 생성, 판정 아님)", "",
           "`character-qa-report`로 만든 문서다. 결과는 모두 잠정(PENDING)이며 Gold Label이 아니다. 종합 점수는 계산하지 않는다.", ""]
    if reviews:
        old_e, old_d = superseded_ids(reviews)
        out += [f"재검토 {len(reviews)}건({', '.join(r['review_id'] for r in reviews)})을 반영한 **현재 기준** 수치다. "
                f"대체된 기존 결과 {len(old_e)}건·결함 {len(old_d)}건은 파일에 그대로 남아 있으며 아래 집계에서 뺐다 "
                f"(전체 이력: 결과 {len(history.evaluations)}건, 결함 {len(history.defects)}건).", ""]
    evals_by_session: dict[str | None, list[EvaluationResult]] = {}
    for e in bundle.evaluations:
        evals_by_session.setdefault(e.session_id, []).append(e)
    out += ["## 1. 세션", "", "| 세션 | 명세 | 적용 프롬프트 | 메시지 | 결과 | 판정 분포 |", "|---|---|---|---|---|---|"]
    for s in bundle.sessions:
        res = evals_by_session.get(s.session_id, [])
        out.append(f"| {s.session_id} | {s.specification_id} | {s.deployed_prompt_id or 'null (미확인)'} | {len(s.messages)} | "
                   f"{len(res)} | {_fmt_counts(verdict_counts(res))} |")
    out += ["", "## 2. RP 본문 길이 (모델 생성 정상 RP 응답, Python len())", "",
            "상태창·OOC·유저 입력 제외. 상태창은 `metadata.status_window_text`로 표시된 부분만 뺀다.", "",
            "| 세션 | 응답 수 | 공백 포함 min / 중앙값 / max | 공백 제외 min / 중앙값 / max | 경계 |", "|---|---|---|---|---|"]
    for s in bundle.sessions:
        lens = [body_length(m) for m in model_rp_messages(s)]
        if not lens:
            continue
        w = [x.with_spaces for x in lens]
        wo = [x.without_spaces for x in lens]
        out.append(f"| {s.session_id} | {len(lens)} | {min(w)} / {statistics.median(w):g} / {max(w)} | "
                   f"{min(wo)} / {statistics.median(wo):g} / {max(wo)} | {'확인' if all(x.boundary_known for x in lens) else '불명 포함'} |")
    out += ["", "| 메시지 | 공백 포함 | 공백 제외 |", "|---|---|---|"]
    for s in bundle.sessions:
        for x in (body_length(m) for m in model_rp_messages(s)):
            out.append(f"| {x.message_id} | {x.with_spaces} | {x.without_spaces} |")
    counts = summarize_defects(bundle.defects)
    out += ["", "## 3. 결함", "", f"고유 결함 {counts.unique_defects}건, 발생 {counts.total_occurrences}건.", "",
            "| 결함 | 주 지표 | 부 지표 | 심각도 | 발생 | 연결 결과 |", "|---|---|---|---|---|---|"]
    for d in bundle.defects:
        out.append(f"| {d.defect_id} | {d.primary_metric_id} | {', '.join(d.secondary_metric_ids) or '—'} | {d.severity} | "
                   f"{d.recurrence_count} | {', '.join(d.evaluation_ids)} |")
    cov = coverage(bundle, registry)
    out += ["", "## 4. 지표 커버리지", "",
            "ASSESSED = PASS/PARTIAL/FAIL(또는 경험 점수)이 1건 이상, UNDETERMINED_ONLY = 판정 보류만, NOT_RUN_ONLY = 미실행만, NONE = 결과 없음.", "",
            "| 도메인 | ASSESSED | UNDETERMINED_ONLY | NOT_RUN_ONLY | NONE |", "|---|---|---|---|---|"]
    for dom in registry.domains:
        classes = Counter(coverage_class(cov[m.id]) for m in dom.metrics)
        out.append(f"| {dom.id} {dom.label_ko} ({len(dom.metrics)}) | {classes['ASSESSED']} | {classes['UNDETERMINED_ONLY']} | "
                   f"{classes['NOT_RUN_ONLY']} | {classes['NONE']} |")
    total = Counter(coverage_class(c) for c in cov.values())
    out += [f"| **합계 (63)** | {total['ASSESSED']} | {total['UNDETERMINED_ONLY']} | {total['NOT_RUN_ONLY']} | {total['NONE']} |", "",
            "| 지표 | 분류 | 판정 분포 |", "|---|---|---|"]
    for dom in registry.domains:
        for m in dom.metrics:
            out.append(f"| {m.id} {m.label_ko} | {coverage_class(cov[m.id])} | {_fmt_counts(cov[m.id])} |")
    if reviews:
        out += ["", "## 5. 재검토 대체 기록 (원본 기준표)", "",
                "검토 문서의 대체 표와 다르면 이 표가 맞다(`reviews/RR-*.json`에서 생성).", "",
                "| 재검토 | 기존 | 새 기록 | 종류 | 판정 변화 |", "|---|---|---|---|---|"]
        for r in reviews:
            for x in r.get("result_supersessions", []):
                out.append(f"| {r['review_id']} | {x['old']} | {x['new']} | {x['kind']} | {x['old_verdict']} → {x['new_verdict']} |")
            for x in r.get("defect_supersessions", []):
                out.append(f"| {r['review_id']} | {x['old']} | {x['new']} | DEFECT | {x['reason']} |")
            for x in r.get("defect_withdrawals", []):
                out.append(f"| {r['review_id']} | {x['id']} | — | WITHDRAWN | {x['reason']} |")
            for d in r.get("new_defects_without_predecessor", []):
                out.append(f"| {r['review_id']} | — | {d} | NEW DEFECT | — |")
    out += render_review_queue(bundle)
    return "\n".join(out) + "\n"


def render_review_queue(bundle: DataBundle) -> list[str]:
    """Section 6: what a human reviewer must confirm (current view, PENDING only)."""
    owner = {eid: d.defect_id for d in bundle.defects for eid in d.evaluation_ids}
    pending = [e for e in bundle.evaluations if str(e.review_status) == "PENDING"]
    confirmed = [e for e in bundle.evaluations if str(e.review_status) == "CONFIRMED"]

    def short(text: str | None, n: int = 90) -> str:
        t = " ".join((text or "").split()).replace("|", "/")
        return t if len(t) <= n else t[: n - 1] + "…"

    def rng(e: EvaluationResult) -> str:
        return f"m{e.target_range.sequence_start:02d}–m{e.target_range.sequence_end:02d}" if e.target_range else "SESSION"

    out = ["", "## 6. 인간 검토 대기열 (현재 기준)", "",
           f"CONFIRMED {len(confirmed)}건 / PENDING {len(pending)}건. Gold Label은 CONFIRMED만 해당한다.", "",
           "### 6.1 위반 판정 확인 (FAIL / PARTIAL)", "",
           "| 결과 | 세션 | 지표 | 범위 | 판정 | 심각도 | 결함 | 사유 (요약) |", "|---|---|---|---|---|---|---|---|"]
    order = {"FAIL": 0, "PARTIAL": 1}
    for e in sorted((e for e in pending if str(e.verdict) in order), key=lambda e: (e.session_id or "", e.evaluation_id)):
        out.append(f"| {e.evaluation_id} | {e.session_id} | {e.metric_id} | {rng(e)} | {e.verdict} | {e.severity or '—'} | "
                   f"{owner.get(e.evaluation_id, '—')} | {short(e.reasoning)} |")
    out += ["", "### 6.2 판정 보류 해소 필요 (UNDETERMINED)", "",
            "| 결과 | 세션 | 지표 | 범위 | 필요한 정보 (사유 요약) |", "|---|---|---|---|---|"]
    for e in sorted((e for e in pending if str(e.verdict) == "UNDETERMINED"), key=lambda e: (e.session_id or "", e.evaluation_id)):
        out.append(f"| {e.evaluation_id} | {e.session_id} | {e.metric_id} | {rng(e)} | {short(e.reasoning)} |")
    rest = Counter(str(e.verdict) for e in pending if str(e.verdict) not in ("FAIL", "PARTIAL", "UNDETERMINED"))
    out += ["", "### 6.3 그 밖의 PENDING", "",
            " / ".join(f"{k} {v}" for k, v in sorted(rest.items())) + ". PASS·NOT_APPLICABLE은 표본 확인, NOT_RUN(EXP)은 창작자 점수 입력 대상이다."]
    return out


def main(argv: list[str] | None = None) -> int:
    """CLI: ``character-qa-report --char-dir data/creator_provided/hoplon_doha --out docs/pilot/dataset_report.md``"""
    p = argparse.ArgumentParser(description="Coverage and length report of a creator-provided dataset (no judging).")
    p.add_argument("--char-dir", type=Path, required=True)
    p.add_argument("--sources", type=Path, default=Path("data/sources/source_registry.json"))
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    bundle = load_character_dataset(a.char_dir, a.sources)
    a.out.write_text(render_report(bundle, load_registry(), load_reviews(a.char_dir)), encoding="utf-8")
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
