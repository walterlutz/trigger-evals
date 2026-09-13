# Rationale

Why the harness is built this way, so a later change does not quietly turn a
measurement into a number that only looks like one.

## The governing constraint: a measurement you cannot trust is worse than none

Every decision here follows from one risk. This tool produces numbers, people
act on numbers, and a harness that reports 0.94 for the wrong reason is more
dangerous than one that reports nothing, because nobody re-checks a number that
looks fine.

Most of what follows is about closing paths to a plausible wrong number.

## Why the tool is presented for real instead of asked about

The obvious implementation asks the model, in prose, "here is a tool
description and a user request, would you use this tool?" It is cheaper, it
parses trivially, and it measures the wrong thing.

That question is a reading-comprehension task. Tool selection is a different
task, performed under different conditions, with the description rendered into
a tool block rather than quoted in a prompt. The two answers do not agree, and
the prose version is systematically more generous because the model's attention
has been pointed directly at the question.

So the harness hands the model an actual tool with `tool_choice: auto` and
records whether a `tool_use` block naming it came back.

## Three request-shape decisions that would each corrupt the result silently

These have tests asserting the request, not just the response, because each
failure produces a plausible number rather than an error.

**No `temperature`.** Current Claude models reject sampling parameters with a
400. The standard eval-harness practice of pinning temperature to zero is not
available at all. This is worth stating plainly because the instinct to add it
back is strong, and on an older model it would succeed, quietly making results
from two runs incomparable.

**Thinking stays on.** Disabling thinking is the obvious cost saving, and on
current Opus models it can cause the model to write a tool call into its
visible text instead of emitting a `tool_use` block. The call never happens,
nothing errors, and this harness records a non-trigger. The report would show a
recall drop and a user would go edit a description that was never the problem.
`--effort low` is the correct way to spend less.

**`tool_choice` stays `auto`.** Forcing tool use makes every case trigger.
Recall goes to 1.00, precision goes to the base rate of positives in the case
file, and the report looks like a strong result.

## Why a case file with no negatives is refused rather than scored

A positives-only file measures recall and reports it as quality. It cannot
detect the failure that matters most: a description so broad it fires on
everything, which scores perfectly on positives while breaking every other tool
in the agent.

Refusing is deliberate. Scoring it with a warning would mean the number still
gets copied into a slide.

The 25% floor is a floor, not a target. The README recommends half, and the
example file is exactly half.

## Why the repeat index is part of the cache key

Without it, every repeat of the same query hashes to the same entry. The first
call is made, the remaining N-1 are served from cache, and every case reports a
rate of exactly 0% or 100%.

The harness would look like it was measuring nondeterminism. The instability
report would be permanently empty. The bug is invisible in the output, which is
why it has its own test with the reason written into the test name.

## Why unstable cases are reported separately from failures

A case that triggered 2 times out of 5 is not the same problem as one that
never triggered. The first will flip the next time anyone runs the suite,
without any edit, and chasing it as a description bug wastes an afternoon.

Naming them separately is what makes the nondeterminism limitation actionable
rather than just disclosed.

## Why precision and recall are printed separately, and F1 last

They describe failures that are not interchangeable.

Low recall: the tool goes quiet. The user notices nothing except that it never
seems to help. Annoying, contained.

Low precision: the tool hijacks requests meant for other tools. That breaks the
whole agent, and the symptom appears in a tool nobody edited.

F1 averages them into one number and hides which one you have. It is printed
because people ask for it, and it is printed last.

## Why two conditions get an explicit warning

A description that fires on **every** case scores recall 1.00. Read quickly,
that is the best possible result. It is in fact the worst: the description
matches everything and is doing no selection at all.

A description that never fires scores precision on an empty set.

Both are common outcomes of a bad edit and both read backwards in the raw
numbers, so the report says so in words.

## Why only the frontmatter is measured

For a Claude skill, only the frontmatter participates in selection. The body is
read after the skill has already been chosen.

The adapter therefore ignores the body entirely. This is not a simplification
to revisit later: measuring the body would measure something the model does not
see at selection time, and would make a description look better or worse than it
is based on text that cannot affect the outcome.

## Why the tool name is printed in every report

A tool named `review_pull_request` carries selection signal regardless of what
the description says. Someone measuring a description edit is really measuring
name plus description, and if the name is doing the work, description edits will
seem to have oddly little effect.

Printing it does not solve the confound. It keeps the reader aware of it.

## Why the competition set is not in v0

It is the most valuable missing feature and it is still not in v0.

Evaluating one description in isolation overstates it, because a real agent
chooses among many tools and the model here has nothing else to pick. That
inflates recall and flatters precision.

Building it means accepting N descriptions, deciding how to present them, and
reporting which won each query, which is a larger design problem than it first
appears: the presentation order alone is a confound worth controlling for.

v0's job is a measurement that is honest about being a lower bound. The README
says "necessary, not sufficient" and means it.

## Why the CI gate is not in v0 either

`baseline save` and `check --max-recall-drop` are what turn this from an
experiment into a tool, and they are the natural next thing to build.

They are not first because a regression gate over an untrustworthy measurement
automates acting on noise. Given the instability this harness exists to
document, a naive gate would fail builds on cases that flipped for no reason,
and the fix everyone reaches for is raising the threshold until it stops firing,
which leaves a gate that cannot detect anything.

The measurement comes first. The gate over it is a small change once the rate
and instability reporting can be trusted.
