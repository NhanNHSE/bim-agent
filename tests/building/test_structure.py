"""Khung BTCT sơ bộ tự sinh từ khối nhà."""

from __future__ import annotations

import pytest

from backend.building.frame import FrameRules, beam_depth, derive_frame
from backend.design.loader import load
from backend.design.schema import BanThietKe
from backend.paths import ROOT

VILLA = ROOT / "designs" / "biet-thu-mau.json"
T = 0.22
SLAB = 0.12


def design(khoi, tang=(("T1", 3.6), ("T2", 3.3)), cot=()):
    return BanThietKe.model_validate({
        "khuon": "ban-thiet-ke/1", "ten": "thu", "tieu_de": "Thử", "mo_ta": "",
        "khu_dat": {"rong_m": 30, "dai_m": 30},
        "tang": [{"id": i, "ten": i, "cao_m": h} for i, h in tang],
        "khoi": [{"id": k, "hcn": {"x": x, "y": y, "rong": w, "sau": d}, "tu_tang": a, "den_tang": b}
                 for k, (x, y, w, d, a, b) in khoi.items()],
        "phong": [{"id": "P1", "ten": "Phòng", "tang": tang[0][0], "loai": "khac",
                   "hcn": {"x": x, "y": y, "rong": w, "sau": d}}
                  for x, y, w, d, *_ in list(khoi.values())[:1]],
        "cua": [],
        "cot": [{"id": c, "x": x, "y": y, "tang": s} for c, (x, y, s) in cot.items()] if cot else [],
    })


def test_single_block_grid():
    f = derive_frame(design({"A": (0, 0, 5, 10, "T1", "T2")}), T, SLAB)
    # cạnh dài 10 m chia 3 nhịp (≤ 4,5 m) → 4 cột mỗi bên
    assert len(f.columns) == 8
    xs = sorted({c.x for c in f.columns})
    ys = sorted({c.y for c in f.columns})
    assert xs == [0.11, 4.89]  # lùi vào nửa bề dày tường
    assert ys == pytest.approx([0.11, 10 / 3, 20 / 3, 9.89])
    assert all(c.storeys == ("T1", "T2") and c.grounded for c in f.columns)
    assert all((c.bx, c.by) == (T, T) for c in f.columns)  # 2 tầng → cột 220×220
    # mỗi cao độ: 2 dầm cạnh ngắn + 6 dầm cạnh dài + 2 dầm ngang; cộng giằng móng
    for level in ("T1", "T2", "mong"):
        assert len([b for b in f.beams if b.level == level]) == 10
    cross = [b for b in f.beams if b.kind == "ngang"]
    assert {round(b.span, 3) for b in cross} == {4.78}
    assert all(b.depth == 0.40 and b.built_depth == pytest.approx(0.28) for b in cross)
    assert len(f.footings) == 8 and {m.size for m in f.footings} == {1.2}
    assert len([p for p in f.panels if p.level == "T1"]) == 3


def test_beam_tops_sit_under_slabs():
    f = derive_frame(design({"A": (0, 0, 5, 10, "T1", "T2")}), T, SLAB)
    assert {b.z_top for b in f.beams if b.level == "T1"} == {3.48}
    assert {b.z_top for b in f.beams if b.level == "T2"} == {6.78}
    assert {b.z_top for b in f.beams if b.level == "mong"} == {-0.45}


def test_beam_clear_length_is_face_to_face():
    f = derive_frame(design({"A": (0, 0, 5, 10, "T1", "T1")}, tang=(("T1", 3.6),)), T, SLAB)
    short = [b for b in f.beams if b.level == "T1" and abs(b.a[1] - b.b[1]) < 1e-9 and b.kind == "bien"]
    assert all(b.clear == pytest.approx(b.span - T) for b in short)


def test_shared_edge_has_one_line_of_columns_and_beams():
    # khối A cao 3 tầng, khối B thấp 2 tầng nằm sát bên trái A
    bt = design({"A": (4, 0, 5, 9, "T1", "T3"), "B": (0, 2, 4, 7, "T1", "T2")},
                tang=(("T1", 3.6), ("T2", 3.3), ("T3", 3.3)))
    f = derive_frame(bt, T, SLAB)
    shared = [c for c in f.columns if abs(c.src[0] - 4) < 1e-9]
    # cột trên cạnh chung lùi vào khối cao hơn (A), nên ở tầng 3 vẫn nằm trong tường của A
    assert shared and all(c.x == pytest.approx(4.11) for c in shared)
    assert all(c.storeys == ("T1", "T2", "T3") for c in shared)
    on_shared = [b for b in f.beams if b.level == "T1" and abs(b.a[0] - b.b[0]) < 1e-9
                 and abs(b.a[0] - 4.11) < 1e-9]
    lines = {b.a[0] for b in f.beams if b.level == "T1" and abs(b.a[0] - b.b[0]) < 1e-9 and 3.5 < b.a[0] < 4.5}
    assert on_shared and lines == {4.11}
    # B dùng lại đường chia của A khi rơi vào cạnh của B
    a_rows = {c.src[1] for c in f.columns if abs(c.src[0] - 9) < 1e-9}
    b_rows = {c.src[1] for c in f.columns if abs(c.src[0]) < 1e-9}
    assert b_rows - {2.0, 9.0} <= a_rows


