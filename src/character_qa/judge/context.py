"""Creator-confirmed context overlay: facts the creator confirmed outside the log.

File: ``<char_dir>/context/<session_id>.context.json``. The raw log and the normalized
session are never edited; this overlay sits next to them (guideline 0.11 §4.2).

Format::

    {"session_id": ..., "maintainer": "QA", "notes": "...",
     "facts": [{"fact_id": "CTX-F01", "status": "CONFIRMED" | "INFERRED",
                "message_ids": [...],            # [] = session-level fact
                "statement": "...",              # a fact, never a verdict or a label
                "basis": ["D-2026-12-21f", ...], # creator decision ids (must exist)
                "creator_quote": "..."}]}        # optional; must be verbatim in the decision log

Only CONFIRMED facts reach the judge. INFERRED facts are kept for the record and are
never sent (they are not a judgment basis). Statements are checked so that no verdict,
severity, label or dataset result id can travel to the judge through this file.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from character_qa.schemas.conversation import ConversationSession

STATUSES = ("CONFIRMED", "INFERRED")
FACT_KEYS = {"fact_id", "status", "message_ids", "statement", "basis", "creator_quote"}
REQUIRED_KEYS = {"fact_id", "status", "message_ids", "statement", "basis"}
# verdict / severity tokens, label words, dataset result ids: none of them may appear in a fact sent to the judge
# ASCII-only boundaries: Hangul is a word character, so \b would miss "PASS이다"
LEAK_PATTERN = (r"(?<![A-Za-z_])(PASS|FAIL|PARTIAL|UNDETERMINED|NOT_APPLICABLE|NOT_OBSERVED|CRITICAL|MAJOR|MINOR|COSMETIC)(?![A-Za-z_])"
                r"|레이블|정답|판정|심각도|위반|label|cp\d|DEF-CP|RR-0\d\d|EXP-0\d|U0\d")
DECISION_ID = re.compile(r"^(D-\d{4}-\d{2}-\d{2}[a-z]?)(-\d+)?$")


class ContextError(ValueError):
    """The overlay is malformed, cites an unknown decision, or carries verdict / label text."""


@dataclass
class ContextFact:
    fact_id: str
    status: str
    message_ids: list[str]
    statement: str
    basis: list[str]
    creator_quote: str | None = None


@dataclass
class SessionContext:
    path: str | None = None
    facts: list[ContextFact] = field(default_factory=list)

    def confirmed_for(self, message_ids: list[str]) -> list[ContextFact]:
        """CONFIRMED facts that are session-level or about a message in the given window."""
        ids = set(message_ids)
        return [f for f in self.facts if f.status == "CONFIRMED" and (not f.message_ids or ids & set(f.message_ids))]

    @property
    def inferred_count(self) -> int:
        return sum(1 for f in self.facts if f.status == "INFERRED")


def _decision_headings(decisions_text: str) -> set[str]:
    return {m.group(1) for m in re.finditer(r"^## (D-\d{4}-\d{2}-\d{2}[a-z]?)\b", decisions_text, re.M)}


def load_context(session: ConversationSession, context_dir: Path | str | None, decisions_path: Path | str | None) -> SessionContext:
    if context_dir is None:
        return SessionContext()
    p = Path(context_dir) / f"{session.session_id}.context.json"
    if not p.is_file():
        return SessionContext()
    doc = json.loads(p.read_text("utf-8"))
    where = f"context/{p.name}"
    if doc.get("session_id") != session.session_id:
        raise ContextError(f"{where}: session_id does not match {session.session_id}")
    if decisions_path is None or not Path(decisions_path).is_file():
        raise ContextError(f"{where}: a decision log is needed to check the basis of each fact")
    decisions = Path(decisions_path).read_text("utf-8")
    known = _decision_headings(decisions)
    msg_ids = {m.message_id for m in session.messages}
    seen: set[str] = set()
    facts = []
    for raw in doc.get("facts", []):
        if not isinstance(raw, dict) or not REQUIRED_KEYS <= set(raw) or set(raw) - FACT_KEYS:
            raise ContextError(f"{where}: fact keys must be {sorted(REQUIRED_KEYS)} (+ creator_quote): {raw}")
        fid = raw["fact_id"]
        if fid in seen:
            raise ContextError(f"{where}: duplicate fact_id {fid}")
        seen.add(fid)
        if raw["status"] not in STATUSES:
            raise ContextError(f"{where}: {fid}: status must be one of {STATUSES}")
        unknown = set(raw["message_ids"]) - msg_ids
        if unknown:
            raise ContextError(f"{where}: {fid}: unknown messages {sorted(unknown)}")
        if not raw["basis"]:
            raise ContextError(f"{where}: {fid}: basis (creator decision ids) is required")
        for b in raw["basis"]:
            m = DECISION_ID.match(b)
            if not m or m.group(1) not in known:
                raise ContextError(f"{where}: {fid}: basis {b!r} is not a decision in the decision log")
        for key in ("statement", "creator_quote"):
            text = raw.get(key)
            if text and re.search(LEAK_PATTERN, text):
                raise ContextError(f"{where}: {fid}: {key} carries verdict/label/result text: {re.search(LEAK_PATTERN, text).group(0)!r}")
        q = raw.get("creator_quote")
        if q is not None and q not in decisions:
            raise ContextError(f"{where}: {fid}: creator_quote is not verbatim in the decision log")
        if raw["status"] == "CONFIRMED" and q is None:
            raise ContextError(f"{where}: {fid}: a CONFIRMED fact needs the creator's words (creator_quote)")
        facts.append(ContextFact(fid, raw["status"], list(raw["message_ids"]), raw["statement"], list(raw["basis"]), q))
    return SessionContext(path=where, facts=facts)
