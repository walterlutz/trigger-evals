"""Scoring, and the two failure shapes a single F1 number would hide."""

from __future__ import annotations

from conftest import ScriptedClient
from trigger_evals.cases import Case
from trigger_evals.runner import run
from trigger_evals.score import mismatches, render, score, unstable


def mixed_cases() -> list[Case]:
    return [
        Case(query="review pull request 1", should_trigger=True, id="p1"),
        Case(query="review pull request 2", should_trigger=True, id="p2"),
        Case(query="merge pull request 1", should_trigger=False, id="n1"),
        Case(query="list pull requests", should_trigger=False, id="n2"),
    ]


def test_a_perfect_description_scores_one(spec) -> None:
    result = run(mixed_cases(), spec, ScriptedClient(["review"]), repeats=1, cache=None)
    s = score(result)
    assert (s.precision, s.recall, s.f1) == (1.0, 1.0, 1.0)
    assert mismatches(result) == []


def test_a_description_that_fires_on_everything_is_called_out(spec) -> None:
    """Perfect recall with zero true negatives is the trap this flag exists for."""
    result = run(mixed_cases(), spec, ScriptedClient(["pull"]), repeats=1, cache=None)
    s = score(result)
    assert s.recall == 1.0
    assert s.precision == 0.5
    assert s.fired_on_everything
    assert "fired on every case" in render(result)


def test_a_description_that_never_fires_is_called_out(spec) -> None:
    result = run(mixed_cases(), spec, ScriptedClient([]), repeats=1, cache=None)
    s = score(result)
    assert s.never_fired
    assert s.recall == 0.0
    assert "never fired" in render(result)


def test_mismatches_name_the_offending_queries(spec) -> None:
    result = run(mixed_cases(), spec, ScriptedClient(["pull"]), repeats=1, cache=None)
    flipped = {r.case.id for r in mismatches(result)}
    assert flipped == {"n1", "n2"}
    assert "fired but should not have" in render(result)


def test_threshold_changes_the_decision(spec) -> None:
    from conftest import AlternatingClient

    result = run(mixed_cases()[:1], spec, AlternatingClient(), repeats=4, cache=None)
    assert result.results[0].rate == 0.5
    assert score(result, threshold=0.5).true_positives == 1
    assert score(result, threshold=0.75).true_positives == 0


def test_unstable_cases_are_reported_separately_from_failures(spec) -> None:
    from conftest import AlternatingClient

    result = run(mixed_cases(), spec, AlternatingClient(), repeats=2, cache=None)
    assert len(unstable(result)) == 4
    assert "unstable across repeats" in render(result)


def test_render_shows_precision_and_recall_separately(spec) -> None:
    out = render(run(mixed_cases(), spec, ScriptedClient(["review"]), repeats=1, cache=None))
    assert "precision" in out and "recall" in out
    assert "of the times it fired" in out


def test_render_reports_the_model_and_repeat_count(spec) -> None:
    result = run(
        mixed_cases(), spec, ScriptedClient(["review"], model="m-1"), repeats=3, cache=None
    )
    out = render(result)
    assert "m-1" in out and "repeats:     3" in out
