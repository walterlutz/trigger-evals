"""Scoring.

Precision and recall are reported separately and F1 last, because the two
failures they describe are not interchangeable. Low recall means the tool goes
quiet and the user notices nothing except that it never helps. Low precision
means the tool hijacks requests meant for something else, which is the failure
that breaks a whole agent rather than one tool. F1 hides which one you have.
"""

from __future__ import annotations

from dataclasses import dataclass

from .runner import CaseResult, RunResult

DEFAULT_THRESHOLD = 0.5


@dataclass(frozen=True)
class Scores:
    true_positives: int
    false_positives: int
    true_negatives: int
    false_negatives: int
    threshold: float

    @property
    def precision(self) -> float:
        denominator = self.true_positives + self.false_positives
        return self.true_positives / denominator if denominator else 0.0

    @property
    def recall(self) -> float:
        denominator = self.true_positives + self.false_negatives
        return self.true_positives / denominator if denominator else 0.0

    @property
    def f1(self) -> float:
        p, r = self.precision, self.recall
        return 2 * p * r / (p + r) if (p + r) else 0.0

    @property
    def fired_on_everything(self) -> bool:
        """A description matching every query scores perfect recall.

        Worth naming explicitly, because the recall number alone looks like a
        triumph and this is the single most common way to misread the report.
        """
        return self.false_negatives == 0 and self.true_negatives == 0 and self.false_positives > 0

    @property
    def never_fired(self) -> bool:
        return self.true_positives == 0 and self.false_positives == 0


def score(run: RunResult, threshold: float = DEFAULT_THRESHOLD) -> Scores:
    tp = fp = tn = fn = 0
    for result in run.results:
        predicted = result.decision(threshold)
        actual = result.case.should_trigger
        if predicted and actual:
            tp += 1
        elif predicted and not actual:
            fp += 1
        elif not predicted and actual:
            fn += 1
        else:
            tn += 1
    return Scores(tp, fp, tn, fn, threshold)


def mismatches(run: RunResult, threshold: float = DEFAULT_THRESHOLD) -> list[CaseResult]:
    """Cases whose outcome disagrees with the label."""
    return [r for r in run.results if r.decision(threshold) != r.case.should_trigger]


def unstable(run: RunResult) -> list[CaseResult]:
    """Cases where repeats disagreed with one another.

    These are the cases most likely to flip on the next run without anyone
    touching the description, so they deserve to be named separately from
    outright failures.
    """
    return [r for r in run.results if r.unstable]


def _bar(rate: float, width: int = 10) -> str:
    filled = round(rate * width)
    return "#" * filled + "." * (width - filled)


def render(run: RunResult, threshold: float = DEFAULT_THRESHOLD) -> str:
    scores = score(run, threshold)
    lines: list[str] = [
        f"tool:        {run.spec.name}",
        f"description: {run.spec.source}",
        f"model:       {run.model}",
        f"repeats:     {run.repeats}"
        + (f"   (api calls: {run.api_calls}, cache hits: {run.cache_hits})"),
        "",
        f"{'case':<34} {'want':<9} {'rate':<12} result",
        "-" * 76,
    ]

    for result in run.results:
        predicted = result.decision(threshold)
        ok = predicted == result.case.should_trigger
        mark = "ok" if ok else "MISMATCH"
        if result.unstable:
            mark += " (unstable)"
        query = result.case.query
        if len(query) > 32:
            query = query[:31] + "..."
        lines.append(
            f"{query:<34} {result.case.label:<9} {_bar(result.rate)} {result.rate:>4.0%}  {mark}"
        )

    lines.extend(
        [
            "-" * 76,
            "",
            f"precision  {scores.precision:.2f}   "
            f"(of the times it fired, how often it should have)",
            f"recall     {scores.recall:.2f}   "
            f"(of the times it should have fired, how often it did)",
            f"f1         {scores.f1:.2f}",
            "",
            f"tp {scores.true_positives}  fp {scores.false_positives}  "
            f"tn {scores.true_negatives}  fn {scores.false_negatives}"
            f"   (decision threshold {threshold:.0%} of repeats)",
        ]
    )

    flipped = mismatches(run, threshold)
    if flipped:
        lines.append("")
        lines.append(f"{len(flipped)} case(s) disagreed with the label:")
        for result in flipped:
            direction = (
                "fired but should not have" if result.decision(threshold) else "stayed quiet"
            )
            lines.append(f"  [{result.rate:.0%}] {result.case.query!r} {direction}")

    shaky = unstable(run)
    if shaky:
        lines.append("")
        lines.append(
            f"{len(shaky)} case(s) were unstable across repeats and may flip on the "
            "next run without any edit:"
        )
        for result in shaky:
            lines.append(f"  [{result.triggers}/{result.repeats}] {result.case.query!r}")

    if scores.fired_on_everything:
        lines.append("")
        lines.append(
            "WARNING: this description fired on every case, including the negatives. "
            "Recall of 1.00 here means it matches everything, not that it is good."
        )
    if scores.never_fired:
        lines.append("")
        lines.append("WARNING: this description never fired. The tool would be dead in practice.")

    return "\n".join(lines)
