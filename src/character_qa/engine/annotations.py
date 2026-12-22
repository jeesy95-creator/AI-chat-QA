"""Explicit annotations the engine may rely on (never inferred by the engine itself).

Sources, merged per message:
1. ``message.metadata`` keys (synthetic fixtures, newly registered logs);
2. an overlay file ``annotations/<session_id>.annotations.json`` (real logs whose
   normalized snapshot must not be edited).

Overlay format::

    {"session_id": ..., "annotator": {"kind": "LLM"|"HUMAN", "name": ...}, "review_status": "PENDING",
     "session": {"initial_form": "HUMAN", "initial_form_basis": "...",
                 "dialogue_policy": "STANDALONE_IS_MAIN_CHARACTER" | null,
                 "applied_spec_status": "CONFIRMED" | "PROVISIONAL",
                 "version_independent_rule_ids": [...], "basis": "..."},
     "messages": {"<message_id>": {"status_window": {"present": false} | {"text": "<verbatim>"},
                                   "form_transitions": [{"after": "<verbatim anchor>", "form": "FULL"}],
                                   "basis": "..."}}}

Annotations are themselves PENDING review material: every engine result that used
one says so in its evidence.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from character_qa.schemas.conversation import ConversationSession

FORMS = ("HUMAN", "PARTIAL", "FULL", "UNKNOWN")
DIALOGUE_POLICIES = ("STANDALONE_IS_MAIN_CHARACTER",)


class AnnotationError(ValueError):
    """An annotation is malformed, does not match the text, or conflicts with another source."""


@dataclass
class MessageAnnotation:
    status_window_texts: list[str] | None = None  # verbatim parts; [] = explicitly absent
    form_transitions: list[tuple[str, str]] = field(default_factory=list)  # (anchor, form)
    sources: list[str] = field(default_factory=list)


@dataclass
class SessionAnnotation:
    initial_form: str = "UNKNOWN"
    dialogue_policy: str | None = None
    applied_spec_status: str | None = None  # None -> derived from session metadata
    version_independent_rule_ids: set[str] = field(default_factory=set)
    annotator: str | None = None
    review_status: str | None = None
    path: str | None = None
    messages: dict[str, MessageAnnotation] = field(default_factory=dict)


def _status_from(obj: Any, where: str) -> list[str] | None:
    if obj is None:
        return None
    if isinstance(obj, dict):
        if obj.get("present") is False:
            return []
        if "text" in obj:
            t = obj["text"]
            return [t] if isinstance(t, str) else list(t)
    if isinstance(obj, str):
        return [obj]
    raise AnnotationError(f"{where}: status_window annotation must be {{'present': false}} or {{'text': ...}}")


def load_annotations(session: ConversationSession, overlay_dir: Path | str | None) -> SessionAnnotation:
    ann = SessionAnnotation()
    overlay: dict = {}
    if overlay_dir is not None:
        p = Path(overlay_dir) / f"{session.session_id}.annotations.json"
        if p.is_file():
            overlay = json.loads(p.read_text("utf-8"))
            if overlay.get("session_id") != session.session_id:
                raise AnnotationError(f"{p}: session_id does not match {session.session_id}")
            ann.path = f"annotations/{p.name}"  # location-independent, so runs are reproducible from any cwd
            a = overlay.get("annotator") or {}
            ann.annotator = f"{a.get('kind', '?')}:{a.get('name', '?')}"
            ann.review_status = overlay.get("review_status")
    s = overlay.get("session", {})
    ann.initial_form = s.get("initial_form", session.metadata.get("initial_form", "UNKNOWN"))
    ann.dialogue_policy = s.get("dialogue_policy", session.metadata.get("dialogue_policy"))
    ann.applied_spec_status = s.get("applied_spec_status")
    ann.version_independent_rule_ids = set(s.get("version_independent_rule_ids", []))
    if ann.initial_form not in FORMS:
        raise AnnotationError(f"{session.session_id}: unknown initial_form {ann.initial_form!r}")
    if ann.dialogue_policy is not None and ann.dialogue_policy not in DIALOGUE_POLICIES:
        raise AnnotationError(f"{session.session_id}: unknown dialogue_policy {ann.dialogue_policy!r}")

    over_msgs = overlay.get("messages", {})
    unknown = set(over_msgs) - {m.message_id for m in session.messages}
    if unknown:
        raise AnnotationError(f"{session.session_id}: annotations for unknown messages {sorted(unknown)}")
    for m in session.messages:
        ma = MessageAnnotation()
        meta_sw = _status_from(m.metadata.get("status_window_text"), m.message_id) if "status_window_text" in m.metadata else None
        if m.metadata.get("status_window_absent") is True:
            meta_sw = []
        over = over_msgs.get(m.message_id, {})
        over_sw = _status_from(over.get("status_window"), m.message_id)
        if meta_sw is not None and over_sw is not None and meta_sw != over_sw:
            raise AnnotationError(f"{m.message_id}: status window annotated differently in metadata and overlay")
        ma.status_window_texts = meta_sw if meta_sw is not None else over_sw
        for t in ma.status_window_texts or []:
            if t not in m.content:
                raise AnnotationError(f"{m.message_id}: annotated status window text is not verbatim in the message")
        transitions = list(m.metadata.get("form_transitions", [])) + list(over.get("form_transitions", []))
        for tr in transitions:
            anchor, form = tr.get("after"), tr.get("form")
            if form not in FORMS:
                raise AnnotationError(f"{m.message_id}: unknown form {form!r}")
            if not anchor or m.content.count(anchor) != 1:
                raise AnnotationError(f"{m.message_id}: form anchor must occur exactly once verbatim: {anchor!r}")
            ma.form_transitions.append((anchor, form))
        if meta_sw is not None or m.metadata.get("form_transitions"):
            ma.sources.append("message.metadata")
        if over:
            ma.sources.append(f"overlay:{ann.path}")
        ann.messages[m.message_id] = ma
    return ann
