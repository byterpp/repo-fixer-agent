import json
from pathlib import Path

import pytest

from fixagent.bench import load_task
from fixagent.llm import ToolCall, Turn

TASKS = Path(__file__).resolve().parents[1] / "tasks"


def call(name, **args):
    return Turn(tool_calls=[ToolCall(name, args)], input_tokens=10, output_tokens=5)


def review(approve, feedback=""):
    return Turn(content=json.dumps({"approve": approve, "feedback": feedback}), input_tokens=20, output_tokens=5)


def solution_calls(task):
    """Tool calls that apply the reference solution, like a perfect agent would."""
    calls = [call("list_files")]
    for f in sorted((task.path / "solution").rglob("*")):
        if f.is_file():
            rel = f.relative_to(task.path / "solution").as_posix()
            calls += [call("read_file", path=rel), call("write_file", path=rel, content=f.read_text())]
    return calls + [call("run_tests"), call("submit", summary="fixed")]


@pytest.fixture
def retry_task():
    return load_task(TASKS / "retry")
