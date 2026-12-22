"""CharacterSpecification and RuleSpecification.

A specification keeps natural-language setting text *and* structured payloads side
by side. Verifiable rules live in separate :class:`RuleSpecification` objects that
sections reference by ``rule_id`` (resolved during reference validation, not here).
"""

from __future__ import annotations

from typing import Any

from pydantic import Field, model_validator

from character_qa.schemas.common import (
    IdStr,
    MetricIdStr,
    NonEmptyStr,
    QABaseModel,
    SourceReference,
)
from character_qa.schemas.expression import DeterministicCheck
from character_qa.schemas.enums import (
    EvaluationScope,
    MessageRole,
    MessageType,
    ModeState,
    RuleCertainty,
    RuleType,
    Severity,
)


class SpecSection(QABaseModel):
    """One setting module: original text + structured payload + linked rules.

    ``applicable=False`` marks an optional module that this work does not use;
    evaluations against it must end in NOT_APPLICABLE rather than PASS.
    """

    applicable: bool = True
    text: str = ""
    structured: dict[str, Any] = Field(default_factory=dict)
    rule_ids: list[IdStr] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> SpecSection:
        if len(set(self.rule_ids)) != len(self.rule_ids):
            raise ValueError("rule_ids contains duplicates")
        if self.applicable and not (self.text.strip() or self.structured or self.rule_ids):
            raise ValueError("an applicable section needs text, structured data or rule_ids; mark it applicable=False otherwise")
        return self


class CharacterProfileSection(SpecSection):
    """Profile module; additionally names the character."""

    character_name: NonEmptyStr


class PersistentModeDefinition(QABaseModel):
    """A reader-UI mode that stays ON/OFF across responses (CREATION STANDARD §9.1).

    Only explicit commands change the state. Omitting the output during OOC is
    *not* a switch to OFF.
    """

    mode_id: IdStr
    description: NonEmptyStr
    default_state: ModeState
    on_commands: list[NonEmptyStr] = Field(min_length=1)
    off_commands: list[NonEmptyStr] = Field(min_length=1)
    certainty: RuleCertainty
    source_reference: SourceReference | None = None

    @model_validator(mode="after")
    def _check(self) -> PersistentModeDefinition:
        if self.default_state is ModeState.UNKNOWN:
            raise ValueError("default_state must be ON or OFF; leave the mode undefined if the default is unknown")
        cmds = [*self.on_commands, *self.off_commands]
        if any(len(c.split()) != 1 for c in cmds):
            raise ValueError("mode commands must be single tokens such as '!상태창OFF'")
        if len(set(cmds)) != len(cmds):
            raise ValueError("a command cannot appear twice or be both an ON and an OFF command")
        return self


class CharacterSpecification(QABaseModel):
    """Reference setting of one character/work at one specification version.

    ``specification_id`` is the globally unique reference key. Every rule,
    session, work-specific test case and evaluation result points at it.
    ``specification_version`` stays as a human-readable label and is checked to
    agree with the referenced specification.
    """

    specification_id: IdStr
    character_id: IdStr
    world_id: IdStr
    specification_version: NonEmptyStr
    character_profile: CharacterProfileSection
    world_rules: SpecSection
    capability_rules: SpecSection
    relationship_rules: SpecSection
    roleplay_rules: SpecSection
    command_rules: SpecSection
    output_rules: SpecSection
    source_references: list[SourceReference] = Field(default_factory=list)
    # v0.3 version tracking (all optional; empty/None = not recorded)
    source_ids: list[IdStr] = Field(default_factory=list)  # SourceDocument ids this version derives from
    deployed_prompt_id: IdStr | None = None  # prompt this version describes / was extracted from
    persistent_modes: list[PersistentModeDefinition] = Field(default_factory=list)

    @model_validator(mode="after")
    def _check(self) -> CharacterSpecification:
        ids = [s.ref_id for s in self.source_references]
        if len(set(ids)) != len(ids):
            raise ValueError("source_references contains duplicate ref_id")
        if len(set(self.source_ids)) != len(self.source_ids):
            raise ValueError("source_ids contains duplicates")
        modes = [m.mode_id for m in self.persistent_modes]
        if len(set(modes)) != len(modes):
            raise ValueError("persistent_modes contains duplicate mode_id")
        cmds = [c for m in self.persistent_modes for c in (*m.on_commands, *m.off_commands)]
        if len(set(cmds)) != len(cmds):
            raise ValueError("a command is assigned to more than one persistent mode")
        return self

    def mode(self, mode_id: str) -> PersistentModeDefinition | None:
        """Return the persistent mode ``mode_id`` or None."""
        return next((m for m in self.persistent_modes if m.mode_id == mode_id), None)

    def sections(self) -> dict[str, SpecSection]:
        """Return all setting sections keyed by field name."""
        return {name: getattr(self, name) for name in SECTION_FIELD_NAMES}

    def referenced_rule_ids(self) -> set[str]:
        """All rule ids referenced by any section."""
        return {rid for s in self.sections().values() for rid in s.rule_ids}


