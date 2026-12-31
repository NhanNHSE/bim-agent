"""Ghi bảng chi phí ra CSV và Excel."""

from __future__ import annotations

import csv
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from backend.outputs.cost.estimate import COST_SECTIONS, DISCLAIMER, OWN_SECTION, Estimate

CSV_COLUMNS = ["phan", "ma", "hang_muc", "don_vi", "khoi_luong", "don_gia", "thanh_tien", "cach_tinh",
               "nguon_don_gia"]
XLSX_COLUMNS = [("STT", 5), ("Mã", 13), ("Hạng mục", 52), ("Đơn vị", 7), ("Khối lượng", 12), ("Đơn giá (đ)", 14),
                ("Thành tiền (đ)", 17), ("Cách tính khối lượng", 60), ("Nguồn đơn giá", 60)]  # (tên cột, bề rộng)
BOLD = Font(bold=True)
HEADER_FILL = PatternFill("solid", fgColor="E8E2D4")
SECTION_FILL = PatternFill("solid", fgColor="F4F1EA")
MONEY, QUANTITY = "#,##0", "#,##0.00"


def write_csv(u: Estimate, path: str | Path) -> Path:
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


def write_xlsx(u: Estimate, path: str | Path) -> Path:
    """Excel có công thức: sửa khối lượng hay đơn giá thì thành tiền và tổng tự tính lại."""
    wb = Workbook()
    _CostSheet(wb.active, u).fill()
    _fill_notes(wb.create_sheet("Ghi chú"), u)
    wb.save(path)
    return Path(path)


class _CostSheet:
    """Ghi trang "Chi phí" từ trên xuống; `row` là dòng đang ghi."""

    def __init__(self, ws, u: Estimate):
        self.ws, self.u, self.row = ws, u, 1

    def fill(self) -> None:
        self.ws.title = "Chi phí"
        self._title()
        present = [p for p in COST_SECTIONS if any(d.hang_muc.phan == p for d in self.u.dong)]
        subtotals = {phan: self._section(letter, phan) for letter, phan in zip("ABCDEFGHIJ", present, strict=False)}
        self._totals(subtotals)
        for c, (_, width) in enumerate(XLSX_COLUMNS, start=1):
            self.ws.column_dimensions[get_column_letter(c)].width = width
        for row in self.ws.iter_rows(min_row=6, max_row=self.row):
            for cell in row[7:9]:
                cell.alignment = Alignment(wrap_text=True, vertical="top")

    def _title(self) -> None:
        ws, u = self.ws, self.u
        ws["A1"] = f"ƯỚC TÍNH CHI PHÍ XÂY DỰNG: {u.ten}"
        ws["A1"].font = Font(bold=True, size=14)
        ws["A2"] = DISCLAIMER
        ws["A2"].font = Font(italic=True, color="9C2A1A")
        ws["A3"] = f"Bảng giá: {u.bang_gia}. Diện tích sàn: {str(round(u.dien_tich_san, 1)).replace('.', ',')} m²."
        for c, (name, _) in enumerate(XLSX_COLUMNS, start=1):
            cell = ws.cell(5, c, name)
            cell.font, cell.fill = BOLD, HEADER_FILL
        ws.freeze_panes = "A6"
        self.row = 6

    def _section(self, letter: str, phan: str) -> str:
        """Một phần của bảng khối lượng; trả về ô cộng của phần."""
        ws = self.ws
        ws.cell(self.row, 1, letter).font = BOLD
        ws.cell(self.row, 3, phan).font = BOLD
        for c in range(1, len(XLSX_COLUMNS) + 1):
            ws.cell(self.row, c).fill = SECTION_FILL
        first = self.row + 1
        lines = [d for d in self.u.dong if d.hang_muc.phan == phan]
        for n, d in enumerate(lines, start=1):
            r, h = self.row + n, d.hang_muc
            for c, value in enumerate((n, h.ma, h.ten, h.don_vi), start=1):
                ws.cell(r, c, value)
            ws.cell(r, 5, h.khoi_luong).number_format = QUANTITY
            if d.don_gia is not None:
                ws.cell(r, 6, d.don_gia).number_format = MONEY
            ws.cell(r, 7, f"=E{r}*F{r}").number_format = MONEY
            ws.cell(r, 8, h.cach_tinh)
            ws.cell(r, 9, d.nguon)
        self.row = first + len(lines)
        subtotal = self._total(f"Cộng {phan.lower()}", f"=SUM(G{first}:G{self.row - 1})")
        self.row += 1
        return subtotal

    def _total(self, label: str, formula: str) -> str:
        """Một dòng tổng in đậm; trả về tên ô chứa số."""
        self.ws.cell(self.row, 3, label).font = BOLD
        cell = self.ws.cell(self.row, 7, formula)
        cell.number_format, cell.font = MONEY, BOLD
        self.row += 1
        return cell.coordinate

    def _totals(self, subtotals: dict[str, str]) -> None:
        """Các dòng tổng. `subtotals`: phần → ô cộng của phần."""
        ws, u = self.ws, self.u
        before_tax = self._total("Cộng trước thuế", "=" + "+".join(subtotals.values()))
        vat = self._total(f"Thuế GTGT {u.vat * 100:.0f} %", f"={before_tax}*{u.vat}")
        total = self._total("TỔNG CỘNG", f"={before_tax}+{vat}")
        ws.cell(self.row, 3, "Diện tích sàn (m²)")
        area = ws.cell(self.row, 7, round(u.dien_tich_san, 2))
        area.number_format = QUANTITY
        self.row += 1
        own = subtotals.get(OWN_SECTION)
        if own is None:
            per_m2 = self._total("Bình quân trên m² sàn", f"={total}/{area.coordinate}")
        else:
            per_m2 = self._total("Bình quân trên m² sàn (không gồm hạng mục tự thêm)",
                                 f"=({total}-{own}*(1+{u.vat}))/{area.coordinate}")
        reference = u.doi_chieu.get("chi_phi_xay_dung_dong_m2")
        if reference:
            self.row += 1
            ws.cell(self.row, 3, f"Đối chiếu: chi phí xây dựng/m² sàn, {u.doi_chieu.get('van_ban', '')}")
            cell = ws.cell(self.row, 7, reference)
            cell.number_format = MONEY
            ws.cell(self.row, 8, u.doi_chieu.get("pham_vi", ""))
            self.row += 1
            ws.cell(self.row, 3, "Tỉ lệ so với mức đối chiếu")
            ws.cell(self.row, 7, f"={per_m2}/{cell.coordinate}").number_format = "0%"


def _fill_notes(ws, u: Estimate) -> None:
    rows = [("Bảng giá", u.bang_gia), ("Lưu ý", DISCLAIMER)]
    if u.doi_chieu:
        rows += [("Đối chiếu", u.doi_chieu.get("van_ban", "")), ("", u.doi_chieu.get("mo_ta", "")),
                 ("", u.doi_chieu.get("pham_vi", "")), ("", u.doi_chieu.get("url", ""))]
    if u.thi_truong:
        lo, hi = (f"{x:,.0f}".replace(",", ".") for x in u.thi_truong.get("tron_goi_dong_m2", [0, 0]))
        rows += [("Giá thị trường", f"trọn gói {lo}–{hi} đ/m² quy đổi; {u.thi_truong.get('pham_vi', '')}"),
                 *(("", url) for url in u.thi_truong.get("nguon", []))]
    for i, (label, text) in enumerate(rows, start=1):
        ws.cell(i, 1, label).font = BOLD
        ws.cell(i, 2, text)
    ws.column_dimensions["A"].width = 16
    ws.column_dimensions["B"].width = 140
