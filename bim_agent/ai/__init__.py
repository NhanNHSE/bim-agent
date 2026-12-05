"""Lớp giao tiếp AI (thiết kế 3.2): agent chỉ thấy các kiểu ở đây, không thấy SDK của nhà cung cấp."""

from __future__ import annotations

from bim_agent.ai.base import HetLuot, LoiAI, Message, Model, Reply, ToolCall, ToolResult, ToolSpec, Usage
from bim_agent.ai.config import Settings, load_settings

__all__ = ["HetLuot", "LoiAI", "Message", "Model", "Reply", "Settings", "ToolCall", "ToolResult", "ToolSpec", "Usage",
           "load_settings", "make_model"]


def make_model(settings: Settings | None = None) -> Model:
    """Model AI thật theo cấu hình (.env hoặc biến môi trường)."""
    from bim_agent.ai.gemini import GeminiModel

    return GeminiModel(settings or load_settings())
