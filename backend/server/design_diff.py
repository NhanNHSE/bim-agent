"""So hai bản thiết kế, nói bằng lời: thêm, bỏ, sửa gì ở từng mục."""

from __future__ import annotations

from typing import Any

from backend.agent.tools import LIST_SECTIONS
from backend.design.schema import BUILDING_TYPE_NAMES
from backend.rules.base import lower_first
from backend.server.editor_form import (
    DOOR_NAMES,
    EMPTY_TEXT,
    FIELD_LABELS,
    HIDDEN_LABELS,
    MATERIAL_ROLES,
    OPENING_KINDS,
    choice_labels,
    editor_form,
    field_spec,
    number_text,
)


def _item_name(muc: str, it: dict[str, Any]) -> str:
    """'Cửa sổ W-07', 'Phòng ngủ (P2)', 'Tầng 2'…"""
    i = it.get("id", "")
    if muc == "cua":
        return f"{OPENING_KINDS.get(it.get('loai'), 'Cửa')} {i}"
    if muc == "phong":
        return f"{it.get('ten') or 'Phòng'} ({i})"
    if muc in ("tang", "ban_cong"):
        return str(it.get("ten") or i)
    head = {"khoi": "Khối", "cot": "Cột", "mai": "Mái", "bac": "Bậc tam cấp", "doc_xe": "Dốc xe",
            "vach_kinh": "Vách kính", "lam": "Lam", "cau_truc": "Cầu trục"}[muc]
    return f"{head} {i}"


def _field_label(muc: str, khoa: str) -> tuple[str, str]:
    """(nhãn viết thường, đơn vị) của một trường để viết câu so sánh."""
    for k, n in FIELD_LABELS.get(muc, []):
        if k == khoa:
            f = field_spec(muc, k, n)
            return lower_first(n), f.get("don_vi", "")
    n = HIDDEN_LABELS.get(khoa, khoa)
    return lower_first(n), ""


def _value_text(muc: str, khoa: str, v: Any, don_vi: str) -> str:
    name = khoa.split(".")[-1]
    if v is None or v == []:
        return EMPTY_TEXT.get((muc, name), "không có" if v == [] else "mặc định")
    if isinstance(v, bool):
        return "có" if v else "không"
    if isinstance(v, (int, float)):
        return number_text(v) + ("" if don_vi == "°" else " ") + don_vi if don_vi else number_text(v)
    labels = choice_labels(muc, name)
    if isinstance(v, list):
        return ", ".join(labels.get(x, str(x)).lower() if labels else str(x) for x in v)
    if labels:
        return labels.get(v, str(v)).lower()
    if name == "mau" and muc == "cua":
        return DOOR_NAMES.get(v, str(v)).lower()
    return f"“{v}”"


def _flatten(it: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in it.items():
        if isinstance(v, dict):
            out.update(_flatten(v, f"{prefix}{k}."))
        else:
            out[f"{prefix}{k}"] = v
    return out


def _change_lines(muc: str, a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    fa, fb = _flatten(a), _flatten(b)
    order = [k for k, _ in FIELD_LABELS.get(muc, [])]
    keys = sorted(set(fa) | set(fb), key=lambda k: (order.index(k) if k in order else len(order), k))
    parts = []
    for k in keys:
        va, vb = fa.get(k), fb.get(k)
        if va in (None, []) and vb in (None, []) or va == vb:
            continue
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)) and not isinstance(va, bool) \
                and abs(float(va) - float(vb)) < 1e-9:
            continue
        nhan, dv = _field_label(muc, k)
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)) and not isinstance(va, bool) and dv:
            parts.append(f"{nhan} {number_text(va)} → {number_text(vb)}{' ' if dv == 'm' else ''}{dv}")
        else:
            parts.append(f"{nhan} {_value_text(muc, k, va, dv)} → {_value_text(muc, k, vb, dv)}")
    return parts


def _materials(pc: dict[str, Any] | None) -> tuple[str, dict[str, str]]:
    pc = pc or {}
    goi = pc.get("goi") or "tan_co_dien"
    roles = dict(editor_form()["phong_cach"]["vai_tro"].get(goi, {}))
    roles.update(pc.get("vat_lieu") or {})
    return goi, roles


_Shift = tuple[float, float]


def _shift_between(x: dict[str, Any], y: dict[str, Any]) -> _Shift | None:
    """Mục (có `hcn`, hay cột có x, y) dời đi bao xa giữa hai bản; None nếu đổi cỡ hay đứng yên."""
    old, new = (v.get("hcn") or v for v in (x, y))
    if "x" not in old or "x" not in new or any(old.get(k) != new.get(k) for k in ("rong", "sau")):
        return None
    shift = (round(new["x"] - old["x"], 3), round(new["y"] - old["y"], 3))
    return shift if any(shift) else None


