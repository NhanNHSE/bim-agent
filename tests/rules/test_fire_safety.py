"""Phần chung của luật an toàn cháy (QCVN 06:2022/BXD): luật theo loại công trình, nhóm F, số người (Bảng G.9),
chiều cao PCCC (mục 1.4.9), đường thoát nạn có khoảng cách (Phụ lục G).

Tòa văn phòng thử `office()` ở tests/helpers/designs.py; toạ độ tâm các cửa ghi ở đó để tính tay khoảng cách.
"""

from __future__ import annotations

import math

import pytest
from pydantic import ValidationError

from backend.design.schema import BanThietKe
from backend.rules import RULES, Context
from backend.rules.base import NHA_O, Rule, applies
from backend.rules.fire_safety import (
    M2_PER_PERSON,
    EscapeGraph,
    fire_group,
    fire_height,
    occupants,
    storey_occupants,
    top_storey,
)
from tests.helpers.designs import ctx_of, office, room

# ───────────────────────── luật theo loại công trình ─────────────────────────


def test_rule_applies_only_to_its_building_types():
    house = BanThietKe.model_validate({**office(), "loai_cong_trinh": "nha_o"})
    flats = BanThietKe.model_validate({**office(), "loai_cong_trinh": "chung_cu"})
    every = Rule("x", "quy_chuan", "X", "nguyen_tac", lambda c: [])
    only_flats = Rule("y", "quy_chuan", "Y", "nguyen_tac", lambda c: [], loai=frozenset({"chung_cu"}))
    assert applies(every, house) and applies(every, flats)
    assert applies(only_flats, flats) and not applies(only_flats, house)
    # các luật viết cho nhà ở riêng lẻ (TCVN 13967, mật độ QCVN 01, kết cấu sơ bộ nhà thấp tầng) giữ nguyên phạm vi
    assert {r.ma for r in RULES.values() if r.loai == NHA_O} >= {"dien_tich_phong", "bac_thang", "nhip_dam"}
    assert all(r.loai is None or r.loai for r in RULES.values())


def test_fire_hazard_group_by_building_type():
    """QCVN 06 Bảng 6: chung cư F1.3, trường phổ thông F4.1, văn phòng F4.3, nhà sản xuất F5.1; chùa không có
    trong bảng."""
    want = {"nha_o": "F1.4", "chung_cu": "F1.3", "truong_hoc": "F4.1", "van_phong": "F4.3", "nha_xuong": "F5.1",
            "chua": None}
    for loai, f in want.items():
        assert fire_group(BanThietKe.model_validate({**office(), "loai_cong_trinh": loai})) == f


# ───────────────────────── khuôn mẫu: cấp học, số công nhân ─────────────────────────


def test_schema_has_school_level_and_worker_count():
    d = office()
    assert BanThietKe.model_validate(d).cap_hoc is None
    assert BanThietKe.model_validate(d).so_cong_nhan is None
    for v in ("tieu_hoc", "thcs", "thpt"):
        assert BanThietKe.model_validate({**d, "cap_hoc": v}).cap_hoc == v
    assert BanThietKe.model_validate({**d, "so_cong_nhan": 120}).so_cong_nhan == 120
    with pytest.raises(ValidationError):
        BanThietKe.model_validate({**d, "cap_hoc": "dai_hoc"})
    with pytest.raises(ValidationError):
        BanThietKe.model_validate({**d, "so_cong_nhan": 0})


# ───────────────────────── số người (Bảng G.9) ─────────────────────────


def test_floor_space_factors_follow_table_g9():
    assert M2_PER_PERSON["hoc"] == 1.5  # hàng 3: phòng học
    assert M2_PER_PERSON["an"] == 1.5  # hàng 3: phòng ăn
    assert M2_PER_PERSON["van_phong"] == M2_PER_PERSON["lam_viec"] == 6.0  # hàng 8
    assert M2_PER_PERSON["sanh"] == 3.0  # hàng 2
    assert M2_PER_PERSON["thuong_mai"] == 3.0  # hàng 6
    assert M2_PER_PERSON["tho"] == 1.0  # hàng 1: nơi đông người (chính điện)
    assert M2_PER_PERSON["bep"] == 7.0 and M2_PER_PERSON["ngu"] == 8.0  # hàng 10, 11
    assert M2_PER_PERSON["khach"] == M2_PER_PERSON["sinh_hoat"] == 10.0  # hàng 12
    assert M2_PER_PERSON["kho"] == 30.0  # hàng 13
    assert M2_PER_PERSON["can_ho"] == 10.0  # chú thích 2): đối tượng tương tự (phòng khách)
    # chú thích G.3: không kể thang bộ, thang máy, khu vệ sinh và phần phụ trợ
    for loai in ("thang", "thang_may", "wc", "hanh_lang", "ky_thuat"):
        assert M2_PER_PERSON[loai] == 0.0


