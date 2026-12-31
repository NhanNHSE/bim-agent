"""Luật thoát nạn theo QCVN 06:2022/BXD cho loại công trình khác nhà ở: số lối ra của tầng (3.2.6, 3.2.7) và của gian
phòng (3.2.5), bố trí phân tán (3.2.8), kích thước lối ra (3.2.9), hành lang (3.3.5, 3.3.6), vế thang (3.4.1–3.4.3),
khoảng cách thoát nạn (Phụ lục G), chiều cao PCCC và diện tích tầng (Phụ lục H), nhà trên 28 m (3.4.13), thang bộ ở
tầng 1 dẫn ra ngoài (3.2.1a).

Tòa văn phòng thử `office()` (tests/helpers/designs.py) không vi phạm luật nào; mỗi test sửa một chỗ cho
luật cần thử bắt.
"""

from __future__ import annotations

import pytest

from backend.rules import RULES, check, load_sources
from backend.rules.egress_base import EGRESS_RULES
from backend.rules.egress_exits import FloorFacts, floor_exit_need, required_flight
from backend.rules.egress_routes import g2a_limit, g3_limit, g4_limit
from backend.rules.fire_limits import floor_area_limit, height_limit
from tests.helpers.designs import bt_of, ctx_of, door, find, office, room


def hits(d, ma: str, muc: str | None = None):
    return [f for f in check(bt_of(d)) if f.ma == ma and (muc is None or f.muc == muc)]


def ids(found) -> set[tuple[str, ...]]:
    return {f.doi_tuong for f in found}


def test_rules_are_registered_for_non_house_types_with_sources():
    sources = load_sources()
    assert EGRESS_RULES == {"so_loi_ra_tang", "loi_ra_gian_phong", "loi_ra_phan_tan", "kich_thuoc_loi_ra",
                            "hanh_lang_thoat_nan", "ve_thang_thoat_nan", "khoang_cach_thoat_nan", "chieu_cao_pccc",
                            "nha_cao_tren_28m", "thang_ra_ngoai", "chieu_toi_thoat_nan",
                            "canh_cua_thang", "tren_dau_thoat_nan"}
    for ma in EGRESS_RULES:
        r = RULES[ma]
        assert r.nhom == "quy_chuan" and "nha_o" not in r.loai and {"van_phong", "chung_cu"} <= r.loai, ma
        s = sources[r.nguon]
        assert s.van_ban.startswith("QCVN 06:2022/BXD") and s.xac_nhan and s.url and s.dieu, ma
    # chùa không có nhóm F: chỉ áp các điều không phụ thuộc nhóm (quyết định của người dùng 2026-12-17)
    assert "chua" in RULES["loi_ra_gian_phong"].loai and "chua" in RULES["kich_thuoc_loi_ra"].loai
    assert "chua" in RULES["so_loi_ra_tang"].loai  # 3.2.6.1b (từ 50 người), 3.2.7: không phụ thuộc nhóm
    for ma in ("khoang_cach_thoat_nan", "chieu_cao_pccc"):
        assert "chua" not in RULES[ma].loai


def test_clean_office_has_no_escape_findings():
    found = [f for f in check(bt_of(office())) if f.ma in EGRESS_RULES]
    assert found == [], "\n".join(map(str, found))


def test_house_is_not_checked_by_these_rules():
    d = office(stair_b=False, loai="nha_o")
    assert not [f for f in check(bt_of(d)) if f.ma in EGRESS_RULES]


# ───────────────────────── số lối ra của tầng (3.2.6, 3.2.7) ─────────────────────────