def _shifted(it: dict[str, Any], new: dict[str, Any]) -> dict[str, Any]:
    """Mục cũ `it` đặt ở chỗ của mục mới `new`."""
    at = {k: (new.get("hcn") or new)[k] for k in ("x", "y")}
    return {**it, "hcn": {**it["hcn"], **at}} if "hcn" in it else {**it, **at}


def _moved_blocks(a: dict[str, Any], b: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """Khối nhà dời chỗ thì hàng trăm phòng, mái, cột đi theo: nói gọn một câu cho mỗi lần dời. Trả bản a đã dời sẵn
    những mục đó, để phần so từng mục chỉ còn nói những gì thật sự khác."""
    new = {(muc, x.get("id")): x for muc in LIST_SECTIONS for x in b.get(muc) or [] if isinstance(x, dict)}

    def shift_of(muc: str, it: Any) -> _Shift | None:
        other = new.get((muc, it.get("id"))) if isinstance(it, dict) else None
        return _shift_between(it, other) if other else None

    blocks: dict[_Shift, list[str]] = {}
    for k in a.get("khoi") or []:
        if shift := shift_of("khoi", k):
            blocks.setdefault(shift, []).append(k["id"])
    if not blocks:
        return a, []
    followers = {shift_of("phong", p) for p in a.get("phong") or []}
    lines = []
    for (dx, dy), ids in blocks.items():
        way = [f"{word} {number_text(abs(d))} m" for d, word in (
            (dx, "sang phải" if dx > 0 else "sang trái"), (dy, "ra phía sau" if dy > 0 else "về phía đường")) if d]
        head = f"khối {ids[0]}" if len(ids) == 1 else f"các khối {', '.join(ids)}"
        along = " cùng mọi thứ trong đó" if (dx, dy) in followers else ""
        lines.append(f"Dời {head}{along} {', '.join(way)}")
    moved = {muc: [_shifted(x, new[muc, x["id"]]) if shift_of(muc, x) in blocks else x for x in a[muc]]
             for muc in LIST_SECTIONS if a.get(muc)}
    return {**a, **moved}, lines


def compare_designs(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    """Danh sách thay đổi từ bản a sang bản b, mỗi dòng một câu thường."""
    out: list[str] = []
    if a.get("tieu_de") != b.get("tieu_de"):
        out.append(f"Tiêu đề: “{a.get('tieu_de', '')}” → “{b.get('tieu_de', '')}”")
    if a.get("mo_ta", "") != b.get("mo_ta", ""):
        out.append("Sửa lời mô tả lưu trong bản thiết kế")
    la, lb = a.get("loai_cong_trinh") or "nha_o", b.get("loai_cong_trinh") or "nha_o"
    if la != lb:
        out.append(f"Loại công trình: {BUILDING_TYPE_NAMES.get(la, la)} → {BUILDING_TYPE_NAMES.get(lb, lb)}")
    if parts := _change_lines("khu_dat", a.get("khu_dat") or {}, b.get("khu_dat") or {}):
        out.append(f"Khu đất: {'; '.join(parts)}")
    (ga, ra), (gb, rb) = _materials(a.get("phong_cach")), _materials(b.get("phong_cach"))
    mats = dict(editor_form()["phong_cach"]["vat_lieu"])
    parts = []
    if ga != gb:
        parts.append(f"gói {ga} → {gb}")
    for role in sorted(set(ra) | set(rb), key=lambda r: list(MATERIAL_ROLES).index(r) if r in MATERIAL_ROLES else 99):
        if ra.get(role) != rb.get(role):
            def ten(m: str | None) -> str:
                return lower_first(mats.get(m or "", m or "không có"))
            parts.append(f"vật liệu {MATERIAL_ROLES.get(role, role).lower()} {ten(ra.get(role))} → {ten(rb.get(role))}")
    if parts:
        out.append(f"Phong cách: {'; '.join(parts)}")
    if (a.get("gia_dinh") or []) != (b.get("gia_dinh") or []):
        out.append("Sửa danh sách điều agent tự quyết")
    a, moves = _moved_blocks(a, b)
    out += moves
    for muc in LIST_SECTIONS:
        la = [x for x in a.get(muc) or [] if isinstance(x, dict)]
        lb = [x for x in b.get(muc) or [] if isinstance(x, dict)]
        ib = {x.get("id"): x for x in lb}
        ia = {x.get("id") for x in la}
        for it in la:
            other = ib.get(it.get("id"))
            if other is None:
                out.append(f"Bỏ {lower_first(_item_name(muc, it))}")
            elif parts := _change_lines(muc, it, other):
                out.append(f"{_item_name(muc, it)}: {'; '.join(parts)}")
        for it in lb:
            if it.get("id") not in ia:
                out.append(f"Thêm {lower_first(_item_name(muc, it))}")
    return out
