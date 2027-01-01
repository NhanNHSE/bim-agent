"""Màn chuyên sâu (màn 5): sửa thông số bản thiết kế qua bản nháp có kiểm tra nhanh tức thì.

    du-an/<mã>/nhap.json   {tu_ban, luc, ban_thiet_ke, thay_doi}   bản nháp đang sửa (mỗi dự án một bản)

Sửa tay đi qua đúng thao tác của công cụ `sua_thiet_ke` (apply_ops) và cùng khuôn mẫu, cùng bộ luật với agent. Bản nháp
chưa phải phiên bản: chỉ khi bấm "Kiểm tra đầy đủ và dựng lại" mới lưu thành phiên bản mới (việc `sua_tay`, không gọi
AI).
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from backend.agent.session import Session, read_text_retry, remove_file, replace_file
from backend.agent.tools import LIST_SECTIONS, EditError, apply_ops
from backend.design.schema import BanThietKe
from backend.server.design_diff import compare_designs
from backend.server.editor_form import number_text
from backend.server.job_queue import ACTIVE, SIDE_JOBS, add_job, list_jobs, requeue_stopped_export
from backend.server.progress import as_dict
from backend.server.results import delivered_version

DRAFT_FILE = "nhap.json"
_lock = threading.Lock()  # hai lần sửa cùng lúc (hai thẻ trình duyệt) không ghi đè nhau


# ───────────────────────── kiểm tra nhanh ─────────────────────────


def _check(design: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    """Kiểm trên bản thiết kế (không dựng IFC): tính nhất quán và bộ luật. Trả (phát hiện, còn lỗi dữ liệu)."""
    from backend import rules
    from backend.rules import GROUP_NAMES

    bt = BanThietKe.model_validate(design)
    cons, found = rules.quick_check(bt)
    data_err = any(f.muc == "loi" for f in cons)
    tagged = [(f, "Dữ liệu bản thiết kế") for f in cons]
    tagged += [(f, GROUP_NAMES.get(f.nhom, "Dựng mô hình")) for f in found]
    order = {"loi": 0, "canh_bao": 1, "goi_y": 2}
    tagged.sort(key=lambda x: order[x[0].muc])
    return [{"muc": f.muc, "ma": f.ma, "noi_dung": f.thong_diep, "doi_tuong": list(f.doi_tuong), "nhom_ten": ten}
            for f, ten in tagged], data_err


@lru_cache(maxsize=32)
def _check_version(path: str, mtime: int) -> tuple[tuple[dict[str, Any], ...], bool]:
    found, err = _check(json.loads(Path(path).read_text(encoding="utf-8")))
    return tuple(found), err


def _stamp(f: dict[str, Any]) -> tuple:
    return (f["muc"], f["ma"], tuple(f["doi_tuong"]))


def quick_findings(d: Path, base: int, design: dict[str, Any]) -> dict[str, Any]:
    """Kiểm nhanh bản đang xem và đối chiếu với bản gốc: vấn đề mới phát sinh, vấn đề đã hết."""
    f = d / f"v{base:03d}.json"
    old, _ = _check_version(str(f), f.stat().st_mtime_ns)
    found, data_err = _check(design)
    old_keys, new_keys = {_stamp(x) for x in old}, {_stamp(x) for x in found}
    dem = {m: sum(x["muc"] == m for x in found) for m in ("loi", "canh_bao", "goi_y")}
    return {"dem": dem, "phat_hien": [x for x in found if x["muc"] != "goi_y"][:60],
            "moi": [x for x in found if _stamp(x) not in old_keys and x["muc"] != "goi_y"],
            "het": [x for x in old if _stamp(x) not in new_keys and x["muc"] != "goi_y"],
            "dung_duoc": not data_err}


# ───────────────────────── bản nháp ─────────────────────────


class SchemaError(ValueError):
    """Thao tác sửa sai khuôn mẫu: báo theo từng ô để giao diện hiện dưới đúng ô."""

    def __init__(self, msg: str, loi_truong: list[dict[str, Any]] | None = None):
        super().__init__(msg)
        self.loi_truong = loi_truong or []


def _error_text(err: dict[str, Any]) -> str:
    t, ctx = err.get("type", ""), err.get("ctx") or {}
    if t == "greater_than":
        return f"phải lớn hơn {number_text(ctx['gt'])}"
    if t == "greater_than_equal":
        return f"ít nhất {number_text(ctx['ge'])}"
    if t == "less_than":
        return f"phải nhỏ hơn {number_text(ctx['lt'])}"
    if t == "less_than_equal":
        return f"tối đa {number_text(ctx['le'])}"
    if t in ("float_parsing", "float_type", "int_parsing", "int_type"):
        return "phải là số"
    if t == "literal_error":
        return f"phải là một trong: {ctx.get('expected', '')}"
    if t == "string_pattern_mismatch":
        return "chỉ dùng chữ không dấu, số và gạch ngang"
    if t == "missing":
        return "thiếu, cần điền"
    if t == "bool_parsing" or t == "bool_type":
        return "phải là có hoặc không"
    return str(err.get("msg", "sai"))


def _field_errors(design: dict[str, Any], e: ValidationError) -> list[dict[str, Any]]:
    out = []
    for err in e.errors():
        loc = [str(p) for p in err["loc"]]
        muc, ident, truong = (loc[0] if loc else ""), None, ".".join(loc[1:])
        if muc in LIST_SECTIONS and len(loc) > 1 and loc[1].isdigit():
            items = design.get(muc) or []
            k = int(loc[1])
            ident = items[k].get("id") if k < len(items) and isinstance(items[k], dict) else None
            truong = ".".join(loc[2:])
        out.append({"muc": muc, "id": ident, "truong": truong, "thong_diep": _error_text(err)})
    return out


def read_draft(d: Path) -> dict[str, Any] | None:
    f = Path(d) / DRAFT_FILE
    try:
        data = json.loads(read_text_retry(f))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("ban_thiet_ke"), dict) else None


def _write_draft(d: Path, data: dict[str, Any]) -> None:
    tmp = d / f"{DRAFT_FILE}.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    replace_file(tmp, d / DRAFT_FILE)


def _locked_reason(viec: list[dict[str, Any]]) -> str | None:
    if any(v["trang_thai"] in ACTIVE and v["loai"] not in SIDE_JOBS for v in viec):
        return "Agent đang làm. Đợi xong rồi hãy sửa thông số."
    return None


def editor_view(d: Path) -> dict[str, Any]:
    """Bản đang xem ở màn chuyên sâu: bản nháp nếu có, không thì bản đã giao; kèm kết quả kiểm tra nhanh."""
    d = Path(d)
    s = Session(d)
    base = delivered_version(s)
    lock = _locked_reason(list_jobs(d))
    if base is None:
        return {"phien_ban": None, "moi_nhat": s.latest, "ban_thiet_ke": None, "nhap": None, "kiem_tra": None,
                "khoa": lock or "Chưa có bản nào dựng xong để sửa."}
    nhap = read_draft(d)
    design = nhap["ban_thiet_ke"] if nhap else s.version(base)
    return {
        "phien_ban": base, "moi_nhat": s.latest, "ban_thiet_ke": design,
        "nhap": {"tu_ban": nhap.get("tu_ban"), "luc": nhap.get("luc"), "thay_doi": nhap.get("thay_doi", []),
                 "cu": nhap.get("tu_ban") != base} if nhap else None,
        "kiem_tra": quick_findings(d, base, design), "khoa": lock,
    }


def _avoid_columns(design: dict[str, Any], thao_tac: list[dict[str, Any]], keo: Iterable[str] = ()) -> dict[str, Any]:
    """Cửa vừa thêm, vừa kéo, hay nằm trong ngôi nhà vừa kéo tường ngoài (`keo`) mà đè lên cột (giao diện không biết cột
    khuất trong tường, và lưới cột chia lại khi nhà đổi cỡ): dời tới chỗ gần nhất luật gợi ý, miễn là ở đó hết lỗi mà
    không sinh lỗi khác. Không có chỗ thì để nguyên, kiểm tra nhanh sẽ báo."""
    added = {str(as_dict(op.get("gia_tri")).get("id")) for op in thao_tac
             if op.get("lam") == "them" and op.get("muc") == "cua"}
    ids = (added if len(added) <= 2 else set()) | set(keo)  # cả tầng chép lại thì để người dùng xem từng cửa
    if not ids:
        return design

    def errors(x: dict[str, Any]) -> dict[tuple, str]:
        return {_stamp(f): f["noi_dung"] for f in _check(x)[0] if f["muc"] == "loi"}

    found = errors(design)
    for nth in (0, 1):  # luật gợi ý tối đa hai chỗ, mỗi bên cột một chỗ
        spots = {ob[0]: _column_free_spots(design, ob[0], msg)[nth:nth + 1]
                 for (_, ma, ob), msg in found.items() if ma == "cua_trung_cot" and ob[0] in ids}
        moves = {cua: spot[0] for cua, spot in spots.items() if spot}
        while moves:  # dời mọi cửa một lượt rồi kiểm một lần; cửa nào chưa ổn thì bỏ ra, kiểm lại
            moved = apply_ops(design, [{"lam": "sua", "muc": "cua", "id": cua, "gia_tri": {"cach_m": cach}}
                                       for cua, cach in moves.items()])
            left = errors(moved)
            if set(left) < set(found) and not any(ma == "cua_trung_cot" and ob[0] in moves for _, ma, ob in left):
                design, found = moved, left
                break
            bad = {cua for cua in moves for stamp in left
                   if cua in stamp[2] and (stamp not in found or stamp[1] == "cua_trung_cot")}
            moves = {cua: cach for cua, cach in moves.items() if cua not in bad} if bad else {}
    return design


def _column_free_spots(design: dict[str, Any], cua: str, msg: str) -> list[float]:
    """Các chỗ (`cach_m`) mà thông báo của luật cửa trùng cột gợi ý dời cửa tới, chỗ gần nhất trước."""
    c = next(x for x in design["cua"] if x["id"] == cua)
    room = next(p for p in design["phong"] if p["id"] == c["phong"])["hcn"]
    middle = room["rong" if c["canh"] in ("truoc", "sau") else "sau"] / 2
    now = c["cach_m"] if c.get("cach_m") is not None else middle
    spots = [float(x.replace(",", ".")) for m in re.findall(r"dời cửa tới (.*)", msg)
             for x in re.findall(r"cach_m = ([0-9]+(?:,[0-9]+)?)", m)]
    return sorted(spots, key=lambda x: abs(x - now))


def edit_draft(d: Path, thao_tac: list[dict[str, Any]], keo: Iterable[str] = ()) -> dict[str, Any]:
    """Áp một lô thao tác (đúng dạng của công cụ sua_thiet_ke) lên bản nháp. `keo`: mã các cửa được tự né cột.
    Bản nháp trùng bản gốc thì tự bỏ."""
    d = Path(d)
    with _lock:
        s = Session(d)
        if msg := _locked_reason(list_jobs(d)):
            raise ValueError(msg)
        base = delivered_version(s)
        if base is None:
            raise ValueError("Chưa có bản nào dựng xong để sửa.")
        nhap = read_draft(d)
        tu_ban = nhap["tu_ban"] if nhap else base
        current = nhap["ban_thiet_ke"] if nhap else s.version(base)
        try:
            design = apply_ops(current, thao_tac)
        except EditError as e:
            raise SchemaError(str(e)) from None
        try:
            BanThietKe.model_validate(design)
        except ValidationError as e:
            loi = _field_errors(design, e)
            raise SchemaError("Chưa lưu: " + "; ".join(f"{x['truong'] or x['muc']} {x['thong_diep']}" for x in loi),
                              loi) from None
        design = _avoid_columns(design, thao_tac, keo)
        changes = compare_designs(s.version(tu_ban), design)
        if changes:
            _write_draft(d, {"tu_ban": tu_ban, "luc": time.time(), "ban_thiet_ke": design, "thay_doi": changes})
        else:
            remove_file(d / DRAFT_FILE)
    return editor_view(d)


def discard_draft(d: Path) -> dict[str, Any]:
    with _lock:
        remove_file(Path(d) / DRAFT_FILE)
        if not _locked_reason(list_jobs(d)):
            requeue_stopped_export(d, delivered_version(Session(d)))
    return editor_view(d)


def build_draft(d: Path) -> int:
    """Bấm "Kiểm tra đầy đủ và dựng lại": xếp việc sua_tay. Còn lỗi dữ liệu thì không dựng được, báo lý do."""
    d = Path(d)
    with _lock:
        if msg := _locked_reason(list_jobs(d)):
            raise ValueError(msg)
        nhap = read_draft(d)
        if not nhap:
            raise ValueError("Chưa sửa gì nên không có gì để dựng lại.")
        found, data_err = _check(nhap["ban_thiet_ke"])
        if data_err:
            first = next(f["noi_dung"] for f in found if f["muc"] == "loi")
            raise ValueError(f"Bản nháp còn lỗi dữ liệu nên chưa dựng được: {first}")
        job = add_job(d, "sua_tay", {"tu_ban": nhap["tu_ban"]})
    return int(job["so"])


def draft_summary(d: Path) -> dict[str, Any] | None:
    """Gọn cho ảnh chụp dự án (đầu trang): có bản nháp chưa dựng không."""
    nhap = read_draft(d)
    return {"tu_ban": nhap.get("tu_ban"), "so_thay_doi": len(nhap.get("thay_doi", []))} if nhap else None
