"""Command-line interface.

    fixagent check-tasks                                   # validate the benchmark itself (no model needed)
    fixagent solve tasks/retry                             # one task, prints progress
    fixagent bench                                         # all tasks -> runs/<model>/results.json + report.html
    fixagent bench --model qwen3.5:9b --no-review          # ablation: same model without the reviewer
    fixagent compare runs/*/results.json                   # markdown table across runs
"""

from __future__ import annotations

import argparse
import glob
import json
import shutil
import sys
from pathlib import Path

from .bench import load_task, load_tasks, run_task, save_run, summarize, verify
from .llm import LLMError, OllamaModel
from .report import compare, render
from .workspace import Workspace, run_pytest

DEFAULT_TASKS = Path(__file__).resolve().parents[2] / "tasks"


def _models(args):
    think = None if args.think == "default" else args.think == "on"
    coder = OllamaModel(args.model, think=think, timeout=args.timeout)
    reviewer = None if args.no_review else OllamaModel(args.reviewer_model or args.model, think=think,
                                                       timeout=args.timeout)
    return coder, reviewer


def cmd_check_tasks(args) -> int:
    ok = True
    for t in load_tasks(args.tasks):
        ws = Workspace(t.repo)
        fails_before = not verify(t, ws.root)[0]
        for f in (t.path / "solution").rglob("*"):
            if f.is_file():
                dest = ws.root / f.relative_to(t.path / "solution")
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy(f, dest)
        passes_after = verify(t, ws.root)[0]
        visible_ok = run_pytest(ws.root)[0]
        ws.cleanup()
        good = fails_before and passes_after and visible_ok
        ok &= good
        print(f"{'OK  ' if good else 'BAD '} {t.id:<18} original fails hidden tests: {fails_before}, "
              f"reference solution passes: {passes_after and visible_ok}")
    return 0 if ok else 1


def cmd_solve(args) -> int:
    coder, reviewer = _models(args)
    task = load_task(args.task)
    print(f"Task: {task.title}\nCoder: {coder.name} | reviewer: {reviewer.name if reviewer else 'none'}\n")
    r = run_task(task, coder, reviewer, max_rounds=args.rounds, max_steps=args.max_steps, verbose=True)
    for ev in r.trace:
        if ev["type"] == "tool":
            print(f"  {'✗' if ev['error'] else '→'} {ev['name']}({', '.join(f'{k}={str(v)[:40]!r}' for k, v in ev['args'].items())})")
    print(f"\n{r.diff or '(no changes)'}")
    print(f"\n{'SOLVED' if r.solved else 'FAILED'} | {r.tool_calls} tool calls | "
          f"{r.input_tokens + r.output_tokens:,} tokens | {r.seconds}s")
    if r.error:
        print(f"error: {r.error}", file=sys.stderr)
    return 0 if r.solved else 1


def cmd_bench(args) -> int:
    coder, reviewer = _models(args)
    tasks = load_tasks(args.tasks, args.only.split(",") if args.only else None)
    out = Path(args.out) if args.out else \
        Path("runs") / (coder.name.replace(":", "_").replace("/", "_") + ("" if reviewer else "_noreview"))
    results = []

    def save() -> Path:
        summary = summarize(results, coder.name, reviewer.name if reviewer else None)
        results_file = save_run(out, summary, results)
        render(results_file)
        return results_file

    try:
        for i, task in enumerate(tasks, 1):
            print(f"[{i}/{len(tasks)}] {task.id} ...", flush=True)
            r = run_task(task, coder, reviewer, max_rounds=args.rounds, max_steps=args.max_steps,
                         verbose=args.verbose)
            print(f"      {'SOLVED' if r.solved else 'FAILED'} in {r.seconds}s, {r.tool_calls} tool calls"
                  + (f" ({r.error})" if r.error else ""), flush=True)
            results.append(r)
            save()  # after every task, so an interrupted run keeps its results
            if r.error and "Can't reach Ollama" in r.error:
                print("Ollama is not running; stopping.", file=sys.stderr)
                return 1
    except KeyboardInterrupt:
        print(f"\nInterrupted after {len(results)} task(s); partial results saved.", file=sys.stderr)
        if not results:
            return 130
    results_file = save()
    summary = json.loads(results_file.read_text(encoding="utf-8"))["summary"]
    print(f"\nSolved {summary['solved']}/{summary['total']} | {summary['total_tokens']:,} tokens | "
          f"{summary['total_seconds'] / 60:.1f} min\nResults: {results_file}\nReport:  {out / 'report.html'}")
    return 0


def cmd_compare(args) -> int:
    files = [f for pattern in args.files for f in glob.glob(pattern)] or args.files
    print(compare(files))
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="fixagent", description="A coding agent that fixes bugs, plus a benchmark.")
    p.add_argument("--tasks", default=str(DEFAULT_TASKS), help="Directory with benchmark tasks")
    sub = p.add_subparsers(dest="cmd", required=True)

    def model_args(sp):
        sp.add_argument("--model", default="qwen3.6:35b", help="Ollama model for the coder")
        sp.add_argument("--reviewer-model", default=None, help="Ollama model for the reviewer (default: same)")
        sp.add_argument("--no-review", action="store_true", help="Disable the reviewer agent")
        sp.add_argument("--rounds", type=int, default=2, help="Max review rounds")
        sp.add_argument("--max-steps", type=int, default=30, help="Max model calls per round")
        sp.add_argument("--think", choices=["default", "on", "off"], default="default",
                        help="Reasoning mode for thinking models ('off' is much faster)")
        sp.add_argument("--timeout", type=float, default=600, help="Seconds to wait for one model reply")

    s = sub.add_parser("check-tasks", help="Validate the benchmark tasks")
    s.set_defaults(fn=cmd_check_tasks)
    s = sub.add_parser("solve", help="Run the agents on one task")
    s.add_argument("task", help="Path to a task directory, e.g. tasks/retry")
    model_args(s)
    s.set_defaults(fn=cmd_solve)
    s = sub.add_parser("bench", help="Run the whole benchmark and write an HTML report")
    model_args(s)
    s.add_argument("--only", help="Comma-separated task ids")
    s.add_argument("--out", help="Output directory (default: runs/<model>)")
    s.add_argument("-v", "--verbose", action="store_true")
    s.set_defaults(fn=cmd_bench)
    s = sub.add_parser("compare", help="Compare results.json files")
    s.add_argument("files", nargs="+")
    s.set_defaults(fn=cmd_compare)

    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except (LLMError, FileNotFoundError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
