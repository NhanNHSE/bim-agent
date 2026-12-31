"""Màn 4: bảng khối lượng và chi phí của một bản đã xuất, sửa đơn giá tính lại ngay (không chạy agent, không dựng lại).

Dựng sẵn thư mục xuất giả (khoi-luong.json, xuat.json) thay vì chạy cả việc xuất: nhanh và số dễ tính tay.
Đơn giá mẫu (backend/outputs/cost/prices_tphcm_2026.json): BT_COT 1.950.000 đ/m³, THEP 23.000.000 đ/tấn, thuế GTGT 10 %.
"""

from __future__ import annotations

import csv
import json

import openpyxl
import pytest
from fastapi.testclient import TestClient

from backend.outputs.cost.estimate import load_prices
from backend.server.app import create_app
from backend.server.costs import cost_view, edit_prices, price_table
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
                            "nguon": by["BT_COT"]["nguon"]}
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
