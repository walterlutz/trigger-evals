"""The case-file validator, which is what stops a file from measuring nothing."""

from __future__ import annotations

from pathlib import Path

import pytest

from trigger_evals.cases import Case, CaseError, load, summarise, validate

EXAMPLE = Path(__file__).resolve().parents[1] / "cases" / "example-pr-review.jsonl"


def case(query: str, should_trigger: bool, cid: str = "") -> Case:
    return Case(query=query, should_trigger=should_trigger, id=cid or query)


def test_example_case_file_loads_and_is_balanced() -> None:
    cases = load(EXAMPLE)
    assert len(cases) == 20
    assert sum(1 for c in cases if c.should_trigger) == 10
    assert "10 positive, 10 negative" in summarise(cases)


def test_every_negative_in_the_example_explains_itself() -> None:
    """A negative without a reason tends to be an unrelated query.

    Unrelated negatives are free to pass and inflate precision, so the example
    file holds itself to explaining why each one is near the boundary.
    """
    negatives = [c for c in load(EXAMPLE) if not c.should_trigger]
    assert all(c.note for c in negatives)


def test_positives_only_file_is_refused() -> None:
    with pytest.raises(CaseError, match="no negative cases"):
        validate([case(f"q{i}", True) for i in range(8)])


def test_too_few_negatives_is_refused() -> None:
    cases = [case(f"pos{i}", True) for i in range(9)] + [case("neg", False)]
    with pytest.raises(CaseError, match="negative"):
        validate(cases)


def test_too_few_cases_is_refused() -> None:
    with pytest.raises(CaseError, match="too few"):
        validate([case("a", True), case("b", False)])


def test_duplicate_query_is_refused() -> None:
    cases = [case("same", True), case("same", False), case("c", False), case("d", True)]
    with pytest.raises(CaseError, match="duplicate query"):
        validate(cases)


def test_missing_label_is_not_treated_as_negative(tmp_path: Path) -> None:
    path = tmp_path / "c.jsonl"
    path.write_text('{"query": "no label here"}\n')
    with pytest.raises(CaseError, match="should_trigger"):
        load(path)


def test_string_label_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "c.jsonl"
    path.write_text('{"query": "q", "should_trigger": "true"}\n')
    with pytest.raises(CaseError, match="must be true or false"):
        load(path)


def test_blank_lines_and_comments_are_skipped(tmp_path: Path) -> None:
    path = tmp_path / "c.jsonl"
    path.write_text(
        "// a comment\n"
        '{"query": "a", "should_trigger": true}\n'
        "\n"
        '{"query": "b", "should_trigger": false}\n'
        '{"query": "c", "should_trigger": false}\n'
        '{"query": "d", "should_trigger": true}\n'
    )
    assert len(load(path)) == 4


def test_missing_file_reports_the_path(tmp_path: Path) -> None:
    with pytest.raises(CaseError, match="no such case file"):
        load(tmp_path / "absent.jsonl")