@pytest.mark.parametrize(("facts", "n", "conditional"), [
    # F4.3: 3.2.6.1a cần 2; 3.2.6.2a cho phép 1 theo chiều cao PCCC
    (FloorFacts("F4.3", None, 12, 280, 18), 1, False),
    (FloorFacts("F4.3", None, 12, 320, 18), 2, False),
    (FloorFacts("F4.3", None, 12, 280, 25), 2, False),
    (FloorFacts("F4.3", None, 18, 190, 18), 1, True),  # 15–21 m: ≤ 200 m², kèm chữa cháy tự động, lối khẩn cấp
    (FloorFacts("F4.3", None, 18, 250, 18), 2, False),
    (FloorFacts("F4.3", None, 23, 140, 14), 1, True),  # 21–25 m: ≤ 150 m², ≤ 15 người
    (FloorFacts("F4.3", None, 23, 140, 16), 2, False),
    (FloorFacts("F4.3", None, 26, 100, 5), 2, False),
    # F4.1: 3.2.6.2d (tiểu học ≤ 9 m, ≤ 300 m²; trường khác ≤ 15 m, ≤ 500 m²); chưa rõ cấp học thì lấy mức tiểu học
    (FloorFacts("F4.1", "tieu_hoc", 8.5, 290, 40), 1, False),
    (FloorFacts("F4.1", "tieu_hoc", 9.25, 290, 40), 2, False),
    (FloorFacts("F4.1", "thcs", 14, 480, 45), 1, False),
    (FloorFacts("F4.1", "thpt", 16, 480, 45), 2, False),
    (FloorFacts("F4.1", None, 12, 290, 40), 2, False),
    # F1.3: theo tổng diện tích căn hộ kể ban công (3.2.6.1c, 3.2.6.2c)
    (FloorFacts("F1.3", None, 20, 600, 40, flats_m2=480), 1, False),
    (FloorFacts("F1.3", None, 20, 600, 40, flats_m2=520), 1, True),
    (FloorFacts("F1.3", None, 20, 700, 40, flats_m2=560), 2, False),
    # F5 hạng C: hơn 25 người làm việc trong ca đông nhất (3.2.6.1d)
    (FloorFacts("F5.1", None, 6, 900, 0, workers=30), 2, False),
    (FloorFacts("F5.1", None, 6, 900, 0, workers=20), 1, False),
    (FloorFacts("F5.1", None, 6, 900, 0), 1, False),
    # mọi nhóm: từ 50 người (3.2.6.1b), tầng hầm (3.2.6.1e), có phòng cần 2 lối ra (3.2.7)
    (FloorFacts("F1.3", None, 20, 300, 50, flats_m2=200), 2, False),
    (FloorFacts(None, None, 3, 200, 30), 1, False),
    (FloorFacts(None, None, 3, 200, 30, basement=True), 2, False),
    (FloorFacts("F1.3", None, 3, 320, 5, basement=True), 2, False),
    (FloorFacts(None, None, 3, 200, 10, rooms_two=("P1",)), 2, False),
])
def test_floor_exit_need(facts, n, conditional):
    need = floor_exit_need(facts)
    assert need.n == n and bool(need.condition) == conditional, need
    assert need.why


def test_office_floor_with_one_stair_needs_two_exits():
    """F4.3, tầng 360 m² > 300 m²: mỗi tầng cần 2 lối ra. Tầng 2 chỉ còn thang TA; tầng 1 chỉ còn cửa sảnh (cửa ra
    sân của TB nay ở trong kho, không đi tới được từ hành lang)."""
    found = hits(office(stair_b=False), "so_loi_ra_tang", "loi")
    assert ids(found) == {("TA-2",), ("D-SANH",)}
    msg = next(f.thong_diep for f in found if f.doi_tuong == ("TA-2",))
    assert "Tầng 2" in msg and "1 lối ra" in msg and "cần ít nhất 2" in msg


def test_same_layout_as_apartments_needs_two_exits_only_where_fifty_people():
    """Cùng mặt bằng nhưng là chung cư (F1.3, không có căn hộ): tầng 2 có ~43 người, một lối ra là đủ; tầng 1 có ~52,6
    người (sảnh 3 m²/người, phòng làm việc 6 m²/người), từ 50 người trở lên nên vẫn cần 2 (3.2.6.1b)."""
    found = hits(office(stair_b=False, loai="chung_cu"), "so_loi_ra_tang", "loi")
    assert ids(found) == {("D-SANH",)}
    assert "53 người" in found[0].thong_diep


# ───────────────────────── số lối ra của gian phòng (3.2.5) ─────────────────────────


