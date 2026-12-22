"""Original sources and deployed prompts (data schema v0.3).

The version stack kept apart by these models (CREATION STANDARD §13.1):

* ``SourceDocument`` - one original file: creation standard, world setting,
  creator decision log, QA evaluation spec, metric registry, annotation guideline.
* ``DeployedPrompt`` - the prompt actually uploaded to a platform, possibly made
  of many components (setting, reference notes, opening, command instructions...).
* ``CharacterSpecification`` - the QA's structured reading of a character at one
  version (``schemas.specification``).
* ``ConversationSession`` - what was observed, pinned to a specification and, when
  known, to a deployed prompt.

Originals are kept byte-for-byte; ``sha256`` pins the exact bytes. A source that
is known to exist but has not been handed over is recorded as ``NOT_RECEIVED``
without path or hash; nothing is reconstructed in its place.
"""

from __future__ import annotations

from datetime import date

from pydantic import AwareDatetime, Field, model_validator

from character_qa.schemas.common import IdStr, NonEmptyStr, QABaseModel, Sha256Str
from character_qa.schemas.enums import DataOrigin, PromptComponentType, SourceLayer, SourceStatus


class SourceDocument(QABaseModel):
    """One registered original source file."""

    source_id: IdStr
    layer: SourceLayer
    title: NonEmptyStr
    version: NonEmptyStr
    status: SourceStatus
    path: str | None = None  # repository-relative path of the preserved original
    sha256: Sha256Str | None = None
    revised: date | None = None  # revision date stated by the document itself
    supersedes: IdStr | None = None
    based_on: list[IdStr] = Field(default_factory=list)  # e.g. world setting -> creation standard it follows
    notes: str | None = None

    @model_validator(mode="after")
    def _check(self) -> SourceDocument:
        if self.status is SourceStatus.NOT_RECEIVED:
            if self.path is not None or self.sha256 is not None:
                raise ValueError("a NOT_RECEIVED source has no path or sha256")
        elif self.path is None or self.sha256 is None:
            raise ValueError(f"a {self.status.value} source needs path and sha256 of the preserved original")
        if self.supersedes == self.source_id or self.source_id in self.based_on:
            raise ValueError("a source cannot supersede or be based on itself")
        return self


class SourceRegistry(QABaseModel):
    """All registered sources of a repository (``data/sources/source_registry.json``)."""

    schema_version: NonEmptyStr
    sources: list[SourceDocument]

    @model_validator(mode="after")
    def _check(self) -> SourceRegistry:
        ids = [s.source_id for s in self.sources]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate source_id")
        known = set(ids)
        for s in self.sources:
            for ref in (s.supersedes, *s.based_on):
                if ref is not None and ref not in known:
                    raise ValueError(f"{s.source_id}: unknown source {ref!r}")
        return self

    def get(self, source_id: str) -> SourceDocument | None:
        return next((s for s in self.sources if s.source_id == source_id), None)


class PromptComponent(QABaseModel):
    """One part of a deployed prompt, preserved verbatim."""

    component_id: IdStr
    component_type: PromptComponentType
    title: NonEmptyStr
    path: NonEmptyStr  # repository-relative path of the verbatim copy
    sha256: Sha256Str
    char_count: int | None = Field(default=None, ge=0)  # Python len() of the decoded text, if measured


class DeployedPrompt(QABaseModel):
    """The prompt actually applied on a platform for one character version.

    ``received=False`` records a prompt version that the creator has named (e.g.
    "v1.2") but whose text is not in the repository yet; it has no components.
    Sessions may point at it, but rules cannot be extracted from it.
    """

    deployed_prompt_id: IdStr
    character_id: IdStr
    version_label: NonEmptyStr
    received: bool
    components: list[PromptComponent] = Field(default_factory=list)
    platform: str | None = None  # null when unknown, never invented
    received_at: AwareDatetime | None = None
    data_origin: DataOrigin = DataOrigin.CREATOR_PROVIDED
    supersedes: IdStr | None = None
    notes: str | None = None

    @model_validator(mode="after")
    def _check(self) -> DeployedPrompt:
        if self.received and not self.components:
            raise ValueError("a received prompt needs at least one preserved component")
        if not self.received and (self.components or self.received_at):
            raise ValueError("a prompt that is not received has no components or received_at")
        ids = [c.component_id for c in self.components]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate component_id")
        if self.data_origin is DataOrigin.SYNTHETIC and self.platform:
            raise ValueError("a SYNTHETIC prompt must not claim a platform")
        return self
