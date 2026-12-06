"""Tasks, the run pipeline (coder -> reviewer -> coder ...), hidden-test verification and benchmark summaries."""

from __future__ import annotations

import json
import shutil
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .agents import CoderSession, Trace, review_patch
from .llm import ChatModel
from .workspace import Workspace, run_pytest


@dataclass
class Task:
    id: str
    title: str
    difficulty: str
    issue: str
    path: Path

    @property
    def repo(self) -> Path:
        return self.path / "repo"


def load_task(path: str | Path) -> Task:
    path = Path(path)
    meta = json.loads((path / "task.json").read_text(encoding="utf-8"))
    return Task(meta["id"], meta["title"], meta["difficulty"], meta["issue"], path)


def load_tasks(root: str | Path, ids: list[str] | None = None) -> list[Task]:
    tasks = [load_task(p) for p in sorted(Path(root).iterdir()) if (p / "task.json").exists()]
    if ids:
        unknown = set(ids) - {t.id for t in tasks}
        if unknown:
            raise ValueError(f"Unknown task(s): {', '.join(sorted(unknown))}")
        tasks = [t for t in tasks if t.id in ids]
    return tasks


def tampered_tests(task: Task, ws: Workspace) -> list[str]:
    """Existing test files from which the patch removed or changed lines. Appending new tests is fine."""
    out = []
    for f in ws.changed_files():
        if not (f.startswith("tests/") and f in ws.original):
            continue
        path = ws.root / f
        current = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        if not set(ws.original[f].splitlines()) <= set(current):
            out.append(f)
    return out


def verify(task: Task, workdir: Path) -> tuple[bool, str]:
    """Judge a solution with hidden tests, on a copy where the original visible tests are restored.

    Restoring the tests means an agent can't "pass" by editing them; the hidden tests check edge cases
    the agent never saw, so special-casing the visible tests doesn't help either.
    """
    tmp = Path(tempfile.mkdtemp(prefix="fixagent-verify-"))
    try:
        shutil.copytree(workdir, tmp / "repo", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        root = tmp / "repo"
        if (task.repo / "tests").exists():
            shutil.rmtree(root / "tests", ignore_errors=True)
            shutil.copytree(task.repo / "tests", root / "tests")
        shutil.copytree(task.path / "hidden_tests", root / "hidden_tests")
        return run_pytest(root, ["tests", "hidden_tests"])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


@dataclass
class TaskResult:
    task: str
    title: str
    difficulty: str
    solved: bool
    submitted: bool
    rounds: int
    tool_calls: int
    input_tokens: int
    output_tokens: int
    seconds: float
    tests_tampered: list[str]
    reviews: list[dict]
    diff: str
    verify_output: str
    error: str | None = None
    trace: list[dict] = field(default_factory=list, repr=False)


def task_message(task: Task, ws: Workspace) -> str:
    return (f"# Issue: {task.title}\n\n{task.issue}\n\n"
            f"Repository files:\n{ws.list_files()}\n\nFix the issue. Start by reading the relevant code.")


def run_task(task: Task, coder: ChatModel, reviewer: ChatModel | None = None, max_rounds: int = 2,
             max_steps: int = 30, verbose: bool = False) -> TaskResult:
    ws = Workspace(task.repo)
    trace = Trace()
    session = CoderSession(coder, ws, trace, max_steps=max_steps)
    reviews: list[dict] = []
    t0 = time.perf_counter()
    message = task_message(task, ws)
    submitted, rounds, error = False, 0, None
    try:
        for rounds in range(1, max_rounds + 2):
            summary = session.run(message)
            submitted = summary is not None
            if verbose:
                print(f"  round {rounds}: {'submitted' if submitted else 'no submission'}, "
                      f"{session.tool_calls} tool calls so far")
            if not submitted or reviewer is None or rounds > max_rounds:
                break
            notes = []
            if tampered := tampered_tests(task, ws):
                notes.append(f"The patch modifies existing test files: {', '.join(tampered)}")
            if not ws.diff():
                notes.append("The patch is empty: no file was changed.")
            passed, output = run_pytest(ws.root)
            notes.append(f"Visible test suite: {'PASSED' if passed else 'FAILED'}")
            review = review_patch(reviewer, task.issue, ws.diff(), output, summary, trace, notes)
            reviews.append(asdict(review))
            if verbose:
                print(f"  reviewer: {'APPROVED' if review.approve else 'CHANGES REQUESTED'} {review.feedback[:100]}")
            if review.approve:
                break
            message = f"The reviewer requested changes:\n\n{review.feedback}\n\nAddress them, re-run the tests and submit again."
        solved, verify_output = verify(task, ws.root)
    except Exception as e:  # noqa: BLE001 - one broken task must not kill a whole benchmark run
        solved, verify_output, error = False, "", f"{type(e).__name__}: {e}"
    result = TaskResult(
        task=task.id, title=task.title, difficulty=task.difficulty, solved=solved, submitted=submitted,
        rounds=rounds, tool_calls=session.tool_calls, input_tokens=trace.input_tokens,
        output_tokens=trace.output_tokens, seconds=round(time.perf_counter() - t0, 1),
        tests_tampered=tampered_tests(task, ws), reviews=reviews, diff=ws.diff(),
        verify_output=verify_output[-4000:], error=error, trace=trace.events)
    ws.cleanup()
    return result


def summarize(results: list[TaskResult], model: str, reviewer: str | None) -> dict:
    n = len(results)
    return {
        "model": model,
        "reviewer": reviewer,
        "solved": sum(r.solved for r in results),
        "total": n,
        "solve_rate": round(sum(r.solved for r in results) / n, 3) if n else 0.0,
        "avg_tool_calls": round(sum(r.tool_calls for r in results) / n, 1) if n else 0.0,
        "total_tokens": sum(r.input_tokens + r.output_tokens for r in results),
        "total_seconds": round(sum(r.seconds for r in results), 1),
        "rejected_by_reviewer": sum(any(not rv["approve"] for rv in r.reviews) for r in results),
        "tampered_with_tests": sum(bool(r.tests_tampered) for r in results),
    }


def save_run(out_dir: str | Path, summary: dict, results: list[TaskResult]) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps({"summary": summary, "results": [asdict(r) for r in results]},
                                                 indent=2, default=str), encoding="utf-8")
    return out / "results.json"