SECTION_FIELD_NAMES: tuple[str, ...] = (
    "character_profile",
    "world_rules",
    "capability_rules",
    "relationship_rules",
    "roleplay_rules",
    "command_rules",
    "output_rules",
)


class RuleClause(QABaseModel):
    """Natural-language condition or constraint as written by the creator.

    The machine-checkable form lives in :attr:`RuleSpecification.deterministic`
    (v0.1 had a free-form ``structured`` dict here; see the migration notes).
    """

    description: NonEmptyStr


class RuleScope(QABaseModel):
    """Where a rule applies. Empty lists mean 'any'."""

    evaluation_scope: EvaluationScope
    message_roles: list[MessageRole] = Field(default_factory=list)
    message_types: list[MessageType] = Field(default_factory=list)


class ModeRequirement(QABaseModel):
    """The rule is active only while ``mode_id`` is in ``state``."""

    mode_id: IdStr
    state: ModeState

    @model_validator(mode="after")
    def _check(self) -> ModeRequirement:
        if self.state is ModeState.UNKNOWN:
            raise ValueError("a mode requirement must be ON or OFF")
        return self


class RuleSpecification(QABaseModel):
    """A work-specific rule that evaluations are judged against.

    ``priority``: smaller number wins (1 = highest) when applicable rules conflict.
    ``is_binary``: a single yes/no mandatory rule; PARTIAL verdicts are then invalid.
    Defaults to True for MANDATORY rules and False for PREFERENCE rules.
    ``condition=None`` means the rule is always active.
    ``deterministic``: optional structured condition/assertion pair. Only rules
    that carry one can back a DETERMINISTIC evaluation result.
    ``certainty``: how settled the rule's source is. Non-CORE rules cannot be the
    basis of a FAIL / PARTIAL verdict (checked in reference validation).
    ``mode_requirement``: the rule applies only while a persistent mode is ON/OFF.
    """

    rule_id: IdStr
    metric_id: MetricIdStr
    specification_id: IdStr
    specification_version: NonEmptyStr
    rule_type: RuleType
    scope: RuleScope
    priority: int = Field(ge=1)
    condition: RuleClause | None = None
    constraint: RuleClause
    severity: Severity
    source_reference: SourceReference | None = None
    applicable: bool = True
    is_binary: bool | None = None  # None -> True for MANDATORY, False for PREFERENCE
    deterministic: DeterministicCheck | None = None
    # v0.3: None = certainty not recorded (v0.2 data). Only CORE can back FAIL/PARTIAL.
    certainty: RuleCertainty | None = None
    mode_requirement: ModeRequirement | None = None

    @model_validator(mode="after")
    def _check(self) -> RuleSpecification:
        if self.is_binary is None:
            self.is_binary = self.rule_type is RuleType.MANDATORY
        elif self.is_binary and self.rule_type is RuleType.PREFERENCE:
            raise ValueError("a PREFERENCE rule cannot be a binary mandatory rule (is_binary=True)")
        return self
