"""CLI behaviour. No test here calls a model."""

from __future__ import annotations

from pathlib import Path

import pytest

from trigger_evals.cli import main

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
CASES = str(ROOT / "cases" / "example-pr-review.jsonl")
SKILL = str(FIXTURES / "pr-review-SKILL.md")


def test_validate_accepts_the_example_file(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["validate", "--cases", CASES]) == 0
    assert "10 positive, 10 negative" in capsys.readouterr().out


def test_validate_rejects_a_positives_only_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "c.jsonl"
    path.write_text("\n".join(f'{{"query": "q{i}", "should_trigger": true}}' for i in range(6)))
    assert main(["validate", "--cases", str(path)]) == 2
    assert "no negative cases" in capsys.readouterr().err


def test_dry_run_reports_the_call_count_without_spending(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert (
        main(["run", "--description", SKILL, "--cases", CASES, "--repeats", "5", "--dry-run"]) == 0
    )
    out = capsys.readouterr().out
    assert "would make up to 100 API call(s)" in out


def test_dry_run_needs_no_api_key(monkeypatch, capsys: pytest.CaptureFixture[str]) -> None:
    """A cost estimate must not require credentials to produce."""
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert main(["run", "--description", SKILL, "--cases", CASES, "--dry-run"]) == 0


def test_bad_description_exits_two(capsys: pytest.CaptureFixture[str]) -> None:
    bad = str(FIXTURES / "no-frontmatter-SKILL.md")
    assert main(["run", "--description", bad, "--cases", CASES, "--dry-run"]) == 2
    assert "no YAML frontmatter" in capsys.readouterr().err


def test_missing_case_file_exits_two(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", "--description", SKILL, "--cases", "nope.jsonl", "--dry-run"]) == 2
    assert "no such case file" in capsys.readouterr().err
