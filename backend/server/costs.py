"""Bảng khối lượng và chi phí của bản đã xuất (màn 4): đọc, tính, ghi lại file. Phần người dùng sửa: cost_edits.py.

Khối lượng đọc từ xuat/vNNN/khoi-luong.json (bản xuất cũ: chi-phi.csv). Những gì người dùng sửa nằm ở don_gia.json của
dự án, nên bản dựng sau vẫn còn:

    {"sua": {MÃ: {"don_gia", "don_vi"}},                                  đơn giá đè lên bảng mẫu (outputs/cost)
     "tu_them": [{"ma", "ten", "don_vi", "khoi_luong", "don_gia"}]}       hạng mục ngoài mô hình

Sửa xong thì ghi lại chi-phi.xlsx, chi-phi.csv và phần chi_phi của xuat.json ở mọi bản đã xuất, để file tải về luôn khớp
số trên màn hình. Tiền chỉ tính ở đây (giao diện hiện số máy chủ trả), một nguồn sự thật.
"""

from __future__ import annotations

import copy
import csv
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.agent.session import replace_file
from backend.design.loader import DesignError, load
from backend.outputs.cost.estimate import COST_SECTIONS, OWN_SECTION, Estimate, estimate, load_prices
from backend.outputs.cost.suggestions import suggested_items
from backend.outputs.cost.workbook import write_csv, write_xlsx
from backend.outputs.quantities.boq import BillItem

PRICES_FILE = "don_gia.json"
EDITED_SOURCE = "bạn sửa"


def _read_json(f: Path) -> Any:
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def write_file(f: Path, write: Callable[[Path], Any], cho_s: float = 0.5) -> None:
    """Ghi file tạm rồi thay: đang ghi dở không bao giờ để lại file hỏng. File đang mở ở Excel thì báo OSError."""
    tmp = f.with_name(f".dang-ghi-{f.name}")  # giữ đuôi .xlsx/.csv cho thư viện ghi
    write(tmp)
    try:
        replace_file(tmp, f, wait_s=cho_s)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def edited_prices(d: Path) -> dict[str, dict[str, Any]]:
    data = _read_json(d / PRICES_FILE)
    return dict(data.get("sua") or {}) if isinstance(data, dict) else {}


def own_items(d: Path) -> list[dict[str, Any]]:
    data = _read_json(d / PRICES_FILE)
    return list(data.get("tu_them") or []) if isinstance(data, dict) else []


def price_table(d: Path) -> dict:
    """Bảng giá của dự án: bảng mẫu đè bằng những dòng người dùng đã sửa, kèm hạng mục tự thêm (dùng cả khi xuất)."""
    prices = copy.deepcopy(load_prices())
    for ma, v in edited_prices(d).items():
        prices["don_gia"][ma] = {**prices["don_gia"].get(ma, {}), "don_vi": v["don_vi"], "don_gia": v["don_gia"],
                                 "nguon": EDITED_SOURCE}
    prices["tu_them"] = own_items(d)
    return prices


def bill_items(out: Path) -> list[BillItem] | None:
    """Khối lượng đo từ mô hình của một bản đã xuất (không gồm hạng mục tự thêm)."""
    rows = _read_json(out / "khoi-luong.json")
    if isinstance(rows, list):
        return [BillItem(ma=r["ma"], phan=r["phan"], ten=r["ten"], don_vi=r["don_vi"],
                         khoi_luong=float(r["khoi_luong"]), cach_tinh=r.get("cach_tinh", "")) for r in rows]
    f = out / "chi-phi.csv"  # bản xuất trước khi có khoi-luong.json
    if not f.exists():
        return None
    with f.open(encoding="utf-8-sig", newline="") as fh:
        return [BillItem(ma=r["ma"], phan=r["phan"], ten=r["hang_muc"], don_vi=r["don_vi"],
                         khoi_luong=float(r["khoi_luong"]), cach_tinh=r["cach_tinh"]) for r in csv.DictReader(fh)
                if r["phan"] != OWN_SECTION]


def exported_versions(d: Path) -> list[Path]:
    return sorted((d / "xuat").glob("v[0-9][0-9][0-9]"))


