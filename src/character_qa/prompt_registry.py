"""Preserve a received deployed prompt verbatim and record it as a DeployedPrompt.

Procedure (docs/architecture/version_tracking.md §4):

1. The creator hands over the prompt files exactly as uploaded to the platform.
2. ``register_deployed_prompt`` copies each file **byte-for-byte** into
   ``<prompt_dir>/<deployed_prompt_id>/`` and records its SHA-256 and ``len()``.
   Nothing is normalised, re-encoded or summarised.
3. It writes ``<prompt_dir>/<deployed_prompt_id>.json``. An existing record is
   replaced only when that record is a ``received=False`` placeholder; a received
   prompt is never overwritten (register a new version instead).
4. A new CharacterSpecification version is then written by hand from the
   preserved text; this module does not extract rules.

``verify_deployed_prompt`` re-hashes the preserved copies.
"""

from __future__ import annotations

import argparse
import hashlib
import shutil
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from character_qa.io import dump_json, load_json
from character_qa.schemas.enums import PromptComponentType
from character_qa.schemas.sources import DeployedPrompt, PromptComponent


class PromptRegistrationError(ValueError):
    """The prompt could not be registered without losing or overwriting data."""


@dataclass(frozen=True)
class ComponentInput:
    component_id: str
    component_type: PromptComponentType
    title: str
    source: Path


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def register_deployed_prompt(
    *,
    deployed_prompt_id: str,
    character_id: str,
    version_label: str,
    components: list[ComponentInput],
    prompt_dir: Path,
    repo_root: Path,
    received_at: datetime | None = None,
    platform: str | None = None,
    supersedes: str | None = None,
    notes: str | None = None,
) -> DeployedPrompt:
    """Copy the originals verbatim and write the DeployedPrompt record."""
    if not components:
        raise PromptRegistrationError("no prompt components given")
    record_path = prompt_dir / f"{deployed_prompt_id}.json"
    if record_path.exists():
        existing = load_json(record_path, DeployedPrompt)
        if existing.received:
            raise PromptRegistrationError(f"{record_path} is already a received prompt; register a new version instead")
    target = prompt_dir / deployed_prompt_id
    if target.exists() and any(target.iterdir()):
        raise PromptRegistrationError(f"{target} is not empty; refusing to overwrite preserved originals")
    target.mkdir(parents=True, exist_ok=True)

    records: list[PromptComponent] = []
    for comp in components:
        if not comp.source.is_file():
            raise PromptRegistrationError(f"component source {comp.source} does not exist")
        dest = target / comp.source.name
        if dest.exists():
            raise PromptRegistrationError(f"two components share the file name {comp.source.name}")
        shutil.copyfile(comp.source, dest)
        digest = _sha256(dest)
        if digest != _sha256(comp.source):  # pragma: no cover - defensive
            raise PromptRegistrationError(f"copy of {comp.source} does not match the original")
        try:
            # decode the raw bytes: read_text() would translate CRLF and change the count
            char_count: int | None = len(dest.read_bytes().decode("utf-8"))
        except UnicodeDecodeError:
            char_count = None
        records.append(PromptComponent(
            component_id=comp.component_id,
            component_type=comp.component_type,
            title=comp.title,
            path=dest.resolve().relative_to(repo_root.resolve()).as_posix(),
            sha256=digest,
            char_count=char_count,
        ))
    prompt = DeployedPrompt(
        deployed_prompt_id=deployed_prompt_id,
        character_id=character_id,
        version_label=version_label,
        received=True,
        components=records,
        platform=platform,
        received_at=received_at,
        supersedes=supersedes,
        notes=notes,
    )
    dump_json(prompt, record_path)
    return prompt


def verify_deployed_prompt(prompt: DeployedPrompt, repo_root: Path) -> list[str]:
    """Return a problem description for every component whose preserved copy is missing or altered."""
    problems: list[str] = []
    for comp in prompt.components:
        path = repo_root / comp.path
        if not path.is_file():
            problems.append(f"{comp.component_id}: {comp.path} is missing")
        elif _sha256(path) != comp.sha256:
            problems.append(f"{comp.component_id}: {comp.path} does not match the recorded sha256")
    return problems


def _parse_component(spec: str) -> ComponentInput:
    try:
        cid, ctype, title, src = spec.split("|", 3)
    except ValueError:
        raise argparse.ArgumentTypeError("component must be 'ID|TYPE|TITLE|PATH'") from None
    return ComponentInput(cid, PromptComponentType(ctype), title, Path(src))


def main(argv: list[str] | None = None) -> int:
    """CLI: ``character-qa-register-prompt --id ... --character ... --version ... --component 'ID|TYPE|TITLE|PATH' ...``"""
    p = argparse.ArgumentParser(description="Preserve a received deployed prompt verbatim.")
    p.add_argument("--id", required=True, dest="deployed_prompt_id")
    p.add_argument("--character", required=True)
    p.add_argument("--version", required=True)
    p.add_argument("--component", action="append", required=True, type=_parse_component,
                   help="ID|TYPE|TITLE|PATH, TYPE one of: " + ", ".join(t.value for t in PromptComponentType))
    p.add_argument("--prompt-dir", type=Path, required=True)
    p.add_argument("--repo-root", type=Path, default=Path("."))
    p.add_argument("--received-at", type=datetime.fromisoformat, default=None,
                   help="ISO datetime with offset; omit if unknown")
    p.add_argument("--platform", default=None, help="omit if unknown")
    p.add_argument("--supersedes", default=None)
    p.add_argument("--notes", default=None)
    a = p.parse_args(argv)
    prompt = register_deployed_prompt(
        deployed_prompt_id=a.deployed_prompt_id, character_id=a.character, version_label=a.version,
        components=a.component, prompt_dir=a.prompt_dir, repo_root=a.repo_root, received_at=a.received_at,
        platform=a.platform, supersedes=a.supersedes, notes=a.notes,
    )
    for c in prompt.components:
        print(f"{c.component_id}\t{c.sha256}\t{c.path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