def test_occupants_from_clear_area_and_unknown_rooms():
    c = ctx_of(office())
    rooms = {p.id: p for p in c.bt.phong}
    assert occupants(c, rooms["B-2"]) == pytest.approx(c.clear_area(rooms["B-2"]) / 6.0)
    assert occupants(c, rooms["A-1"]) == pytest.approx(c.clear_area(rooms["A-1"]) / 3.0)
    assert occupants(c, rooms["HL-2"]) == 0.0
    total, unknown = storey_occupants(c, "T2")
    offices = [p for p in c.bt.phong if p.tang == "T2" and p.loai == "van_phong"]
    assert total == pytest.approx(sum(c.clear_area(p) for p in offices) / 6.0)
    assert unknown == []

    d = office()
    d["phong"][1]["loai"] = "can_ho"  # căn hộ: bảng không có, lấy như phòng khách 10 m²/người (chú thích 2)
    d["phong"][2]["loai"] = "khac"  # phòng khác: không ước được
    c = ctx_of(d)
    total, unknown = storey_occupants(c, "T1")
    assert occupants(c, c.bt.phong[1]) == pytest.approx(c.clear_area(c.bt.phong[1]) / 10.0)
    assert occupants(c, c.bt.phong[2]) is None
    assert unknown == ["C-1"]


def test_lobby_counts_people_only_on_the_ground_floor():
    """Bảng G.9 hàng 2 là sảnh lớn, khu tiếp đón, khu khách chờ (3 m²/người): sảnh tầng 1. Sảnh ở tầng khác (sảnh
    thang dưới hầm, sảnh tum) là lối đi phụ trợ, chú thích G.3 không kể: người ở đó là người của các phòng khác đang
    đi qua."""
    d = office()
    next(p for p in d["phong"] if p["id"] == "B-2")["loai"] = "sanh"
    c = ctx_of(d)
    rooms = {p.id: p for p in c.bt.phong}
    assert occupants(c, rooms["A-1"]) == pytest.approx(c.clear_area(rooms["A-1"]) / 3.0)
    assert occupants(c, rooms["B-2"]) == 0.0


def test_workers_spread_over_workshops_by_area():
    """Xưởng không có trong Bảng G.9: theo số công nhân người dùng nêu, chia cho các phòng xưởng theo diện tích;
    không nêu thì không ước được."""
    c = ctx_of("nha-xuong-mau")
    shops = [p for p in c.bt.phong if p.loai == "xuong"]
    assert len(shops) == 3 and all(occupants(c, p) is None for p in shops)
    b = c.bt.model_copy(update={"so_cong_nhan": 150})
    c = Context(b)
    shops = [p for p in c.bt.phong if p.loai == "xuong"]
    got = [occupants(c, p) for p in shops]
    assert sum(got) == pytest.approx(150)
    big = max(shops, key=c.clear_area)
    assert occupants(c, big) == pytest.approx(150 * c.clear_area(big) / sum(map(c.clear_area, shops)))


# ───────────────────────── chiều cao PCCC (mục 1.4.9) ─────────────────────────


