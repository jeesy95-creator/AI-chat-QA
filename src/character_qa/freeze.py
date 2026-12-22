"""Dataset freeze: a hash-pinned snapshot that separates human-confirmed from PENDING data.

Procedure: docs/collection/dataset_freeze.md. This module only *reads* the dataset
and writes one new manifest file. It never edits sessions, results or defects; the
data split of a session lives in the freeze manifest, not in the session snapshot.

Rules enforced here:
* the current view (re-reviews applied) must pass reference validation;
* every session belongs to exactly one chat group, and a split is assigned per
  group (excerpts of one chat can never land in different splits);
* an UNCONFIRMED group cannot go to VALIDATION / TEST unless explicitly allowed;
* Gold = current results with ``review_status=CONFIRMED`` by a HUMAN evaluator.
  Everything else is PENDING and is listed separately.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from character_qa.registry import load_registry
from character_qa.reporting import current_view, load_character_dataset, load_reviews
from character_qa.schemas.common import DATA_SCHEMA_VERSION
from character_qa.schemas.enums import DatasetSplit, EvaluatorKind, ReviewStatus
from character_qa.validation import IssueLevel, validate_bundle

GUARDED_SPLITS = {DatasetSplit.VALIDATION.value, DatasetSplit.TEST.value}


class FreezeError(ValueError):
    """The dataset cannot be frozen as requested."""


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_chat_groups(path: Path | str) -> dict:
    data = json.loads(Path(path).read_text("utf-8"))
    ids = [g["group_id"] for g in data["groups"]]
    if len(set(ids)) != len(ids):
        raise FreezeError("duplicate group_id in chat groups")
    for g in data["groups"]:
        if g.get("relation_status") not in ("CONFIRMED", "UNCONFIRMED"):
            raise FreezeError(f"{g['group_id']}: relation_status must be CONFIRMED or UNCONFIRMED")
    return data


def check_groups(groups: dict, session_ids: set[str]) -> dict[str, str]:
    """Return {session_id: group_id}; every session exactly once, no unknown session."""
    owner: dict[str, str] = {}
    for g in groups["groups"]:
        if g.get("merged_into"):
            continue
        for sid in g["sessions"]:
            if sid in owner:
                raise FreezeError(f"session {sid} is in two groups ({owner[sid]}, {g['group_id']})")
            owner[sid] = g["group_id"]
    if set(owner) - session_ids:
        raise FreezeError(f"chat groups name unknown sessions: {sorted(set(owner) - session_ids)}")
    if session_ids - set(owner):
        raise FreezeError(f"sessions without a chat group: {sorted(session_ids - set(owner))}")
    return owner


def build_freeze_manifest(*, freeze_id: str, char_dir: Path, repo_root: Path, sources_path: Path, groups_path: Path,
                          splits: dict[str, str] | None = None, allow_unconfirmed: bool = False,
                          created_at: datetime | None = None) -> dict:
    """Validate the dataset and return the manifest dict (nothing is written)."""
    splits = dict(splits or {})
    registry = load_registry()
    history = load_character_dataset(char_dir, sources_path)
    reviews = load_reviews(char_dir)
    cur = current_view(history, reviews)
    errors = [i for i in validate_bundle(cur, registry) if i.level is IssueLevel.ERROR]
    if errors:
        raise FreezeError("current view has reference errors:\n" + "\n".join(map(str, errors)))

    groups = load_chat_groups(groups_path)
    owner = check_groups(groups, {s.session_id for s in cur.sessions})
    gstatus = {g["group_id"]: g["relation_status"] for g in groups["groups"] if not g.get("merged_into")}
    valid_splits = {s.value for s in DatasetSplit}
    for gid, split in splits.items():
        if gid not in gstatus:
            raise FreezeError(f"unknown chat group {gid!r}")
        if split not in valid_splits:
            raise FreezeError(f"unknown split {split!r}; use one of {sorted(valid_splits)}")
        if split in GUARDED_SPLITS and gstatus[gid] == "UNCONFIRMED" and not allow_unconfirmed:
            raise FreezeError(f"{gid} has relation_status UNCONFIRMED; confirm it before assigning {split}")

    def is_gold(e) -> bool:
        return e.review_status is ReviewStatus.CONFIRMED and e.evaluator is not None and e.evaluator.kind is EvaluatorKind.HUMAN

    gold = sorted(e.evaluation_id for e in cur.evaluations if is_gold(e))
    pending = sorted(e.evaluation_id for e in cur.evaluations if not is_gold(e))
    gold_set = set(gold)
    gold_defects = sorted(d.defect_id for d in cur.defects if d.evaluation_ids and set(d.evaluation_ids) <= gold_set)
    pending_defects = sorted(d.defect_id for d in cur.defects if d.defect_id not in gold_defects)

    files = sorted(p for p in Path(char_dir).rglob("*") if p.is_file() and not p.name.startswith("."))
    files += [sources_path]
    guideline = next((s for s in history.sources if s.layer.value == "ANNOTATION_GUIDELINE" and s.status.value == "ACTIVE"), None)
    if guideline is not None:
        files.append(repo_root / guideline.path)
    root = repo_root.resolve()
    return {
        "freeze_id": freeze_id,
        "created_at": (created_at or datetime.now(timezone.utc)).replace(microsecond=0).isoformat(),
        "character_id": cur.sessions[0].character_id if cur.sessions else None,
        "versions": {
            "data_schema": DATA_SCHEMA_VERSION,
            "taxonomy": registry.version,
            "annotation_guideline": guideline.source_id if guideline else None,
            "reviews_applied": [r["review_id"] for r in reviews],
        },
        "chat_groups": [{"group_id": gid, "relation_status": gstatus[gid],
                         "sessions": sorted(s for s, g in owner.items() if g == gid), "split": splits.get(gid)}
                        for gid in sorted(gstatus)],
        "session_splits": {sid: splits.get(gid) for sid, gid in sorted(owner.items())},
        "gold": {"results": gold, "defects": gold_defects},
        "pending": {"results": pending, "defects": pending_defects},
        "counts": {"sessions": len(cur.sessions), "gold_results": len(gold), "pending_results": len(pending),
                   "gold_defects": len(gold_defects), "pending_defects": len(pending_defects)},
        "files": {p.resolve().relative_to(root).as_posix(): _sha(p) for p in files},
        "note": "Gold = HUMAN 평가자의 CONFIRMED 결과만. PENDING은 Gold로 쓰지 않는다. 동결 후 변경은 새 freeze_id로만 한다.",
    }


def verify_freeze(manifest: dict, repo_root: Path) -> list[str]:
    """Problems found when re-hashing the files pinned by a manifest (empty = intact)."""
    problems = []
    for rel, digest in manifest["files"].items():
        p = repo_root / rel
        if not p.is_file():
            problems.append(f"missing: {rel}")
        elif _sha(p) != digest:
            problems.append(f"changed: {rel}")
    return problems


def main(argv: list[str] | None = None) -> int:
    """CLI: ``character-qa-freeze --freeze-id F-001 --char-dir ... --groups ... --out ... [--split CG-002=VALIDATION]``"""
    p = argparse.ArgumentParser(description="Write a hash-pinned dataset freeze manifest (gold vs pending).")
    p.add_argument("--freeze-id")
    p.add_argument("--char-dir", type=Path)
    p.add_argument("--groups", type=Path)
    p.add_argument("--sources", type=Path, default=Path("data/sources/source_registry.json"))
    p.add_argument("--repo-root", type=Path, default=Path("."))
    p.add_argument("--split", action="append", default=[], help="GROUP_ID=SPLIT, e.g. CG-002=VALIDATION")
    p.add_argument("--allow-unconfirmed", action="store_true")
    p.add_argument("--out", type=Path)
    p.add_argument("--verify", type=Path, default=None, help="verify an existing manifest instead of writing one")
    a = p.parse_args(argv)
    if a.verify:
        problems = verify_freeze(json.loads(a.verify.read_text("utf-8")), a.repo_root)
        print("\n".join(problems) or "intact")
        return 1 if problems else 0
    missing = [n for n in ("freeze_id", "char_dir", "groups", "out") if getattr(a, n) is None]
    if missing:
        p.error("required when not using --verify: " + ", ".join("--" + m.replace("_", "-") for m in missing))
    if a.out.exists():
        raise FreezeError(f"{a.out} exists; a freeze is never overwritten (use a new --freeze-id)")
    splits = dict(s.split("=", 1) for s in a.split)
    manifest = build_freeze_manifest(freeze_id=a.freeze_id, char_dir=a.char_dir, repo_root=a.repo_root, sources_path=a.sources,
                                     groups_path=a.groups, splits=splits, allow_unconfirmed=a.allow_unconfirmed)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(a.out, manifest["counts"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
