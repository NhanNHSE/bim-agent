"""Khoảng cách chống cháy lan giữa các nhà trên cùng khu đất (QCVN 06:2022 mục 4.34, phụ lục E)."""

from __future__ import annotations

import copy
import json

import pytest

from backend.paths import DESIGNS
from backend.rules.base import Context
from backend.rules.fire_facades import distance_needed, facade_of, facades
from backend.rules.house_spacing import house_spacing
from tests.helpers.designs import bt_of
from tests.rules.test_detached_houses import two_offices


def sample(name: str, **lot) -> dict:
    d = json.loads((DESIGNS / f"{name}-mau.json").read_text(encoding="utf-8"))
    d["khu_dat"].update(lot)
    return d


def shed(d: dict, x: float, y: float, rong: float, sau: float, loai: str = "de_xe", ma: str = "NX") -> dict:
    """Thêm một nhà phụ một tầng: nhà xe để hở bốn phía, hay nhà bảo vệ tường kín."""
    d = copy.deepcopy(d)
    hcn = {"x": x, "y": y, "rong": rong, "sau": sau}
    d["khoi"].append({"id": ma, "hcn": hcn, "tu_tang": "T1", "den_tang": "T1", "cao_m": 2.8})
    d["phong"].append({"id": f"P-{ma}", "ten": "Nhà để xe" if loai == "de_xe" else "Phòng bảo vệ", "tang": "T1",
                       "loai": loai, "hcn": hcn, **({"ho": "khong"} if loai == "de_xe" else {})})
    return d


def hits(d: dict) -> list[tuple[str, str]]:
    return [(muc, msg) for muc, msg, _ in house_spacing(Context(bt_of(d)))]


def big_offices(gap: float, **kw) -> dict:
    """Hai văn phòng dài, tổng diện tích đất quá một khoang cháy nên phải giữ khoảng cách."""
    d = two_offices(gap=gap, length=60, **kw)
    for k, depth in ((k, 60) for k in d["khoi"]):  # kéo sâu ra phía sau cho đủ lớn, phòng giữ nguyên
        k["hcn"]["sau"] = depth
    d["khu_dat"]["dai_m"] = 80
    d["vach_kinh"] = [{"id": "VK", "khoi": "K", "canh": "phai"}]  # mặt kính quay sang nhà kia
    return d


@pytest.mark.parametrize(("share", "area", "industry", "need"), [
    (0, 100, False, 0),  # tường kín đứng sát cũng được
    (8, 65, False, 1.5),  # đúng ô của Bảng E.4b
    (9, 65, False, 1.8),
    (5, 65, True, 1.8),  # Bảng E.4a khắt khe hơn
    (16, 65, False, 3.0),
    (30, 65, False, 3.001),  # quá hàng 3 m: phải xa hơn 3 m
    (100, 9, True, 3.001),
    (3.5, 65, False, 1.05),  # nội suy giữa 0,9 m (0 %) và 1,2 m (7 %)
])
def test_distance_to_the_line_follows_the_tables(share, area, industry, need):
    assert distance_needed(share, area, industry) == pytest.approx(need, abs=0.001)


def test_facades_count_windows_glass_and_open_sides():
    school = Context(bt_of(shed(sample("truong-hoc"), 2, 2, 10, 5)))
    main, parking = (c for _, c in school.houses)
    assert {w.share for w in facades(parking)} == {100.0}  # để hở bốn phía
    back = facade_of(facades(main), main.bt.khoi[0], "sau")
    assert 5 < back.share < 60  # tường xây có cửa sổ
    glass = Context(bt_of(sample("van-phong")))
    assert facade_of(facades(glass), glass.bt.khoi[0], "truoc").share > 80  # vách kính
    steel = Context(bt_of(sample("nha-xuong")))
    assert all(w.share > 70 for w in facades(steel) if w.area > 200)  # tôn ốp trên chân gạch


