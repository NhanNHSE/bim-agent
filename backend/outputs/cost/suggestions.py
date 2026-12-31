"""Gợi ý hạng mục ngoài mô hình để người dùng tự thêm vào bảng chi phí. Chỉ gợi ý tên, đơn vị và số lượng tính được từ
khu đất; đơn giá để người dùng nhập, không đoán."""

from __future__ import annotations

from typing import Any

from backend.design.queries import floor_area
from backend.design.schema import BanThietKe
from backend.number_format import trimmed


def suggested_items(bt: BanThietKe | None) -> list[dict[str, Any]]:
    """Cổng, tường rào, sân vườn… `bt` None (không đọc được bản thiết kế) thì để trống số lượng theo khu đất."""
    fence = garden = None
    fence_note = garden_note = ""
    if bt is not None:
        site = bt.khu_dat
        ground = next((t.id for t in bt.tang if bt.elevation(t.id) > -1e-6), bt.tang[0].id)
        built = floor_area(bt, ground)
        fence = round(2 * (site.rong_m + site.dai_m), 1)
        fence_note = (f"Chu vi khu đất {trimmed(site.rong_m)} × {trimmed(site.dai_m)} m; trừ bớt chỗ làm cổng và "
                      "cạnh không xây rào.")
        garden = round(site.rong_m * site.dai_m - built, 1)
        garden_note = f"Diện tích khu đất trừ {trimmed(built, 1)} m² nhà phủ ở tầng trệt."
        if garden <= 0:
            garden, garden_note = None, ""
    return [
        _item("Cổng", "bộ", 1),
        _item("Tường rào", "m", fence, fence_note),
        _item("Sân vườn", "m2", garden, garden_note),
        _item("Nội thất rời", "khoản", 1),
        _item("Thiết kế, giám sát", "khoản", 1),
    ]


def _item(ten: str, don_vi: str, khoi_luong: float | None, ghi_chu: str = "") -> dict[str, Any]:
    return {"ten": ten, "don_vi": don_vi, "khoi_luong": khoi_luong, "ghi_chu": ghi_chu}
