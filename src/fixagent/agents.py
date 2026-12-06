"""The two agents: a Coder that edits the repository with tools, and a Reviewer that judges the patch."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from .llm import ChatModel
from .workspace import ToolError, Workspace, ollama_tools

CODER_SYSTEM = """You are a careful software engineer fixing an issue in a Python repository.

Work in this order:
1. Explore: list_files, read the relevant code. Don't guess file contents.
2. Reproduce: run the tests. If no test covers the issue, add one in tests/ that fails for the reported bug.
3. Fix the root cause in the source code with small, targeted edits (replace_in_file).
4. Verify: run all tests until they pass.
5. Call submit with a short summary.

Rules:
- Never weaken, delete or edit existing tests to make them pass. Fix the code instead. Adding new tests is good.
- Never special-case the exact values from the tests; the fix must work in general.
- Always respond with a tool call."""

REVIEWER_SYSTEM = """You are a strict senior code reviewer. You receive a bug report, a patch (unified diff) and the
test results after the patch. Decide whether to approve the patch.

Reject it if any of these is true:
- it does not fully fix what the issue describes (check every requirement in the issue);
- it edits or deletes existing tests, or weakens assertions, instead of fixing the code;
- it hard-codes or special-cases specific input values instead of fixing the logic;
- it introduces an obvious new bug.
Do not reject for style. If you reject, the feedback must say concretely what to change."""

REVIEW_SCHEMA = {
    "type": "object",
    "properties": {
        "approve": {"type": "boolean"},
        "feedback": {"type": "string", "description": "Concrete changes required (empty if approved)."},
    },
    "required": ["approve", "feedback"],
}


@dataclass
class Trace:
    """Everything that happened during a run, for debugging and for the HTML report."""

    events: list[dict] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0

    def add(self, **event) -> None:
        self.events.append(event)

    def count_tokens(self, turn) -> None:
        self.input_tokens += turn.input_tokens
        self.output_tokens += turn.output_tokens


class CoderSession:
    """A multi-turn tool-calling loop. The conversation persists across review rounds."""

    def __init__(self, model: ChatModel, ws: Workspace, trace: Trace, max_steps: int = 30,
                 keep_recent_outputs: int = 8, max_nudges: int = 3):
        self.model = model
        self.ws = ws
        self.trace = trace
        self.max_steps = max_steps
        self.keep_recent_outputs = keep_recent_outputs
        self.max_nudges = max_nudges
        self.messages: list[dict] = [{"role": "system", "content": CODER_SYSTEM}]
        self.tool_calls = 0

    # -- context management: old tool outputs are replaced by a stub so long sessions fit in the context window
    def _context(self) -> list[dict]:
        tool_idx = [i for i, m in enumerate(self.messages) if m["role"] == "tool"]
        old = set(tool_idx[:-self.keep_recent_outputs]) if self.keep_recent_outputs else set(tool_idx)
        view = []
        for i, m in enumerate(self.messages):
            if i in old and len(m["content"]) > 200:
                m = {**m, "content": f"[older {m.get('tool_name', 'tool')} output elided, {len(m['content'])} chars]"}
            view.append(m)
        return view

    def _execute(self, name: str, args: dict) -> tuple[str, bool]:
        handlers = {"list_files": self.ws.list_files, "read_file": self.ws.read_file, "search": self.ws.search,
                    "replace_in_file": self.ws.replace_in_file, "write_file": self.ws.write_file,
                    "run_tests": self.ws.run_tests}
        if name not in handlers:
            return f"ERROR: unknown tool '{name}'. Available: {', '.join(handlers)}, submit", True
        try:
            return handlers[name](**args), False
        except ToolError as e:
            return f"ERROR: {e}", True
        except TypeError as e:
            return f"ERROR: bad arguments for {name}: {e}", True

    def run(self, task_message: str) -> str | None:
        """Run until the model calls submit (returns the summary) or the step budget runs out (returns None)."""
        self.messages.append({"role": "user", "content": task_message})
        nudges = 0
        for _ in range(self.max_steps):
            turn = self.model.chat(self._context(), tools=ollama_tools())
            self.trace.count_tokens(turn)
            self.trace.add(agent="coder", type="llm", content=turn.content[:2000], seconds=round(turn.seconds, 2),
                           tokens=turn.input_tokens + turn.output_tokens)
            self.messages.append(turn.as_message())

            if not turn.tool_calls:
                nudges += 1
                if nudges > self.max_nudges:
                    self.trace.add(agent="coder", type="stop", reason="model stopped calling tools")
                    return None
                self.messages.append({"role": "user", "content": "Respond with a tool call. "
                                      "If the issue is fixed and tests pass, call submit."})
                continue
            nudges = 0

            for call in turn.tool_calls:
                self.tool_calls += 1
                if call.name == "submit":
                    summary = str(call.arguments.get("summary", ""))
                    self.trace.add(agent="coder", type="submit", summary=summary)
                    self.messages.append({"role": "tool", "tool_name": "submit", "content": "Submitted for review."})
                    return summary
                t0 = time.perf_counter()
                output, is_error = self._execute(call.name, call.arguments)
                self.trace.add(agent="coder", type="tool", name=call.name, args=call.arguments, error=is_error,
                               output=output[:3000], seconds=round(time.perf_counter() - t0, 2))
                self.messages.append({"role": "tool", "tool_name": call.name, "content": output})

        self.trace.add(agent="coder", type="stop", reason=f"step limit ({self.max_steps}) reached")
        return None


@dataclass
class Review:
    approve: bool
    feedback: str
    error: str | None = None


def review_patch(model: ChatModel, issue: str, diff: str, test_output: str, summary: str, trace: Trace,
                 notes: list[str] | None = None) -> Review:
    notes_text = "\n".join(f"- {n}" for n in notes or []) or "- none"
    prompt = (f"## Issue\n{issue}\n\n## Author's summary\n{summary or '(none)'}\n\n"
              f"## Automatic checks\n{notes_text}\n\n## Patch\n```diff\n{diff or '(empty patch)'}\n```\n\n"
              f"## Test results after the patch\n```\n{test_output[-3000:]}\n```\n\n"
              'Reply with JSON: {"approve": true|false, "feedback": "..."}')
    turn = model.chat([{"role": "system", "content": REVIEWER_SYSTEM}, {"role": "user", "content": prompt}],
                      schema=REVIEW_SCHEMA)
    trace.count_tokens(turn)
    try:
        data = json.loads(turn.content)
        review = Review(bool(data["approve"]), str(data.get("feedback", "")))
    except (json.JSONDecodeError, KeyError, TypeError) as e:
        # A broken review must not block the pipeline; the hidden tests remain the real judge.
        review = Review(True, "", error=f"unparseable review ({e}): {turn.content[:200]}")
    trace.add(agent="reviewer", type="review", approve=review.approve, feedback=review.feedback, error=review.error,
              seconds=round(turn.seconds, 2))
    return review
