"""The labelled case file.

JSONL, one object per line, with `query` and `should_trigger`. Optional `id`
and `note`.

The positives are easy to write and nearly worthless on their own. A case file
of twenty ways to ask for the thing the tool does will score 100% recall and
tell you nothing about whether the description hijacks requests meant for
something else. **The negatives are the product**, and the validator enforces
enough of them that a case file cannot quietly become a positives-only set.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

# Below this share of negatives, a case file measures recall and calls it
# quality. The number is a floor, not a target: half is the recommendation.
MIN_NEGATIVE_SHARE = 0.25
MIN_CASES = 4


class CaseError(ValueError):
    """Raised when a case file cannot be trusted as a measurement."""


@dataclass(frozen=True)
class Case:
    query: str
    should_trigger: bool
    id: str
    note: str = ""

    @property
    def label(self) -> str:
        return "positive" if self.should_trigger else "negative"


def _parse_line(raw: str, path: Path, lineno: int, seen: set[str]) -> Case:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CaseError(f"{path}:{lineno}: not valid JSON: {exc}") from None

    if not isinstance(data, dict):
        raise CaseError(f"{path}:{lineno}: expected a JSON object")

    query = data.get("query")
    if not isinstance(query, str) or not query.strip():
        raise CaseError(f"{path}:{lineno}: `query` must be a non-empty string")

    should_trigger = data.get("should_trigger")
    if not isinstance(should_trigger, bool):
        raise CaseError(
            f"{path}:{lineno}: `should_trigger` must be true or false, "
            f"got {type(should_trigger).__name__}. A missing label is not a negative."
        )

    case_id = str(data.get("id") or f"{path.stem}:{lineno}")
    if case_id in seen:
        raise CaseError(f"{path}:{lineno}: duplicate case id {case_id!r}")
    seen.add(case_id)

    return Case(
        query=query.strip(),
        should_trigger=should_trigger,
        id=case_id,
        note=str(data.get("note") or ""),
    )


def load(path: str | Path) -> list[Case]:
    """Read and validate a case file."""
    path = Path(path)
    try:
        raw_text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        raise CaseError(f"no such case file: {path}") from None

    cases: list[Case] = []
    seen: set[str] = set()
    for lineno, raw in enumerate(raw_text.splitlines(), start=1):
        if not raw.strip() or raw.lstrip().startswith("//"):
            continue
        cases.append(_parse_line(raw, path, lineno, seen))

    validate(cases, str(path))
    return cases


def validate(cases: list[Case], source: str = "<cases>") -> None:
    """Refuse a case file that cannot measure what it claims to measure."""
    if len(cases) < MIN_CASES:
        raise CaseError(f"{source}: {len(cases)} case(s) is too few to mean anything")

    negatives = [c for c in cases if not c.should_trigger]
    if not negatives:
        raise CaseError(
            f"{source}: no negative cases. A positives-only file measures recall and "
            "reports it as quality. It cannot detect a description that fires on "
            "everything, which scores perfectly here and breaks every other tool."
        )

    share = len(negatives) / len(cases)
    if share < MIN_NEGATIVE_SHARE:
        raise CaseError(
            f"{source}: only {len(negatives)}/{len(cases)} cases are negative "
            f"({share:.0%}). At least {MIN_NEGATIVE_SHARE:.0%} is required and half "
            "is the recommendation."
        )

    queries = [c.query.strip().lower() for c in cases]
    duplicates = {q for q in queries if queries.count(q) > 1}
    if duplicates:
        example = sorted(duplicates)[0]
        raise CaseError(f"{source}: duplicate query text, e.g. {example!r}")


def summarise(cases: list[Case]) -> str:
    positives = sum(1 for c in cases if c.should_trigger)
    negatives = len(cases) - positives
    return f"{len(cases)} cases: {positives} positive, {negatives} negative"
