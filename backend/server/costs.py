"""Bảng khối lượng và chi phí của bản đã xuất (màn 4). Sửa đơn giá thì tính lại ngay: không chạy agent, không dựng lại.

Khối lượng đọc từ xuat/vNNN/khoi-luong.json (bản xuất cũ: chi-phi.csv). Đơn giá = bảng mẫu (outputs/cost) đè bằng những
dòng người dùng sửa, lưu ở <dự án>/don_gia.json dạng {"sua": {MÃ: {"don_gia", "don_vi"}}}. Sửa xong thì ghi lại
chi-phi.xlsx, chi-phi.csv và phần chi_phi của xuat.json ở mọi bản đã xuất, để file tải về luôn khớp số trên màn hình.
Tiền chỉ tính ở đây (giao diện hiện số máy chủ trả), một nguồn sự thật.
"""

from __future__ import annotations

import copy
import csv
import json
import math
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.agent.session import replace_file
from backend.outputs.cost.estimate import Estimate, estimate, load_prices
from backend.outputs.cost.workbook import write_csv, write_xlsx
from backend.outputs.quantities.boq import SECTIONS, BillItem

PRICES_FILE = "don_gia.json"
EDITED_SOURCE = "bạn sửa"
MAX_PRICE = 1e12  # đồng cho một đơn vị: chặn số gõ nhầm
_lock = threading.Lock()  # hai lần sửa gần nhau (gõ nhanh qua nhiều dòng) không được ghi đè nhau


def _read_json(f: Path) -> Any:
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _write(f: Path, write: Callable[[Path], Any], cho_s: float = 0.5) -> None:
    """Ghi file tạm rồi thay: đang ghi dở không bao giờ để lại file hỏng. File đang mở ở Excel thì báo OSError."""
    tmp = f.with_name(f".dang-ghi-{f.name}")  # giữ đuôi .xlsx/.csv cho thư viện ghi
    write(tmp)
    try:
        replace_file(tmp, f, wait_s=cho_s)
    except OSError:
        tmp.unlink(missing_ok=True)
        raise


def _edited_prices(d: Path) -> dict[str, dict[str, Any]]:
    data = _read_json(d / PRICES_FILE)
    return dict(data.get("sua") or {}) if isinstance(data, dict) else {}


def price_table(d: Path) -> dict:
    """Bảng đơn giá của dự án: bảng mẫu đè bằng những dòng người dùng đã sửa (dùng cho lần xuất sau)."""
    prices = copy.deepcopy(load_prices())
    for ma, v in _edited_prices(d).items():
        prices["don_gia"][ma] = {**prices["don_gia"].get(ma, {}), "don_vi": v["don_vi"], "don_gia": v["don_gia"],
                                 "nguon": EDITED_SOURCE}
    return prices


def bill_items(out: Path) -> list[BillItem] | None:
    rows = _read_json(out / "khoi-luong.json")
    if isinstance(rows, list):
        return [BillItem(ma=r["ma"], phan=r["phan"], ten=r["ten"], don_vi=r["don_vi"],
                         khoi_luong=float(r["khoi_luong"]), cach_tinh=r.get("cach_tinh", "")) for r in rows]
    f = out / "chi-phi.csv"  # bản xuất trước khi có khoi-luong.json
    if not f.exists():
        return None
    with f.open(encoding="utf-8-sig", newline="") as fh:
        return [BillItem(ma=r["ma"], phan=r["phan"], ten=r["hang_muc"], don_vi=r["don_vi"],
                         khoi_luong=float(r["khoi_luong"]), cach_tinh=r["cach_tinh"]) for r in csv.DictReader(fh)]


