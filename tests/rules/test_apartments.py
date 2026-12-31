"""Luật QCVN 04:2021/BXD cho nhà chung cư: diện tích căn hộ (2.2.4.1), tỷ lệ căn nhỏ (2.2.4.2), phòng ngủ (2.2.4.4),
chiều cao thông thủy (2.2.10), cửa sổ cứu nạn (2.2.11), lan can 1,4 m (2.2.12), thang máy (2.4.1–2.4.3).

Tòa thử `flats()`: tòa văn phòng thử (tests/helpers/designs.py) đổi thành chung cư. Tầng 1 là cửa hàng; từ tầng 2 mỗi
tầng 5 căn hộ: A, B, C phía trước (10 × 6 m, thông thủy 55,7 / 56,6 / 55,7 m²), D, E phía sau (12 × 4 m, thông thủy
44,3 m²); căn nào cũng có cửa sổ 1,2 × 1,4 m trên tường ngoài. Tường ngoài 0,22 m, tường trong 0,11 m, sàn 0,12 m
(tầng cao 3,6 m → thông thủy 3,48 m). Với `length=14`: A, C thông thủy 25,1 m², B 26,1 m², D, E 14,5 m².
"""

from __future__ import annotations

import pytest

from backend.rules import RULES, apartments, check, load_sources
from backend.rules.apartments import APARTMENT_RULES, clear_need, fire_lift_reason, lifts_needed
from tests.helpers.designs import H, bt_of, ctx_of, door, find, office, room

FLATS = ("A", "B", "C", "D", "E")
WINDOW_EDGE = {"A": "truoc", "B": "truoc", "C": "truoc", "D": "sau", "E": "sau"}


def flats(length: float = 30, floors: int = 2, lift: bool = False) -> dict:
    d = office(length=length, loai="chung_cu")
    for p in d["phong"]:
        if p["loai"] == "van_phong":
            p["loai"] = "can_ho" if p["tang"] == "T2" else "thuong_mai"
        if lift and p["id"] in ("E-1", "E-2"):
            p["loai"] = "thang_may"
    d["cua"] += [{"id": f"W{x}", "loai": "cua_so", "mau": "chu_nhat", "phong": f"{x}-2", "canh": WINDOW_EDGE[x],
                  "rong_m": 1.2, "cao_m": 1.4} for x in FLATS if not (lift and x == "E")]
    d["tang"] += [{"id": f"T{n}", "ten": f"Tầng {n}", "cao_m": 3.6, "giong_tang": "T2"} for n in range(3, floors + 1)]
    d["khoi"][0]["den_tang"] = f"T{floors}"
    return d


def found(d, ma: str | None = None, muc: str | None = None):
    return [f for f in check(bt_of(d)) if f.ma in APARTMENT_RULES and (ma is None or f.ma == ma)
            and (muc is None or f.muc == muc)]


def ids(fs) -> set[tuple[str, ...]]:
    return {f.doi_tuong for f in fs}


def test_rules_are_registered_for_apartment_buildings_with_sources():
    sources = load_sources()
    assert APARTMENT_RULES == {"can_ho_toi_thieu", "ty_le_can_nho", "phong_ngu_chung_cu", "cao_thong_thuy_chung_cu",
                               "cua_so_cuu_nan", "lan_can_chung_cu", "thang_may_chung_cu"}
    for ma in APARTMENT_RULES:
        r = RULES[ma]
        assert r.nhom == "quy_chuan" and r.loai == {"chung_cu"}, ma
        s = sources[r.nguon]
        assert s.van_ban.startswith("QCVN 04:2021/BXD") and s.xac_nhan and "moc.gov.vn" in s.url and s.dieu, ma


def test_clean_flats_only_get_the_small_flat_advice():
    fs = found(flats())
    assert [(f.ma, f.muc) for f in fs] == [("ty_le_can_nho", "goi_y")], "\n".join(map(str, fs))
    msg = fs[0].thong_diep
    assert "2/5 căn" in msg and "40 %" in msg and "thương mại" in msg
    assert ids(fs) == {("D-2", "E-2")}


