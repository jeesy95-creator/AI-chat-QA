"""Temporal state per message: form, persistent modes, OOC, menu follow-up.

A state is only fixed by an explicit record (annotation, mode event, message type)
or a deterministic rule of carry-over: a form stays valid until a recorded
transition (CREATION STANDARD §8.4). Anything else is UNKNOWN.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from character_qa.engine.annotations import SessionAnnotation
from character_qa.engine.semantics import UNKNOWN
from character_qa.schemas.conversation import ConversationSession
from character_qa.schemas.enums import MessageRole, MessageType
from character_qa.schemas.specification import CharacterSpecification
from character_qa.tracking import command_token, resolve_mode_states

NONE = ""  # known absence (e.g. "the previous message is not a command"), distinct from UNKNOWN


@dataclass
class MessageState:
    form_at_start: str
    form_spans: list[tuple[int, str]]  # (offset, form) changes inside the message, offset 0 = start
    form_at_end: str
    mode: dict[str, Any]
    previous_response_type: Any
    previous_command: Any
    previous_command_kind: Any
    previous_command_registered: Any
    menu_pending_before: Any  # was a menu waiting for a choice when the previous user input arrived
    menu_selection: Any  # is the previous user input a menu choice
    sources: list[str] = field(default_factory=list)

    def form_at(self, offset: int) -> str:
        form = self.form_at_start
        for off, f in self.form_spans:
            if offset >= off:
                form = f
        return form


def command_specs(spec: CharacterSpecification) -> dict[str, dict] | None:
    cmds = spec.command_rules.structured.get("commands")
    if cmds is None:
        return None
    out: dict[str, dict] = {}
    for c in cmds:
        entry = {"name": c} if isinstance(c, str) else dict(c)  # plain names: kind unknown
        out[entry["name"]] = entry
    return out


def is_menu_choice(text: str, menu_items: list[str] | None) -> bool:
    t = text.strip()
    if t.isdigit():
        return True
    return bool(menu_items) and t in menu_items


def compute_states(session: ConversationSession, spec: CharacterSpecification, ann: SessionAnnotation) -> list[MessageState]:
    modes = resolve_mode_states(session, spec)
    cmds = command_specs(spec)
    out: list[MessageState] = []
    form = ann.initial_form
    last_response_type: Any = NONE
    menu_pending: Any = False
    pending_items: list[str] | None = None
    prev_cmd: Any = NONE
    prev_kind: Any = NONE
    prev_reg: Any = False
    choice: Any = False
    pending_before: Any = False
    for i, m in enumerate(session.messages):
        ma = ann.messages.get(m.message_id)
        start = form
        spans: list[tuple[int, str]] = []
        for anchor, f in (ma.form_transitions if ma else []):
            spans.append((m.content.index(anchor) + len(anchor), f))
        spans.sort()
        if spans:
            form = spans[-1][1]
        st = MessageState(
            form_at_start=start, form_spans=spans, form_at_end=form,
            mode={k: v[i].value for k, v in modes.items()},
            previous_response_type=last_response_type,
            previous_command=prev_cmd, previous_command_kind=prev_kind, previous_command_registered=prev_reg,
            menu_pending_before=pending_before, menu_selection=choice,
            sources=list(ma.sources) if ma else [],
        )
        out.append(st)
        # update running state with this message, for the messages after it
        if m.role is MessageRole.USER:
            pending_before = menu_pending
            if m.message_type is MessageType.COMMAND:
                tok = command_token(m.content)
                prev_cmd = tok
                if cmds is None:
                    prev_kind, prev_reg = UNKNOWN, UNKNOWN
                else:
                    prev_reg = tok in cmds
                    prev_kind = cmds[tok].get("kind", UNKNOWN) if tok in cmds else NONE
                choice = False
            else:
                prev_cmd, prev_kind, prev_reg = NONE, NONE, False
                if menu_pending is UNKNOWN:
                    choice = UNKNOWN
                else:
                    choice = bool(menu_pending) and is_menu_choice(m.content, pending_items)
            menu_pending, pending_items = False, None
        elif m.role is MessageRole.ASSISTANT:
            rtype = m.message_type.value if m.message_type is not MessageType.UNKNOWN else UNKNOWN
            if prev_kind is UNKNOWN:
                menu_pending = UNKNOWN
            elif prev_kind == "MENU" and rtype == "OOC":
                menu_pending = True
                pending_items = (cmds or {}).get(prev_cmd, {}).get("menu_items")
            last_response_type = rtype
            prev_cmd, prev_kind, prev_reg, choice, pending_before = NONE, NONE, False, False, False
        else:  # UNKNOWN / SYSTEM lines (e.g. auto-progress): state of the following turn is no longer certain
            prev_cmd, prev_kind, prev_reg = UNKNOWN, UNKNOWN, UNKNOWN
            choice = UNKNOWN if menu_pending is not False else False
            pending_before = menu_pending
    return out
