"""Phát hiện khi kiểm tra bản thiết kế hoặc mô hình."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

MucDo = Literal["loi", "canh_bao", "goi_y"]



@dataclass(frozen=True)
class Finding:
    """Một phát hiện khi kiểm tra: lỗi (phải sửa), cảnh báo, gợi ý."""

    muc: MucDo
    ma: str
    thong_diep: str
    doi_tuong: tuple[str, ...] = ()

    def __str__(self) -> str:
        tag = {"loi": "LỖI", "canh_bao": "CẢNH BÁO", "goi_y": "GỢI Ý"}[self.muc]
        return f"[{tag}] {self.ma}: {self.thong_diep}"