def test_sample_apartment_block_passes_every_apartment_rule():
    fs = found("chung-cu-mau")
    assert fs == [], "\n".join(map(str, fs))


def test_other_building_types_skip_apartment_rules():
    assert not found(office())  # văn phòng
    d = flats()
    d["loai_cong_trinh"] = "nha_o"
    assert not found(d)


# ───────────────────────── 2.2.4: diện tích căn hộ, phòng ngủ ─────────────────────────


def test_flat_under_25_m2_is_an_error():
    fs = found(flats(length=14), "can_ho_toi_thieu")
    assert ids(fs) == {("D-2",), ("E-2",)} and {f.muc for f in fs} == {"loi"}
    msg = next(f.thong_diep for f in fs if f.doi_tuong == ("D-2",))
    assert "14,5 m²" in msg and "tối thiểu 25 m²" in msg


def test_balcony_counts_toward_flat_area():
    d = flats(length=14)
    d["ban_cong"] = [{"id": "BC-D", "ten": "Ban công D", "tang": "T2", "hcn": H(8, 17, 4, 2.75), "lan_can": "kinh"}]
    assert ids(found(d, "can_ho_toi_thieu")) == {("E-2",)}  # 14,49 + 11 = 25,49 m²
    d["ban_cong"][0]["hcn"]["sau"] = 2.5
    fs = [f for f in found(d, "can_ho_toi_thieu") if f.doi_tuong == ("D-2",)]
    assert len(fs) == 1 and "24,5 m²" in fs[0].thong_diep and "10,0 m² ban công" in fs[0].thong_diep


def test_flat_area_counts_every_typical_floor_once():
    fs = found(flats(length=14, floors=4), "can_ho_toi_thieu")
    assert ids(fs) == {("D-2",), ("E-2",)}  # bản sao ở T3, T4 gộp về căn mẫu


def test_small_flat_share_counts_flats_on_every_floor():
    fs = found(flats(floors=4), "ty_le_can_nho")
    assert len(fs) == 1 and "6/15 căn" in fs[0].thong_diep and "40 %" in fs[0].thong_diep
    assert ids(fs) == {("D-2", "E-2")}


def test_bedroom_under_9_m2_is_an_error():
    d = flats()
    find(d, "phong", "E-2").update(loai="ngu", hcn=H(20, 13, 2.5, 4))
    d["phong"].append(room("G-2", "T2", "can_ho", 22.5, 13, 9.5, 4))
    d["cua"] = [c for c in d["cua"] if c["id"] not in ("WE", "DE-2")] + [door("DE-2", "E-2", "truoc", 1.25)]
    fs = found(d, "phong_ngu_chung_cu")
    assert ids(fs) == {("E-2",)} and fs[0].muc == "loi"
    assert "8,9 m²" in fs[0].thong_diep and "tối thiểu 9 m²" in fs[0].thong_diep  # 2,39 × 3,725 = 8,90 m²
    find(d, "phong", "E-2")["hcn"] = H(20, 13, 3, 4)  # 2,89 × 3,725 = 10,77 m²
    find(d, "phong", "G-2")["hcn"] = H(23, 13, 9, 4)
    assert not found(d, "phong_ngu_chung_cu")


# ───────────────────────── 2.2.10: chiều cao thông thủy ─────────────────────────


def test_clear_height_needs_by_room_type():
    assert clear_need("can_ho", False) == 2.6 and clear_need("ngu", False) == 2.6 and clear_need("khach", False) == 2.6
    assert clear_need("bep", False) == 2.3 and clear_need("wc", False) == 2.3
    assert clear_need("ky_thuat", False) == 2.0 and clear_need("de_xe", True) == 2.0
    assert clear_need("wc", True) == 2.3  # khu vệ sinh dưới hầm vẫn cần 2,3 m
    assert clear_need("thuong_mai", False) is None and clear_need("sinh_hoat", False) is None


