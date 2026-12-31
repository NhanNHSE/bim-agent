"""Màn 4: bảng khối lượng và chi phí của một bản đã xuất; sửa đơn giá, thêm hạng mục ngoài mô hình thì tính lại ngay
(không chạy agent, không dựng lại).

Dựng sẵn thư mục xuất giả (khoi-luong.json, xuat.json) thay vì chạy cả việc xuất: nhanh và số dễ tính tay.
Đơn giá mẫu (backend/outputs/cost/prices_tphcm_2026.json): BT_COT 1.950.000 đ/m³, THEP 23.000.000 đ/tấn, thuế GTGT 10 %.
"""

from __future__ import annotations

import csv
import json
import shutil

import openpyxl
import pytest
from fastapi.testclient import TestClient

from backend.outputs.cost.estimate import estimate, load_prices
from backend.outputs.quantities.boq import BillItem
from backend.paths import DESIGNS
from backend.server.app import create_app
from backend.server.cost_edits import MAX_OWN_ITEMS, add_item, edit_item, edit_prices, remove_item
from backend.server.costs import cost_view, price_table
from tests.helpers.web import fake_dist

ITEMS = [
    {"ma": "BT_COT", "phan": "Phần thân", "ten": "Bê tông cột", "don_vi": "m3", "khoi_luong": 10.0,
     "cach_tinh": "đo thể tích trên IFC"},
    {"ma": "THEP", "phan": "Phần thân", "ten": "Cốt thép", "don_vi": "tấn", "khoi_luong": 2.0,
     "cach_tinh": "ước theo hàm lượng thép"},
    {"ma": "MOI_LA", "phan": "Phần khác (ước theo diện tích)", "ten": "Hạng mục chưa có giá", "don_vi": "m2",
     "khoi_luong": 5.0, "cach_tinh": "theo diện tích"},
]


