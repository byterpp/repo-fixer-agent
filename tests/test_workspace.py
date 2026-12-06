import pytest
from conftest import TASKS

from fixagent.workspace import ToolError, Workspace, ollama_tools


@pytest.fixture
def ws():
    w = Workspace(TASKS / "retry" / "repo")
    yield w
    w.cleanup()


def test_copy_is_isolated(ws):
    ws.write_file("retrying.py", "x = 1\n")
    assert "functools" in (TASKS / "retry" / "repo" / "retrying.py").read_text()


def test_read_file_numbers_and_range(ws):
    out = ws.read_file("retrying.py", 1, 2)
    assert out.splitlines()[0] == "   1 | import functools"
    assert len(out.splitlines()) == 2


@pytest.mark.parametrize("path", ["../../etc/passwd", "/etc/passwd", "tests/../../outside.py"])
def test_paths_outside_workspace_are_rejected(ws, path):
    with pytest.raises(ToolError):
        ws.read_file(path)
    with pytest.raises(ToolError):
        ws.write_file(path, "x")


def test_replace_requires_unique_match(ws):
    with pytest.raises(ToolError, match="not found"):
        ws.replace_in_file("retrying.py", "does not exist", "x")
    ws.write_file("dup.py", "a = 1\na = 1\n")
    with pytest.raises(ToolError, match="2 times"):
        ws.replace_in_file("dup.py", "a = 1", "a = 2")


def test_diff_and_changed_files(ws):
    assert ws.diff() == ""
    ws.replace_in_file("retrying.py", "range(1, times)", "range(1, times + 1)")
    assert "+            for attempt in range(1, times + 1):" in ws.diff()
    assert ws.changed_files() == ["retrying.py"]


def test_run_tests_and_search(ws):
    assert ws.run_tests().startswith("PASSED")
    assert "retrying.py:9:" in ws.search(r"for attempt")
    with pytest.raises(ToolError):
        ws.search("(")


def test_tool_specs():
    names = [t["function"]["name"] for t in ollama_tools()]
    assert names == ["list_files", "read_file", "search", "replace_in_file", "write_file", "run_tests", "submit"]
