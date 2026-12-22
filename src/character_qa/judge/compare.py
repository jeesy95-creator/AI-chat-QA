"""Side-by-side view of deterministic (D) and semantic (S) results. Nothing is overwritten.

Rows are keyed by (session, metric, target range). A row needs human review when
the sources disagree on an assessed verdict (PASS / PARTIAL / FAIL), or when any
source reports a violation. D and S violations are listed separately per message so
a reviewer sees which kind of finding each one is.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from character_qa.schemas.enums import Verdict
from character_qa.schemas.evaluation import EvaluationResult

ASSESSED = {Verdict.PASS, Verdict.PARTIAL, Verdict.FAIL}


def _key(e: EvaluationResult) -> tuple:
    r = e.target_range
    return (e.session_id, e.metric_id, r.sequence_start if r else None, r.sequence_end if r else None)


def compare(sources: dict[str, list[EvaluationResult]]) -> dict[str, Any]:
    """``sources`` = {"D:engine-run": [...], "S:judge-run": [...], "PENDING:dataset": [...]}."""
    rows: dict[tuple, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for label, results in sources.items():
        for e in results:
            if e.verdict is Verdict.NOT_APPLICABLE:
                continue
            rows[_key(e)][label].append({"evaluation_id": e.evaluation_id, "verdict": e.verdict.value,
                                         "method": e.evaluation_method.value, "severity": e.severity.value if e.severity else None})
    out = []
    for key, by in sorted(rows.items(), key=lambda kv: tuple("" if x is None else str(x) for x in kv[0])):
        assessed = {v["verdict"] for lst in by.values() for v in lst if Verdict(v["verdict"]) in ASSESSED}
        violation = any(v["verdict"] in ("FAIL", "PARTIAL") for lst in by.values() for v in lst)
        conflict = len(assessed) > 1
        out.append({"session_id": key[0], "metric_id": key[1], "target_range": None if key[2] is None else [key[2], key[3]],
                    "sources": {k: v for k, v in by.items()}, "conflict": conflict,
                    "human_review": conflict or violation,
                    "reason": "CONFLICT" if conflict else ("VIOLATION_REPORTED" if violation else "")})
    per_message: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for label, results in sources.items():
        kind = label.split(":", 1)[0]
        for e in results:
            if e.verdict in (Verdict.FAIL, Verdict.PARTIAL):
                for ev in e.evidence:
                    for mid in ev.message_ids:
                        per_message[mid][kind].append(f"{e.metric_id}:{e.evaluation_id}")
    return {"rows": out, "conflicts": sum(r["conflict"] for r in out), "human_review": sum(r["human_review"] for r in out),
            "violations_by_message": {k: dict(v) for k, v in sorted(per_message.items())},
            "note": "어느 쪽도 다른 쪽을 덮어쓰지 않는다. 모든 결과는 PENDING이며, 충돌·위반 행은 인간 검토 대상이다."}
