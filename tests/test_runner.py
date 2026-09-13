"""The runner, including the request shape sent to the API."""

from __future__ import annotations

import pytest

from conftest import AlternatingClient, FakeSDK, ScriptedClient
from trigger_evals.cache import Cache
from trigger_evals.cases import Case
from trigger_evals.runner import AnthropicClient, run


def cases() -> list[Case]:
    return [
        Case(query="review pull request 12", should_trigger=True, id="a"),
        Case(query="merge pull request 12", should_trigger=False, id="b"),
    ]


def test_repeats_are_all_executed(spec) -> None:
    client = ScriptedClient(["review"])
    result = run(cases(), spec, client, repeats=5, cache=None)
    assert client.calls == 10
    assert result.api_calls == 10


def test_rate_reflects_disagreement_across_repeats(spec) -> None:
    result = run(cases()[:1], spec, AlternatingClient(), repeats=4, cache=None)
    assert result.results[0].rate == 0.5
    assert result.results[0].unstable


def test_a_consistent_case_is_not_unstable(spec) -> None:
    result = run(cases(), spec, ScriptedClient(["review"]), repeats=3, cache=None)
    assert not any(r.unstable for r in result.results)


def test_repeats_must_be_positive(spec) -> None:
    with pytest.raises(ValueError, match="at least 1"):
        run(cases(), spec, ScriptedClient([]), repeats=0)


# --- cache ---------------------------------------------------------------


def test_cache_prevents_a_second_run_from_spending(tmp_path, spec) -> None:
    cache = Cache(tmp_path / "c")
    first = run(cases(), spec, ScriptedClient(["review"]), repeats=3, cache=cache)
    assert first.api_calls == 6

    second_client = ScriptedClient(["review"])
    second = run(cases(), spec, second_client, repeats=3, cache=Cache(tmp_path / "c"))
    assert second.api_calls == 0
    assert second_client.calls == 0


def test_editing_the_description_invalidates_the_cache(tmp_path, spec) -> None:
    from dataclasses import replace

    cache_dir = tmp_path / "c"
    run(cases(), spec, ScriptedClient(["review"]), repeats=1, cache=Cache(cache_dir))
    edited = replace(spec, description=spec.description + " Now with more words.")
    client = ScriptedClient(["review"])
    result = run(cases(), edited, client, repeats=1, cache=Cache(cache_dir))
    assert result.api_calls == 2, "an edited description must not reuse cached answers"


def test_repeat_index_is_part_of_the_cache_key(tmp_path, spec) -> None:
    """Without this, every repeat collapses to one cached answer.

    The harness would then report a rate of exactly 0% or 100% for every case
    while claiming to measure nondeterminism.
    """
    cache = Cache(tmp_path / "c")
    result = run(cases()[:1], spec, AlternatingClient(), repeats=4, cache=cache)
    assert result.api_calls == 4
    assert result.results[0].rate == 0.5


def test_corrupt_cache_entry_is_a_miss_not_a_crash(tmp_path, spec) -> None:
    cache_dir = tmp_path / "c"
    run(cases(), spec, ScriptedClient(["review"]), repeats=1, cache=Cache(cache_dir))
    for entry in cache_dir.glob("*.json"):
        entry.write_text("{ truncated")
    result = run(cases(), spec, ScriptedClient(["review"]), repeats=1, cache=Cache(cache_dir))
    assert result.api_calls == 2


def test_no_cache_directory_means_no_caching(spec) -> None:
    cache = Cache(None, enabled=False)
    result = run(cases(), spec, ScriptedClient(["review"]), repeats=2, cache=cache)
    assert result.api_calls == 4


# --- the request shape sent to the API -----------------------------------


def test_trigger_is_detected_from_a_tool_use_block(spec) -> None:
    sdk = FakeSDK(lambda q: "review" in q)
    client = AnthropicClient(model="claude-sonnet-5", client=sdk)
    assert client.did_trigger(spec, "review pull request 12") is True
    assert client.did_trigger(spec, "merge pull request 12") is False


def test_request_never_sends_temperature(spec) -> None:
    """Current models reject sampling parameters with a 400.

    The usual eval-harness advice to pin temperature to zero is simply not
    available, which is why repeats exist.
    """
    sdk = FakeSDK(lambda q: True)
    AnthropicClient(client=sdk).did_trigger(spec, "q")
    sent = sdk.messages.calls[0]
    assert "temperature" not in sent
    assert "top_p" not in sent
    assert "top_k" not in sent


def test_request_does_not_disable_thinking(spec) -> None:
    """Disabling thinking can make a model write a tool call as visible text.

    The call never happens, nothing errors, and this harness would record a
    non-trigger: a measurement artifact reported as a description failure.
    """
    sdk = FakeSDK(lambda q: True)
    AnthropicClient(client=sdk).did_trigger(spec, "q")
    assert "thinking" not in sdk.messages.calls[0]


def test_tool_choice_is_auto_not_forced(spec) -> None:
    """Forcing tool use would make every case trigger and every score meaningless."""
    sdk = FakeSDK(lambda q: True)
    AnthropicClient(client=sdk).did_trigger(spec, "q")
    assert sdk.messages.calls[0]["tool_choice"] == {"type": "auto"}


def test_effort_is_passed_inside_output_config(spec) -> None:
    sdk = FakeSDK(lambda q: True)
    AnthropicClient(client=sdk, effort="low").did_trigger(spec, "q")
    assert sdk.messages.calls[0]["output_config"] == {"effort": "low"}


def test_effort_is_absent_when_not_requested(spec) -> None:
    sdk = FakeSDK(lambda q: True)
    AnthropicClient(client=sdk).did_trigger(spec, "q")
    assert "output_config" not in sdk.messages.calls[0]


def test_a_tool_use_block_for_a_different_tool_is_not_a_trigger(spec) -> None:
    from conftest import FakeBlock, FakeResponse

    class OtherToolSDK:
        class messages:
            calls: list = []

            @staticmethod
            def create(**kwargs):
                return FakeResponse([FakeBlock(type="tool_use", name="something_else")])

    assert AnthropicClient(client=OtherToolSDK()).did_trigger(spec, "q") is False
