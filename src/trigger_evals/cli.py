"""Command line entry point."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence

from . import cases as cases_mod
from .adapters import claude_skill
from .cache import DEFAULT_DIR, Cache
from .runner import AnthropicClient, run
from .score import DEFAULT_THRESHOLD, render

ADAPTERS = {"claude-skill": claude_skill}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="trigger-evals",
        description=(
            "Measure whether a tool description fires on the phrasings people "
            "really type, and whether your last edit broke it."
        ),
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    run_cmd = subparsers.add_parser("run", help="run a case file against a model")
    run_cmd.add_argument("--description", required=True, help="path to a SKILL.md")
    run_cmd.add_argument("--cases", required=True, help="path to a .jsonl case file")
    run_cmd.add_argument("--model", default="claude-sonnet-5")
    run_cmd.add_argument("--repeats", type=int, default=1)
    run_cmd.add_argument("--adapter", default="claude-skill", choices=sorted(ADAPTERS))
    run_cmd.add_argument(
        "--effort",
        default=None,
        choices=["low", "medium", "high", "xhigh", "max"],
        help="model effort level; lower is cheaper and may change results",
    )
    run_cmd.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    run_cmd.add_argument("--cache-dir", default=str(DEFAULT_DIR))
    run_cmd.add_argument("--no-cache", action="store_true")
    run_cmd.add_argument(
        "--dry-run",
        action="store_true",
        help="validate inputs and report the call count without spending anything",
    )

    validate = subparsers.add_parser("validate", help="check a case file without calling a model")
    validate.add_argument("--cases", required=True)
    return parser


def _cmd_validate(args) -> int:
    loaded = cases_mod.load(args.cases)
    print(f"{args.cases}: ok")
    print(f"  {cases_mod.summarise(loaded)}")
    return 0


def _cmd_run(args) -> int:
    adapter = ADAPTERS[args.adapter]
    spec = adapter.load(args.description)
    loaded = cases_mod.load(args.cases)

    if args.repeats < 1:
        print("trigger-evals: --repeats must be at least 1", file=sys.stderr)
        return 2

    total = len(loaded) * args.repeats
    if args.dry_run:
        print(f"tool:        {spec.name}")
        print(f"description: {spec.source}")
        print(f"cases:       {cases_mod.summarise(loaded)}")
        print(f"model:       {args.model}")
        print(f"repeats:     {args.repeats}")
        print(f"would make up to {total} API call(s) before cache hits.")
        return 0

    cache = Cache(None if args.no_cache else args.cache_dir, enabled=not args.no_cache)
    client = AnthropicClient(model=args.model, effort=args.effort)
    result = run(
        loaded,
        spec,
        client,
        repeats=args.repeats,
        cache=cache,
        adapter=args.adapter,
        effort=args.effort,
    )
    print(render(result, args.threshold))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "validate":
            return _cmd_validate(args)
        return _cmd_run(args)
    except (cases_mod.CaseError, claude_skill.AdapterError) as exc:
        print(f"trigger-evals: {exc}", file=sys.stderr)
        return 2
    except ImportError as exc:
        print(f"trigger-evals: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
