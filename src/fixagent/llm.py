"""Chat models with tool calling: Ollama (local) plus a scripted fake for tests.

Messages use Ollama's native format throughout:
    {"role": "assistant", "content": "...", "tool_calls": [{"function": {"name": ..., "arguments": {...}}}]}
    {"role": "tool", "tool_name": "...", "content": "..."}
"""

from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol


class LLMError(RuntimeError):
    pass


@dataclass
class ToolCall:
    name: str
    arguments: dict


@dataclass
class Turn:
    content: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0

    def as_message(self) -> dict:
        msg: dict = {"role": "assistant", "content": self.content}
        if self.tool_calls:
            msg["tool_calls"] = [{"function": {"name": c.name, "arguments": c.arguments}} for c in self.tool_calls]
        return msg


class ChatModel(Protocol):
    name: str

    def chat(self, messages: list[dict], tools: list[dict] | None = None, schema: dict | None = None) -> Turn: ...


def _strip_thinking(text: str) -> str:
    return re.sub(r"<think>.*?</think>", "", text or "", flags=re.DOTALL).strip()


class OllamaModel:
    """Any Ollama model with tool support, e.g. qwen3.6:35b, qwen4, gemma4:12b, qwen3.5:9b."""

    def __init__(self, name: str = "qwen3.6:35b", host: str | None = None, num_ctx: int = 32768,
                 think: bool | None = None, timeout: float = 600):
        self.name = name
        self.host = (host or os.environ.get("OLLAMA_HOST", "http://localhost:11434")).rstrip("/")
        if not self.host.startswith("http"):
            self.host = "http://" + self.host
        self.num_ctx = num_ctx
        self.think = think  # None = model default; False = faster tool calls on reasoning models
        self.timeout = timeout

    def _post(self, payload: dict) -> dict:
        req = urllib.request.Request(f"{self.host}/api/chat", data=json.dumps(payload).encode(),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                return json.loads(resp.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")
            if e.code == 404 and "not found" in detail:
                raise LLMError(f"Model '{self.name}' is not downloaded. Run: ollama pull {self.name}") from e
            raise LLMError(f"Ollama error {e.code}: {detail}") from e
        except urllib.error.URLError as e:
            raise LLMError(f"Can't reach Ollama at {self.host}. Is it running? ({e.reason})") from e
        except TimeoutError as e:
            raise LLMError(f"Model reply took longer than {self.timeout:.0f}s. For reasoning models try "
                           f"--think off, or raise --timeout") from e

    def chat(self, messages: list[dict], tools: list[dict] | None = None, schema: dict | None = None) -> Turn:
        payload: dict = {"model": self.name, "messages": messages, "stream": False,
                         "options": {"temperature": 0, "num_ctx": self.num_ctx}}
        if tools:
            payload["tools"] = tools
        if schema:
            payload["format"] = schema  # structured output: Ollama constrains the reply to this JSON schema
        if self.think is not None:
            payload["think"] = self.think
        t0 = time.perf_counter()
        data = self._post(payload)
        msg = data.get("message", {})
        turn = Turn(content=_strip_thinking(msg.get("content", "")), input_tokens=data.get("prompt_eval_count", 0),
                    output_tokens=data.get("eval_count", 0), seconds=time.perf_counter() - t0)
        for call in msg.get("tool_calls") or []:
            fn = call.get("function", {})
            args = fn.get("arguments") or {}
            if isinstance(args, str):  # some models send arguments as a JSON string
                try:
                    args = json.loads(args)
                except json.JSONDecodeError:
                    args = {"_unparsed": args}
            turn.tool_calls.append(ToolCall(fn.get("name", ""), args))
        return turn


class ScriptedModel:
    """Replays a fixed list of turns (or a function of the messages). Records every request it receives."""

    def __init__(self, turns, name: str = "scripted"):
        self.name = name
        self.turns = turns if callable(turns) else list(turns)
        self.requests: list[dict] = []

    def chat(self, messages, tools=None, schema=None) -> Turn:
        self.requests.append({"messages": [dict(m) for m in messages], "tools": tools, "schema": schema})
        if callable(self.turns):
            return self.turns(messages, tools, schema)
        if not self.turns:
            raise LLMError("ScriptedModel ran out of turns")
        return self.turns.pop(0)