@pytest.mark.parametrize(("name", "top", "height"), [
    # tầng trên cùng T7 (tum chỉ có thang, thang máy, kho, hành lang: tầng kỹ thuật trên cùng, không tính);
    # sàn T7 ở 4,2 + 5 × 3,0 = 19,2 m; cửa sổ kho bậu cao nhất 1,6 m → 20,8 m (lan can ban công 1,4 m tới 20,6 m);
    # mặt sân −0,45 m → 21,25 m
    ("chung-cu-mau", "T7", 21.25),
    # T8 ở 5,0 + 6 × 3,6 = 26,6 m; mái T8 là vườn trên mái (khai thác sử dụng, chú thích 1): mép trên lan can kính
    # 26,6 + 3,6 + 1,1 = 31,3 m; mặt sân −0,3 m → 31,6 m
    ("van-phong-mau", "T8", 31.6),
    # T3 ở 7,2 m; cửa sổ WC bậu 1,6 m → 8,8 m (lan can hành lang hở 8,3 m); mặt sân −0,45 m → 9,25 m
    ("truong-hoc-mau", "T3", 9.25),
    # T2 (văn phòng trong góc xưởng) ở 4,5 m; cửa sổ bậu 0,9 m → 5,4 m; mặt sân −0,3 m → 5,7 m
    ("nha-xuong-mau", "T2", 5.7),
    # một tầng; cửa sổ gác bậu 0,9 m; nền tôn cao 0,75 m → 1,65 m
    ("chua-mau", "T1", 1.65),
])
def test_fire_height_of_sample_buildings(name, top, height):
    c = ctx_of(name)
    assert top_storey(c) == top
    assert fire_height(c) == pytest.approx(height)


def test_fire_height_without_windows_is_mid_storey():
    """Không có cửa sổ ở tầng trên cùng: nửa tổng khoảng cách tới mặt sàn và tới trần (trần = đáy sàn tầng trên)."""
    c = ctx_of(office())
    assert top_storey(c) == "T2"
    room = next(p for p in c.bt.phong if p.tang == "T2")
    assert fire_height(c) == pytest.approx(3.6 + c.clear_height(room) / 2 - c.bt.khu_dat.cot_san_m)


# ───────────────────────── đường thoát nạn (Phụ lục G) ─────────────────────────


def test_route_from_door_on_upper_floor_between_two_stairs():
    g = EscapeGraph(ctx_of(office()), "T2")
    r = g.from_door("DA-2")  # (11, 11) → cửa thang TA (8, 12)
    assert r.dist == pytest.approx(math.sqrt(10), abs=1e-3) and r.between and r.exit == "DTA-2"
    r = g.from_door("DB-2")  # giữa hành lang: 12,04 m tới cả hai thang
    assert r.dist == pytest.approx(math.sqrt(145), abs=1e-3) and r.between
    r = g.from_door("DE-2")  # (26, 13) → cửa thang TB (32, 12)
    assert r.dist == pytest.approx(math.sqrt(37), abs=1e-3) and r.between and r.exit == "DTB-2"
    assert g.from_door("DTA-2").dist == 0.0  # cửa vào buồng thang là lối ra thoát nạn


def test_route_with_one_stair_is_a_dead_end():
    g = EscapeGraph(ctx_of(office(stair_b=False)), "T2")
    r = g.from_door("DC-2")  # (29, 11) → TA (8, 12); TB là kho: không phải lối ra
    assert r.dist == pytest.approx(math.sqrt(442), abs=1e-3) and not r.between and r.exit == "DTA-2"
    assert not g.from_door("DA-2").between


def test_route_on_ground_floor_goes_out_through_lobby_or_stair():
    """Tầng 1: lối ra là cửa ra ngoài. Từ DB-1 (20, 11): qua hành lang tới cửa sảnh (11, 11) rồi ra cửa sảnh (10, 5)
    = 9 + √37 = 15,08 m; qua buồng thang TB = √145 + √13 = 15,65 m. Hai hướng ngược nhau: nằm giữa hai lối ra."""
    g = EscapeGraph(ctx_of(office()), "T1")
    r = g.from_door("DB-1")
    assert r.dist == pytest.approx(9 + math.sqrt(37), abs=1e-3) and r.exit == "D-SANH" and r.between
    r = g.from_door("DE-1")  # (26, 13) → TB (32, 12) → (35, 14)
    assert r.dist == pytest.approx(math.sqrt(37) + math.sqrt(13), abs=1e-3) and r.exit == "D-TB-RA"


