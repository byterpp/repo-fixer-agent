"""A sandboxed copy of a repository plus the tools the coding agent can use on it.

Every path the model sends is resolved and must stay inside the workspace. Commands are not free-form:
the agent can only run the test suite, with a timeout, so a confused model can't damage the machine.
"""

from __future__ import annotations

import difflib
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

IGNORED = {"__pycache__", ".pytest_cache", ".git"}
MAX_OUTPUT = 6000


class ToolError(Exception):
    """An error the model caused and can fix (bad path, ambiguous edit...). Reported back to it."""


def _files(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() and not IGNORED.intersection(p.parts) and p.suffix in {".py", ".md", ".txt", ".cfg", ".toml",
                                                                               ".json", ".ini", ""}:
            out[p.relative_to(root).as_posix()] = p.read_text(encoding="utf-8", errors="replace")
    return out


def _truncate(text: str, limit: int = MAX_OUTPUT) -> str:
    if len(text) <= limit:
        return text
    half = limit // 2
    return f"{text[:half]}\n... [{len(text) - limit} characters omitted] ...\n{text[-half:]}"


def run_pytest(root: Path, args: list[str] | None = None, timeout: float = 60) -> tuple[bool, str]:
    """Run pytest in `root` in a fresh process. Returns (passed, output)."""
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-header", *(args or [])]
    env = {**os.environ, "PYTHONPATH": str(root), "PYTHONDONTWRITEBYTECODE": "1"}
    try:
        proc = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=timeout, env=env,
                              check=False)
    except subprocess.TimeoutExpired:
        return False, f"Tests timed out after {timeout:.0f}s (infinite loop?)"
    output = (proc.stdout + proc.stderr).strip()
    return proc.returncode == 0, output


class Workspace:
    def __init__(self, source: str | Path, root: str | Path | None = None):
        self.source = Path(source)
        self.root = Path(root) if root else Path(tempfile.mkdtemp(prefix="fixagent-"))
        if self.root.exists():
            shutil.rmtree(self.root)
        shutil.copytree(self.source, self.root, ignore=shutil.ignore_patterns(*IGNORED))
        self.original = _files(self.root)

    # ------------------------------------------------------------ helpers

    def path(self, rel: str) -> Path:
        p = (self.root / rel).resolve()
        if p != self.root.resolve() and self.root.resolve() not in p.parents:
            raise ToolError(f"Path '{rel}' is outside the repository")
        return p

    def diff(self) -> str:
        current = _files(self.root)
        chunks = []
        for name in sorted(set(self.original) | set(current)):
            a, b = self.original.get(name, ""), current.get(name, "")
            if a != b:
                chunks.extend(difflib.unified_diff(a.splitlines(keepends=True), b.splitlines(keepends=True),
                                                   fromfile=f"a/{name}", tofile=f"b/{name}"))
        return "".join(chunks)

    def changed_files(self) -> list[str]:
        current = _files(self.root)
        return sorted(n for n in set(self.original) | set(current) if self.original.get(n) != current.get(n))

    def cleanup(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    # ------------------------------------------------------------ tools

    def list_files(self) -> str:
        return "\n".join(_files(self.root)) or "(empty)"

    def read_file(self, path: str, start_line: int = 1, end_line: int | None = None) -> str:
        p = self.path(path)
        if not p.is_file():
            raise ToolError(f"File not found: {path}. Use list_files to see what exists.")
        lines = p.read_text(encoding="utf-8").splitlines()
        start = max(1, int(start_line))
        end = min(len(lines), int(end_line)) if end_line else len(lines)
        return "\n".join(f"{i:4d} | {lines[i - 1]}" for i in range(start, end + 1)) or "(empty file)"

    def search(self, pattern: str) -> str:
        try:
            rx = re.compile(pattern)
        except re.error as e:
            raise ToolError(f"Invalid regex: {e}") from e
        hits = [f"{name}:{i}: {line.strip()}" for name, text in _files(self.root).items()
                for i, line in enumerate(text.splitlines(), 1) if rx.search(line)]
        return _truncate("\n".join(hits[:100])) or "No matches."

    def replace_in_file(self, path: str, old: str, new: str) -> str:
        p = self.path(path)
        if not p.is_file():
            raise ToolError(f"File not found: {path}")
        text = p.read_text(encoding="utf-8")
        count = text.count(old)
        if count == 0:
            raise ToolError("`old` text not found. Copy it exactly from read_file output, without the line numbers.")
        if count > 1:
            raise ToolError(f"`old` text appears {count} times; include more surrounding lines to make it unique.")
        p.write_text(text.replace(old, new, 1), encoding="utf-8")
        return f"Edited {path}."

    def write_file(self, path: str, content: str) -> str:
        p = self.path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        return f"Wrote {path} ({len(content.splitlines())} lines)."

    def run_tests(self, path: str | None = None) -> str:
        args = [str(self.path(path).relative_to(self.root.resolve()))] if path else []
        passed, output = run_pytest(self.root, args)
        return ("PASSED\n" if passed else "FAILED\n") + _truncate(output)


TOOL_SPECS = [
    {"name": "list_files", "description": "List all files in the repository.", "parameters": {}},
    {"name": "read_file", "description": "Read a file with line numbers. Optionally only a line range.",
     "parameters": {"path": {"type": "string"}, "start_line": {"type": "integer"}, "end_line": {"type": "integer"}},
     "required": ["path"]},
    {"name": "search", "description": "Search all files for a regular expression. Returns file:line: text.",
     "parameters": {"pattern": {"type": "string"}}, "required": ["pattern"]},
    {"name": "replace_in_file",
     "description": "Replace an exact snippet of a file. `old` must match exactly once (copy it from read_file, "
                    "without line numbers). Prefer this over write_file for edits.",
     "parameters": {"path": {"type": "string"}, "old": {"type": "string"}, "new": {"type": "string"}},
     "required": ["path", "old", "new"]},
    {"name": "write_file", "description": "Create or overwrite a whole file (e.g. a new test file).",
     "parameters": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]},
    {"name": "run_tests", "description": "Run pytest (all tests, or one file/directory). Returns PASSED/FAILED and output.",
     "parameters": {"path": {"type": "string"}}},
    {"name": "submit", "description": "Finish: call this once the issue is fixed and the tests pass.",
     "parameters": {"summary": {"type": "string", "description": "What was wrong and what you changed."}},
     "required": ["summary"]},
]


def ollama_tools() -> list[dict]:
    return [{"type": "function", "function": {
        "name": s["name"], "description": s["description"],
        "parameters": {"type": "object", "properties": s["parameters"], "required": s.get("required", [])}}}
        for s in TOOL_SPECS]
