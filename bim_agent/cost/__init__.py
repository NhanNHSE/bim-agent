"""Ước tính chi phí: khối lượng (bim_agent.quantities) × bảng đơn giá JSON, kèm đối chiếu suất vốn đầu tư.

Kết quả là ước tính để định hướng, không thay dự toán. Bảng Excel ghi công thức (thành tiền = khối lượng × đơn
giá, các dòng cộng), nên người dùng sửa đơn giá ngay trong Excel cũng được.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, field
from pathlib import Path

from bim_agent.quantities import PHAN, HangMuc

PRICES_FILE = Path(__file__).with_name("don_gia_tphcm_2026.json")
DISCLAIMER = ("Ước tính, không thay dự toán. Khối lượng đo từ mô hình sơ bộ; đơn giá tham khảo, chưa xác nhận. "
              "Cần kỹ sư có chứng chỉ lập dự toán chính thức.")


def load_prices(path: str | Path | None = None) -> dict:
    return json.loads(Path(path or PRICES_FILE).read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Dong:
    hang_muc: HangMuc
    don_gia: float | None
    nguon: str

    @property
    def thanh_tien(self) -> float:
        return 0.0 if self.don_gia is None else self.hang_muc.khoi_luong * self.don_gia


@dataclass
class UocTinh:
    ten: str
    dong: list[Dong]
    dien_tich_san: float
    vat: float
    doi_chieu: dict = field(default_factory=dict)
    thi_truong: dict = field(default_factory=dict)
    bang_gia: str = ""

    @property
    def thieu_gia(self) -> list[str]:
        return [d.hang_muc.ma for d in self.dong if d.don_gia is None]

    def theo_phan(self) -> dict[str, float]:
        out = {p: 0.0 for p in PHAN}
        for d in self.dong:
            out[d.hang_muc.phan] += d.thanh_tien
        return {k: v for k, v in out.items() if v > 0}

    @property
    def truoc_thue(self) -> float:
        return sum(d.thanh_tien for d in self.dong)

    @property
    def thue(self) -> float:
        return self.truoc_thue * self.vat

    @property
    def tong(self) -> float:
        return self.truoc_thue + self.thue

    @property
    def tren_m2(self) -> float:
        return self.tong / self.dien_tich_san if self.dien_tich_san else 0.0

    @property
    def ti_le_doi_chieu(self) -> float | None:
        ref = self.doi_chieu.get("chi_phi_xay_dung_dong_m2")
        return self.tren_m2 / ref if ref else None


def estimate(items: list[HangMuc], dien_tich_san: float, ten: str = "", prices: dict | None = None) -> UocTinh:
    prices = prices or load_prices()
    table = prices["don_gia"]
    lines = []
    for it in items:
        p = table.get(it.ma)
        if p is None:
            lines.append(Dong(it, None, "chưa có đơn giá"))
            continue
        if p["don_vi"] != it.don_vi:
            raise ValueError(f"đơn giá {it.ma} tính theo {p['don_vi']}, khối lượng tính theo {it.don_vi}")
        lines.append(Dong(it, float(p["don_gia"]), p.get("nguon", "")))
    return UocTinh(ten, lines, dien_tich_san, float(prices.get("vat", 0.0)), prices.get("doi_chieu", {}),
                   prices.get("thi_truong", {}), prices.get("ten", ""))


# ───────────────────────── ghi file ─────────────────────────

CSV_COLUMNS = ["phan", "ma", "hang_muc", "don_vi", "khoi_luong", "don_gia", "thanh_tien", "cach_tinh",
               "nguon_don_gia"]


def write_csv(u: UocTinh, path: str | Path) -> Path:
    """CSV một dòng mỗi hạng mục (UTF-8 có BOM để Excel đọc đúng tiếng Việt)."""
    path = Path(path)
    with path.open("w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(CSV_COLUMNS)
        for d in u.dong:
            h = d.hang_muc
            w.writerow([h.phan, h.ma, h.ten, h.don_vi, f"{h.khoi_luong:.3f}",
                        "" if d.don_gia is None else f"{d.don_gia:.0f}", f"{d.thanh_tien:.0f}", h.cach_tinh, d.nguon])
    return path


def write_xlsx(u: UocTinh, path: str | Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    path = Path(path)
    wb = Workbook()
    ws = wb.active
    ws.title = "Chi phí"
    bold = Font(bold=True)
    head_fill = PatternFill("solid", fgColor="E8E2D4")
    sec_fill = PatternFill("solid", fgColor="F4F1EA")
    money, qty = "#,##0", "#,##0.00"

    ws["A1"] = f"ƯỚC TÍNH CHI PHÍ XÂY DỰNG: {u.ten}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A2"] = DISCLAIMER
    ws["A2"].font = Font(italic=True, color="9C2A1A")
    ws["A3"] = f"Bảng giá: {u.bang_gia}. Diện tích sàn: {str(round(u.dien_tich_san, 1)).replace('.', ',')} m²."
    header = ["STT", "Mã", "Hạng mục", "Đơn vị", "Khối lượng", "Đơn giá (đ)", "Thành tiền (đ)",
              "Cách tính khối lượng", "Nguồn đơn giá"]
    r = 5
    for c, text in enumerate(header, start=1):
        cell = ws.cell(r, c, text)
        cell.font, cell.fill = bold, head_fill
    ws.freeze_panes = "A6"
    r += 1
    subtotal_cells = []
    letters = "ABCDEFGHIJ"
    for k, phan in enumerate(p for p in PHAN if any(d.hang_muc.phan == p for d in u.dong)):
        ws.cell(r, 1, letters[k]).font = bold
        ws.cell(r, 3, phan).font = bold
        for c in range(1, 10):
            ws.cell(r, c).fill = sec_fill
        r += 1
        first = r
        n = 0
        for d in u.dong:
            h = d.hang_muc
            if h.phan != phan:
                continue
            n += 1
            ws.cell(r, 1, n)
            ws.cell(r, 2, h.ma)
            ws.cell(r, 3, h.ten)
            ws.cell(r, 4, h.don_vi)
            ws.cell(r, 5, h.khoi_luong).number_format = qty
            if d.don_gia is not None:
                ws.cell(r, 6, d.don_gia).number_format = money
            ws.cell(r, 7, f"=E{r}*F{r}").number_format = money
            ws.cell(r, 8, h.cach_tinh)
            ws.cell(r, 9, d.nguon)
            r += 1
        ws.cell(r, 3, f"Cộng {phan.lower()}").font = bold
        cell = ws.cell(r, 7, f"=SUM(G{first}:G{r - 1})")
        cell.number_format, cell.font = money, bold
        subtotal_cells.append(f"G{r}")
        r += 2

    def total(label: str, formula: str, fmt: str = money) -> str:
        nonlocal r
        ws.cell(r, 3, label).font = bold
        cell = ws.cell(r, 7, formula)
        cell.number_format, cell.font = fmt, bold
        ref = f"G{r}"
        r += 1
        return ref

    pre = total("Cộng trước thuế", "=" + "+".join(subtotal_cells))
    vat = total(f"Thuế GTGT {u.vat * 100:.0f} %", f"={pre}*{u.vat}")
    tot = total("TỔNG CỘNG", f"={pre}+{vat}")
    area_row = r
    ws.cell(r, 3, "Diện tích sàn (m²)")
    ws.cell(r, 7, round(u.dien_tich_san, 2)).number_format = qty
    r += 1
    per = total("Bình quân trên m² sàn", f"={tot}/G{area_row}")
    ref = u.doi_chieu.get("chi_phi_xay_dung_dong_m2")
    if ref:
        r += 1
        ws.cell(r, 3, f"Đối chiếu: chi phí xây dựng/m² sàn, {u.doi_chieu.get('van_ban', '')}")
        ws.cell(r, 7, ref).number_format = money
        ws.cell(r, 8, u.doi_chieu.get("pham_vi", ""))
        r += 1
        ws.cell(r, 3, "Tỉ lệ so với mức đối chiếu")
        ws.cell(r, 7, f"={per}/G{r - 1}").number_format = "0%"
    for c, width in enumerate([5, 13, 52, 7, 12, 14, 17, 60, 60], start=1):
        ws.column_dimensions[get_column_letter(c)].width = width
    for row in ws.iter_rows(min_row=6, max_row=r):
        for cell in row[7:9]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")

    notes = wb.create_sheet("Ghi chú")
    rows = [("Bảng giá", u.bang_gia), ("Lưu ý", DISCLAIMER)]
    if u.doi_chieu:
        rows += [("Đối chiếu", u.doi_chieu.get("van_ban", "")), ("", u.doi_chieu.get("mo_ta", "")),
                 ("", u.doi_chieu.get("pham_vi", "")), ("", u.doi_chieu.get("url", ""))]
    if u.thi_truong:
        lo, hi = (f"{x:,.0f}".replace(",", ".") for x in u.thi_truong.get("tron_goi_dong_m2", [0, 0]))
        rows += [("Giá thị trường", f"trọn gói {lo}–{hi} đ/m² quy đổi; {u.thi_truong.get('pham_vi', '')}"),
                 *(("", url) for url in u.thi_truong.get("nguon", []))]
    for i, (a, b) in enumerate(rows, start=1):
        notes.cell(i, 1, a).font = bold
        notes.cell(i, 2, b)
    notes.column_dimensions["A"].width = 16
    notes.column_dimensions["B"].width = 140
    wb.save(path)
    return path
