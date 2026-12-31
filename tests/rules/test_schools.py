"""Luật trường học: TCVN 8793:2011 (trường tiểu học, mức cảnh báo vì là tiêu chuẩn) và TCVN 8794:2011 mục 4.2.4
(trường trung học). Chưa rõ cấp học (`cap_hoc` trống) thì không kiểm các điều này.

Trường thử `school()`: khối 30 m × (`depth` + `hall`) đặt ở x = 5, y = 5, các tầng cao `h` (mặc định 3,6 m). Mỗi
tầng: dải trước sâu `depth` gồm phòng học A (x 5–14), B (x 14–23), cầu thang TA rộng `wa`, phòng vệ sinh WC, cầu thang
TB rộng `wb` ở đầu phải; dải sau là hành lang HL rộng `hall` chạy suốt. Mỗi phòng học hai cửa 1,0 m ra hành lang (cách
đầu cạnh 1 m và 8 m) và một cửa sổ ở tường ngoài phía trước. Tường ngoài 0,22 m, tường trong 0,11 m, sàn 0,12 m.

Số đo với mặc định (depth 7, hall 2,5, wa = wb = 4,5): phòng học A lọt lòng 8,725 × 6,725 m (58,7 m²), B 8,89 × 6,725 m
(59,8 m²), mỗi tầng 70 học sinh (35 mỗi lớp). Hành lang lọt lòng 2,225 m. Cầu thang TA lọt lòng 4,39 × 6,725 m: vế
2,145 m; TB 4,225 m: vế 2,0625 m. Tiểu học dựng bậc 150 mm, dốc 23° (mặt bậc 353 mm).
"""

from __future__ import annotations

import pytest

from backend.rules import RULES, check, load_sources, schools
from backend.rules.schools import SCHOOL_RULES
from tests.helpers.designs import H, bt_of, find, office, room


def school(depth: float = 7, hall: float = 2.5, wa: float = 4.5, wb: float = 4.5, floors: int = 2,
           cap: str | None = "tieu_hoc", h: float = 3.6, open_hall: str | None = None) -> dict:
    wc = 30 - 18 - wa - wb
    rooms, doors = [], []
    for n in ("1", "2"):
        s = f"T{n}"
        rooms += [
            room(f"A-{n}", s, "hoc", 5, 5, 9, depth),
            room(f"B-{n}", s, "hoc", 14, 5, 9, depth),
            room(f"TA-{n}", s, "thang", 23, 5, wa, depth),
            room(f"WC-{n}", s, "wc", 23 + wa, 5, wc, depth),
            room(f"TB-{n}", s, "thang", 35 - wb, 5, wb, depth),
            room(f"HL-{n}", s, "hanh_lang", 5, 5 + depth, 30, hall, **({"ho": open_hall} if open_hall else {})),
        ]
        for x in ("A", "B"):
            doors += [
                {"id": f"D{x}1-{n}", "loai": "cua_di", "mau": "go", "phong": f"{x}-{n}", "canh": "sau", "cach_m": 1.0,
                 "rong_m": 1.0, "cao_m": 2.4},
                {"id": f"D{x}2-{n}", "loai": "cua_di", "mau": "go", "phong": f"{x}-{n}", "canh": "sau", "cach_m": 8.0,
                 "rong_m": 1.0, "cao_m": 2.4},
                {"id": f"W{x}-{n}", "loai": "cua_so", "mau": "chu_nhat", "phong": f"{x}-{n}", "canh": "truoc",
                 "rong_m": 2.4, "cao_m": 1.6},
            ]
        doors += [
            {"id": f"DTA-{n}", "loai": "cua_di", "mau": "go", "phong": f"TA-{n}", "canh": "sau", "rong_m": 1.4,
             "cao_m": 2.4},
            {"id": f"DTB-{n}", "loai": "cua_di", "mau": "go", "phong": f"TB-{n}", "canh": "sau", "rong_m": 1.4,
             "cao_m": 2.4},
            {"id": f"DWC-{n}", "loai": "cua_di", "mau": "go", "phong": f"WC-{n}", "canh": "sau", "rong_m": 0.9,
             "cao_m": 2.2},
        ]
    doors += [
        {"id": "D-HL-RA", "loai": "cua_di", "mau": "go", "phong": "HL-1", "canh": "trai", "rong_m": 1.4, "cao_m": 2.4},
        {"id": "D-TB-RA", "loai": "cua_di", "mau": "go", "phong": "TB-1", "canh": "phai", "rong_m": 1.4, "cao_m": 2.4},
    ]
    tang = [{"id": "T1", "ten": "Tầng 1", "cao_m": h}, {"id": "T2", "ten": "Tầng 2", "cao_m": h}]
    tang += [{"id": f"T{k}", "ten": f"Tầng {k}", "cao_m": h, "giong_tang": "T2"} for k in range(3, floors + 1)]
    return {
        "khuon": "ban-thiet-ke/1", "ten": "truong-thu", "tieu_de": "Trường thử", "loai_cong_trinh": "truong_hoc",
        "cap_hoc": cap, "khu_dat": {"rong_m": 40, "dai_m": depth + hall + 10},
        "tang": tang,
        "khoi": [{"id": "K", "hcn": H(5, 5, 30, depth + hall), "tu_tang": "T1", "den_tang": f"T{floors}"}],
        "phong": rooms,
        "cua": doors,
    }