def crowd_b2(d: dict) -> dict:
    find(d, "phong", "B-2")["loai"] = "tho"  # nơi đông người 1 m²/người: B-2 lọt lòng ~55 m² → ~55 người
    return d


def test_room_with_fifty_people_needs_two_exits():
    found = hits(crowd_b2(office()), "loi_ra_gian_phong", "loi")
    assert ids(found) == {("B-2",)}
    assert "2 lối ra" in found[0].thong_diep


def test_room_with_two_dispersed_doors_passes():
    d = crowd_b2(office())
    find(d, "cua", "DB-2")["cach_m"] = 1.0  # x = 16
    d["cua"].append(door("DB-2b", "B-2", "sau", 9.0))  # x = 24: mép xa cách 8,9 m ≥ ½ đường chéo lọt lòng 5,7 m
    assert not hits(d, "loi_ra_gian_phong") and not hits(d, "loi_ra_phan_tan")


def test_two_doors_side_by_side_are_not_dispersed():
    d = crowd_b2(office())
    find(d, "cua", "DB-2")["cach_m"] = 4.0
    d["cua"].append(door("DB-2b", "B-2", "sau", 6.0))
    assert not hits(d, "loi_ra_gian_phong")
    assert ids(hits(d, "loi_ra_phan_tan", "loi")) == {("DB-2", "DB-2b")}


def test_big_workshop_needs_two_exits_by_area():
    """Nhà xưởng mẫu: lòng xưởng (3 phòng thông nhau, ~4 900 m²) lớn hơn 1 000 m² nên cần 2 lối ra (3.2.5f); xưởng có
    9 cửa cuốn nên đạt."""
    assert not hits("nha-xuong-mau", "loi_ra_gian_phong")


# ───────────────────────── phân tán lối ra của tầng (3.2.8) ─────────────────────────


def test_two_stairs_next_to_each_other_are_not_dispersed():
    """Thang thứ hai đặt ngay cạnh thang TA (phòng D thành thang): cửa thang D (14; 13) cách cửa TA (8; 12) √37 =
    6,08 m theo hành lang, nhỏ hơn ½ đường chéo mặt bằng (√(30² + 12²) / 2 = 16,16 m)."""
    d = office(stair_b=False)
    for n in ("1", "2"):
        find(d, "phong", f"D-{n}")["loai"] = "thang"
    found = hits(d, "loi_ra_phan_tan", "loi")
    assert ids(found) == {("TA-2", "D-2")}
    assert "16,16 m" in found[0].thong_diep


def test_stairs_at_both_ends_are_dispersed():
    assert not hits(office(), "loi_ra_phan_tan")


# ───────────────────────── kích thước lối ra (3.2.9) ─────────────────────────


def test_escape_door_height_and_minimum_width():
    d = office()
    find(d, "cua", "DTA-2")["cao_m"] = 1.8
    find(d, "cua", "DD-2")["rong_m"] = 0.7
    found = hits(d, "kich_thuoc_loi_ra", "loi")
    assert ids(found) == {("DTA-2",), ("DD-2",)}
    assert any("1,8 m" in f.thong_diep and "1,9 m" in f.thong_diep for f in found)


def test_doors_for_more_than_fifty_people_need_one_point_two_metres():
    """B-2 ~55 người: cửa phòng cần 1,2 m; tầng 2 ~90 người: cửa vào hai buồng thang cũng cần 1,2 m.
    Chung cư (F1.3) được trừ: 0,8 m là đủ."""
    found = hits(crowd_b2(office()), "kich_thuoc_loi_ra", "loi")
    assert ids(found) == {("DB-2",), ("DTA-2",), ("DTB-2",)}
    assert not hits(crowd_b2(office(loai="chung_cu")), "kich_thuoc_loi_ra")


def test_stair_exit_door_on_ground_floor_not_narrower_than_required_flight():
    d = office()
    find(d, "cua", "DTA-1")["rong_m"] = 0.85  # ≥ 0,8 m nhưng hẹp hơn bản thang yêu cầu 0,9 m
    assert ids(hits(d, "kich_thuoc_loi_ra", "loi")) == {("DTA-1",)}


# ───────────────────────── hành lang (3.3.5, 3.3.6) ─────────────────────────