def _estimate(d: Path, out: Path) -> tuple[Estimate, dict, dict] | None:
    items = bill_items(out)
    manifest = _read_json(out / "xuat.json")
    if items is None or not isinstance(manifest, dict):
        return None
    area = float((manifest.get("chi_phi") or {}).get("dien_tich_san") or 0.0)
    prices = price_table(d)
    return estimate(items, area, manifest.get("ten", ""), prices), prices, manifest


def cost_view(d: Path, n: int) -> dict[str, Any] | None:
    """Bảng của bản n (None nếu bản đó chưa xuất): từng hạng mục theo phần, tổng, so với suất vốn đầu tư."""
    got = _estimate(d, d / "xuat" / f"v{n:03d}")
    if got is None:
        return None
    u, prices, _ = got
    mau, sua = load_prices()["don_gia"], edited_prices(d)
    order = {p: i for i, p in enumerate(COST_SECTIONS)}
    lines = sorted(enumerate(u.dong), key=lambda t: (order.get(t[1].hang_muc.phan, len(COST_SECTIONS)), t[0]))
    rows = []
    for _, line in lines:
        h, m = line.hang_muc, mau.get(line.hang_muc.ma)
        rows.append({"ma": h.ma, "phan": h.phan, "ten": h.ten, "don_vi": h.don_vi, "khoi_luong": h.khoi_luong,
                     "cach_tinh": h.cach_tinh, "don_gia": line.don_gia,
                     "don_gia_mau": float(m["don_gia"]) if m else None, "da_sua": h.ma in sua,
                     "thanh_tien": line.thanh_tien, "nguon": line.nguon, "tu_them": h.phan == OWN_SECTION})
    ref = u.doi_chieu
    return {
        "phien_ban": n, "dong": rows, "truoc_thue": u.truoc_thue, "vat": u.vat, "thue": u.thue, "tong": u.tong,
        "dien_tich_san": u.dien_tich_san, "tren_m2": u.tren_m2, "thieu_gia": u.thieu_gia,
        "bang_gia": u.bang_gia, "ghi_chu": prices.get("ghi_chu", ""), "so_da_sua": len(sua),
        "tong_tu_them": u.tu_them * (1 + u.vat), "goi_y_them": _suggestions(d, n),
        "doi_chieu": {"van_ban": ref.get("van_ban", ""), "chi_phi_m2": ref.get("chi_phi_xay_dung_dong_m2"),
                      "ti_le": u.ti_le_doi_chieu} if ref else None,
        "xlsx": f"/api/du-an/{d.name}/file/xuat/v{n:03d}/chi-phi.xlsx",
    }


def _suggestions(d: Path, n: int) -> list[dict[str, Any]]:
    try:
        bt = load(d / f"v{n:03d}.json")
    except (OSError, ValueError, DesignError):  # gợi ý thiếu số lượng còn hơn không mở được bảng chi phí
        bt = None
    return suggested_items(bt)


def rewrite_cost_files(d: Path, n: int | None = None) -> list[str]:
    """Ghi lại chi-phi.xlsx, chi-phi.csv, chi_phi trong xuat.json theo đơn giá hiện tại (bản n, hoặc mọi bản đã
    xuất). Trả lời báo cho những bản không ghi được (thường do file đang mở trong Excel)."""
    warn = []
    for out in [d / "xuat" / f"v{n:03d}"] if n else exported_versions(d):
        got = _estimate(d, out)
        if got is None:
            continue
        u, _, manifest = got
        manifest["chi_phi"] = {"tong": round(u.tong), "tren_m2": round(u.tren_m2), "dien_tich_san": u.dien_tich_san}
        try:
            write_file(out / "chi-phi.xlsx", lambda p, u=u: write_xlsx(u, p))
            write_file(out / "chi-phi.csv", lambda p, u=u: write_csv(u, p))
            text = json.dumps(manifest, ensure_ascii=False, indent=2)
            write_file(out / "xuat.json", lambda p, text=text: p.write_text(text, encoding="utf-8"), cho_s=5.0)
        except OSError:
            warn.append(f"Chưa ghi được bảng chi phí của bản {out.name}: file đang mở ở chương trình khác (Excel?). "
                        "Đóng file rồi sửa lại một dòng để ghi lại.")
    return warn