def found(d, ma: str | None = None, muc: str | None = None):
    return [f for f in check(bt_of(d)) if f.ma in SCHOOL_RULES and (ma is None or f.ma == ma)
            and (muc is None or f.muc == muc)]


def ids(fs) -> set[tuple[str, ...]]:
    return {f.doi_tuong for f in fs}


def test_rules_are_registered_for_schools_with_sources():
    sources = load_sources()
    assert SCHOOL_RULES == {"so_tang_tieu_hoc", "so_tang_trung_hoc", "phong_hoc_tang_ham", "cao_thong_thuy_tieu_hoc",
                            "hanh_lang_tieu_hoc", "cau_thang_tieu_hoc", "rong_phong_hoc", "dien_tich_phong_hoc",
                            "cua_phong_hoc"}
    for ma in SCHOOL_RULES:
        r = RULES[ma]
        assert r.nhom == "quy_chuan" and r.loai == {"truong_hoc"}, ma
        s = sources[r.nguon]
        assert s.van_ban.startswith(("TCVN 8793:2011", "TCVN 8794:2011")) and s.xac_nhan and s.url and s.dieu, ma
        assert s.trich, ma
    assert sources[RULES["so_tang_trung_hoc"].nguon].van_ban.startswith("TCVN 8794:2011")


def test_clean_primary_school_has_no_findings():
    assert found(school()) == []


def test_sample_school_passes():
    assert [f for f in check(bt_of("truong-hoc-mau")) if f.ma in SCHOOL_RULES] == []


def test_sample_school_is_a_primary_school():
    assert bt_of("truong-hoc-mau").cap_hoc == "tieu_hoc"


def test_unknown_school_level_is_not_checked_against_the_school_standards():
    d = school(cap=None, hall=2.2, floors=4)
    find(d, "cua", "DB1-2")["rong_m"] = 0.9
    assert found(d) == []


def test_other_building_types_skip_school_rules():
    assert [f for f in check(bt_of(office())) if f.ma in SCHOOL_RULES] == []


# ───────────────────────── 4.2.4: số tầng ─────────────────────────


def test_primary_school_should_not_exceed_three_storeys():
    assert found(school(floors=3)) == []
    fs = found(school(floors=4), "so_tang_tieu_hoc")
    assert len(fs) == 1 and fs[0].muc == "canh_bao"
    assert "4 tầng" in fs[0].thong_diep and "3 tầng" in fs[0].thong_diep


def test_secondary_school_should_not_exceed_four_storeys():
    assert found(school(floors=4, cap="thcs"), "so_tang_trung_hoc") == []
    fs = found(school(floors=5, cap="thpt"), "so_tang_trung_hoc")
    assert len(fs) == 1 and fs[0].muc == "canh_bao" and "5 tầng" in fs[0].thong_diep
    assert found(school(floors=5, cap="thcs"), "so_tang_tieu_hoc") == []


