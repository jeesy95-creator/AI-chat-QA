"""Persistent-mode state tracking inside one session (data schema v0.3).

This only *derives* the ON/OFF/UNKNOWN state of each mode at each message from
recorded data: the specification's default, the session's initial override and
the explicit :class:`ModeEvent` switches. It does not judge any output; it is the
input a reviewer (or a later rule engine) needs to know whether a mode-dependent
rule such as "status window at the bottom once while ON" was active.
"""

from __future__ import annotations

from character_qa.schemas.conversation import ConversationSession
from character_qa.schemas.enums import ModeState
from character_qa.schemas.specification import CharacterSpecification


def resolve_mode_states(session: ConversationSession, spec: CharacterSpecification) -> dict[str, list[ModeState]]:
    """Return ``{mode_id: [state at message 0, state at message 1, ...]}``.

    The state at message *i* is the state after applying every switch recorded
    at messages 0..i (a command takes effect from its own message on). Initial
    state: ``session.initial_mode_states[mode_id]`` if given, else the mode's
    ``default_state``. Modes not defined in ``spec`` are ignored; unknown ids are
    reported by reference validation.
    """
    events_at: dict[str, dict[str, ModeState]] = {}
    for ev in session.mode_events:
        events_at.setdefault(ev.message_id, {})[ev.mode_id] = ev.new_state
    result: dict[str, list[ModeState]] = {}
    for mode in spec.persistent_modes:
        state = session.initial_mode_states.get(mode.mode_id, mode.default_state)
        states: list[ModeState] = []
        for m in session.messages:
            state = events_at.get(m.message_id, {}).get(mode.mode_id, state)
            states.append(state)
        result[mode.mode_id] = states
    return result


def mode_state_at(session: ConversationSession, spec: CharacterSpecification, mode_id: str,
                  sequence_index: int) -> ModeState:
    """State of ``mode_id`` at ``sequence_index``; UNKNOWN if the mode is not defined."""
    states = resolve_mode_states(session, spec).get(mode_id)
    if states is None or not 0 <= sequence_index < len(states):
        return ModeState.UNKNOWN
    return states[sequence_index]


def command_token(content: str) -> str:
    """First whitespace-separated token of a message (the command name)."""
    parts = content.split()
    return parts[0] if parts else ""