def _exported_versions(d: Path) -> list[Path]:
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
    mau, sua = load_prices()["don_gia"], _edited_prices(d)
    order = {p: i for i, p in enumerate(SECTIONS)}
    lines = sorted(enumerate(u.dong), key=lambda t: (order.get(t[1].hang_muc.phan, len(SECTIONS)), t[0]))
    rows = []
    for _, line in lines:
        h, m = line.hang_muc, mau.get(line.hang_muc.ma)
        rows.append({"ma": h.ma, "phan": h.phan, "ten": h.ten, "don_vi": h.don_vi, "khoi_luong": h.khoi_luong,
                     "cach_tinh": h.cach_tinh, "don_gia": line.don_gia,
                     "don_gia_mau": float(m["don_gia"]) if m else None, "da_sua": h.ma in sua,
                     "thanh_tien": line.thanh_tien, "nguon": line.nguon})
    ref = u.doi_chieu
    return {
        "phien_ban": n, "dong": rows, "truoc_thue": u.truoc_thue, "vat": u.vat, "thue": u.thue, "tong": u.tong,
        "dien_tich_san": u.dien_tich_san, "tren_m2": u.tren_m2, "thieu_gia": u.thieu_gia,
        "bang_gia": u.bang_gia, "ghi_chu": prices.get("ghi_chu", ""), "so_da_sua": len(sua),
        "doi_chieu": {"van_ban": ref.get("van_ban", ""), "chi_phi_m2": ref.get("chi_phi_xay_dung_dong_m2"),
                      "ti_le": u.ti_le_doi_chieu} if ref else None,
        "xlsx": f"/api/du-an/{d.name}/file/xuat/v{n:03d}/chi-phi.xlsx",
    }


def rewrite_cost_files(d: Path, n: int | None = None) -> list[str]:
    """Ghi lại chi-phi.xlsx, chi-phi.csv, chi_phi trong xuat.json theo đơn giá hiện tại (bản n, hoặc mọi bản đã
    xuất). Trả lời báo cho những bản không ghi được (thường do file đang mở trong Excel)."""
    warn = []
    for out in [d / "xuat" / f"v{n:03d}"] if n else _exported_versions(d):
        got = _estimate(d, out)
        if got is None:
            continue
        u, _, manifest = got
        manifest["chi_phi"] = {"tong": round(u.tong), "tren_m2": round(u.tren_m2), "dien_tich_san": u.dien_tich_san}
        try:
            _write(out / "chi-phi.xlsx", lambda p, u=u: write_xlsx(u, p))
            _write(out / "chi-phi.csv", lambda p, u=u: write_csv(u, p))
            _write(out / "xuat.json", lambda p, m=manifest: p.write_text(json.dumps(m, ensure_ascii=False, indent=2),
                                                                           encoding="utf-8"), cho_s=5.0)
        except OSError:
            warn.append(f"Chưa ghi được bảng chi phí của bản {out.name}: file đang mở ở chương trình khác (Excel?). "
                        "Đóng file rồi sửa lại một đơn giá để ghi lại.")
    return warn


def edit_prices(d: Path, changes: Any) -> list[str]:
    """Sửa đơn giá của dự án: {MÃ: số đồng cho một đơn vị}; None hoặc bằng giá mẫu thì về giá mẫu.
    Sai thì báo ValueError và không đổi gì. Trả lời báo của rewrite_cost_files."""
    if not isinstance(changes, dict) or not changes:
        raise ValueError("Chưa có đơn giá nào để sửa.")
    with _lock:
        mau = load_prices()["don_gia"]
        units = {h.ma: h.don_vi for out in _exported_versions(d) for h in bill_items(out) or []}
        sua = _edited_prices(d)
        for ma, v in changes.items():
            unit = units.get(ma) or (mau.get(ma) or {}).get("don_vi")
            if unit is None:
                raise ValueError(f"Không có hạng mục {ma} trong bảng khối lượng.")
            if v is None:
                sua.pop(ma, None)
                continue
            so = isinstance(v, int | float) and not isinstance(v, bool)
            if not so or not math.isfinite(v) or not 0 <= v <= MAX_PRICE:
                raise ValueError(f"Đơn giá {ma} phải là một số từ 0 tới 1.000 tỷ đồng.")
            m = mau.get(ma)
            if m and float(m["don_gia"]) == float(v) and m["don_vi"] == unit:
                sua.pop(ma, None)  # gõ lại đúng giá mẫu thì thôi coi là đã sửa
            else:
                sua[ma] = {"don_gia": float(v), "don_vi": unit}
        _write(d / PRICES_FILE, lambda p: p.write_text(json.dumps({"sua": sua}, ensure_ascii=False, indent=1),
                                                       encoding="utf-8"), cho_s=5.0)
        return rewrite_cost_files(d)