def narrow_corridor(d: dict) -> dict:
    """Hành lang tầng 2 hẹp lại còn 1,25 m (lọt lòng 1,14 m); dải sau lấn ra."""
    find(d, "phong", "HL-2")["hcn"]["sau"] = 1.25
    for r in ("D-2", "E-2"):
        find(d, "phong", r)["hcn"].update(y=12.25, sau=4.75)
    for c in ("DTA-2", "DTB-2"):
        find(d, "cua", c)["cach_m"] = 0.6
    return d


def test_corridor_width_depends_on_people_served():
    """Văn phòng: hành lang phục vụ ~42 người (≤ 50) cần 1,0 m: 1,14 m đạt. Cùng mặt bằng là nhà nhóm F1: hơn 15
    người cần 1,2 m."""
    assert not hits(narrow_corridor(office()), "hanh_lang_thoat_nan")
    found = hits(narrow_corridor(office(loai="chung_cu")), "hanh_lang_thoat_nan", "loi")
    assert ids(found) == {("HL-2",)}
    assert "1,14 m" in found[0].thong_diep and "1,2 m" in found[0].thong_diep


def test_corridor_longer_than_sixty_metres_needs_smoke_partition():
    found = hits(office(length=70), "hanh_lang_thoat_nan", "canh_bao")
    assert ids(found) == {("HL-1",), ("HL-2",)}
    assert "60 m" in found[0].thong_diep


# ───────────────────────── vế thang (3.4.1–3.4.3) ─────────────────────────


def narrow_stair(d: dict) -> dict:
    for n in ("1", "2"):
        find(d, "phong", f"TA-{n}")["hcn"].update(x=6.4, rong=1.6)
        d["phong"].append(room(f"KA-{n}", f"T{n}", "kho", 5, 11, 1.4, 6))
    return d


def test_flight_narrower_than_point_nine_metres():
    found = hits(narrow_stair(office()), "ve_thang_thoat_nan", "loi")
    assert ids(found) == {("CT-TA-1",)}
    assert "0,9 m" in found[0].thong_diep


def test_required_flight_width():
    """3.4.1: 1,2 m khi tầng bất kỳ trừ tầng 1 có hơn 200 người; 0,7 m khi cao PCCC ≤ 15 m và mỗi tầng ≤ 15 người;
    còn lại 0,9 m."""
    assert required_flight(ctx_of(office())) == 0.9
    d = office()
    for p in d["phong"]:
        if p["tang"] == "T2" and p["loai"] == "van_phong":
            p["loai"] = "tho"
    assert required_flight(ctx_of(d)) == 1.2
    d = office()
    for p in d["phong"]:
        if p["loai"] in ("van_phong", "sanh"):
            p["loai"] = "kho"
    assert required_flight(ctx_of(d)) == 0.7


# ───────────────────────── khoảng cách thoát nạn (Phụ lục G) ─────────────────────────


def test_table_g2a_by_flow_density():
    assert g2a_limit(1.5) == (60, 30)
    assert g2a_limit(2.5) == (50, 25)
    assert g2a_limit(3.5) == (40, 20)
    assert g2a_limit(4.5) == (35, 15)
    assert g2a_limit(6.0) == (20, 10)


def test_table_g3_for_class_c_workshops():
    assert g3_limit(volume_m3=10_000, height=6, density=0.5) == 100
    assert g3_limit(volume_m3=35_000, height=6, density=0.5) == pytest.approx(152.5)  # nội suy 30–40 nghìn m³
    assert g3_limit(volume_m3=90_000, height=6, density=0.5) == 240
    assert g3_limit(volume_m3=15_000, height=9, density=0.5) == pytest.approx(120)  # cao đến 12 m: +20 %
    assert g3_limit(volume_m3=90_000, height=9, density=0.5) == 240  # không quá 240 m với hạng C
    assert g3_limit(volume_m3=10_000, height=6, density=2) == 60
    assert g3_limit(volume_m3=10_000, height=6, density=4) == 40


def test_table_g4_for_small_production_rooms():
    assert g4_limit(between=True, density=1.5) == 120
    assert g4_limit(between=True, density=4.5) == 65
    assert g4_limit(between=False, density=1.5) == 30
    assert g4_limit(between=False, density=3.5) == 20


