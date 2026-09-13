"""Adapter for Claude skill frontmatter (a SKILL.md file).

    ---
    name: pr-review
    description: Review a pull request and post a verdict.
    ---

    Body, which the model does not see when deciding whether to select the
    skill, and which this adapter therefore ignores.

That last point is the reason this adapter is thin rather than clever. Only the
frontmatter participates in selection, so only the frontmatter is measured.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from . import ToolSpec

FORMAT = "claude-skill"


class AdapterError(ValueError):
    pass


def _split_frontmatter(text: str, source: str) -> dict:
    stripped = text.lstrip("﻿")
    if not stripped.startswith("---"):
        raise AdapterError(
            f"{source}: no YAML frontmatter. A skill file must open with a --- fence."
        )
    parts = stripped.split("---", 2)
    if len(parts) < 3:
        raise AdapterError(f"{source}: frontmatter is not closed with a second --- fence")
    try:
        data = yaml.safe_load(parts[1])
    except yaml.YAMLError as exc:
        raise AdapterError(f"{source}: frontmatter is not valid YAML: {exc}") from None
    if not isinstance(data, dict):
        raise AdapterError(f"{source}: frontmatter must be a mapping")
    return data


def load(path: str | Path) -> ToolSpec:
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise AdapterError(f"no such description file: {path}") from None

    data = _split_frontmatter(text, str(path))

    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise AdapterError(f"{path}: frontmatter needs a non-empty `name`")

    description = data.get("description")
    if not isinstance(description, str) or not description.strip():
        raise AdapterError(
            f"{path}: frontmatter needs a non-empty `description`. That field is the "
            "thing being measured, so an absent one is not a default, it is a no-op."
        )

    return ToolSpec(
        name=name.strip().replace("-", "_"),
        description=description.strip(),
        source=str(path),
    )
