"""Đọc và kiểm khuôn mẫu một file bản thiết kế; sai thì báo bằng lời."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from backend.design.consistency import consistency
from backend.design.findings import Finding
from backend.design.schema import BanThietKe


class DesignError(Exception):
    def __init__(self, findings: list[Finding]):
        self.findings = findings
        super().__init__("\n".join(str(f) for f in findings))


def load(path: str | Path) -> BanThietKe:
    """Đọc file JSON, kiểm khuôn mẫu và tính nhất quán. Có lỗi thì ném DesignError liệt kê đủ mọi lỗi."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        bt = BanThietKe.model_validate(raw)
    except ValidationError as e:
        raise DesignError(
            [Finding("loi", "khuon_mau", f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}") for err in e.errors()]
        ) from None
    errs = [f for f in consistency(bt) if f.muc == "loi"]
    if errs:
        raise DesignError(errs)
    return bt