def test_three_storey_columns_are_bigger():
    bt = design({"A": (0, 0, 5, 9, "T1", "T3")}, tang=(("T1", 3.6), ("T2", 3.3), ("T3", 3.3)))
    f = derive_frame(bt, T, SLAB)
    assert {tuple(sorted((c.bx, c.by))) for c in f.columns} == {(0.22, 0.30)}
    assert {m.size for m in f.footings} == {1.4}


def test_block_starting_upstairs_has_unsupported_columns():
    bt = design({"A": (0, 0, 5, 8, "T1", "T2"), "B": (5, 0, 3, 4, "T2", "T2")})
    f = derive_frame(bt, T, SLAB)
    hanging = [c for c in f.columns if not c.grounded]
    assert hanging and all(c.storeys == ("T2",) for c in hanging)
    assert {m.column for m in f.footings}.isdisjoint({c.id for c in hanging})


def _setback_grid(b_rect=(0, 2, 9, 6)):
    """Khối A tầng 1 có lưới 2 × 6 m (đường x 0, 6, 12; y 0, 8); khối B chỉ tầng 2 đặt lệch lưới trên sàn của A."""
    d = design({"A": (0, 0, 12, 8, "T1", "T1"), "B": (*b_rect, "T2", "T2")}).model_dump()
    d["khoi"][0].update(nhip_x_m=[6, 6], nhip_y_m=[8])
    return BanThietKe.model_validate(d)


def _on_beam(c, beams) -> bool:
    for b in beams:
        lo_x, hi_x = sorted((b.a[0], b.b[0]))
        lo_y, hi_y = sorted((b.a[1], b.b[1]))
        if lo_x - 0.12 <= c.x <= hi_x + 0.12 and lo_y - 0.12 <= c.y <= hi_y + 0.12:
            return True
    return False


def test_setback_block_edges_get_support_beams_on_the_slab_below():
    """Cạnh khối tầng trên nằm trên sàn tầng dưới mà chưa có dầm: khung thêm dầm đỡ (loại "do") ở sàn dưới, chạy theo
    tim tường tầng trên, kéo tới dầm vuông góc gần nhất hai đầu và chia nhịp ở mỗi dầm cắt qua; dầm mới đánh số sau
    các dầm cũ cùng cao độ nên mã dầm cũ giữ nguyên."""
    f = derive_frame(_setback_grid(), T, SLAB)
    do = [b for b in f.beams if b.kind == "do"]
    got = {(b.level, b.a, b.b) for b in do}
    assert got == {("T1", (0.11, 2.11), (6.0, 2.11)), ("T1", (6.0, 2.11), (11.89, 2.11)),
                   ("T1", (8.89, 2.11), (8.89, 7.89))}
    assert all(b.depth == beam_depth(b.span, FrameRules()) and b.width == T for b in do)
    first_do = min(int(b.id.rsplit("-", 1)[1]) for b in do)
    assert all(int(b.id.rsplit("-", 1)[1]) < first_do for b in f.beams if b.level == "T1" and b.kind != "do")
    # mọi cột treo ở tầng 2 giờ đứng trên một dầm của sàn tầng 1
    t1 = [b for b in f.beams if b.level == "T1"]
    hanging = [c for c in f.columns if c.unsupported]
    assert hanging and all(_on_beam(c, t1) for c in hanging)


def test_no_support_beams_where_the_upper_edge_is_already_on_a_beam_or_off_the_slab():
    f = derive_frame(design({"A": (0, 0, 12, 8, "T1", "T2")}), T, SLAB)
    assert not [b for b in f.beams if b.kind == "do"]
    # cạnh phải của B trùng đường lưới x = 6: chỉ cạnh y = 2 cần dầm đỡ
    f = derive_frame(_setback_grid((0, 2, 6, 6)), T, SLAB)
    assert {(b.a[1], b.b[1]) for b in f.beams if b.kind == "do"} == {(2.11, 2.11)}


