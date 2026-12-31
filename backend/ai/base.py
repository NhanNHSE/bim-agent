"""Kiểu dữ liệu chung của lớp giao tiếp AI, giãn nhịp gọi và thử lại.

Agent chỉ dùng các kiểu ở đây, không đụng tới SDK của nhà cung cấp, nên đổi được sang nhà khác (thiết kế 3.2).
Mọi kiểu đều ghi ra JSON được, để lưu lịch sử trò chuyện vào phiên làm việc và chạy tiếp sau khi máy tắt.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field
from typing import Any, Literal, Protocol, TypeVar

T = TypeVar("T")


class AIError(Exception):
    """Lỗi gọi AI không tự khắc phục được: yêu cầu sai, key sai, hoặc lỗi tạm thời lặp lại quá nhiều lần."""


class QuotaExhausted(AIError):
    """Hết lượt gọi trong ngày (gói miễn phí): dừng, lưu trạng thái, chạy tiếp khi có lượt."""


@dataclass
class ToolSpec:
    """Một công cụ agent được gọi: tên, mô tả, khuôn đối số (JSON Schema)."""

    name: str
    description: str
    parameters: dict[str, Any]


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]
    id: str | None = None


@dataclass
class ToolResult:
    name: str
    content: dict[str, Any]
    id: str | None = None
    images: list[str] = field(default_factory=list)  # đường dẫn ảnh gửi kèm (không giữ bytes trong lịch sử)


@dataclass
class Message:
    """Một lượt trong cuộc trò chuyện.

    role "user": lời người dùng (kèm ảnh); "model": trả lời của AI (chữ, lời gọi công cụ, `raw` là bản gốc của nhà
    cung cấp để gửi lại nguyên vẹn, ví dụ chữ ký suy nghĩ của Gemini); "tool": kết quả các công cụ vừa chạy.
    """

    role: Literal["user", "model", "tool"]
    text: str = ""
    images: list[str] = field(default_factory=list)
    calls: list[ToolCall] = field(default_factory=list)
    results: list[ToolResult] = field(default_factory=list)
    raw: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Message:
        return cls(
            role=d["role"], text=d.get("text", ""), images=list(d.get("images", [])),
            calls=[ToolCall(**c) for c in d.get("calls", [])],
            results=[ToolResult(**r) for r in d.get("results", [])],
            raw=d.get("raw"),
        )


@dataclass
class Usage:
    """Số lượt gọi thành công và số token đã dùng."""

    calls: int = 0
    tokens_in: int = 0
    tokens_out: int = 0

    def add(self, tokens_in: int, tokens_out: int) -> None:
        self.calls += 1
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out


@dataclass
class Reply:
    text: str
    calls: list[ToolCall]
    message: Message  # nối vào lịch sử để gửi lại ở lượt sau


class Model(Protocol):
    name: str
    usage: Usage

    def chat(self, system: str, history: list[Message], tools: list[ToolSpec]) -> Reply:
        """Một lượt trò chuyện có công cụ: AI trả lời bằng chữ và/hoặc các lời gọi công cụ."""
        ...

    def ask_json(self, system: str, prompt: str, schema: dict[str, Any], images: list[str] | None = None) -> dict:
        """Một câu hỏi riêng, trả lời đúng khuôn JSON `schema` (dùng để chấm ảnh)."""
        ...


# ───────────────────────── giãn nhịp, thử lại ─────────────────────────


class Pacer:
    """Giãn nhịp: hai lượt gửi cách nhau ít nhất 60/rpm giây (gói miễn phí giới hạn số lượt mỗi phút)."""

    def __init__(self, rpm: float, clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], None] = time.sleep):
        self.gap = 60.0 / rpm if rpm > 0 else 0.0
        self.clock, self.sleep = clock, sleep
        self.last: float | None = None

    def wait(self) -> None:
        if self.last is not None:
            d = self.last + self.gap - self.clock()
            if d > 0:
                self.sleep(d)
        self.last = self.clock()


@dataclass(frozen=True)
class Failure:
    """Cách xử lý một lỗi: tam_thoi (chờ rồi thử lại), qua_gio (lượt gọi quá thời hạn: thử lại một lần),
    het_luot_ngay (dừng hẳn), loi (báo lỗi, không thử lại)."""

    kind: Literal["tam_thoi", "qua_gio", "het_luot_ngay", "loi"]
    delay: float | None  # giây phải chờ do máy chủ yêu cầu
    message: str


TIMEOUT_MESSAGE = ("{who} trả lời quá {phut} phút {lan} lần liền (bản thiết kế lớn viết lâu). Trạng thái đã lưu; bấm "
                   "Chạy tiếp để thử lại, hoặc rút gọn mô tả.")
QUOTA_MESSAGE = ("Hết lượt gọi Gemini trong ngày (gói miễn phí). Trạng thái đã lưu; chạy tiếp được sau khi lượt được "
                 "cấp lại lúc nửa đêm giờ Thái Bình Dương (khoảng 14–15 giờ chiều giờ Việt Nam).")


def call_with_retry(fn: Callable[[], T], classify: Callable[[Exception], Failure | None],
                    sleep: Callable[[float], None], attempts: int = 5, base: float = 2.0,
                    max_delay: float = 120.0, deadline_attempts: int = 2, deadline_min: int = 10,
                    who: str = "Gemini") -> T:
    """Gọi `fn`; lỗi tạm thời thì chờ tăng dần (2, 4, 8… giây, hoặc đúng thời gian máy chủ yêu cầu) rồi thử lại.

    Quá thời hạn thì chỉ gọi tới `deadline_attempts` lần: gửi lại y nguyên một câu trả lời quá dài thường lại
    quá giờ, mỗi lần mất cả thời hạn (`deadline_min` phút) và vẫn tốn lượt gọi."""
    timeouts = 0
    for i in range(attempts):
        try:
            return fn()
        except Exception as e:
            f = classify(e)
            if f is None:
                raise
            if f.kind == "het_luot_ngay":
                raise QuotaExhausted(QUOTA_MESSAGE) from e
            if f.kind == "loi":
                raise AIError(f.message) from e
            if f.kind == "qua_gio":
                timeouts += 1
                if timeouts >= deadline_attempts:
                    raise AIError(TIMEOUT_MESSAGE.format(who=who, phut=deadline_min, lan=timeouts)) from e
            if i == attempts - 1:
                raise AIError(f"{who} lỗi tạm thời {attempts} lần liền: {f.message}") from e
            sleep(min(max_delay, f.delay if f.delay is not None else base * 2**i))
    raise AssertionError("không tới được đây")
