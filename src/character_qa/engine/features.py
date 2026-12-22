"""Per-message features. The original text is never modified.

Each feature is a known value, a known absence (0 / False / ""), or UNKNOWN when it
could not be established. "Not found" is only reported when a defined detector or
an explicit annotation looked for it.

Specification inputs (``SpecSection.structured``, no schema change):
* ``output_rules.structured.has_status_window``: the work uses a status window
* ``output_rules.structured.status_window``: ``{"start_pattern": <re2>, "end_pattern": <re2>?}``
  (absent = no detector: the status window format is not known)
* ``output_rules.structured.dialogue_format``: ``{"HUMAN": "DOUBLE", "PARTIAL": "DOUBLE", "FULL": "CORNER"}``
* ``output_rules.structured.main_character_name``
* ``command_rules.structured.commands``: ``[{"name", "kind", "required_patterns"?, "menu_items"?}]``
"""

from __future__ import annotations

from typing import Any

from character_qa.engine.annotations import MessageAnnotation, SessionAnnotation
from character_qa.engine.semantics import UNKNOWN
from character_qa.engine.state import NONE, MessageState, command_specs
from character_qa.regex_safe import RegexInputTooLong, finditer, search
from character_qa.schemas.conversation import ConversationMessage
from character_qa.schemas.enums import MessageRole, MessageType
from character_qa.schemas.specification import CharacterSpecification
from character_qa.tracking import command_token

DOUBLE_OPEN, DOUBLE_CLOSE = ('"', "“"), ('"', "”")
LABEL_PATTERN = r"^([^\"“「\n|]{1,20}?)\s*\|\s*"


def status_window_expected(spec: CharacterSpecification) -> bool:
    return bool(spec.output_rules.structured.get("has_status_window")) or spec.mode("STATUS_WINDOW") is not None


def _status_window(m: ConversationMessage, spec: CharacterSpecification, ma: MessageAnnotation | None) -> dict[str, Any]:
    text = m.content
    if ma is not None and ma.status_window_texts is not None:
        spans = []
        for t in ma.status_window_texts:
            i = text.index(t)
            spans.append((i, i + len(t)))
        source = "ANNOTATION"
    else:
        det = spec.output_rules.structured.get("status_window")
        if not det or "start_pattern" not in det:
            return {"present": UNKNOWN, "count": UNKNOWN, "at_bottom": UNKNOWN, "source": "NONE", "spans": []}
        starts = finditer(det["start_pattern"], text, multiline=True)
        spans = []
        for k, (s, _e) in enumerate(starts):
            limit = starts[k + 1][0] if k + 1 < len(starts) else len(text)
            end = limit
            if det.get("end_pattern"):
                mt = search(det["end_pattern"], text[s:limit], multiline=True)
                if mt is not None:
                    end = s + mt.end()
            spans.append((s, end))
        source = "DETECTOR"
    spans.sort()
    count = len(spans)
    at_bottom: Any = (text[spans[-1][1]:].strip() == "") if spans else False
    return {"present": count > 0, "count": count, "at_bottom": at_bottom, "source": source, "spans": spans}


def _body(m: ConversationMessage, sw: dict[str, Any], spec: CharacterSpecification) -> Any:
    if sw["count"] is UNKNOWN:
        if status_window_expected(spec):
            return UNKNOWN
        spans: list[tuple[int, int]] = []
    else:
        spans = sw["spans"]
    parts, cur = [], 0
    for s, e in spans:
        parts.append(m.content[cur:s])
        cur = e
    parts.append(m.content[cur:])
    body = "".join(parts)
    return {"text": body, "length": len(body), "length_no_ws": len("".join(body.split()))}


def dialogue_segments(text: str) -> list[dict[str, Any]]:
    """Standalone dialogue lines only (inline quotes inside narration are ignored)."""
    segs, cursor = [], 0
    for line in text.split("\n"):
        offset = text.index(line, cursor) if line else cursor
        cursor = offset + len(line)
        s = line.strip()
        if not s:
            continue
        label = None
        lm = search(LABEL_PATTERN, s)
        if lm is not None:
            label = lm.group(1).strip()
            s = s[lm.end():].strip()
        kind = None
        if len(s) >= 2 and s[0] in DOUBLE_OPEN and s[-1] in DOUBLE_CLOSE:
            inner = s[1:-1].strip()
            kind = "NESTED" if inner.startswith("「") and inner.endswith("」") else "DOUBLE"
        elif len(s) >= 2 and s.startswith("「") and s.endswith("」"):
            kind = "CORNER"
        if kind:
            segs.append({"offset": offset + (len(line) - len(line.lstrip())), "text": line.strip(), "kind": kind, "label": label})
    return segs


