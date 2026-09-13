"""Provider adapters.

An adapter turns whatever format a description lives in into a ToolSpec, which
is what the runner presents to the model. One adapter ships in v0: Claude skill
frontmatter. The indirection exists so that adding an MCP tool definition or an
OpenAI function spec later is a new file rather than a rewrite.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ToolSpec:
    """A tool as the model will see it.

    `description` is the thing under test. `name` and `input_schema` matter
    because the model sees them too: a tool named `review_pull_request` carries
    selection signal no matter what the description says, which is why the
    report prints the name alongside the scores.
    """

    name: str
    description: str
    input_schema: dict | None = None
    source: str = "<spec>"

    def as_tool_param(self) -> dict:
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.input_schema
            or {
                "type": "object",
                "properties": {
                    "request": {
                        "type": "string",
                        "description": "The user's request, restated.",
                    }
                },
                "required": ["request"],
            },
        }