def test_low_flat_storey_is_an_error():
    d = flats()
    find(d, "tang", "T2")["cao_m"] = 2.7  # thông thủy 2,58 m
    fs = found(d, "cao_thong_thuy_chung_cu")
    assert ids(fs) == {(f"{x}-2",) for x in FLATS} and {f.muc for f in fs} == {"loi"}
    assert "2,58 m" in fs[0].thong_diep and "2,60 m" in fs[0].thong_diep
    find(d, "tang", "T2")["cao_m"] = 2.72  # thông thủy 2,60 m: vừa đủ
    assert not found(d, "cao_thong_thuy_chung_cu")


# ───────────────────────── 2.2.11: cửa sổ cứu nạn ─────────────────────────


def test_flat_without_balcony_needs_a_rescue_window():
    d = flats()
    d["cua"] = [c for c in d["cua"] if c["id"] != "WA"]
    fs = found(d, "cua_so_cuu_nan")
    assert ids(fs) == {("A-2",)} and fs[0].muc == "loi" and "600" in fs[0].thong_diep


def test_too_small_window_is_not_a_rescue_window():
    d = flats()
    find(d, "cua", "WA").update(rong_m=0.5)
    assert ids(found(d, "cua_so_cuu_nan")) == {("A-2",)}
    find(d, "cua", "WA").update(rong_m=0.6, cao_m=0.6)
    assert not found(d, "cua_so_cuu_nan")


def test_flat_with_a_balcony_needs_no_rescue_window():
    d = flats()
    d["cua"] = [c for c in d["cua"] if c["id"] != "WA"]
    d["ban_cong"] = [{"id": "BC-A", "ten": "Ban công A", "tang": "T2", "hcn": H(7, 3.6, 4, 1.4), "lan_can": "kinh"}]
    assert not found(d, "cua_so_cuu_nan")


# ───────────────────────── 2.2.12: lan can 1,4 m ─────────────────────────


def test_apartment_railings_are_built_1_4_m_high():
    d = flats()
    d["ban_cong"] = [{"id": "BC-A", "ten": "Ban công A", "tang": "T2", "hcn": H(7, 3.6, 4, 1.4), "lan_can": "kinh"}]
    c = ctx_of(d)
    assert c.asm.railing_h == pytest.approx(1.4)
    assert next(e for e in c.model.by_class("IfcRailing") if e.id == "BC-A-LC").props["cao_m"] == pytest.approx(1.4)
    assert ctx_of(office()).asm.railing_h == pytest.approx(1.1)  # công trình khác vẫn 1,1 m
    assert not found(d, "lan_can_chung_cu")


def test_railing_lower_than_1_4_m_is_an_error(monkeypatch):
    d = flats()
    d["ban_cong"] = [{"id": "BC-A", "ten": "Ban công A", "tang": "T2", "hcn": H(7, 3.6, 4, 1.4), "lan_can": "kinh"}]
    monkeypatch.setattr(apartments, "RAILING_MIN", 1.5)
    fs = found(d, "lan_can_chung_cu")
    assert ids(fs) == {("BC-A-LC",)} and fs[0].muc == "loi" and "1400 mm" in fs[0].thong_diep


def test_balcony_or_open_corridor_without_railing_is_an_error():
    d = flats()
    d["ban_cong"] = [{"id": "BC-A", "ten": "Ban công A", "tang": "T2", "hcn": H(7, 3.6, 4, 1.4), "lan_can": "khong"}]
    find(d, "phong", "E-2").update(loai="hanh_lang", ho="khong")
    d["cua"] = [c for c in d["cua"] if c["id"] != "WE"]
    assert ids(found(d, "lan_can_chung_cu")) == {("BC-A",), ("E-2",)}


