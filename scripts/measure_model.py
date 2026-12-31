"""Dò model Gemini dùng được với key hiện tại: gọi công cụ được không, đọc ảnh được không.

    .venv/Scripts/python scripts/measure_model.py                          # các model ứng viên mặc định
    .venv/Scripts/python scripts/measure_model.py gemini-2.5-flash gemma-4-31b-it

Mỗi model hai yêu cầu rất nhỏ (một lần gọi công cụ, một ảnh 8 × 8 px). Agent cần cả hai: gọi công cụ để viết, sửa, dựng
bản thiết kế; đọc ảnh để tự chấm render. Dùng khi đổi key hoặc hết tiền trả trước để chọn BIM_MODEL. Key đọc từ cấu
hình dự án (biến môi trường rồi .env), không in ra.
"""

from __future__ import annotations

import io
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# model chính trước, rồi các model rẻ và mở hơn; dò ít để không tốn hạn mức ngày của gói miễn phí
UNG_VIEN = ("gemini-3.8-flash", "gemini-3.5-flash", "gemini-2.5-flash", "gemini-3.5-flash-lite",
            "gemini-2.5-flash-lite", "gemma-4-31b-it")


@dataclass
class KetQua:
    model: str
    cong_cu: str  # "được" | "không gọi" | mô tả lỗi
    anh: str
    giay: float

    @property
    def dung_duoc(self) -> bool:
        return self.cong_cu == "được" and self.anh == "được"


def _loi(e: Exception) -> str:
    code = getattr(e, "code", None)
    return {402: "402 hết tiền trả trước", 429: "429 hết hạn mức", 404: "404 không có model",
            400: "400 không hỗ trợ"}.get(code, f"{code or type(e).__name__} lỗi")


def _png() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (8, 8), (200, 30, 30)).save(buf, "PNG")
    return buf.getvalue()


def do(client: Any, names: list[str]) -> list[KetQua]:
    from google.genai import types

    tool = types.Tool(function_declarations=[types.FunctionDeclaration(
        name="cong", description="Cộng hai số nguyên",
        parameters=types.Schema(type="OBJECT", required=["a", "b"],
                                properties={"a": types.Schema(type="INTEGER"), "b": types.Schema(type="INTEGER")}))])
    image = types.Part.from_bytes(data=_png(), mime_type="image/png")
    out = []
    for name in names:
        t0 = time.monotonic()
        try:
            r = client.models.generate_content(model=name, contents="Dùng công cụ cong để tính 17 + 25.",
                                               config=types.GenerateContentConfig(tools=[tool]))
            parts = [p for c in (r.candidates or []) for p in ((c.content and c.content.parts) or [])]
            tools = "được" if any(p.function_call and p.function_call.name == "cong" for p in parts) else "không gọi"
        except Exception as e:  # noqa: BLE001 — mọi lỗi đều là kết quả dò
            tools = _loi(e)
        if tools.startswith(("402", "404")):
            seen = tools  # lỗi cả model: khỏi gửi yêu cầu thứ hai
        else:
            try:
                r = client.models.generate_content(model=name, contents=[image, "Ảnh này màu gì? Trả lời một từ."])
                seen = "được" if (r.text or "").strip() else "trả rỗng"
            except Exception as e:  # noqa: BLE001
                seen = _loi(e)
        out.append(KetQua(name, tools, seen, round(time.monotonic() - t0, 1)))
    return out


def bang(rows: list[KetQua]) -> str:
    lines = [f"{'model':<26} {'gọi công cụ':<24} {'đọc ảnh':<24} giây"]
    lines += [f"{r.model:<26} {r.cong_cu:<24} {r.anh:<24} {r.giay}" for r in rows]
    ok = [r.model for r in rows if r.dung_duoc]
    lines.append(f"Dùng được cho agent: {', '.join(ok)}" if ok else "Không model nào dùng được với key này.")
    if not ok and rows and all(r.cong_cu.startswith("402") for r in rows):
        lines.append("Cả dự án Google của key đang khoá vì hết tiền trả trước: nạp thêm, hoặc tạo key ở một dự án "
                     "không gắn thanh toán (gói miễn phí) tại https://aistudio.google.com/apikey rồi thay "
                     "GEMINI_API_KEY trong .env.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    from google import genai

    from backend.ai.config import load_settings

    names = (argv if argv is not None else sys.argv[1:]) or list(UNG_VIEN)
    st = load_settings()
    print(f"BIM_MODEL đang đặt: {st.model}")
    print(bang(do(genai.Client(api_key=st.require_key()), names)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
