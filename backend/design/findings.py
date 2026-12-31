"""Phát hiện khi kiểm tra bản thiết kế hoặc mô hình."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Severity = Literal["loi", "canh_bao", "goi_y"]
SEVERITY_ORDER = {"loi": 0, "canh_bao": 1, "goi_y": 2}


@dataclass(frozen=True)
class Finding:
    """Một phát hiện khi kiểm tra: lỗi (phải sửa), cảnh báo, gợi ý.

    `nhom` và `nguon` chỉ có ở phát hiện của bộ luật (backend.rules): nhóm luật và mã nguồn điều khoản.
    """

    muc: Severity
    ma: str
    thong_diep: str
    doi_tuong: tuple[str, ...] = ()
    nhom: str = ""
    nguon: str = ""

    def __str__(self) -> str:
        tag = {"loi": "LỖI", "canh_bao": "CẢNH BÁO", "goi_y": "GỢI Ý"}[self.muc]
        return f"[{tag}] {self.ma}: {self.thong_diep}"