def test_office_dead_end_within_limit():
    """Một thang: DC-2 cách thang TA √442 = 21,0 m, ở hành lang cụt; mật độ trên hành lang < 2 người/m² nên giới hạn
    30 m: đạt."""
    assert not hits(office(stair_b=False), "khoang_cach_thoat_nan")


def test_long_office_dead_end_over_limit():
    found = hits(office(length=70, stair_b=False), "khoang_cach_thoat_nan", "loi")
    assert ("DC-2",) in ids(found)
    msg = next(f.thong_diep for f in found if f.doi_tuong == ("DC-2",))
    assert "hành lang cụt" in msg and "30 m" in msg


def test_apartment_doors_use_table_g1():
    d = office(length=70, stair_b=False, loai="chung_cu")
    assert not hits(d, "khoang_cach_thoat_nan")  # không có căn hộ: Bảng G.1 chỉ đo từ cửa căn hộ
    for r in ("A-2", "B-2", "C-2"):
        find(d, "phong", r)["loai"] = "can_ho"
    found = hits(d, "khoang_cach_thoat_nan", "loi")
    assert ("DC-2",) in ids(found)
    assert "25 m" in next(f.thong_diep for f in found if f.doi_tuong == ("DC-2",))


# ───────────────────────── chiều cao PCCC, diện tích tầng (Phụ lục H), nhà trên 28 m ─────────────────────────


def test_height_limits_of_annex_h():
    assert height_limit("F1.3", None, stairs=1) == (75.0, None)  # Bảng H.1, bậc I, S0
    assert height_limit("F4.3", None, stairs=1) == (50.0, None)  # Bảng H.2, bậc I, S0
    assert height_limit("F4.1", "tieu_hoc", stairs=2) == (19.0, 5)  # Bảng H.6
    assert height_limit("F4.1", "thcs", stairs=2) == (25.0, 7)  # chú thích Bảng H.6: có ≥ 2 thang thoát nạn
    assert height_limit("F4.1", "thpt", stairs=1) == (19.0, 5)
    assert height_limit("F5.1", None, stairs=1) is None  # chưa kiểm nhà sản xuất


def test_floor_area_limits_of_annex_h():
    assert floor_area_limit("F1.3", 9) == 2500
    assert floor_area_limit("F4.3", 1) == 6000
    assert floor_area_limit("F4.3", 4) == 5000
    assert floor_area_limit("F4.1", 9) == 5000
    assert floor_area_limit("F4.3", 12) == 2500
    assert floor_area_limit("F5.1", 1) is None


def test_sample_office_is_above_28_metres():
    """Văn phòng mẫu cao PCCC 31,6 m (vườn trên mái): buồng thang phải không nhiễm khói, có loại N1 (3.4.13)."""
    found = hits("van-phong-mau", "nha_cao_tren_28m")
    assert [f.muc for f in found] == ["canh_bao"]
    assert "31,6 m" in found[0].thong_diep and "N1" in found[0].thong_diep
    assert not hits(office(), "nha_cao_tren_28m")


# ───────────────────────── thang bộ ở tầng 1 dẫn ra ngoài (3.2.1a) ─────────────────────────


def test_stair_must_lead_outside_through_corridor_or_lobby():
    d = office(stair_b=False)
    find(d, "phong", "A-1")["loai"] = "van_phong"  # sảnh thành phòng làm việc: thang TA chỉ ra được qua phòng đó
    assert ids(hits(d, "thang_ra_ngoai", "loi")) == {("TA-1",)}
    assert not hits(office(), "thang_ra_ngoai")


# ───────────────────────── 5 căn mẫu ─────────────────────────


@pytest.mark.parametrize("name", ["chung-cu-mau", "van-phong-mau", "truong-hoc-mau", "nha-xuong-mau", "chua-mau"])
def test_sample_buildings_have_no_escape_errors(name):
    found = [f for f in check(bt_of(name)) if f.ma in EGRESS_RULES and f.muc == "loi"]
    assert found == [], "\n".join(map(str, found))
