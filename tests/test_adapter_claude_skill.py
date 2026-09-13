"""The Claude skill frontmatter adapter."""

from __future__ import annotations

from pathlib import Path

import pytest

from trigger_evals.adapters.claude_skill import AdapterError, load

FIXTURES = Path(__file__).parent / "fixtures"


def test_loads_name_and_description() -> None:
    spec = load(FIXTURES / "pr-review-SKILL.md")
    assert spec.name == "pr_review"
    assert "safe to merge" in spec.description


def test_body_is_not_part_of_the_description() -> None:
    """Only frontmatter participates in selection, so only it is measured."""
    spec = load(FIXTURES / "pr-review-SKILL.md")
    assert "The body is not seen" not in spec.description


def test_missing_frontmatter_is_refused() -> None:
    with pytest.raises(AdapterError, match="no YAML frontmatter"):
        load(FIXTURES / "no-frontmatter-SKILL.md")


def test_missing_description_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "SKILL.md"
    path.write_text("---\nname: thing\n---\n\nbody\n")
    with pytest.raises(AdapterError, match="non-empty `description`"):
        load(path)


def test_unclosed_frontmatter_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "SKILL.md"
    path.write_text("---\nname: thing\ndescription: x\n")
    with pytest.raises(AdapterError, match="not closed"):
        load(path)


def test_tool_param_has_a_schema_the_api_will_accept() -> None:
    param = load(FIXTURES / "pr-review-SKILL.md").as_tool_param()
    assert set(param) == {"name", "description", "input_schema"}
    assert param["input_schema"]["type"] == "object"