def xuat_gia(d, n=1, items=ITEMS):
    out = d / "xuat" / f"v{n:03d}"
    out.mkdir(parents=True, exist_ok=True)
    (out / "khoi-luong.json").write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    manifest = {"ten": "nha-thu", "ngay": "04/12/2026", "kiem_tra": {"loi": 0, "canh_bao": 0, "goi_y": 0},
                "chi_phi": {"tong": 1, "tren_m2": 1, "dien_tich_san": 50.0}, "ban_ve": [], "file": {}}
    (out / "xuat.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    return out


def test_cost_table_from_saved_quantities(tmp_path):
    xuat_gia(tmp_path)
    k = cost_view(tmp_path, 1)
    by = {r["ma"]: r for r in k["dong"]}
    assert list(by) == ["BT_COT", "THEP", "MOI_LA"]  # theo thứ tự phần, giữ thứ tự hạng mục
    assert by["BT_COT"] == {"ma": "BT_COT", "phan": "Phần thân", "ten": "Bê tông cột", "don_vi": "m3",
                            "khoi_luong": 10.0, "cach_tinh": "đo thể tích trên IFC", "don_gia": 1950000.0,
                            "don_gia_mau": 1950000.0, "da_sua": False, "thanh_tien": 19500000.0,
                            "nguon": by["BT_COT"]["nguon"], "tu_them": False}
    assert by["MOI_LA"]["don_gia"] is None and by["MOI_LA"]["thanh_tien"] == 0.0
    assert k["thieu_gia"] == ["MOI_LA"]
    assert k["truoc_thue"] == pytest.approx(65_500_000) and k["thue"] == pytest.approx(6_550_000)
    assert k["tong"] == pytest.approx(72_050_000) and k["vat"] == 0.1
    assert k["dien_tich_san"] == 50.0 and k["tren_m2"] == pytest.approx(1_441_000)
    assert k["phien_ban"] == 1 and k["bang_gia"] == load_prices()["ten"] and k["so_da_sua"] == 0
    assert k["doi_chieu"]["chi_phi_m2"] == load_prices()["doi_chieu"]["chi_phi_xay_dung_dong_m2"]
    assert 0 < k["doi_chieu"]["ti_le"] < 1


def test_version_not_exported_has_no_table(tmp_path):
    xuat_gia(tmp_path)
    assert cost_view(tmp_path, 2) is None


def test_editing_prices_recosts_and_rewrites_every_exported_version(tmp_path):
    v1, v2 = xuat_gia(tmp_path, 1), xuat_gia(tmp_path, 2, ITEMS[:1])
    edit_prices(tmp_path, {"BT_COT": 2_000_000, "MOI_LA": 100_000})
    k = cost_view(tmp_path, 1)
    by = {r["ma"]: r for r in k["dong"]}
    assert by["BT_COT"]["don_gia"] == 2_000_000 and by["BT_COT"]["da_sua"] is True
    assert by["BT_COT"]["don_gia_mau"] == 1_950_000 and by["BT_COT"]["nguon"] == "bạn sửa"
    assert by["MOI_LA"]["don_gia"] == 100_000 and by["MOI_LA"]["don_gia_mau"] is None and k["thieu_gia"] == []
    assert k["tong"] == pytest.approx((20_000_000 + 46_000_000 + 500_000) * 1.1) and k["so_da_sua"] == 2
    # file tải về và tóm tắt ở màn kết quả theo giá mới, ở mọi bản đã xuất
    for out, total in ((v1, 73_150_000), (v2, 22_000_000)):
        assert json.loads((out / "xuat.json").read_text(encoding="utf-8"))["chi_phi"] == {
            "tong": total, "tren_m2": total // 50, "dien_tich_san": 50.0}
        rows = list(csv.DictReader((out / "chi-phi.csv").open(encoding="utf-8-sig")))
        assert next(r for r in rows if r["ma"] == "BT_COT")["don_gia"] == "2000000"
        ws = openpyxl.load_workbook(out / "chi-phi.xlsx").active
        assert 2_000_000 in [c.value for row in ws.iter_rows() for c in row]
    saved = json.loads((tmp_path / "don_gia.json").read_text(encoding="utf-8"))
    assert saved == {"sua": {"BT_COT": {"don_gia": 2000000.0, "don_vi": "m3"},
                             "MOI_LA": {"don_gia": 100000.0, "don_vi": "m2"}}}


def test_null_restores_the_sample_price(tmp_path):
    xuat_gia(tmp_path)
    edit_prices(tmp_path, {"BT_COT": 2_000_000})
    edit_prices(tmp_path, {"BT_COT": None})
    assert cost_view(tmp_path, 1)["tong"] == pytest.approx(72_050_000)
    assert json.loads((tmp_path / "don_gia.json").read_text(encoding="utf-8")) == {"sua": {}}


@pytest.mark.parametrize("bad", [{"BT_COT": -1}, {"BT_COT": "rẻ"}, {"BT_COT": True}, {"KHONG_CO": 5},
                                 {"BT_COT": 1e13}, {}])
def test_bad_prices_are_refused_and_nothing_changes(tmp_path, bad):
    xuat_gia(tmp_path)
    with pytest.raises(ValueError):
        edit_prices(tmp_path, bad)
    assert not (tmp_path / "don_gia.json").exists()


def test_project_price_table_feeds_the_next_export(tmp_path):
    xuat_gia(tmp_path)
    edit_prices(tmp_path, {"BT_COT": 2_000_000, "MOI_LA": 100_000})
    table = price_table(tmp_path)["don_gia"]
    assert table["BT_COT"]["don_gia"] == 2_000_000 and table["BT_COT"]["nguon"] == "bạn sửa"
    assert table["MOI_LA"] == {"don_vi": "m2", "don_gia": 100_000, "nguon": "bạn sửa"}
    assert table["THEP"] == load_prices()["don_gia"]["THEP"]
    assert price_table(tmp_path / "khong-co")["don_gia"] == load_prices()["don_gia"]


def test_old_exports_without_quantity_file_read_the_csv(tmp_path):
    out = xuat_gia(tmp_path)
    edit_prices(tmp_path, {"BT_COT": 1_950_000})  # ghi chi-phi.csv theo khuôn của lệnh xuat
    (out / "khoi-luong.json").unlink()
    k = cost_view(tmp_path, 1)
    assert [r["ma"] for r in k["dong"]] == ["BT_COT", "THEP", "MOI_LA"]
    assert k["tong"] == pytest.approx(72_050_000)


def test_api_reads_and_edits_prices(tmp_path):
    with TestClient(create_app(du_an=tmp_path / "du-an", dist=fake_dist(tmp_path), chay_nen=False)) as c:
        ma = c.post("/api/du-an", json={"mo_ta": "Nhà một tầng hai phòng, mái dốc lợp ngói"}).json()["ma"]
        d = tmp_path / "du-an" / ma
        assert c.get(f"/api/du-an/{ma}/chi-phi/1").status_code == 404
        xuat_gia(d)
        k = c.get(f"/api/du-an/{ma}/chi-phi/1").json()
        assert k["tong"] == pytest.approx(72_050_000)
        assert k["xlsx"] == f"/api/du-an/{ma}/file/xuat/v001/chi-phi.xlsx"
        r = c.put(f"/api/du-an/{ma}/don-gia?phien_ban=1", json={"don_gia": {"BT_COT": 2_000_000}})
        assert r.status_code == 200 and r.json()["tong"] == pytest.approx(72_600_000)
        r = c.put(f"/api/du-an/{ma}/don-gia?phien_ban=1", json={"don_gia": {"BT_COT": -5}})
        assert r.status_code == 400 and "đơn giá" in r.json()["loi"].lower()
        assert c.get(f"/api/du-an/{ma}/file/xuat/v001/chi-phi.xlsx").status_code == 200


# ───────────────────────── hạng mục tự thêm ─────────────────────────

GATE = {"ten": "Cổng sắt", "don_vi": "bộ", "khoi_luong": 1, "don_gia": 20_000_000}
FENCE = {"ten": "Tường rào", "don_vi": "m", "khoi_luong": 62.5, "don_gia": 1_000_000}


def own(d, n=1):
    return [r for r in cost_view(d, n)["dong"] if r["tu_them"]]


def test_own_items_join_the_total_but_not_the_house_price_per_m2(tmp_path):
    xuat_gia(tmp_path)
    before = cost_view(tmp_path, 1)
    add_item(tmp_path, GATE)
    add_item(tmp_path, FENCE)
    k = cost_view(tmp_path, 1)
    assert [(r["ma"], r["phan"], r["thanh_tien"]) for r in k["dong"][-2:]] == [
        ("TU_THEM_1", "Hạng mục tự thêm", 20_000_000), ("TU_THEM_2", "Hạng mục tự thêm", 62_500_000)]
    assert k["dong"][-1]["da_sua"] is False and k["dong"][-1]["don_gia_mau"] is None
    assert k["tong"] == pytest.approx(before["tong"] + 82_500_000 * 1.1)
    assert k["tong_tu_them"] == pytest.approx(90_750_000) and before["tong_tu_them"] == 0
    assert k["tren_m2"] == pytest.approx(before["tren_m2"])  # so với suất vốn: chỉ tính phần nhà
    assert k["doi_chieu"] == before["doi_chieu"]


def test_own_items_reach_every_exported_file_and_the_next_export(tmp_path):
    v1, v2 = xuat_gia(tmp_path, 1), xuat_gia(tmp_path, 2, ITEMS[:1])
    add_item(tmp_path, GATE)
    for out, total in ((v1, 72_050_000 + 22_000_000), (v2, 21_450_000 + 22_000_000)):
        chi_phi = json.loads((out / "xuat.json").read_text(encoding="utf-8"))["chi_phi"]
        assert chi_phi["tong"] == total and chi_phi["tren_m2"] == (total - 22_000_000) // 50
        row = list(csv.DictReader((out / "chi-phi.csv").open(encoding="utf-8-sig")))[-1]
        assert (row["phan"], row["hang_muc"], row["thanh_tien"]) == ("Hạng mục tự thêm", "Cổng sắt", "20000000")
        assert "Cổng sắt" in [c.value for c in openpyxl.load_workbook(out / "chi-phi.xlsx").active["C"]]
    xuat_gia(tmp_path, 3)  # bản dựng sau: chưa có gì để ghi lại mà bảng vẫn đủ
    assert [r["ten"] for r in own(tmp_path, 3)] == ["Cổng sắt"]
    # lệnh xuất dùng thẳng bảng giá của dự án nên báo cáo, Excel có luôn hạng mục tự thêm
    u = estimate([BillItem("BT_COT", "Phần thân", "Bê tông cột", "m3", 1.0, "đo")], 50.0, prices=price_table(tmp_path))
    assert [x.hang_muc.ten for x in u.dong] == ["Bê tông cột", "Cổng sắt"]
    assert u.theo_phan()["Hạng mục tự thêm"] == 20_000_000


def test_old_exports_do_not_count_own_items_twice(tmp_path):
    out = xuat_gia(tmp_path)
    add_item(tmp_path, GATE)  # chi-phi.csv giờ có cả dòng tự thêm
    total = cost_view(tmp_path, 1)["tong"]
    (out / "khoi-luong.json").unlink()
    assert cost_view(tmp_path, 1)["tong"] == pytest.approx(total) and len(own(tmp_path)) == 1


def test_edit_and_remove_own_items(tmp_path):
    xuat_gia(tmp_path)
    add_item(tmp_path, GATE)
    add_item(tmp_path, FENCE)
    edit_item(tmp_path, "TU_THEM_1", {"don_gia": 25_000_000})
    edit_item(tmp_path, "TU_THEM_2", {"khoi_luong": 60, "ten": "  Tường   rào gạch "})
    assert [(r["ten"], r["khoi_luong"], r["don_gia"]) for r in own(tmp_path)] == [
        ("Cổng sắt", 1, 25_000_000), ("Tường rào gạch", 60, 1_000_000)]
    remove_item(tmp_path, "TU_THEM_1")
    add_item(tmp_path, GATE)
    assert [r["ma"] for r in own(tmp_path)] == ["TU_THEM_2", "TU_THEM_3"]  # mã không trùng dòng còn lại
    remove_item(tmp_path, "TU_THEM_2")
    remove_item(tmp_path, "TU_THEM_3")
    assert cost_view(tmp_path, 1)["tong"] == pytest.approx(72_050_000)
    with pytest.raises(ValueError, match="không còn"):
        remove_item(tmp_path, "TU_THEM_3")


def test_own_items_and_edited_prices_do_not_erase_each_other(tmp_path):
    xuat_gia(tmp_path)
    edit_prices(tmp_path, {"BT_COT": 2_000_000})
    add_item(tmp_path, GATE)
    edit_prices(tmp_path, {"THEP": 24_000_000})
    k = cost_view(tmp_path, 1)
    assert k["so_da_sua"] == 2 and len(own(tmp_path)) == 1
    edit_prices(tmp_path, {"BT_COT": None, "THEP": None})  # "về toàn bộ giá mẫu" không xoá hạng mục tự thêm
    assert len(own(tmp_path)) == 1


def test_own_item_without_price_is_reported_missing(tmp_path):
    xuat_gia(tmp_path)
    add_item(tmp_path, {**GATE, "don_gia": None})
    k = cost_view(tmp_path, 1)
    assert k["thieu_gia"] == ["MOI_LA", "TU_THEM_1"] and k["tong"] == pytest.approx(72_050_000)


@pytest.mark.parametrize("bad", [
    {"ten": ""}, {"ten": "   "}, {"ten": None}, {"ten": "x" * 121}, {"ten": "=1+1"}, {"ten": "Cổng\x07"},
    {"don_vi": ""}, {"don_vi": "@SUM"}, {"don_vi": "đ" * 21},
    {"khoi_luong": 0}, {"khoi_luong": -2}, {"khoi_luong": None}, {"khoi_luong": "3"}, {"khoi_luong": True},
    {"khoi_luong": 0.0001}, {"khoi_luong": 1e8}, {"don_gia": -1}, {"don_gia": "rẻ"}, {"don_gia": 1e13},
])
def test_bad_own_items_are_refused_and_nothing_changes(tmp_path, bad):
    xuat_gia(tmp_path)
    with pytest.raises(ValueError):
        add_item(tmp_path, {**GATE, **bad})
    assert not (tmp_path / "don_gia.json").exists()
    add_item(tmp_path, GATE)
    with pytest.raises(ValueError):
        edit_item(tmp_path, "TU_THEM_1", bad)
    assert own(tmp_path)[0]["ten"] == "Cổng sắt"


def test_own_items_have_a_limit(tmp_path):
    xuat_gia(tmp_path)
    items = [{"ma": f"TU_THEM_{i + 1}", **GATE} for i in range(MAX_OWN_ITEMS)]
    (tmp_path / "don_gia.json").write_text(json.dumps({"sua": {}, "tu_them": items}), encoding="utf-8")
    with pytest.raises(ValueError, match="nhiều nhất"):
        add_item(tmp_path, GATE)


def test_suggestions_take_quantities_from_the_site(tmp_path):
    xuat_gia(tmp_path)
    by = {g["ten"]: g for g in cost_view(tmp_path, 1)["goi_y_them"]}
    assert by["Tường rào"]["khoi_luong"] is None and by["Cổng"]["khoi_luong"] == 1  # chưa đọc được bản thiết kế
    shutil.copy(DESIGNS / "biet-thu-mau.json", tmp_path / "v001.json")  # khu đất 15 × 20 m
    by = {g["ten"]: g for g in cost_view(tmp_path, 1)["goi_y_them"]}
    assert (by["Tường rào"]["khoi_luong"], by["Tường rào"]["don_vi"]) == (70.0, "m")
    assert "15 × 20 m" in by["Tường rào"]["ghi_chu"]
    assert 150 < by["Sân vườn"]["khoi_luong"] < 230 and by["Sân vườn"]["don_vi"] == "m2"
    assert not any("don_gia" in g for g in by.values())  # không đoán giá


def test_api_adds_edits_and_removes_own_items(tmp_path):
    with TestClient(create_app(du_an=tmp_path / "du-an", dist=fake_dist(tmp_path), chay_nen=False)) as c:
        ma = c.post("/api/du-an", json={"mo_ta": "Nhà một tầng hai phòng, mái dốc lợp ngói"}).json()["ma"]
        xuat_gia(tmp_path / "du-an" / ma)
        url, q = f"/api/du-an/{ma}/hang-muc", "?phien_ban=1"
        k = c.post(url + q, json=GATE).json()
        assert k["dong"][-1]["ten"] == "Cổng sắt" and k["canh_bao"] == []
        k = c.put(f"{url}/TU_THEM_1{q}", json={"khoi_luong": 2}).json()
        assert k["dong"][-1]["thanh_tien"] == 40_000_000
        r = c.post(url + q, json={**GATE, "ten": ""})
        assert r.status_code == 400 and r.json()["loi"] == "Tên hạng mục đang để trống."
        k = c.delete(f"{url}/TU_THEM_1{q}").json()
        assert not any(r["tu_them"] for r in k["dong"])
        assert c.delete(f"{url}/TU_THEM_1{q}").status_code == 400
