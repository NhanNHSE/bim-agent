"""Người dùng sửa bảng chi phí: đơn giá của hạng mục đo từ mô hình, và hạng mục tự thêm (cổng, tường rào, sân vườn…).

Mỗi hàm kiểm dữ liệu trước (sai thì báo ValueError và không đổi gì), lưu vào don_gia.json của dự án rồi ghi lại file
chi phí của mọi bản đã xuất; trả lời báo cho những file không ghi được. Đọc và tính tiền: costs.py.
"""

from __future__ import annotations

import json
import math
import threading
from pathlib import Path
from typing import Any

from backend.outputs.cost.estimate import load_prices
from backend.server.costs import (
    PRICES_FILE,
    bill_items,
    edited_prices,
    exported_versions,
    own_items,
    rewrite_cost_files,
    write_file,
)

MAX_PRICE = 1e12  # đồng cho một đơn vị: chặn số gõ nhầm
MAX_QUANTITY = 1e7
MAX_OWN_ITEMS = 100
NAME_LENGTH, UNIT_LENGTH = 120, 20
OWN_CODE = "TU_THEM_"
_lock = threading.Lock()  # hai lần sửa gần nhau (gõ nhanh qua nhiều dòng) không được ghi đè nhau


def edit_prices(d: Path, changes: Any) -> list[str]:
    """Sửa đơn giá: {MÃ: số đồng cho một đơn vị}; None hoặc bằng giá mẫu thì về giá mẫu."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("Chưa có đơn giá nào để sửa.")
    with _lock:
        mau = load_prices()["don_gia"]
        units = {h.ma: h.don_vi for out in exported_versions(d) for h in bill_items(out) or []}
        sua = edited_prices(d)
        for ma, v in changes.items():
            unit = units.get(ma) or (mau.get(ma) or {}).get("don_vi")
            if unit is None:
                raise ValueError(f"Không có hạng mục {ma} trong bảng khối lượng.")
            if v is None:
                sua.pop(ma, None)
                continue
            price = _price(v, ma)
            m = mau.get(ma)
            if m and float(m["don_gia"]) == price and m["don_vi"] == unit:
                sua.pop(ma, None)  # gõ lại đúng giá mẫu thì thôi coi là đã sửa
            else:
                sua[ma] = {"don_gia": price, "don_vi": unit}
        return _save(d, sua, own_items(d))


def add_item(d: Path, values: dict[str, Any]) -> list[str]:
    """Thêm một hạng mục: {"ten", "don_vi", "khoi_luong", "don_gia"}; đơn giá None là chưa có giá."""
    with _lock:
        items = own_items(d)
        if len(items) >= MAX_OWN_ITEMS:
            raise ValueError(f"Bảng đã có {MAX_OWN_ITEMS} hạng mục tự thêm, là mức nhiều nhất.")
        number = max((int(x["ma"].removeprefix(OWN_CODE)) for x in items), default=0) + 1
        return _save(d, edited_prices(d), [*items, {"ma": f"{OWN_CODE}{number}", **_checked(values)}])


def edit_item(d: Path, ma: str, values: dict[str, Any]) -> list[str]:
    """Sửa một hạng mục tự thêm; `values` chỉ cần những ô đổi."""
    with _lock:
        items = own_items(d)
        i = _index(items, ma)
        items[i] = {"ma": ma, **_checked({**items[i], **values})}
        return _save(d, edited_prices(d), items)


def remove_item(d: Path, ma: str) -> list[str]:
    with _lock:
        items = own_items(d)
        del items[_index(items, ma)]
        return _save(d, edited_prices(d), items)


def _index(items: list[dict[str, Any]], ma: str) -> int:
    for i, x in enumerate(items):
        if x["ma"] == ma:
            return i
    raise ValueError("Hạng mục này không còn trong bảng. Tải lại trang để xem bảng mới nhất.")


def _checked(values: dict[str, Any]) -> dict[str, Any]:
    ten = _text(values.get("ten"), "Tên hạng mục", NAME_LENGTH)
    don_vi = _text(values.get("don_vi"), "Đơn vị", UNIT_LENGTH).replace("²", "2").replace("³", "3")
    quantity, price = values.get("khoi_luong"), values.get("don_gia")
    if not _is_number(quantity) or not 0 < round(quantity, 3) <= MAX_QUANTITY:
        raise ValueError("Số lượng phải là một số lớn hơn 0 và không quá 10 triệu.")
    return {"ten": ten, "don_vi": don_vi, "khoi_luong": round(float(quantity), 3),
            "don_gia": None if price is None else _price(price, ten)}


def _text(v: Any, label: str, limit: int) -> str:
    text = " ".join(v.split()) if isinstance(v, str) else ""
    if not text:
        raise ValueError(f"{label} đang để trống.")
    if len(text) > limit:
        raise ValueError(f"{label} dài quá {limit} ký tự.")
    # Excel coi ô bắt đầu bằng = + - @ là công thức
    if not text[0].isalnum() or not text.isprintable():
        raise ValueError(f"{label} phải bắt đầu bằng chữ hoặc số.")
    return text


def _price(v: Any, name: str) -> float:
    if not _is_number(v) or not 0 <= v <= MAX_PRICE:
        raise ValueError(f"Đơn giá {name} phải là một số từ 0 tới 1.000 tỷ đồng.")
    return float(v)


def _is_number(v: Any) -> bool:
    return isinstance(v, int | float) and not isinstance(v, bool) and math.isfinite(v)


def _save(d: Path, sua: dict[str, dict[str, Any]], items: list[dict[str, Any]]) -> list[str]:
    data = {"sua": sua, **({"tu_them": items} if items else {})}
    write_file(d / PRICES_FILE, lambda p: p.write_text(json.dumps(data, ensure_ascii=False, indent=1),
                                                       encoding="utf-8"), cho_s=5.0)
    return rewrite_cost_files(d)
