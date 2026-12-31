"""Ước tính chi phí: phép nhân, cộng, thuế, bảng giá phủ đủ mã hạng mục, file Excel và CSV."""

from __future__ import annotations

import csv
import re

import pytest
from openpyxl import load_workbook

from backend.outputs.cost.estimate import DISCLAIMER, estimate, load_prices
from backend.outputs.cost.workbook import write_csv, write_xlsx
from backend.outputs.quantities.boq import BillItem
from backend.paths import ROOT


def items() -> list[BillItem]:
    return [
        BillItem("BT_MONG", "Phần ngầm", "Bê tông móng", "m3", 10.0, "đo"),
        BillItem("BT_COT", "Phần thân", "Bê tông cột", "m3", 5.0, "đo"),
        BillItem("LOP_NGOI", "Mái", "Lợp ngói", "m2", 100.0, "đo"),
    ]


def prices() -> dict:
    return {
        "ten": "Bảng thử", "vat": 0.1,
        "doi_chieu": {"van_ban": "thử", "chi_phi_xay_dung_dong_m2": 1_000_000},
        "don_gia": {
            "BT_MONG": {"don_vi": "m3", "don_gia": 2_000_000, "nguon": "a"},
            "BT_COT": {"don_vi": "m3", "don_gia": 3_000_000, "nguon": "b"},
            "LOP_NGOI": {"don_vi": "m2", "don_gia": 500_000, "nguon": "c"},
        },
    }


def test_totals_vat_and_per_m2():
    u = estimate(items(), 100.0, "Nhà thử", prices())
    assert u.truoc_thue == pytest.approx(10 * 2e6 + 5 * 3e6 + 100 * 5e5)  # 85 triệu
    assert u.thue == pytest.approx(8.5e6) and u.tong == pytest.approx(93.5e6)
    assert u.tren_m2 == pytest.approx(935_000)
    assert u.ti_le_doi_chieu == pytest.approx(0.935)
    assert u.theo_phan() == {"Phần ngầm": 20e6, "Phần thân": 15e6, "Mái": 50e6}


def test_missing_price_is_reported_not_guessed():
    p = prices()
    del p["don_gia"]["LOP_NGOI"]
    u = estimate(items(), 100.0, prices=p)
    assert u.thieu_gia == ["LOP_NGOI"] and u.truoc_thue == pytest.approx(35e6)


def test_unit_mismatch_is_an_error():
    p = prices()
    p["don_gia"]["BT_COT"]["don_vi"] = "m2"
    with pytest.raises(ValueError, match="BT_COT"):
        estimate(items(), 100.0, prices=p)


def test_price_table_covers_every_bill_code_with_matching_unit():
    src = (ROOT / "backend" / "outputs" / "quantities" / "boq.py").read_text(encoding="utf-8")
    codes = dict(re.findall(r'add\("([A-Z_]+)", (?:f?"[^"]*"|f"[^"]*"), "([^"]+)"', src))
    table = load_prices()
    assert len(codes) >= 30
    for ma, unit in codes.items():
        assert ma in table["don_gia"], ma
        assert table["don_gia"][ma]["don_vi"] == unit, ma
        assert table["don_gia"][ma]["don_gia"] > 0 and table["don_gia"][ma]["nguon"]
    ref = table["doi_chieu"]
    assert ref["chi_phi_xay_dung_dong_m2"] == 9_135_000 and "425/QĐ-BXD" in ref["van_ban"]


def test_excel_has_formulas_and_disclaimer(tmp_path):
    u = estimate(items(), 100.0, "Nhà thử", prices())
    ws = load_workbook(write_xlsx(u, tmp_path / "chi_phi.xlsx"))["Chi phí"]
    cells = {(c.row, c.column): c.value for row in ws.iter_rows() for c in row if c.value is not None}
    assert DISCLAIMER in cells.values()
    line = next(r for (r, c), v in cells.items() if v == "BT_COT")
    assert cells[(line, 5)] == 5.0 and cells[(line, 6)] == 3_000_000 and cells[(line, 7)] == f"=E{line}*F{line}"
    labels = {v: r for (r, c), v in cells.items() if c == 3}
    assert str(cells[(labels["TỔNG CỘNG"], 7)]).startswith("=")
    assert cells[(labels["Diện tích sàn (m²)"], 7)] == 100.0


def test_csv_one_row_per_item(tmp_path):
    u = estimate(items(), 100.0, prices=prices())
    with write_csv(u, tmp_path / "chi_phi.csv").open(encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    assert [r["ma"] for r in rows] == ["BT_MONG", "BT_COT", "LOP_NGOI"]
    assert rows[1]["thanh_tien"] == "15000000"


def test_excel_keeps_own_items_out_of_the_house_price_per_m2(tmp_path):
    gate = {"ma": "TU_THEM_1", "ten": "Cổng", "don_vi": "bộ", "khoi_luong": 1.0, "don_gia": 15e6}
    p = {**prices(), "tu_them": [gate]}
    u = estimate(items(), 100.0, "Nhà thử", p)
    assert u.tong == pytest.approx(110e6) and u.tren_m2 == pytest.approx(935_000)
    ws = load_workbook(write_xlsx(u, tmp_path / "chi_phi.xlsx"))["Chi phí"]
    row = {ws.cell(r, 3).value: r for r in range(1, ws.max_row + 1)}
    own = f"G{row['Cộng hạng mục tự thêm']}"
    assert own in ws.cell(row["Cộng trước thuế"], 7).value
    total, area = f"G{row['TỔNG CỘNG']}", f"G{row['Diện tích sàn (m²)']}"
    per_m2 = ws.cell(row["Bình quân trên m² sàn (không gồm hạng mục tự thêm)"], 7).value
    assert per_m2 == f"=({total}-{own}*(1+0.1))/{area}"