def test_secondary_school_gets_only_the_storey_rule():
    d = school(cap="thcs", hall=2.2)
    find(d, "cua", "DB1-2")["rong_m"] = 0.9
    assert found(d) == []


# ───────────────────────── 5.1.4: tầng hầm ─────────────────────────


def test_classroom_in_a_basement():
    d = school()
    d["tang"].insert(0, {"id": "H1", "ten": "Tầng hầm", "cao_m": 3.3, "ham": True})
    d["khoi"].append({"id": "KH", "hcn": H(5, 5, 30, 9.5), "tu_tang": "H1", "den_tang": "H1"})
    d["phong"].append(room("HOC-H", "H1", "hoc", 5, 5, 30, 9.5))
    fs = found(d, "phong_hoc_tang_ham")
    assert ids(fs) == {("HOC-H",)} and fs[0].muc == "canh_bao"


# ───────────────────────── 5.1.7: chiều cao thông thủy ─────────────────────────


def test_clear_height_table():
    assert schools.CLEAR["hoc"] == 3.3 and schools.CLEAR["lam_viec"] == 3.3 and schools.CLEAR["wc"] == 2.7
    assert schools.CLEAR["kho"] == 2.7 and schools.CLEAR["hanh_lang"] == 2.4


def test_low_classrooms():
    fs = found(school(h=3.3), "cao_thong_thuy_tieu_hoc")
    assert ids(fs) == {("A-1",), ("B-1",), ("A-2",), ("B-2",)}
    assert all(f.muc == "canh_bao" and "3,18 m" in f.thong_diep and "3,3 m" in f.thong_diep for f in fs)


# ───────────────────────── 5.1.8: hành lang ─────────────────────────


def test_corridor_narrower_than_2_1_m():
    fs = found(school(hall=2.2), "hanh_lang_tieu_hoc")
    assert ids(fs) == {("HL-1",), ("HL-2",)}
    assert all(f.muc == "canh_bao" and "1,93 m" in f.thong_diep and "2,1 m" in f.thong_diep for f in fs)


def test_open_corridor_railing():
    assert found(school(open_hall="song_thep"), "hanh_lang_tieu_hoc") == []
    fs = found(school(open_hall="khong"), "hanh_lang_tieu_hoc")
    assert ids(fs) == {("HL-2",)} and fs[0].muc == "canh_bao" and "lan can" in fs[0].thong_diep


def test_corridor_railing_height(monkeypatch):
    monkeypatch.setattr(schools, "HALL_RAILING", 1.2)
    fs = found(school(open_hall="song_thep"), "hanh_lang_tieu_hoc")
    assert ids(fs) == {("HL-2-LC",)} and "1100 mm" in fs[0].thong_diep


# ───────────────────────── 5.1.9: cầu thang ─────────────────────────


def test_primary_school_stairs_are_built_with_low_risers_at_23_degrees():
    ctx_stairs = {e.id: e.props for e in check_model(school()).by_class("IfcStair")}
    p = ctx_stairs["CT-TA-1"]
    assert p["so_bac"] == 24 and p["cao_bac_m"] == pytest.approx(0.15)
    assert p["rong_bac_m"] == pytest.approx(0.15 / 0.42447, abs=1e-3)


def test_other_schools_keep_the_ordinary_stairs():
    p = {e.id: e.props for e in check_model(school(cap="thcs")).by_class("IfcStair")}["CT-TA-1"]
    assert p["so_bac"] == 22 and p["rong_bac_m"] == pytest.approx(0.28)


def test_stair_room_too_short_for_the_school_steps():
    fs = found(school(depth=6), "cau_thang_tieu_hoc")
    by = {f.doi_tuong: f for f in fs}
    assert set(by) == {("CT-TA-1",), ("CT-TB-1",)}
    ta = by[("CT-TA-1",)].thong_diep
    assert by[("CT-TA-1",)].muc == "canh_bao"
    assert "294 mm" in ta and "300 mm" in ta and "27" in ta and "0,51 m" in ta
    assert "dốc" in by[("CT-TB-1",)].thong_diep and "0,43 m" in by[("CT-TB-1",)].thong_diep


