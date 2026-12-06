"""The benchmark must be valid: the bug is real (hidden tests fail) and solvable (reference solution passes)."""

import shutil

import pytest
from conftest import TASKS

from fixagent.bench import load_tasks, verify
from fixagent.workspace import Workspace, run_pytest

ALL = load_tasks(TASKS)


def test_task_metadata():
    assert len(ALL) == 11
    assert {t.difficulty for t in ALL} <= {"easy", "medium", "hard"}
    assert all(t.issue and t.title for t in ALL)


@pytest.mark.parametrize("task", ALL, ids=lambda t: t.id)
def test_original_fails_and_solution_passes(task):
    ws = Workspace(task.repo)
    try:
        assert not verify(task, ws.root)[0], "hidden tests should fail on the buggy code"
        for f in (task.path / "solution").rglob("*"):
            if f.is_file():
                shutil.copy(f, ws.root / f.relative_to(task.path / "solution"))
        passed, out = verify(task, ws.root)
        assert passed, out
        assert run_pytest(ws.root)[0], "visible tests should pass with the reference solution"
    finally:
        ws.cleanup()
