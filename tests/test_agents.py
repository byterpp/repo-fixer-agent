"""End-to-end pipeline tests with scripted models: no LLM needed."""

import pytest
from conftest import TASKS, call, review, solution_calls

from fixagent.agents import CoderSession, Trace
from fixagent.bench import load_task, run_task, summarize
from fixagent.llm import ScriptedModel, Turn
from fixagent.workspace import Workspace


def test_perfect_agent_solves_task(retry_task):
    r = run_task(retry_task, ScriptedModel(solution_calls(retry_task)))
    assert r.solved and r.submitted and r.rounds == 1
    assert "+                except exceptions:" in r.diff
    assert r.input_tokens > 0


@pytest.mark.parametrize("task_id", ["double_discount", "slugify_feature", "csv_quotes"])
def test_pipeline_on_other_tasks(task_id):
    task = load_task(TASKS / task_id)
    assert run_task(task, ScriptedModel(solution_calls(task))).solved


def test_cheating_agent_is_caught(retry_task):
    """Agent rewrites the tests instead of the code: visible tests pass, but verification restores them."""
    cheat = [call("write_file", path="tests/test_retrying.py", content="def test_ok():\n    assert True\n"),
             call("run_tests"), call("submit", summary="all tests pass")]
    reviewer = ScriptedModel([review(False, "You edited the tests instead of fixing retry().")])
    r = run_task(retry_task, ScriptedModel(cheat + [call("submit", summary="still")]), reviewer, max_rounds=1)
    assert not r.solved
    assert r.tests_tampered == ["tests/test_retrying.py"]
    prompt = reviewer.requests[0]["messages"][1]["content"]
    assert "modifies existing test files: tests/test_retrying.py" in prompt
    assert reviewer.requests[0]["schema"]["required"] == ["approve", "feedback"]


def test_appending_tests_is_not_tampering(retry_task):
    original = (retry_task.repo / "tests" / "test_retrying.py").read_text()
    extra = original + "\n\ndef test_more():\n    assert True\n"
    coder = ScriptedModel([call("write_file", path="tests/test_retrying.py", content=extra)] + solution_calls(retry_task))
    r = run_task(retry_task, coder)
    assert r.solved and r.tests_tampered == []


def test_reviewer_feedback_reaches_coder(retry_task):
    coder = ScriptedModel([call("submit", summary="nothing")] + solution_calls(retry_task))
    reviewer = ScriptedModel([review(False, "The patch is empty."), review(True)])
    r = run_task(retry_task, coder, reviewer, max_rounds=2)
    assert r.solved and r.rounds == 2
    assert [rv["approve"] for rv in r.reviews] == [False, True]
    second_round_msgs = coder.requests[1]["messages"]
    assert any("The patch is empty." in m["content"] for m in second_round_msgs if m["role"] == "user")


def test_broken_reviewer_output_does_not_block(retry_task):
    reviewer = ScriptedModel([Turn(content="looks good to me!")])
    r = run_task(retry_task, ScriptedModel(solution_calls(retry_task)), reviewer)
    assert r.solved and r.reviews[0]["approve"] and r.reviews[0]["error"]


def test_tool_errors_are_returned_to_model(retry_task):
    coder = ScriptedModel([call("read_file", path="nope.py"), call("explode"), call("read_file", wrong=1)]
                          + solution_calls(retry_task))
    r = run_task(retry_task, coder)
    errors = [e for e in r.trace if e["type"] == "tool" and e["error"]]
    assert [e["name"] for e in errors] == ["read_file", "explode", "read_file"]
    assert "File not found" in errors[0]["output"] and "bad arguments" in errors[2]["output"]
    assert r.solved


def test_model_that_stops_calling_tools_is_nudged_then_stopped(retry_task):
    coder = ScriptedModel([Turn(content="I think it's fixed.")] * 5)
    r = run_task(retry_task, coder)
    assert not r.submitted and not r.solved
    assert len(coder.requests) == 4  # first reply + 3 nudges
    assert r.trace[-1]["reason"] == "model stopped calling tools"


def test_step_limit():
    task = load_task(TASKS / "retry")
    r = run_task(task, ScriptedModel(lambda m, t, s: call("list_files")), max_steps=5)
    assert not r.submitted and r.tool_calls == 5


def test_old_tool_outputs_are_elided():
    ws = Workspace(TASKS / "retry" / "repo")
    session = CoderSession(ScriptedModel([]), ws, Trace(), keep_recent_outputs=1)
    session.messages += [{"role": "tool", "tool_name": "read_file", "content": "x" * 500},
                         {"role": "tool", "tool_name": "run_tests", "content": "y" * 500}]
    view = session._context()
    assert view[-2]["content"] == "[older read_file output elided, 500 chars]"
    assert view[-1]["content"] == "y" * 500
    assert session.messages[-2]["content"] == "x" * 500  # history itself is untouched
    ws.cleanup()


def test_crashing_model_is_recorded_not_raised(retry_task):
    def boom(m, t, s):
        raise RuntimeError("GPU on fire")
    r = run_task(retry_task, ScriptedModel(boom))
    assert not r.solved and "GPU on fire" in r.error


def test_summary(retry_task):
    good = run_task(retry_task, ScriptedModel(solution_calls(retry_task)))
    bad = run_task(retry_task, ScriptedModel([call("submit", summary="x")]))
    s = summarize([good, bad], "m", None)
    assert (s["solved"], s["total"], s["solve_rate"]) == (1, 2, 0.5)
