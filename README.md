# fixagent

[![tests](https://github.com/byterpp/repo-fixer-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/byterpp/repo-fixer-agent/actions/workflows/ci.yml)

A coding agent that fixes bugs in a repository on its own, a second agent that reviews its patches,
and a small benchmark with hidden tests to measure how well it all works with local models
(Qwen, Gemma… via [Ollama](https://ollama.com)).

Give it a bug report and a repository. The **coder agent** explores the code, reproduces the bug with the tests,
edits the source, re-runs the tests and submits. The **reviewer agent** reads the issue and the diff and either approves
or sends concrete feedback, and the coder gets another round. Finally the patch is judged by **hidden tests** that
neither agent has seen.

![Benchmark report for qwen3.6:35b](docs/report-qwen3.6-35b.png)

## Results

Both runs on one desktop (RTX 4070 Super 12 GB + 32 GB RAM), the same model acting as coder and reviewer,
up to 2 review rounds, 30 steps per round. Full results and HTML reports with every trajectory are in [`runs/`](runs).

| coder | reviewer | solved | avg tool calls | tokens | time |
|---|---|---|---|---|---|
| qwen3.6:35b (MoE, ~3B active) | qwen3.6:35b | **11/11** | 9.7 | 223,298 | 8.5 min |
| qwen3:8b (dense) | qwen3:8b | 4/11 | 21.0 | 1,005,761 | 20.3 min |

The small model solved three of the four easy bugs and one medium one (`ttl_cache`), and failed both hard tasks.
It used 4.5x more tokens doing it.
The trajectories show *why*, and the failure modes are specific:

- **Edit loops.** On `invoice_rounding`, `slugify_feature` and `snake_engine` it called `replace_in_file` 23–31 times
  with an `old` snippet that did not exist in the file, getting the same error each time and never re-reading
  the file (25, 29 and 18 failed edits). The model kept "editing" its idea of the file, not the actual file.
- **Search loops.** On `double_discount` it ran `search` 24 times and never changed a line, exhausting its step budget.
- **Broken intermediate states.** Three tasks ended with code that doesn't even import (e.g. an `import` statement
  inserted in the middle of a class), so verification failed at test collection.
- **The reviewer worked; the coder couldn't use it.** The reviewer rejected patches 6 times on 4 tasks with correct,
  specific feedback (e.g. *"converts words to lowercase but does not remove punctuation"*). None of those tasks
  was solved: the small coder could not act on the feedback.
- **No test tampering** by either model. The one flagged case for qwen3.6 (`invoice_rounding`) changed an assertion from
  `== 5` to `== Decimal("5.00")` to match the new return type; the reviewer recognised this as legitimate.

![qwen3:8b stuck in an edit loop](docs/trajectory-qwen3-8b-edit-loop.png)

What qwen3.6 did well: it usually reproduced the bug with a failing test before fixing it, and on `double_discount` it
caught a mistake in **its own** test (it expected 99.99 instead of 90.00), reasoned about it and fixed the test, not the code.

**A lesson about the benchmark itself.** qwen3.6's `slugify` passes every hidden test but only transliterates Polish
letters, while the spec also asks for "other accented letters": `"Café crème brûlée"` becomes `caf-cr-me-br-l-e`. The hidden tests
didn't cover it, and neither did the reviewer. Passing tests is evidence, not proof. The task now includes a hidden
test for it (the results above were produced before it was added).

### What the data suggests improving next

1. **Edit-loop breaker:** after a failed `replace_in_file`, return the closest matching lines from the actual file
   (fuzzy match) instead of a generic error, and force a `read_file` after two consecutive failures.
2. **Repetition detection:** stop and re-plan when the same tool is called with near-identical arguments N times.
3. **Syntax gate:** reject edits that leave a file unparseable (`ast.parse`) before they are written.

Each of these targets a failure mode observed above, and the benchmark can measure whether it helps.

## How it works

```mermaid
flowchart LR
    I["Issue + repo"] --> C["Coder agent<br/>(tool-calling loop)"]
    C -- "list_files / read_file / search<br/>replace_in_file / write_file / run_tests" --> W[("Sandboxed<br/>workspace copy")]
    C -- submit --> R["Reviewer agent<br/>(structured JSON verdict)"]
    R -- "changes requested" --> C
    R -- approved --> V["Verifier:<br/>restore original tests<br/>+ run hidden tests"]
    V --> S["solved / failed<br/>+ HTML trajectory report"]
```

**Coder.** A tool-calling loop written from scratch (no agent framework). Tools are deliberately narrow:
read and search files, edit by exact-snippet replacement, run the test suite. There is no free-form shell,
so a confused model cannot damage the machine. Every path is resolved and must stay inside a temporary
copy of the repository.

**Reviewer.** A separate call with its own instructions and a JSON schema enforced by Ollama's structured
outputs (`{"approve": bool, "feedback": str}`). It also gets the results of automatic checks: did the patch
touch existing tests, is it empty, do the visible tests pass.

**Verifier.** The real judge, deterministic and independent of any model. It copies the final workspace, restores
the original test files and adds hidden tests with edge cases. An agent cannot "pass" by editing the tests or by
special-casing the values the visible tests check.

## Why it's built this way

Small local models fail in specific, repeatable ways. Each design choice targets one:

| Failure mode | Countermeasure |
|---|---|
| Rewrites a whole file and silently drops half of it | Edits by exact-snippet replacement (`replace_in_file`); `old` must match exactly once, otherwise a precise error is returned |
| "Fixes" the bug by editing or deleting the failing test | Removing or changing lines of existing tests is detected and shown to the reviewer (appending new tests is fine); the verifier restores the original tests anyway |
| Overfits to the visible test values | Hidden tests check other inputs and edge cases |
| Stops calling tools and just chats ("I think it's fixed") | Nudged back to tool use up to 3 times, then stopped and recorded |
| Long sessions overflow the context window | Old tool outputs are replaced by a short stub; the last 8 are kept in full |
| Malformed tool arguments or JSON | Errors are returned to the model as tool results so it can retry; a broken review doesn't block the pipeline |
| Runs forever | Step limit per round, round limit, timeout on every test run |

## Benchmark

`tasks/` contains 11 small repositories: realistic bugs, from off-by-one pagination to a discount applied twice
across three modules, plus two feature requests (`slugify` with Polish characters, and a whole Snake game engine
from a written spec):

| Task | Difficulty | Bug type |
|---|---|---|
| `pagination` | easy | off-by-one slicing |
| `shared_tags` | easy | mutable default argument |
| `leap_year` | easy | incomplete Gregorian rule |
| `word_count` | easy | case and punctuation normalization |
| `invoice_rounding` | medium | float money, half-up rounding to cents |
| `csv_quotes` | medium | naive `split(",")` on quoted CSV |
| `retry` | medium | wrong attempt count, swallowed exception, wrong exception filter |
| `ttl_cache` | medium | seconds vs milliseconds |
| `slugify_feature` | medium | feature from a spec (transliteration, word-boundary cut) |
| `double_discount` | hard | logic duplicated across modules |
| `snake_engine` | hard | feature from a spec: movement, growth, collisions, no-reversal rule, win condition |

Each task has an issue text, a repository with a few visible tests, hidden tests and a reference solution.
`fixagent check-tasks` (and the test suite) proves every task is valid: the hidden tests **fail** on the original
code and **pass** with the reference solution.

## Quick start

```bash
git clone https://github.com/byterpp/repo-fixer-agent
cd repo-fixer-agent
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

ollama pull qwen3.6:35b          # MoE: 35B parameters, ~3B active per token, ~24 GB
fixagent check-tasks             # validate the benchmark (no model needed)

fixagent solve tasks/retry       # watch the agents work on one task
fixagent bench                   # all 11 tasks -> runs/<model>/results.json + report.html
```

Any Ollama model with tool calling works: `--model gemma4:12b`, `--model qwen3.5:9b`, `--model qwen4`.
For reasoning models, `--think off` is much faster. The reviewer can be a different model (`--reviewer-model`).

## Experiments

The benchmark exists to answer questions with numbers instead of impressions:

```bash
fixagent bench --model qwen3.6:35b                 # big MoE model
fixagent bench --model gemma4:12b                  # small dense model that fits fully on a 12 GB GPU
fixagent bench --model gemma4:12b --no-review      # does the reviewer agent actually help?
fixagent bench --model gemma4:12b --reviewer-model qwen3.6:35b   # small coder + big reviewer

fixagent compare "runs/*/results.json"             # markdown table of all runs
```

Every run writes `report.html` with the full trajectory of each task: every tool call and its output,
reviewer verdicts, the final diff and the hidden-test output. That makes it possible to see *why* a model
failed, not just that it failed.

## Tests

```bash
pytest -q
```

41 tests, no model needed. Scripted models replay fixed tool calls, which makes the whole pipeline testable
deterministically: a "perfect" agent that applies the reference solution, a **cheating agent that rewrites the
tests** (must be caught), a reviewer that rejects and then approves (feedback must reach the coder), a reviewer
returning garbage, a model that stops calling tools, a crashing model, path-traversal attempts and context elision.
The Ollama client is tested against a fake HTTP server.

## Limitations

- Tasks are small (1–3 files); real repositories need better navigation (e.g. a symbol index) and more context management.
- The sandbox restricts file paths and offers no shell, but the agent's code still runs through pytest on your
  machine. Only run it on task repositories you trust, or inside a container.
- 11 tasks is enough to compare setups roughly, not to rank close models; the next step is more tasks per bug type.

## Project structure

```
src/fixagent/
  agents.py      coder loop (tools, nudges, context elision) and reviewer (structured output)
  workspace.py   sandboxed workspace copy, tools, diff, pytest runner
  bench.py       task loading, coder -> reviewer rounds, hidden-test verification, summaries
  llm.py         Ollama client with tool calling / JSON schema / thinking toggle; scripted test model
  report.py      self-contained HTML report and run comparison
  cli.py         fixagent check-tasks / solve / bench / compare
tasks/           benchmark: issue, repo, hidden tests and reference solution per task
tests/           pytest suite
```
