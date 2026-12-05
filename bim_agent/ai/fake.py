"""Model giả chạy theo kịch bản: để test agent mà không cần mạng và không tốn lượt Gemini.

Mỗi bước kịch bản là một dict {"text": ..., "calls": [(tên, đối số), ...]} hoặc một hàm nhận lịch sử và trả dict đó
(để trả lời tuỳ theo kết quả công cụ vừa nhận).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from bim_agent.ai.base import LoiAI, Message, Reply, ToolCall, ToolSpec, Usage

Step = dict[str, Any] | Callable[[list[Message]], dict[str, Any]]
JsonStep = dict[str, Any] | Callable[[str, list[str]], dict[str, Any]]


class ScriptedModel:
    def __init__(self, script: list[Step], json_replies: list[JsonStep] | None = None, name: str = "gia"):
        self.name = name
        self.usage = Usage()
        self.script = list(script)
        self.json_replies = list(json_replies or [])
        self.requests: list[dict[str, Any]] = []

    def chat(self, system: str, history: list[Message], tools: list[ToolSpec]) -> Reply:
        self.requests.append({"kind": "chat", "system": system, "history": list(history),
                              "tools": [t.name for t in tools]})
        if not self.script:
            raise LoiAI("Model giả hết kịch bản.")
        step = self.script.pop(0)
        d = step(history) if callable(step) else step
        self.usage.add(0, 0)
        n = self.usage.calls
        calls = [ToolCall(name, dict(args), f"c{n}-{i}") for i, (name, args) in enumerate(d.get("calls", []))]
        text = d.get("text", "")
        return Reply(text, calls, Message("model", text=text, calls=calls))

    def ask_json(self, system: str, prompt: str, schema: dict[str, Any], images: list[str] | None = None) -> dict:
        self.requests.append({"kind": "json", "system": system, "prompt": prompt, "images": list(images or [])})
        if not self.json_replies:
            raise LoiAI("Model giả hết kịch bản trả lời JSON.")
        step = self.json_replies.pop(0)
        self.usage.add(0, 0)
        return step(prompt, list(images or [])) if callable(step) else dict(step)
