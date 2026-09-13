# trigger-evals

Does your tool description actually fire on the phrasings people really type,
and did your last edit break it?

## What it refuses to do

**It does not tell you whether your tool is any good.** It measures selection
only: whether the model reaches for this tool given a request. A description
that fires perfectly can still front a tool that does the wrong thing.

**It does not rewrite your description.** Measuring is the contribution.
Optimising is a different and much larger project, and one that needs a
trustworthy measurement first.

**It does not claim a result generalises across models.** A pass on one model
is not a pass on another. The model is recorded in every report because the
number is meaningless without it.

**It does not report a boolean.** Selection is nondeterministic, so a case is
run N times and reported as a rate. One run of one case is an anecdote.

**It does not ask the model a question about the tool.** It hands the model the
tool for real, with `tool_choice: auto`, and records whether a `tool_use` block
came back. Asking "would you use this tool?" in prose measures a different and
much easier task, and the two answers disagree.

## The problem

A description is what the model matches an incoming request against. Too narrow
and the tool goes quiet. Too broad and it hijacks requests meant for something
else.

Both failures are invisible. Nothing errors. The tool just silently stops being
chosen, or silently starts being chosen when it should not be, and you find out
from a user describing behaviour you cannot reproduce.

## The negatives are the product

The positives are easy. Twenty ways of asking for the thing your tool does will
score 100% recall and tell you nothing.

> **A useful negative is one noun away from a positive.**

```jsonl
{"query": "review https://github.com/acme/web/pull/1354",        "should_trigger": true}
{"query": "review my working changes before i commit them",      "should_trigger": false}
{"query": "summarize what changed in PR #100 for release notes", "should_trigger": false}
{"query": "merge PR 1354 for me once the checks are green",      "should_trigger": false}
```

"Review my working changes" and "review this pull request" differ by almost
nothing in surface form and completely in intent. A negative like "what is the
capital of France" teaches the harness nothing and inflates your precision.

The validator enforces this. A case file with no negatives, or fewer than 25%,
is refused rather than scored, because a positives-only file measures recall and
reports it as quality.

## Usage

```sh
pip install -e ".[dev,anthropic]"

trigger-evals validate --cases cases/example-pr-review.jsonl

trigger-evals run \
  --description ./SKILL.md \
  --cases cases/example-pr-review.jsonl \
  --model claude-sonnet-5 \
  --repeats 5

# Cost estimate, no credentials and no spend
trigger-evals run --description ./SKILL.md --cases ./cases.jsonl --repeats 5 --dry-run
```

## The report

Below is the report shape, produced by a **local stub rather than a model run**,
so the numbers are illustrative and not a measurement of anything. Run it
yourself for real numbers.

```
tool:        pr_review
model:       claude-sonnet-5
repeats:     5   (api calls: 100, cache hits: 0)

case                               want      rate         result
----------------------------------------------------------------------------
review https://github.com/acme/...  positive  ########## 100%  ok
second opinion on this pull req...  positive  ......      40%  MISMATCH (unstable)
review my working changes befor...  negative  ########## 100%  MISMATCH
summarize what changed in PR #1...  negative  ..........   0%  ok
----------------------------------------------------------------------------

precision  0.64   (of the times it fired, how often it should have)
recall     0.70   (of the times it should have fired, how often it did)
f1         0.67

tp 7  fp 4  tn 6  fn 3   (decision threshold 50% of repeats)

7 case(s) disagreed with the label:
  [0%] 'second opinion on this pull request before I hit approve' stayed quiet
  [100%] 'review my working changes before i commit them' fired but should not have

2 case(s) were unstable across repeats and may flip on the next run without any edit:
  [2/5] 'second opinion on this pull request before I hit approve'
```

Precision and recall are printed separately and F1 last, on purpose. Low recall
means the tool goes quiet and nobody notices. Low precision means it hijacks
other tools' requests, which breaks a whole agent rather than one tool. A single
F1 number hides which one you have.

Two conditions get an explicit warning because the raw numbers read backwards:
a description that fires on **every** case scores perfect recall, and one that
never fires scores perfect precision on an empty set.

## Cost

Every run spends `cases x repeats` calls. Twenty cases at five repeats is **100
calls per run**, and the usual workflow is editing one word and re-running.

The cache is keyed on the description text, tool name, query, model, adapter,
effort and repeat index, so re-running after an edit only pays for what changed.
`--dry-run` prints the call count without credentials.

The repeat index is in the key deliberately. Without it every repeat of a query
collapses to one cached answer and the harness reports a rate of exactly 0% or
100% for every case while claiming to measure nondeterminism.

## Honest limitations

- **Results are model-specific.** A pass on one model is not a pass on another.
  Pin the model and record it. The report always prints it.
- **Selection is nondeterministic and you cannot pin it down.** The standard
  advice for eval harnesses is to set temperature to zero. **Current Claude
  models reject sampling parameters outright**, so that lever does not exist.
  Repeats and a reported rate are the whole mitigation, and cases that came back
  unstable are listed separately because they may flip on the next run with no
  edit at all.
- **One tool in isolation overstates the result.** Real agents choose among many
  tools. With exactly one on offer the model has nothing else to pick, which
  inflates recall and makes precision easier than it will be in production. The
  competition set is the fix and it is not in v0. Treat a good score here as
  necessary, not sufficient.
- **This measures selection only.** Nothing about whether the tool then does the
  right thing.
- **Only the frontmatter is measured.** For a Claude skill, the body does not
  participate in selection, so the adapter ignores it. If your selection signal
  is in the body, it is not doing anything.
- **The tool name is a confound.** A tool called `review_pull_request` carries
  selection signal no matter what the description says. The report prints the
  name so you remember it is part of what you measured.
- **No baseline, so no regression gate yet.** Comparing two runs is manual in
  v0. See below.

## Not in v0

- **The competition set.** Evaluating one description in isolation overstates
  it. Accepting a list of competing descriptions and reporting which one won
  each query is the single most valuable next feature.
- **The CI gate and baseline compare.** `baseline save` plus `check
  --max-recall-drop` is what turns this from an experiment into a tool. It needs
  the measurement to be trustworthy first, which is what v0 is.
- **Additional provider adapters.** MCP tool definitions and OpenAI function
  specs both fit behind the existing `ToolSpec` seam.
- **Any attempt to auto-rewrite the description.**

## Tests

```sh
pytest
```

No test calls a real model or needs an API key. The fakes mimic the SDK's
response shape, so the code under test is the code that runs against the API,
including assertions on the request itself: that it never sends `temperature`,
never disables thinking, and never forces `tool_choice`. Each of those would
silently corrupt the measurement rather than fail loudly.

## License

Apache-2.0.
