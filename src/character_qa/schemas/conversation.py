"""ConversationSession and ConversationMessage.

``role`` (who wrote it) and ``message_type`` (RP / OOC / COMMAND / UNKNOWN) are
separate fields and are never inferred from one another.
"""

from __future__ import annotations

from typing import Any

from pydantic import AwareDatetime, Field, model_validator

from character_qa.schemas.common import IdStr, NonEmptyStr, QABaseModel
from character_qa.schemas.enums import DatasetSplit, DataOrigin, MessageRole, MessageType, ModeState


class ConversationMessage(QABaseModel):
    """One message of a session. ``sequence_index`` is 0-based and contiguous."""

    message_id: IdStr
    session_id: IdStr
    sequence_index: int = Field(ge=0)
    role: MessageRole
    content: NonEmptyStr
    timestamp: AwareDatetime | None = None
    message_type: MessageType = MessageType.UNKNOWN
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _check(self) -> ConversationMessage:
        if self.message_type is MessageType.COMMAND and self.role is not MessageRole.USER:
            raise ValueError("message_type COMMAND is a user invocation and requires role USER")
        return self


class UserPersona(QABaseModel):
    """User-side persona provided for the session (name, grade, abilities...)."""

    name: str | None = None
    description: str | None = None
    attributes: dict[str, Any] = Field(default_factory=dict)


class ModeEvent(QABaseModel):
    """An explicit persistent-mode switch caused by a user command message.

    Recorded by the annotator, checked against the specification's commands. Only
    commands switch modes; OOC omission or a missing output never does.
    """

    mode_id: IdStr
    message_id: IdStr
    new_state: ModeState

    @model_validator(mode="after")
    def _check(self) -> ModeEvent:
        if self.new_state is ModeState.UNKNOWN:
            raise ValueError("a mode event switches to ON or OFF")
        return self


TestConditionValue = str | int | float | bool | None


class ConversationSession(QABaseModel):
    """One chat session pinned to a character and specification version.

    ``platform`` / ``model_name`` / ``created_at`` are null when unknown (never invented). SYNTHETIC sessions must
    leave both null so that they cannot be mistaken for a real platform log.

    v0.3 version tracking:
    ``deployed_prompt_id`` is the prompt actually used; null means unknown and is
    never guessed. ``test_conditions`` records how the test was run (new chat,
    regenerated, ...). ``initial_mode_states`` overrides the specification's mode
    defaults at the first message (e.g. UNKNOWN for a log excerpt);
    ``mode_events`` lists explicit mode switches.
    """

    session_id: IdStr
    character_id: IdStr
    specification_id: IdStr
    specification_version: NonEmptyStr
    platform: str | None = None
    model_name: str | None = None
    user_persona: UserPersona | None = None
    created_at: AwareDatetime | None = None
    messages: list[ConversationMessage] = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
    data_origin: DataOrigin
    dataset_split: DatasetSplit | None = None
    deployed_prompt_id: IdStr | None = None
    test_conditions: dict[str, TestConditionValue] = Field(default_factory=dict)
    initial_mode_states: dict[str, ModeState] = Field(default_factory=dict)
    mode_events: list[ModeEvent] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> ConversationSession:
        # Structural invariants of the session aggregate (its own messages only).
        ids = [m.message_id for m in self.messages]
        if len(set(ids)) != len(ids):
            dup = sorted({i for i in ids if ids.count(i) > 1})
            raise ValueError(f"duplicate message_id within session: {dup}")
        for position, m in enumerate(self.messages):
            if m.session_id != self.session_id:
                raise ValueError(f"message {m.message_id!r} has session_id {m.session_id!r}, expected {self.session_id!r}")
            if m.sequence_index != position:
                raise ValueError(
                    f"message order not preserved: message {m.message_id!r} has sequence_index "
                    f"{m.sequence_index} at list position {position} (must be contiguous from 0)"
                )
        stamps = [m.timestamp for m in self.messages if m.timestamp is not None]
        if any(a > b for a, b in zip(stamps, stamps[1:])):
            raise ValueError("message timestamps must be non-decreasing in sequence order")
        if self.data_origin is DataOrigin.SYNTHETIC and (self.platform or self.model_name):
            raise ValueError("a SYNTHETIC session must not claim a platform or model_name")
        positions = {m.message_id: i for i, m in enumerate(self.messages)}
        last = -1
        seen: set[tuple[str, str]] = set()
        for ev in self.mode_events:
            pos = positions.get(ev.message_id)
            if pos is None:
                raise ValueError(f"mode event refers to message {ev.message_id!r} which is not in the session")
            msg = self.messages[pos]
            if msg.role is not MessageRole.USER or msg.message_type is not MessageType.COMMAND:
                raise ValueError(f"mode event at {ev.message_id!r}: only a USER COMMAND message can switch a mode")
            if pos < last:
                raise ValueError("mode_events must follow message order")
            if (ev.mode_id, ev.message_id) in seen:
                raise ValueError(f"duplicate mode event {ev.mode_id} at {ev.message_id}")
            seen.add((ev.mode_id, ev.message_id))
            last = pos
        return self

    def message_by_id(self, message_id: str) -> ConversationMessage | None:
        """Return the message with ``message_id`` or None."""
        return next((m for m in self.messages if m.message_id == message_id), None)
