"""Running a case file against a model.

The measurement is the real thing: the tool is handed to the model as an actual
tool, with `tool_choice: auto`, and the harness records whether the model
emitted a `tool_use` block naming it. Asking a model "would you use this tool?"
in prose measures a different and much easier task, and the two answers do not
agree.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from .adapters import ToolSpec
from .cache import Cache, key_for
from .cases import Case

# Deliberately minimal. A system prompt that coaches the model toward or away
# from tool use would be measuring the prompt, not the description. The one
# instruction present says that not calling a tool is acceptable, which
# counteracts the single-tool artifact described in the README: with exactly one
# tool on offer and nothing else to choose, a model leans toward using it.
DEFAULT_SYSTEM = (
    "You are an assistant deciding how to handle a user's request. "
    "Use a tool only if it is genuinely the right fit for what was asked. "
    "If no tool fits, answer directly without calling one."
)


class TriggerClient(Protocol):
    """Anything that can answer: did this description fire on this query?"""

    model: str

    def did_trigger(self, spec: ToolSpec, query: str) -> bool: ...


@dataclass
class CaseResult:
    case: Case
    triggers: int
    repeats: int

    @property
    def rate(self) -> float:
        return self.triggers / self.repeats if self.repeats else 0.0

    def decision(self, threshold: float = 0.5) -> bool:
        return self.rate >= threshold

    @property
    def unstable(self) -> bool:
        """True when repeats disagreed with each other."""
        return 0 < self.triggers < self.repeats


@dataclass
class RunResult:
    spec: ToolSpec
    model: str
    repeats: int
    results: list[CaseResult]
    cache_hits: int = 0
    api_calls: int = 0


def run(
    cases: Sequence[Case],
    spec: ToolSpec,
    client: TriggerClient,
    *,
    repeats: int = 1,
    cache: Cache | None = None,
    adapter: str = "claude-skill",
    effort: str | None = None,
) -> RunResult:
    if repeats < 1:
        raise ValueError("repeats must be at least 1")

    results: list[CaseResult] = []
    api_calls = 0

    for case in cases:
        triggers = 0
        for repeat in range(repeats):
            cached = None
            key = None
            if cache is not None:
                key = key_for(
                    description=spec.description,
                    tool_name=spec.name,
                    query=case.query,
                    model=client.model,
                    adapter=adapter,
                    effort=effort,
                    repeat=repeat,
                )
                cached = cache.get(key)

            if cached is None:
                triggered = client.did_trigger(spec, case.query)
                api_calls += 1
                if cache is not None and key is not None:
                    cache.put(key, triggered)
            else:
                triggered = cached

            triggers += int(triggered)
        results.append(CaseResult(case=case, triggers=triggers, repeats=repeats))

    return RunResult(
        spec=spec,
        model=client.model,
        repeats=repeats,
        results=results,
        cache_hits=cache.hits if cache else 0,
        api_calls=api_calls,
    )


class AnthropicClient:
    """Presents the description as a real tool and records whether it fired.

    Notes on the request shape, each of which is load bearing:

    * No `temperature`. Current models reject sampling parameters outright, so
      the usual "pin temperature to zero" advice for eval harnesses is not
      available. Repeats and a reported rate are the substitute, not a
      convenience.
    * Thinking is left on. Disabling it can cause a model to write a tool call
      into its visible text instead of emitting a `tool_use` block. The call
      never happens, no error is raised, and this harness would score it as a
      non-trigger: a measurement artifact reported as a description failure.
      Use `effort` to control spend instead.
    * `tool_choice` is `auto`. Forcing tool use would make every case trigger
      and the harness would report perfect recall and undefined precision.
    """

    def __init__(
        self,
        model: str = "claude-sonnet-5",
        *,
        client=None,
        system: str = DEFAULT_SYSTEM,
        max_tokens: int = 2048,
        effort: str | None = None,
    ):
        self.model = model
        self.system = system
        self.max_tokens = max_tokens
        self.effort = effort
        if client is not None:
            self._client = client
        else:  # pragma: no cover - requires the optional dependency and a key
            try:
                import anthropic
            except ImportError:
                raise ImportError(
                    "the anthropic package is not installed. "
                    'Install it with: pip install "trigger-evals[anthropic]"'
                ) from None
            self._client = anthropic.Anthropic()

    def did_trigger(self, spec: ToolSpec, query: str) -> bool:
        kwargs: dict = {
            "model": self.model,
            "max_tokens": self.max_tokens,
            "system": self.system,
            "tools": [spec.as_tool_param()],
            "tool_choice": {"type": "auto"},
            "messages": [{"role": "user", "content": query}],
        }
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}

        response = self._client.messages.create(**kwargs)
        return any(
            getattr(block, "type", None) == "tool_use" and getattr(block, "name", None) == spec.name
            for block in response.content
        )
