"""Gemini qua thư viện google-genai (bản ghim trong pyproject). Chỉ file này biết tới SDK của Google.

- Tắt tự gọi hàm của SDK: agent tự chạy công cụ và tự quyết vòng lặp.
- Tắt thử lại của SDK: thử lại, giãn nhịp, nhận biết hết lượt ngày nằm ở `call_with_retry` để kiểm soát số lượt gọi.
- Tin nhắn của model được giữ nguyên bản gốc (`Message.raw`) vì Gemini 3 trở đi đòi gửi lại chữ ký suy nghĩ
  (thought_signature) đi kèm lời gọi hàm ở các lượt sau.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from google import genai
from google.genai import errors, types

from bim_agent.ai.base import (
    Failure,
    LoiAI,
    Message,
    Pacer,
    Reply,
    ToolCall,
    ToolSpec,
    Usage,
    call_with_retry,
)
from bim_agent.ai.config import Settings

# Thời hạn mỗi lượt gọi (gửi cả lên máy chủ). Bản thiết kế 2 tầng ~20 phòng mất hơn 3 phút để viết (2026-12-10).
TIMEOUT_MS = 600_000
# Gemini thỉnh thoảng nghĩ lặp tới hết giới hạn token ra (~65 nghìn) và trả về rỗng; gọi lại thường được
# (2026-12-11: 2 lần trong một đợt chấm, một lần ngay ở bản đầu của nhà cấp 4). Mỗi lần như vậy mất ~8 phút.
CUT_OFF_ATTEMPTS = 2
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}


def classify(e: Exception) -> Failure | None:
    """Phân loại lỗi để biết nên chờ thử lại, dừng vì hết lượt ngày, hay báo lỗi luôn."""
    if isinstance(e, errors.APIError):
        detail = e.details if isinstance(e.details, str) else json.dumps(e.details, ensure_ascii=False)
        msg = e.message or detail[:300]
        if e.code == 429:
            if "PerDay" in detail:
                return Failure("het_luot_ngay", None, msg)
            m = re.search(r'"retryDelay":\s*"(\d+(?:\.\d+)?)s"', detail)
            return Failure("tam_thoi", float(m.group(1)) if m else None, msg)
        if e.code in (408, 504):
            return Failure("qua_gio", None, msg)
        if e.code in (500, 502, 503):
            return Failure("tam_thoi", None, msg)
        if e.code == 402:
            return Failure("loi", None, "Tài khoản Gemini đã hết tiền trả trước (402); nạp thêm ở AI Studio rồi "
                                        "chạy lại để làm tiếp.")
        if e.code in (401, 403) or "API_KEY_INVALID" in detail or "API key not valid" in detail:
            return Failure("loi", None, f"Key Gemini không hợp lệ hoặc không có quyền ({e.code}); kiểm tra "
                                        f"GEMINI_API_KEY trong .env.")
        if e.code == 404:
            return Failure("loi", None, f"Không có model này ({msg}); đổi BIM_MODEL trong .env.")
        return Failure("loi", None, f"Gemini từ chối yêu cầu ({e.code}): {msg}")
    if isinstance(e, TimeoutError) or "Timeout" in type(e).__name__:
        return Failure("qua_gio", None, str(e))
    if isinstance(e, ConnectionError) or type(e).__module__.split(".")[0] in ("httpx", "httpx2",
                                                                            "httpcore", "httpcore2"):
        return Failure("tam_thoi", None, str(e))
    return None


def _image_part(path: str) -> types.Part:
    p = Path(path)
    return types.Part.from_bytes(data=p.read_bytes(), mime_type=MIME.get(p.suffix.lower(), "image/png"))


class GeminiModel:
    def __init__(self, settings: Settings, client: Any = None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        self.name = settings.model
        self.usage = Usage()
        self._client = client or genai.Client(api_key=settings.require_key(),
                                              http_options=types.HttpOptions(timeout=TIMEOUT_MS))
        self._sleep = sleep
        self._pacer = Pacer(settings.rpm, clock, sleep)

    # ── chuyển đổi tin nhắn ──

    def to_content(self, m: Message) -> types.Content:
        if m.role == "model":
            if m.raw:
                return types.Content.model_validate_json(m.raw)
            parts = ([types.Part.from_text(text=m.text)] if m.text else []) + [
                types.Part(function_call=types.FunctionCall(name=c.name, args=c.args, id=c.id)) for c in m.calls]
            return types.Content(role="model", parts=parts)
        if m.role == "tool":
            parts = [types.Part.from_function_response(name=r.name, response=r.content, id=r.id) for r in m.results]
            parts += [_image_part(p) for r in m.results for p in r.images]
            return types.Content(role="user", parts=parts)
        parts = ([types.Part.from_text(text=m.text)] if m.text else []) + [_image_part(p) for p in m.images]
        return types.Content(role="user", parts=parts)

    # ── gọi ──

    def _generate(self, contents: list[types.Content], config: types.GenerateContentConfig):
        def once():
            self._pacer.wait()
            return self._client.models.generate_content(model=self.name, contents=contents, config=config)

        r = call_with_retry(once, classify, self._sleep, deadline_min=TIMEOUT_MS // 60_000)
        um = r.usage_metadata
        if um is None:
            self.usage.add(0, 0)
        else:  # token ra gồm cả token suy nghĩ (cũng tính vào hạn mức)
            out = (um.candidates_token_count or 0) + (um.thoughts_token_count or 0)
            self.usage.add(um.prompt_token_count or 0, out)
        return r

    def chat(self, system: str, history: list[Message], tools: list[ToolSpec]) -> Reply:
        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=[
                types.FunctionDeclaration(name=t.name, description=t.description, parameters_json_schema=t.parameters)
                for t in tools])] if tools else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        contents = [self.to_content(m) for m in history]
        for lan in range(1, CUT_OFF_ATTEMPTS + 1):
            r = self._generate(contents, config)
            cand = r.candidates[0] if r.candidates else None
            if cand is not None and cand.content is not None and cand.content.parts:
                break
            reason = getattr(cand.finish_reason, "value", cand.finish_reason) if cand else "không có ứng viên"
            if reason != "MAX_TOKENS":
                raise LoiAI(f"Gemini không trả lời (lý do: {reason}).")
            if lan == CUT_OFF_ATTEMPTS:
                raise LoiAI(f"Gemini viết quá dài, bị cắt {lan} lần liền (lý do: MAX_TOKENS).")
        parts = cand.content.parts
        text = "".join(p.text for p in parts if p.text and not p.thought)
        calls = [ToolCall(p.function_call.name or "", dict(p.function_call.args or {}), p.function_call.id)
                 for p in parts if p.function_call]
        raw = cand.content.model_dump_json(exclude_none=True)
        return Reply(text, calls, Message("model", text=text, calls=calls, raw=raw))

    def ask_json(self, system: str, prompt: str, schema: dict[str, Any], images: list[str] | None = None) -> dict:
        config = types.GenerateContentConfig(system_instruction=system, response_mime_type="application/json",
                                             response_json_schema=schema)
        parts = [types.Part.from_text(text=prompt)] + [_image_part(p) for p in images or []]
        r = self._generate([types.Content(role="user", parts=parts)], config)
        try:
            return json.loads(r.text or "")
        except json.JSONDecodeError as e:
            raise LoiAI(f"Gemini trả lời không phải JSON hợp lệ: {(r.text or '')[:200]}") from e
