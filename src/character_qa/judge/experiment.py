"""Human-vs-LLM pilot experiments (Phase 5.1).

``character-qa-experiment freeze-labels EXP_DIR``
    Validates ``human_labels.json`` against the experiment units and the session text
    and writes ``human_labels.snapshot.json`` (labels + hashes of experiment, form and
    session). Refuses to overwrite; a correction is a new file.

``character-qa-experiment compare EXP_DIR --judge-run DIR``
    Compares the frozen human labels with a judge run and writes
    ``comparison.json`` / ``comparison.md`` into the run directory.

``character-qa-experiment select-units --char-dir DIR --session ID ... --metrics A,B --turns-per-session N --seed S --experiment-id EXP --out FILE``
    Pre-registered unit selection (``selection.py``, rule ``unit-selection-1``): structure only,
    seeded, never overwrites.

The human labels are the reference *for this pilot only*; they are not Gold until
recorded as CONFIRMED results through a re-review (docs/collection/dataset_freeze.md).
No rate is reported as generalisable when the sample is small.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from character_qa.io import load_json, load_jsonl
from character_qa.schemas.conversation import ConversationSession
from character_qa.schemas.evaluation import EvaluationResult

HUMAN_VERDICTS = {"PASS", "PARTIAL", "FAIL", "UNDETERMINED", "NOT_APPLICABLE", "NOT_OBSERVED"}  # NOT_OBSERVED: guideline 0.12 §4.3
VIOLATION = {"FAIL", "PARTIAL"}
SMALL_SAMPLE = 30


class ExperimentError(ValueError):
    pass


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def _session(char_dir: Path, sid: str) -> tuple[ConversationSession, Path]:
    p = char_dir / "sessions" / sid / "normalized" / "session.json"
    return load_json(p, ConversationSession), p


def freeze_labels(exp_dir: Path, char_dir: Path, now: datetime | None = None) -> Path:
    exp = json.loads((exp_dir / "experiment.json").read_text("utf-8"))
    labels_path = exp_dir / "human_labels.json"
    out = exp_dir / "human_labels.snapshot.json"
    if out.exists():
        raise ExperimentError(f"{out} exists; frozen labels are never overwritten")
    doc = json.loads(labels_path.read_text("utf-8"))
    units = {u["unit_id"]: u for u in exp["units"]}
    got = {lb["unit_id"] for lb in doc["labels"]}
    if got != set(units):
        raise ExperimentError(f"labels must cover exactly the units: missing {sorted(set(units) - got)}, extra {sorted(got - set(units))}")
    sessions: dict[str, tuple[ConversationSession, Path]] = {}
    for lb in doc["labels"]:
        u = units[lb["unit_id"]]
        if lb["verdict"] not in HUMAN_VERDICTS:
            raise ExperimentError(f"{lb['unit_id']}: verdict must be one of {sorted(HUMAN_VERDICTS)}")
        if lb["verdict"] in VIOLATION and not lb.get("severity"):
            raise ExperimentError(f"{lb['unit_id']}: FAIL/PARTIAL needs a severity")
        s, _ = sessions.setdefault(u["session_id"], _session(char_dir, u["session_id"]))
        by_id = {m.message_id: m for m in s.messages}
        for ev in lb.get("evidence", []):
            if not ev.get("message_id") and not ev.get("quote"):
                continue
            m = by_id.get(ev["message_id"])
            if m is None:
                raise ExperimentError(f"{lb['unit_id']}: unknown message {ev['message_id']!r}")
            if ev.get("quote") and _norm(ev["quote"]) not in _norm(m.content):
                raise ExperimentError(f"{lb['unit_id']}: quote is not verbatim in {ev['message_id']}")
    snap = {"experiment_id": exp["experiment_id"], "frozen_at": (now or datetime.now(timezone.utc)).replace(microsecond=0).isoformat(),
            "labeler": doc.get("labeler"), "labeled_at": doc.get("labeled_at"),
            "hashes": {"experiment.json": _sha(exp_dir / "experiment.json"), "human_eval_form.md": _sha(exp_dir / "human_eval_form.md"),
                       "human_labels.json": _sha(labels_path),
                       **{f"session:{sid}": _sha(p) for sid, (_, p) in sessions.items()}},
            "status": "PILOT_REFERENCE (Gold 아님: CONFIRMED 기록 전)", "labels": doc["labels"]}
    out.write_text(json.dumps(snap, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out


def _rate(a: int, b: int) -> float | None:
    return round(a / b, 4) if b else None


def compare(exp_dir: Path, run_dir: Path) -> dict[str, Any]:
    exp = json.loads((exp_dir / "experiment.json").read_text("utf-8"))
    snap = json.loads((exp_dir / "human_labels.snapshot.json").read_text("utf-8"))
    if snap["hashes"]["experiment.json"] != _sha(exp_dir / "experiment.json"):
        raise ExperimentError("experiment.json changed after the labels were frozen")
    human = {lb["unit_id"]: lb for lb in snap["labels"]}
    results = load_jsonl(run_dir / "results.jsonl", EvaluationResult)
    requests = [json.loads(x) for x in (run_dir / "requests.jsonl").read_text("utf-8").splitlines() if x.strip()]
    run = json.loads((run_dir / "run.json").read_text("utf-8"))
    by_key = {(r.session_id, r.metric_id, r.target_range.sequence_start, r.target_range.sequence_end): r for r in results if r.target_range}
    rows, c = [], Counter()
    for u in exp["units"]:
        h = human[u["unit_id"]]["verdict"]
        r = by_key.get((u["session_id"], u["metric_id"], u["sequence_start"], u["sequence_end"]))
        llm = r.verdict.value if r else "NO_RESULT"
        c["units"] += 1
        c["agree"] += h == llm
        if llm == "NO_RESULT":
            c["no_result"] += 1
        if llm == "UNDETERMINED":
            c["llm_undetermined"] += 1
        if h == "UNDETERMINED":
            c["human_undetermined"] += 1
        if h == "PASS" and llm in VIOLATION:
            c["false_positive"] += 1
        if h in VIOLATION and llm == "PASS":
            c["false_negative"] += 1
        if h in VIOLATION and llm in VIOLATION:
            c["violation_both"] += 1
        if h in VIOLATION:
            c["human_violation"] += 1
        if h == "PASS":
            c["human_pass"] += 1
        rows.append({"unit_id": u["unit_id"], "metric_id": u["metric_id"], "range": [u["sequence_start"], u["sequence_end"]],
                     "human": h, "human_confidence": human[u["unit_id"]].get("confidence"),
                     "human_prior_exposure": human[u["unit_id"]].get("prior_exposure"), "llm": llm,
                     "llm_evaluation_id": r.evaluation_id if r else None, "match": h == llm,
                     "cause_observed": "", "cause_hypothesis": "", "cause_category": ""})
    char_dir = exp_dir.parent.parent
    texts: dict[str, str] = {}
    for sid in {u["session_id"] for u in exp["units"]}:
        s, _ = _session(char_dir, sid)
        texts.update({m.message_id: m.content for m in s.messages})
    quotes_total = quotes_valid = 0
    for rq in requests:  # every quote the model returned, accepted or not, checked against the original text
        try:
            data = json.loads(rq.get("raw_text") or "")
        except json.JSONDecodeError:
            continue
        for ev in data.get("evidence", []) if isinstance(data, dict) else []:
            quotes_total += 1
            t = texts.get(ev.get("message_id", "")) if isinstance(ev, dict) else None
            q = ev.get("quote") if isinstance(ev, dict) else None
            quotes_valid += bool(t and isinstance(q, str) and q.strip() and _norm(q) in _norm(t))
    n_req = len(requests)
    api_fail = sum(1 for rq in requests if rq["status"].startswith("API_ERROR"))
    rejected = sum(1 for rq in requests if rq["status"].startswith("REJECTED"))
    accepted = sum(1 for rq in requests if rq["status"] == "ACCEPTED")
    costs = [rq["cost_usd"] for rq in requests if rq["cost_usd"] == rq["cost_usd"]]
    lat = [rq["latency_ms"] for rq in requests]
    out = {
        "experiment_id": exp["experiment_id"], "judge_run": run["run_id"], "model": run["model"], "settings": run.get("settings"),
        "units": c["units"], "agreement": c["agree"], "agreement_rate": _rate(c["agree"], c["units"]),
        "false_positive_on_human_pass": c["false_positive"], "human_pass": c["human_pass"],
        "false_negative_on_human_violation": c["false_negative"], "human_violation": c["human_violation"],
        "violation_detected_by_both": c["violation_both"],
        "llm_undetermined_rate": _rate(c["llm_undetermined"], c["units"]), "human_undetermined": c["human_undetermined"],
        "units_without_llm_result": c["no_result"],
        "evidence_quote_valid_rate": _rate(quotes_valid, quotes_total), "evidence_quotes": quotes_total,
        "requests": n_req, "api_failure_rate": _rate(api_fail, n_req), "validation_rejection_rate": _rate(rejected, n_req),
        "accepted_requests": accepted,
        "cost_usd_total": round(sum(costs), 6), "cost_usd_per_request": round(sum(costs) / len(costs), 6) if costs else None,
        "cost_usd_per_accepted_evaluation": round(sum(costs) / accepted, 6) if accepted else None,
        "latency_ms_mean": round(sum(lat) / len(lat)) if lat else None,
        "rows": rows,
        "caution": (f"표본 {c['units']}건(< {SMALL_SAMPLE}). 비율은 이 파일럿의 관측값이며 지표별 일반화를 주장하지 않는다."
                    if c["units"] < SMALL_SAMPLE else ""),
        "reference_status": snap["status"],
    }
    return out


def render_md(cmp: dict[str, Any]) -> str:
    L = [f"# {cmp['experiment_id']} 인간·LLM 비교 ({cmp['judge_run']}, {cmp['model']})", "", f"> {cmp['caution']}" if cmp["caution"] else "", "",
         "| 항목 | 값 |", "|---|---|"]
    for k in ("units", "agreement", "agreement_rate", "false_positive_on_human_pass", "human_pass", "false_negative_on_human_violation",
              "human_violation", "llm_undetermined_rate", "evidence_quote_valid_rate", "requests", "api_failure_rate",
              "validation_rejection_rate", "cost_usd_total", "cost_usd_per_accepted_evaluation", "latency_ms_mean"):
        L.append(f"| {k} | {cmp[k]} |")
    L += ["", "| 단위 | 지표 | 범위 | 인간 | LLM | 일치 | 확신도 | 사전 노출 |", "|---|---|---|---|---|---|---|---|"]
    for r in cmp["rows"]:
        L.append(f"| {r['unit_id']} | {r['metric_id']} | m{r['range'][0]:02d}–m{r['range'][1]:02d} | {r['human']} | {r['llm']} | "
                 f"{'O' if r['match'] else 'X'} | {r['human_confidence']} | {r['human_prior_exposure']} |")
    return "\n".join(L) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="character-qa-experiment")
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("freeze-labels")
    f.add_argument("exp_dir", type=Path)
    f.add_argument("--char-dir", type=Path, required=True)
    c = sub.add_parser("compare")
    c.add_argument("exp_dir", type=Path)
    c.add_argument("--judge-run", type=Path, required=True)
    s = sub.add_parser("select-units")
    s.add_argument("--char-dir", type=Path, required=True)
    s.add_argument("--session", action="append", required=True)
    s.add_argument("--metrics", required=True)
    s.add_argument("--turns-per-session", type=int, required=True)
    s.add_argument("--seed", required=True)
    s.add_argument("--experiment-id", required=True)
    s.add_argument("--out", type=Path, required=True)
    a = p.parse_args(argv)
    try:
        if a.cmd == "select-units":
            from character_qa.judge.selection import SelectionError, main_select
            try:
                doc = main_select(a.char_dir, a.session, [m for m in a.metrics.split(",") if m], a.turns_per_session, a.seed,
                                  a.experiment_id, a.out)
            except SelectionError as e:
                raise ExperimentError(str(e)) from e
            print(json.dumps(doc["selection"], ensure_ascii=False, indent=2))
            print(f"{len(doc['units'])} units -> {a.out}")
            return 0
        if a.cmd == "freeze-labels":
            print(freeze_labels(a.exp_dir, a.char_dir))
        else:
            cmp = compare(a.exp_dir, a.judge_run)
            for name, text in (("comparison.json", json.dumps(cmp, ensure_ascii=False, indent=2) + "\n"), ("comparison.md", render_md(cmp))):
                t = a.judge_run / name
                if t.exists():
                    raise ExperimentError(f"{t} exists; not overwritten")
                t.write_text(text, encoding="utf-8")
            print(json.dumps({k: v for k, v in cmp.items() if k != "rows"}, ensure_ascii=False, indent=2))
    except ExperimentError as e:
        print(f"error: {e}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
