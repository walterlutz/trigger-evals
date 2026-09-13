"""On-disk response cache.

Every run costs cases x repeats API calls. Twenty cases at five repeats is a
hundred calls, and the common workflow is editing one word of a description and
re-running, which should not re-pay for the cases that did not change.

The key covers everything that can change the answer: the description text, the
tool name, the query, the model, the adapter, the effort level, and the repeat
index. The repeat index is in the key on purpose. Without it every repeat of a
query would collapse to one cached answer, and the harness would report a
trigger rate of exactly 0.0 or 1.0 for every case while claiming to measure
nondeterminism.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

DEFAULT_DIR = Path(".trigger-evals-cache")


def key_for(
    *,
    description: str,
    tool_name: str,
    query: str,
    model: str,
    adapter: str,
    effort: str | None,
    repeat: int,
) -> str:
    payload = json.dumps(
        {
            "description": description,
            "tool_name": tool_name,
            "query": query,
            "model": model,
            "adapter": adapter,
            "effort": effort,
            "repeat": repeat,
            "v": 1,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class Cache:
    def __init__(self, directory: str | Path | None = DEFAULT_DIR, enabled: bool = True):
        self.enabled = enabled and directory is not None
        self.directory = Path(directory) if directory is not None else None
        self.hits = 0
        self.misses = 0

    def get(self, key: str) -> bool | None:
        if not self.enabled or self.directory is None:
            return None
        path = self.directory / f"{key}.json"
        if not path.exists():
            self.misses += 1
            return None
        try:
            value = json.loads(path.read_text(encoding="utf-8"))["triggered"]
        except (json.JSONDecodeError, KeyError, OSError):
            # A corrupt entry is a cache miss, never a crash and never a
            # silently wrong answer.
            self.misses += 1
            return None
        self.hits += 1
        return bool(value)

    def put(self, key: str, triggered: bool) -> None:
        if not self.enabled or self.directory is None:
            return
        self.directory.mkdir(parents=True, exist_ok=True)
        path = self.directory / f"{key}.json"
        path.write_text(json.dumps({"triggered": bool(triggered)}), encoding="utf-8")

    @property
    def calls_saved(self) -> int:
        return self.hits