def test_roof_landing_on_an_existing_slab_needs_no_railing_of_its_own():
    fs = [f for f in found("chung-cu-mau", "lan_can_chung_cu")]
    assert fs == []  # SAN-MAI: lối ra mái nằm trên sàn mái, không có lan can riêng


def test_roof_garden_parapet_must_reach_1_4_m():
    d = flats()
    d["mai"] = [{"id": "MAI", "kieu": "bang", "hcn": H(5, 5, 30, 12), "tren_tang": "T2", "vuon": True,
                 "tuong_chan_m": 1.1}]
    fs = found(d, "lan_can_chung_cu")
    assert ids(fs) == {("MAI",)} and "1100 mm" in fs[0].thong_diep
    d["mai"][0]["tuong_chan_m"] = 1.4
    assert not found(d, "lan_can_chung_cu")
    d["mai"][0].update(tuong_chan_m=1.1, lan_can="kinh")  # lan can kính dựng theo chiều cao lan can 1,4 m
    assert not found(d, "lan_can_chung_cu")
    d["mai"][0].update(vuon=False, lan_can="tuong")  # mái không khai thác: theo QCXDVN 05, không kiểm ở đây
    assert not found(d, "lan_can_chung_cu")


# ───────────────────────── 2.4: thang máy ─────────────────────────


def test_lifts_needed_by_storeys_and_flats():
    assert lifts_needed(4, 30, has_lift=False) == 0
    assert lifts_needed(5, 30, has_lift=False) == 1
    assert lifts_needed(9, 70, has_lift=True) == 1
    assert lifts_needed(9, 71, has_lift=True) == 2  # 1 thang / 70 căn
    assert lifts_needed(10, 20, has_lift=True) == 2
    assert lifts_needed(4, 150, has_lift=True) == 3  # nhà thấp có thang máy vẫn theo số căn
    assert lifts_needed(4, 150, has_lift=False) == 0


def test_five_storeys_without_lift_is_an_error():
    fs = found(flats(floors=5), "thang_may_chung_cu")
    assert len(fs) == 1 and fs[0].muc == "loi"
    assert "5 tầng" in fs[0].thong_diep and "1 thang máy" in fs[0].thong_diep
    assert not found(flats(floors=5, lift=True), "thang_may_chung_cu")


def test_ten_storeys_need_two_lifts():
    fs = found(flats(floors=10, lift=True), "thang_may_chung_cu")
    assert len(fs) == 1 and "10 tầng" in fs[0].thong_diep and "2 thang máy" in fs[0].thong_diep


def test_tum_counts_as_a_storey():
    d = flats(floors=4, lift=True)
    assert not found(d, "thang_may_chung_cu")
    d["tang"].append({"id": "TUM", "ten": "Tum", "cao_m": 3.0})
    d["khoi"].append({"id": "KT", "hcn": H(5, 11, 3, 6), "tu_tang": "TUM", "den_tang": "TUM"})
    d["phong"].append(room("TA-TUM", "TUM", "thang", 5, 11, 3, 6))
    for p in d["phong"]:
        if p["loai"] == "thang_may":
            p["loai"] = "kho"
    fs = found(d, "thang_may_chung_cu")
    assert len(fs) == 1 and "5 tầng" in fs[0].thong_diep  # 4 tầng + tum = 5 tầng (QCVN 04 mục 1.4.14)


def test_firefighting_lift_reason():
    assert fire_lift_reason(50.0, 9.0) is None
    assert "50,5 m" in fire_lift_reason(50.5, 0.0)
    assert "9,9 m" in fire_lift_reason(30.0, 9.9)


def test_tall_building_gets_a_firefighting_lift_warning(monkeypatch):
    d = flats(floors=5, lift=True)
    assert not found(d, "thang_may_chung_cu")
    monkeypatch.setattr(apartments, "fire_height", lambda ctx: 50.5)
    fs = found(d, "thang_may_chung_cu")
    assert [f.muc for f in fs] == ["canh_bao"] and "chữa cháy" in fs[0].thong_diep and "50,5 m" in fs[0].thong_diep