def _dialogue(m: ConversationMessage, spec: CharacterSpecification, ann: SessionAnnotation, st: MessageState) -> dict[str, Any]:
    fmt = spec.output_rules.structured.get("dialogue_format")
    main = spec.output_rules.structured.get("main_character_name") or spec.character_profile.character_name
    segs = dialogue_segments(m.content)
    mismatches = unknown = main_n = 0
    for sg in segs:
        if sg["label"] is not None:
            who = "MAIN" if sg["label"] == main else "OTHER"
        else:
            who = "MAIN" if ann.dialogue_policy == "STANDALONE_IS_MAIN_CHARACTER" else "UNKNOWN"
        form = st.form_at(sg["offset"])
        expected = fmt.get(form) if fmt and form != "UNKNOWN" else None
        sg.update(speaker=who, form=form, expected=expected or "UNKNOWN")
        if who == "OTHER":
            sg["result"] = "NOT_MAIN"
            continue
        if who == "UNKNOWN" or expected is None:
            sg["result"] = "UNKNOWN"
            unknown += 1
            continue
        main_n += 1
        sg["result"] = "MATCH" if sg["kind"] == expected else "MISMATCH"
        mismatches += sg["result"] == "MISMATCH"
    return {
        "candidates": len(segs),
        "main": main_n if unknown == 0 else (main_n if main_n else UNKNOWN),
        "mismatches": mismatches if (mismatches or unknown == 0) else UNKNOWN,
        "unknown": unknown,
        "kinds": sorted({s["kind"] for s in segs}),
        "segments": segs,
    }


def _command(m: ConversationMessage, spec: CharacterSpecification) -> dict[str, Any]:
    if m.role is not MessageRole.USER or m.message_type is not MessageType.COMMAND:
        return {"token": NONE, "args": NONE, "registered": False, "kind": NONE}
    tok = command_token(m.content)
    cmds = command_specs(spec)
    if cmds is None:
        return {"token": tok, "args": m.content.strip()[len(tok):].strip(), "registered": UNKNOWN, "kind": UNKNOWN}
    c = cmds.get(tok)
    return {"token": tok, "args": m.content.strip()[len(tok):].strip(), "registered": c is not None, "kind": c.get("kind", UNKNOWN) if c else NONE}


def _command_output(m: ConversationMessage, spec: CharacterSpecification, st: MessageState) -> dict[str, Any]:
    if st.previous_command in (NONE,) or st.previous_command is UNKNOWN:
        return {"for_command": st.previous_command, "missing_required": UNKNOWN if st.previous_command is UNKNOWN else 0}
    cmds = command_specs(spec) or {}
    req = cmds.get(st.previous_command, {}).get("required_patterns")
    if req is None:
        return {"for_command": st.previous_command, "missing_required": UNKNOWN}
    missing = [p for p in req if search(p, m.content, multiline=True) is None]
    return {"for_command": st.previous_command, "missing_required": len(missing), "missing_patterns": missing}


def extract_features(m: ConversationMessage, spec: CharacterSpecification, ann: SessionAnnotation, st: MessageState) -> dict[str, Any]:
    ma = ann.messages.get(m.message_id)
    errors: list[str] = []
    try:
        sw = _status_window(m, spec, ma)
    except RegexInputTooLong as e:
        errors.append(str(e))
        sw = {"present": UNKNOWN, "count": UNKNOWN, "at_bottom": UNKNOWN, "source": "ERROR", "spans": []}
    try:
        dialogue = _dialogue(m, spec, ann, st)
        cmd_out = _command_output(m, spec, st)
    except RegexInputTooLong as e:
        errors.append(str(e))
        dialogue = {"candidates": UNKNOWN, "main": UNKNOWN, "mismatches": UNKNOWN, "unknown": UNKNOWN, "kinds": [], "segments": []}
        cmd_out = {"for_command": st.previous_command, "missing_required": UNKNOWN}
    return {
        "role": m.role.value,
        "response_type": m.message_type.value if m.message_type is not MessageType.UNKNOWN else UNKNOWN,
        "status_window": sw,
        "body": _body(m, sw, spec),
        "dialogue": dialogue,
        "command": _command(m, spec),
        "command_output": cmd_out,
        "extraction_errors": errors,
    }
