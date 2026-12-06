import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from typing import ClassVar

import pytest
from conftest import TASKS, solution_calls

from fixagent.bench import load_task, run_task, save_run, summarize
from fixagent.cli import main
from fixagent.llm import LLMError, OllamaModel, ScriptedModel
from fixagent.report import compare, render


class FakeOllama(BaseHTTPRequestHandler):
    requests: ClassVar[list] = []
    reply: ClassVar[dict] = {}

    def do_POST(self):
        FakeOllama.requests.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(FakeOllama.reply).encode())

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    FakeOllama.requests = []
    httpd = HTTPServer(("127.0.0.1", 0), FakeOllama)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()


def test_ollama_tool_calls_and_options(server):
    FakeOllama.reply = {"message": {"content": "<think>hm</think>ok", "tool_calls": [
        {"function": {"name": "read_file", "arguments": {"path": "a.py"}}},
        {"function": {"name": "search", "arguments": '{"pattern": "x"}'}}]},
        "prompt_eval_count": 100, "eval_count": 7}
    m = OllamaModel("qwen3.6:35b", host=server, think=False)
    turn = m.chat([{"role": "user", "content": "hi"}], tools=[{"type": "function"}], schema={"type": "object"})
    assert turn.content == "ok"
    assert [(c.name, c.arguments) for c in turn.tool_calls] == [("read_file", {"path": "a.py"}),
                                                              ("search", {"pattern": "x"})]
    req = FakeOllama.requests[0]
    assert req["think"] is False and req["format"] == {"type": "object"} and req["options"]["temperature"] == 0


def test_ollama_unreachable():
    with pytest.raises(LLMError, match="Is it running"):
        OllamaModel(host="http://127.0.0.1:1", timeout=2).chat([])


def test_report_and_compare(tmp_path):
    task = load_task(TASKS / "retry")
    r = run_task(task, ScriptedModel(solution_calls(task)))
    f = save_run(tmp_path, summarize([r], "qwen-test", None), [r])
    html = render(f).read_text(encoding="utf-8")
    assert "qwen-test" in html and "solved" in html and "write_file" in html
    assert "<script" not in html  # task content is escaped
    table = compare([f])
    assert "| qwen-test | - | 1/1 |" in table


def test_cli_check_tasks(capsys):
    assert main(["check-tasks"]) == 0
    assert capsys.readouterr().out.count("OK ") == 11


def test_cli_without_ollama(monkeypatch, capsys):
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:1")
    assert main(["solve", str(TASKS / "retry")]) == 1


def test_bench_saves_partial_results_on_interrupt(monkeypatch, tmp_path):
    from fixagent import cli
    calls = {"n": 0}
    real = cli.run_task

    def fake_run_task(task, coder, reviewer, **kw):
        calls["n"] += 1
        if calls["n"] == 3:
            raise KeyboardInterrupt
        return real(task, ScriptedModel(solution_calls(task)), None, **kw)

    monkeypatch.setattr(cli, "run_task", fake_run_task)
    out = tmp_path / "run"
    assert main(["bench", "--no-review", "--out", str(out)]) == 0
    data = json.loads((out / "results.json").read_text())
    assert data["summary"]["total"] == 2 and data["summary"]["solved"] == 2
    assert (out / "report.html").exists()
