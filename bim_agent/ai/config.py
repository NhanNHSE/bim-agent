"""Cấu hình AI: key, model, nhịp gọi. Đọc từ biến môi trường, rồi tới file .env ở thư mục dự án (đã gitignore)."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from bim_agent.ai.base import LoiAI

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL = "gemini-3.8-flash"  # quyết định 20
DEFAULT_RPM = 5.0  # gói miễn phí: giãn nhịp an toàn; xem hạn mức thật ở aistudio.google.com/rate-limit
DEFAULT_LOCAL_PORT = 8090  # llama-server của model local (BIM_LOCAL_PORT)
DEFAULT_LOCAL_CTX = 65536  # số token ngữ cảnh của model local (BIM_LOCAL_CTX); lớn hơn thì tốn thêm bộ nhớ card

KEY_HELP = ("Chưa có key Gemini. Chép file .env.example thành .env ở thư mục dự án rồi dán key lấy ở "
            "https://aistudio.google.com/apikey vào dòng GEMINI_API_KEY=... (file .env không lên git).")


@dataclass
class Settings:
    api_key: str | None = field(default=None, repr=False)  # không in key ra log
    model: str = DEFAULT_MODEL
    rpm: float = DEFAULT_RPM  # số lượt gửi tối đa mỗi phút
    local_port: int = DEFAULT_LOCAL_PORT
    local_ctx: int = DEFAULT_LOCAL_CTX

    def require_key(self) -> str:
        if not self.api_key:
            raise LoiAI(KEY_HELP)
        return self.api_key


def read_dotenv(path: Path) -> dict[str, str]:
    """Đọc file KEY=VALUE đơn giản: bỏ dòng trống, dòng #, tiền tố export, dấu nháy bao ngoài."""
    out: dict[str, str] = {}
    if not path.is_file():
        return out
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        out[key] = value
    return out


def load_settings(root: Path = ROOT, env: Mapping[str, str] | None = None) -> Settings:
    values = read_dotenv(root / ".env")
    values.update({k: v for k, v in (os.environ if env is None else env).items() if v})
    key = values.get("GEMINI_API_KEY") or values.get("GOOGLE_API_KEY") or None
    return Settings(api_key=key, model=values.get("BIM_MODEL", DEFAULT_MODEL),
                    rpm=float(values.get("GEMINI_RPM", DEFAULT_RPM)),
                    local_port=int(values.get("BIM_LOCAL_PORT", DEFAULT_LOCAL_PORT)),
                    local_ctx=int(values.get("BIM_LOCAL_CTX", DEFAULT_LOCAL_CTX)))