def test_open_shed_close_to_a_school_is_an_error_until_moved_away():
    near = hits(shed(sample("truong-hoc"), 2, 26, 15, 5))  # cách dãy sau 3 m
    assert [m for m, _ in near] == ["loi"]
    assert "nhà để xe (NX) cách nhau 3 m" in near[0][1] and "cần 10 m (Bảng E.1), hoặc 6,1 m" in near[0][1]
    assert hits(shed(sample("truong-hoc"), 2, 22.9, 15, 5)) == []  # 6,1 m


def test_diagonal_neighbours_are_measured_corner_to_corner():
    d = sample("truong-hoc")
    d["khoi"][1]["hcn"]["x"] = 40  # dãy B: x 40–49,6; y 17–34
    assert hits(shed(d, 28, 8, 5, 2)) == []  # chéo góc 7 m theo mỗi phương
    assert [m for m, _ in hits(shed(d, 32, 11, 5, 2))] == ["loi"]  # chéo góc 3 m và 4 m


def test_apartment_shed_is_exempt_while_the_plot_is_one_fire_compartment():
    """Bảng E.1 chú thích 5: nhà ở và công trình phục vụ sinh hoạt, đất xây dựng không quá 2 500 m²."""
    assert hits(shed(sample("chung-cu"), 1, 4, 5, 10)) == []
    d = sample("chung-cu", rong_m=400)
    d["khoi"][0]["hcn"]["rong"] = 380  # nhà dài 380 m: quá một khoang cháy
    assert [m for m, _ in hits(shed(d, 1, 4, 5, 10))] == ["loi"]


def test_two_public_houses_are_exempt_only_when_small():
    """Chú thích 6: văn phòng 2 tầng, một khoang cháy tới 5 000 m²."""
    assert hits(two_offices(gap=3)) == []
    found = hits(big_offices(3))
    assert [m for m, _ in found] == ["loi"] and "cần 6 m (Bảng E.1)" in found[0][1]
    assert hits(big_offices(6)) == []


def test_few_windows_allow_a_smaller_gap_with_a_reminder():
    """Mục 4.34: đạt Bảng E.1 hoặc đạt theo tỷ lệ cửa (E.3). Hai đầu hồi kín thì đứng gần được."""
    d = big_offices(3)
    d["vach_kinh"] = []
    (level, text), = hits(d)
    assert level == "goi_y" and "đừng mở thêm cửa" in text


def test_school_kitchen_beside_the_other_house_cancels_the_exemption():
    d = shed(sample("truong-hoc"), 2, 29, 8, 3, "khac", "BV")  # nhà bảo vệ cách dãy sau 2 m
    assert hits(d) == []
    room = next(p for p in d["phong"] if p["tang"] == "T1" and p["hcn"]["y"] == 34 and p["hcn"]["x"] < 10)
    room["loai"] = "kho"
    found = hits(d)
    assert [m for m, _ in found] == ["loi"] and f"Phòng {room['id']} (kho, bếp) nằm ngay chỗ tiếp giáp" in found[0][1]


def test_factory_and_its_sheds_follow_table_e2():
    """Hai nhà hạng C: 9 m, miễn khi tổng diện tích sàn không quá 7 800 m²."""
    d = sample("nha-xuong", rong_m=200)
    assert hits(shed(d, 112, 60, 5, 15)) == []  # xưởng 5 200 m² và nhà xe 75 m²
    found = hits(shed(d, 112, 20, 80, 70))  # thêm một kho 5 600 m²
    assert [m for m, _ in found] == ["loi"] and "cần 9 m (Bảng E.2)" in found[0][1]
    guard = hits(shed(d, 112, 60, 3, 3, "khac"))  # nhà bảo vệ tính như nhà công cộng, không được miễn
    assert [m for m, _ in guard] == ["loi"] and "cần 10 m (Bảng E.1)" in guard[0][1]


def test_pagoda_is_only_advised_and_villas_are_out_of_scope():
    d = sample("chua")
    assert hits(d) == []
    found = hits(shed(d, 17, 38.5, 10, 5))  # sau gác, cách 1,3 m
    assert [m for m, _ in found] == ["canh_bao"] and "1.1.2b" in found[0][1]
    from backend.rules import RULES
    assert "nha_o" not in RULES["khoang_cach_nha"].loai