def test_hall_void_levels_have_no_interior_grid_beams_or_panels():
    """Khối thông tầng: ở cao độ trong lòng (khối còn tiếp lên tầng trên) không có dầm lưới bên trong và không có ô
    sàn của khối đó; sàn lửng chỉ dùng dầm, ô của khối thường chồng bên trong (văn phòng trong xưởng)."""
    from tests.helpers.factory import xuong

    bt = BanThietKe.model_validate(xuong())
    f = derive_frame(bt, T, SLAB)
    hx0, hy0, hx1, hy1 = 5, 5, 35, 45  # lòng xưởng
    ox0, oy0, ox1, oy1 = 5, 5, 11, 13  # văn phòng hai tầng trong góc
    for b in f.beams:
        if b.level != "T1":
            continue
        on_edge = all(min(abs(p[0] - hx0), abs(p[0] - hx1)) <= T or min(abs(p[1] - hy0), abs(p[1] - hy1)) <= T
                      for p in (b.a, b.b)) and (abs(b.a[0] - b.b[0]) < 1e-6 and min(abs(b.a[0] - hx0),
                                                abs(b.a[0] - hx1)) <= T or abs(b.a[1] - b.b[1]) < 1e-6
                                                and min(abs(b.a[1] - hy0), abs(b.a[1] - hy1)) <= T)
        in_office = all(ox0 - T <= p[0] <= ox1 + T and oy0 - T <= p[1] <= oy1 + T for p in (b.a, b.b))
        assert on_edge or in_office, b
    t1 = [p for p in f.panels if p.level == "T1"]
    assert t1 and all(ox0 <= p.rect[0] and p.rect[2] <= ox1 and oy0 <= p.rect[1] and p.rect[3] <= oy1 for p in t1)
    # cao độ mái (khối không còn tiếp lên) vẫn có lưới đủ: kèo thép thay dầm ở bước dựng
    assert [b for b in f.beams if b.level == "T2" and b.kind == "ngang"]


def test_declared_round_columns_get_footings():
    bt = design({"A": (0, 2, 5, 8, "T1", "T2")}, cot={"COT-1": (1.0, 1.0, "T1")})
    f = derive_frame(bt, T, SLAB)
    c = f.column("COT-1")
    assert c.round and c.grounded
    assert "M-COT-1" in {m.id for m in f.footings}


def test_declared_column_standing_on_another_declared_column_is_supported():
    cot = {"A1": (1.0, 1.0, "T1"), "A2": (1.0, 1.0, "T2"), "B2": (3.0, 1.0, "T2")}
    f = derive_frame(design({"A": (0, 2, 5, 8, "T1", "T2")}, cot=cot), T, SLAB)
    assert not f.column("A2").unsupported and not f.column("A2").grounded  # nối trên A1, không có móng riêng
    assert f.column("B2").unsupported == ("T2",)  # dưới không có gì vẫn là lỗi
    assert {m.id for m in f.footings} & {"M-A1", "M-A2", "M-B2"} == {"M-A1"}


def test_porch_columns_beside_a_basement_stand_on_soil():
    """Nhà có hầm: cột sảnh ở tầng 1 nằm ngoài phạm vi hầm thì đứng trên đất, có móng; trên nóc hầm thì không."""
    d = design({"H": (5, 5, 10, 8, "H1", "H1"), "A": (5, 5, 10, 6, "T1", "T1")}, tang=(("H1", 3.0), ("T1", 3.6)),
               cot={"SAN": (8.0, 4.0, "T1"), "NOC": (8.0, 12.0, "T1")}).model_dump()
    d["tang"][0]["ham"] = True
    f = derive_frame(BanThietKe.model_validate(d), T, SLAB)
    assert f.column("SAN").grounded and "M-SAN" in {m.id for m in f.footings}
    assert f.column("NOC").unsupported == ("T1",)


def test_square_blocks_keep_the_same_grid_wherever_they_stand():
    """43,6 − 35,2 tính ra hơi nhỏ hơn 8,4: khối vuông dời chỗ không được đổi trục chia cột."""
    def grid(y):
        f = derive_frame(design({"A": (4.0, y, 8.4, 8.4, "T1", "T1")}, tang=(("T1", 3.6),)), T, SLAB)
        return sorted((c.src[0], round(c.src[1] - y, 6)) for c in f.columns)

    assert grid(12.4) == grid(35.2)


def test_beam_depth_rule():
    r = FrameRules()
    assert beam_depth(3.0, r) == 0.30
    assert beam_depth(5.4, r) == 0.45
    assert beam_depth(6.0, r) == 0.50


def test_villa_frame_is_deterministic_and_continuous():
    bt = load(VILLA)
    f1, f2 = derive_frame(bt, T, SLAB), derive_frame(bt, T, SLAB)
    assert f1 == f2
    assert all(c.grounded and not c.unsupported for c in f1.columns)
    assert max(b.span for b in f1.beams) <= 6.0
    ids = [x.id for x in f1.columns + f1.beams + f1.footings + f1.panels]
    assert len(ids) == len(set(ids))


def test_footings_next_to_the_lot_line_are_eccentric():
    """Nhà phố xây sát ranh: móng dời vào trong, mép móng trùng ranh đất, vẫn nằm dưới chân cột."""
    f = derive_frame(design({"A": (0, 5, 5, 10, "T1", "T2")}), T, SLAB)
    at = {c.id: c for c in f.columns}
    left = [m for m in f.footings if at[m.column].x < 1]
    assert left and {(m.x, m.size) for m in left} == {(0.6, 1.2)}
    assert all(abs(m.x - at[m.column].x) <= (m.size - at[m.column].bx) / 2 + 1e-9 for m in left)
    right = [m for m in f.footings if at[m.column].x > 1]
    assert all((m.x, m.y) == (at[m.column].x, at[m.column].y) for m in right)
