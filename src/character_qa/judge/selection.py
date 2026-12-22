"""Pre-registered evaluation-unit selection (Phase 5.3).

The rule uses message *structure* only (roles, authorship, unit planning). It never
reads message text, verdicts, labels or judge output, so the units cannot be picked
after seeing results.

Rule ``unit-selection-1``:
1. Candidates per session: the TURN ranges of the judge's unit planner (a
   model-generated RP response and the input before it). SCENE metrics (AGN-04) are
   judged on the same one-turn range, as in EXP-01; other scopes are refused.
2. Each session gets ``turns_per_session`` turns, drawn without replacement with
   ``random.Random(f"{seed}:{session_id}")`` from its candidates in sequence order.
3. A session with fewer candidates gives all of them. The shortfall is filled one
   turn at a time from the other sessions' remaining candidates, visiting sessions in
   session-id order and drawing with ``random.Random(f"{seed}:topup")``.
4. Every selected turn becomes one unit per metric (same range). Whether a metric has
   a real opportunity in that turn is decided by the evaluators (NOT_OBSERVED), not by
   the selector.
5. Units are numbered in (session id, sequence, metric) order.

The output records the seed, the rule id, per-session candidate counts, the session
file hashes and each session's ``test_conditions.elicitation`` (NATURAL / INDUCED /
UNKNOWN), so natural and induced data can be reported apart.
"""

from __future__ import annotations

import hashlib
import json
import random
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from character_qa.judge.runner import _model_out, _turn_start
from character_qa.registry import MetricRegistry
from character_qa.schemas.conversation import ConversationSession
from character_qa.schemas.enums import EvaluationScope, MessageType

RULE_ID = "unit-selection-1"


class SelectionError(ValueError):
    pass


def candidate_turns(session: ConversationSession, metrics: list[str], registry: MetricRegistry) -> list[tuple[int, int]]:
    for mid in metrics:
        if registry.get(mid).scope not in (EvaluationScope.TURN, EvaluationScope.SCENE):
            raise SelectionError(f"{mid}: unit-selection-1 covers TURN metrics and SCENE metrics on one-turn ranges only")
    return [(_turn_start(session, i), i) for i, m in enumerate(session.messages)
            if _model_out(m) and m.message_type is MessageType.RP]


def select_units(sessions: list[ConversationSession], metrics: list[str], registry: MetricRegistry, *,
                 turns_per_session: int, seed: str, session_hashes: dict[str, str] | None = None,
                 experiment_id: str, now: datetime | None = None) -> dict[str, Any]:
    if not sessions:
        raise SelectionError("no sessions")
    if turns_per_session < 1:
        raise SelectionError("turns_per_session must be >= 1")
    sessions = sorted(sessions, key=lambda s: s.session_id)
    cands = {s.session_id: candidate_turns(s, metrics, registry) for s in sessions}
    chosen: dict[str, list[tuple[int, int]]] = {}
    for sid, c in cands.items():
        k = min(turns_per_session, len(c))
        chosen[sid] = sorted(random.Random(f"{seed}:{sid}").sample(c, k))
    shortfall = turns_per_session * len(sessions) - sum(len(v) for v in chosen.values())
    rng = random.Random(f"{seed}:topup")
    topup: list[str] = []
    while shortfall > 0:
        progressed = False
        for sid in cands:
            rest = [t for t in cands[sid] if t not in chosen[sid]]
            if shortfall > 0 and rest:
                pick = rng.choice(rest)
                chosen[sid] = sorted(chosen[sid] + [pick])
                topup.append(f"{sid}:{pick[0]}-{pick[1]}")
                shortfall -= 1
                progressed = True
        if not progressed:
            break
    units = []
    for s in sessions:
        for lo, hi in chosen[s.session_id]:
            for mid in sorted(metrics):
                units.append({"unit_id": f"U{len(units) + 1:02d}", "session_id": s.session_id, "metric_id": mid,
                              "sequence_start": lo, "sequence_end": hi})
    return {
        "experiment_id": experiment_id,
        "selection": {
            "rule": RULE_ID, "seed": seed, "metrics": sorted(metrics), "turns_per_session": turns_per_session,
            "created_at": (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat(),
            "candidates": {sid: len(c) for sid, c in cands.items()},
            "selected_turns": {sid: [f"{lo}-{hi}" for lo, hi in v] for sid, v in chosen.items()},
            "topup": topup, "unfilled": max(shortfall, 0),
            "elicitation": {s.session_id: s.test_conditions.get("elicitation", "UNKNOWN") for s in sessions},
            "session_sha256": session_hashes or {},
            "note": "구조(역할·작성 주체·단위 계획)만으로 뽑았다. 메시지 내용, 판정, 레이블, Judge 출력은 보지 않았다.",
        },
        "units": units,
    }


def main_select(char_dir: Path, session_ids: list[str], metrics: list[str], turns_per_session: int, seed: str,
                experiment_id: str, out: Path) -> dict[str, Any]:
    from character_qa.registry import load_registry
    from character_qa.schemas.conversation import ConversationSession as CS
    if out.exists():
        raise SelectionError(f"{out} exists; a selection is never overwritten")
    sessions, hashes = [], {}
    for sid in session_ids:
        p = Path(char_dir) / "sessions" / sid / "normalized" / "session.json"
        if not p.is_file():
            raise SelectionError(f"{p} not found (register the log first)")
        sessions.append(CS.model_validate_json(p.read_text("utf-8")))
        hashes[sid] = hashlib.sha256(p.read_bytes()).hexdigest()
    doc = select_units(sessions, metrics, load_registry(), turns_per_session=turns_per_session, seed=seed,
                       session_hashes=hashes, experiment_id=experiment_id)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return doc
