"""Lớp giao tiếp AI (thiết kế 3.2): agent chỉ thấy các kiểu ở đây, không thấy SDK của nhà cung cấp."""

from __future__ import annotations

from bim_agent.ai.base import HetLuot, LoiAI, Message, Model, Reply, ToolCall, ToolResult, ToolSpec, Usage
from bim_agent.ai.config import Settings, load_settings

__all__ = ["HetLuot", "LoiAI", "Message", "Model", "Reply", "Settings", "ToolCall", "ToolResult", "ToolSpec", "Usage",
           "load_settings", "make_model"]


def make_model(settings: Settings | None = None) -> Model:
    """Model AI thật theo cấu hình (.env hoặc biến môi trường): `BIM_MODEL` trùng một model khai trong tools.json
    (vd qwen3.5-9b) thì chạy local qua llama-server, còn lại là Gemini."""
    from bim_agent.ai.local import LocalModel, local_models

    settings = settings or load_settings()
    if settings.model in local_models():
        return LocalModel(settings)
    from bim_agent.ai.gemini import GeminiModel

    return GeminiModel(settings)
