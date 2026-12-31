"""Tạo dự án từ một bản thiết kế có sẵn, không gọi AI: căn mẫu đã duyệt (`designs/*-mau.json`) hoặc file bản thiết kế
người dùng đã lưu (nút tải "Bản thiết kế", chép sang máy khác).

Bản mở vào thành phiên bản 1, việc `mo_ban` dựng, kiểm tra rồi xếp việc xuất hồ sơ. File sai khuôn mẫu hay còn lỗi dữ
liệu (không dựng được) thì từ chối ngay, không tạo dự án hỏng.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from backend.agent.image_review import REFERENCE_DIR
from backend.design.schema import KHUON, BanThietKe
from backend.paths import DESIGNS
from backend.server.draft import _check, _field_errors

MAX_FILE = 2_000_000  # byte; căn mẫu lớn nhất chưa tới 60 KB
# mã căn mẫu (tên file designs/<mã>-mau.json) → (tên ngắn, ảnh đã duyệt trong agent/reference_images)
SAMPLES: dict[str, tuple[str, str]] = {
    "biet-thu": ("Biệt thự tân cổ điển", "biet-thu-mau.jpg"),
    "chung-cu": ("Chung cư", "chung_cu.jpg"),
    "van-phong": ("Tòa văn phòng", "van_phong.jpg"),
    "truong-hoc": ("Trường tiểu học", "truong_hoc.jpg"),
    "chua": ("Chùa Bắc Bộ", "chua.jpg"),
    "nha-xuong": ("Nhà xưởng", "nha_xuong.jpg"),
}


def read_sample(ma: str) -> dict[str, Any]:
    if ma not in SAMPLES:
        raise KeyError(ma)
    return json.loads((DESIGNS / f"{ma}-mau.json").read_text(encoding="utf-8"))


def sample_image(ma: str) -> Path:
    return REFERENCE_DIR / SAMPLES[ma][1]


@lru_cache(maxsize=1)
def list_samples() -> list[dict[str, Any]]:
    out = []
    for ma, (ten, _) in SAMPLES.items():
        d = read_sample(ma)
        so = sum(not t.get("ham") and not t["ten"].lower().startswith("tum") for t in d["tang"])
        tum = " và tum" if any(t["ten"].lower().startswith("tum") for t in d["tang"]) else ""
        dat = d["khu_dat"]
        out.append({"ma": ma, "ten": ten, "anh": f"/api/can-mau/{ma}/anh",
                    "ta": f"{so} tầng{tum} · đất {dat['rong_m']:g} × {dat['dai_m']:g} m".replace(".", ",")})
    return out


def description_of(design: dict[str, Any], nguon: str) -> str:
    """Lời mô tả của dự án: lấy trong bản thiết kế, không có thì ghi mở từ đâu (agent đọc khi người dùng nhắn sửa)."""
    text = str(design.get("mo_ta") or "").replace(" (ảnh mốc)", "").strip()
    return text or f"Mở từ {'căn mẫu' if nguon == 'mau' else 'file'}: {design.get('tieu_de', '')}."


def check_design(design: Any) -> dict[str, Any]:
    """Bản thiết kế mở vào có dựng được không. Không thì ValueError nói rõ bằng lời thường."""
    if not isinstance(design, dict) or not isinstance(design.get("tang"), list):
        raise ValueError("Đây không phải file bản thiết kế của BIM Agent. Chọn file .json tải từ mục “Tải về” của một "
                         "dự án.")
    if design.get("khuon", KHUON) != KHUON:
        raise ValueError(f"File thuộc khuôn “{design['khuon']}”, phần mềm này chỉ mở được khuôn “{KHUON}”.")
    try:
        BanThietKe.model_validate(design)
    except ValidationError as e:
        loi = _field_errors(design, e)
        lines = [" ".join(x for x in (f"{f['muc']} {f['id'] or ''}".strip(), f["truong"], f["thong_diep"]) if x)
                 for f in loi[:3]]
        more = f" (và {len(loi) - 3} chỗ khác)" if len(loi) > 3 else ""
        raise ValueError(f"File bản thiết kế có chỗ sai: {'; '.join(lines)}{more}.") from None
    found, data_err = _check(design)
    if data_err:
        first = next(f["noi_dung"] for f in found if f["muc"] == "loi")
        raise ValueError(f"Bản thiết kế trong file còn lỗi dữ liệu nên chưa dựng được: {first}.")
    return design
