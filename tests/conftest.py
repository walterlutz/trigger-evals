"""Fakes.

No test calls a real model. Every fake here mimics the shape the SDK returns,
so the code under test is the same code that runs against the API.
"""

from __future__ import annotations

from dataclasses import dataclass

import pytest

from trigger_evals.adapters import ToolSpec


@dataclass
class FakeBlock:
    type: str
    name: str | None = None
    text: str | None = None


@dataclass
class FakeResponse:
    content: list[FakeBlock]


class FakeMessages:
    """Stands in for client.messages, recording what it was asked."""

    def __init__(self, decide):
        self._decide = decide
        self.calls: list[dict] = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        query = kwargs["messages"][0]["content"]
        tool_name = kwargs["tools"][0]["name"]
        if self._decide(query):
            return FakeResponse([FakeBlock(type="tool_use", name=tool_name)])
        return FakeResponse([FakeBlock(type="text", text="I can answer directly.")])


class FakeSDK:
    def __init__(self, decide):
        self.messages = FakeMessages(decide)


class ScriptedClient:
    """A TriggerClient that fires on queries containing any of `fires_on`."""

    def __init__(self, fires_on: list[str], model: str = "fake-model"):
        self.fires_on = [s.lower() for s in fires_on]
        self.model = model
        self.calls = 0

    def did_trigger(self, spec: ToolSpec, query: str) -> bool:
        self.calls += 1
        return any(token in query.lower() for token in self.fires_on)


class AlternatingClient:
    """Fires on every other call, to exercise the unstable-case reporting."""

    def __init__(self, model: str = "fake-model"):
        self.model = model
        self.calls = 0

    def did_trigger(self, spec: ToolSpec, query: str) -> bool:
        self.calls += 1
        return self.calls % 2 == 0


@pytest.fixture
def spec() -> ToolSpec:
    return ToolSpec(name="pr_review", description="Review a pull request.")