def test_route_from_point_and_farthest_point_in_a_room():
    c = ctx_of(office())
    g = EscapeGraph(c, "T2", through=["B-2"])
    # từ điểm (24, 6) trong phòng B-2 tới cửa phòng (20, 11) rồi tới thang gần nhất
    assert g.from_point("B-2", (24, 6)) == pytest.approx(math.sqrt(41) + math.sqrt(145), abs=1e-3)
    dist, pt, rid = g.farthest(["B-2"])
    x0, y0, x1, y1 = c.clear_rect(next(p for p in c.bt.phong if p.id == "B-2"))
    corners = [(x0, y0), (x1, y0)]  # hai góc trước, xa cửa nhất và đối xứng qua cửa
    assert rid == "B-2" and min(math.dist(pt, q) for q in corners) < 1e-6
    assert dist == pytest.approx(math.dist((x0, y0), (20, 11)) + math.sqrt(145), abs=1e-3)


def test_unreachable_room_has_no_route():
    d = office()
    d["phong"] = [p for p in d["phong"] if p["id"] != "TA-2"] + [room("TA-2", "T2", "kho", 5, 11, 3, 6)]
    for p in d["phong"]:
        if p["id"] == "TB-2":
            p["loai"] = "kho"
    g = EscapeGraph(ctx_of(d), "T2")
    assert g.from_door("DB-2") is None
    assert g.farthest(["B-2"])[0] == math.inf


def test_open_ground_floor_corridor_is_an_exit_along_its_open_side():
    """Trường học mẫu: hành lang hở chữ L ở tầng 1 (HLA dọc y 34–36,4; HLB dọc x 40–42,4) thông thẳng ra sân theo
    cạnh hở. Cửa lớp B1 (42,4; 26,5) cách cạnh hở x = 40 đúng bề rộng hành lang 2,4 m; cửa lớp C (41,2; 36,4) nằm ở
    góc chữ L, điểm hở gần nhất là góc (40; 34): √(1,2² + 2,4²) = 2,68 m. Mọi cửa trên hai hành lang không quá 2,7 m."""
    c = ctx_of("truong-hoc-mau")
    g = EscapeGraph(c, "T1")
    r = g.from_door("D-B1-1")
    assert r.dist == pytest.approx(2.4, abs=1e-3) and r.exit == "ho:HLB-1" and r.between
    r = g.from_door("D-C-1")
    assert r.dist == pytest.approx(math.hypot(1.2, 2.4), abs=1e-3) and r.exit == "ho:HLA-1" and r.between
    doors = [n for n in g.nodes.values() if not n.id.startswith("mo:")]
    assert len(doors) >= 10
    for n in doors:
        r = g.from_door(n.id)
        assert r is not None and r.dist <= 2.7 and r.between and r.exit.startswith("ho:"), n.id


def test_sample_office_second_stair_opens_onto_the_office_floor():
    """Căn mẫu văn phòng (mỗi tầng hai thang): thang 2 phía sau bên phải. Tầng 2 có hai lối
    ra là cửa hai buồng thang. Cửa D-VP (8,2; 12,4) vẫn ra hành lang cụt tới thang chính D-S-T2 (9,4; 15,4):
    √(1,2² + 3²) = 3,231 m; cửa thang 2 mở thẳng vào sàn văn phòng nên chính nó là lối ra thứ hai của phòng."""
    c = ctx_of("van-phong-mau")
    g = EscapeGraph(c, "T2")
    assert {e for _, e, _ in g.exits.values()} == {"D-S-T2", "D-S2-T2"}
    r = g.from_door("D-VP")
    assert r is not None and not r.between and r.exit == "D-S-T2"
    assert r.dist == pytest.approx(math.hypot(1.2, 3.0), abs=1e-3)


def test_large_workshop_farthest_point_is_finite_and_inside():
    c = ctx_of("nha-xuong-mau")
    shops = [p.id for p in c.bt.phong if p.loai == "xuong"]
    g = EscapeGraph(c, "T1", through=shops)
    dist, pt, rid = g.farthest(shops, step=2.0)
    x0, y0, x1, y1 = c.clear_rect(next(p for p in c.bt.phong if p.id == rid))
    assert 20 < dist < 200 and x0 - 1e-6 <= pt[0] <= x1 + 1e-6 and y0 - 1e-6 <= pt[1] <= y1 + 1e-6