def test_stair_problems_list():
    assert schools.stair_problems(0.15, 0.3534) == []
    out = schools.stair_problems(0.17, 0.28)
    assert any("170 mm" in s for s in out) and any("280 mm" in s for s in out) and any("31" in s for s in out)
    assert any("21" in s for s in schools.stair_problems(0.12, 0.31))  # quá thoải: 21,2°


def test_main_stair_flight_under_1_8_m():
    fs = found(school(wa=3.8, wb=3.8), "cau_thang_tieu_hoc")
    assert ids(fs) == {("CT-TA-1",)}
    assert "chính" in fs[0].thong_diep and "1,795 m" in fs[0].thong_diep and "1,8 m" in fs[0].thong_diep


def test_auxiliary_stair_flight_under_1_2_m():
    fs = found(school(wb=2.6), "cau_thang_tieu_hoc")
    assert ids(fs) == {("CT-TB-1",)}
    assert "phụ" in fs[0].thong_diep and "vế 1,11" in fs[0].thong_diep and "1,2 m" in fs[0].thong_diep


def test_main_stair_needs_2_1_m_above_200_pupils(monkeypatch):
    assert found(school(wa=4.2, wb=4.2), "cau_thang_tieu_hoc") == []
    monkeypatch.setattr(schools, "PUPILS_MAIN", 60)
    fs = found(school(wa=4.2, wb=4.2), "cau_thang_tieu_hoc")
    assert ids(fs) == {("CT-TA-1",)}
    assert "70 học sinh" in fs[0].thong_diep and "2,1 m" in fs[0].thong_diep


def test_pupils_per_floor():
    from tests.helpers.designs import ctx_of

    ctx = ctx_of(school())
    assert schools.pupils(ctx, "T1") == 70 and schools.pupils(ctx, "T2") == 70


# ───────────────────────── 5.2.2, 5.2.3, 5.2.7, 5.2.8: phòng học ─────────────────────────


def test_classroom_lit_from_one_side_deeper_than_7_2_m():
    fs = found(school(depth=8), "rong_phong_hoc")
    assert ids(fs) == {("A-1",), ("B-1",), ("A-2",), ("B-2",)}
    assert all(f.muc == "canh_bao" and "7,73 m" in f.thong_diep and "7,2 m" in f.thong_diep for f in fs)


def test_classroom_with_windows_on_two_sides_may_be_deep():
    d = school(depth=8)
    for n in ("1", "2"):
        d["cua"].append({"id": f"WA2-{n}", "loai": "cua_so", "mau": "chu_nhat", "phong": f"A-{n}", "canh": "sau",
                         "cach_m": 4.5, "rong_m": 1.8, "cao_m": 1.0, "be_cua_m": 1.4})
    assert ids(found(d, "rong_phong_hoc")) == {("B-1",), ("B-2",)}


def test_classroom_area_per_pupil(monkeypatch):
    assert found(school(), "dien_tich_phong_hoc") == []
    monkeypatch.setattr(schools, "PUPILS_PER_CLASS", 50)
    fs = found(school(), "dien_tich_phong_hoc")
    assert ids(fs) == {("A-1",), ("B-1",), ("A-2",), ("B-2",)} and all(f.muc == "goi_y" for f in fs)
    a = next(f for f in fs if f.doi_tuong == ("A-1",)).thong_diep
    assert "58,7 m²" in a and "46 học sinh" in a and "1,25 m²" in a and "50" in a


def test_classroom_needs_two_doors():
    d = school()
    d["cua"] = [c for c in d["cua"] if c["id"] != "DA2-2"]
    fs = found(d, "cua_phong_hoc")
    assert ids(fs) == {("A-2",)} and fs[0].muc == "canh_bao" and "1 cửa" in fs[0].thong_diep


def test_classroom_door_at_least_1_m_wide():
    d = school()
    find(d, "cua", "DB1-2")["rong_m"] = 0.9
    fs = found(d, "cua_phong_hoc")
    assert ids(fs) == {("DB1-2",)} and "0,9 m" in fs[0].thong_diep and "1 m" in fs[0].thong_diep


def check_model(d):
    from tests.helpers.designs import ctx_of

    return ctx_of(d).model
