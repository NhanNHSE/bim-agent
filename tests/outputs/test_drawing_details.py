"""Phần thêm của bộ bản vẽ: trục định vị, tên và thống kê cửa, mặt bằng mái, chạy lõi vẽ song song.

Chạy trên các căn mẫu nhưng không gọi lõi vẽ (trừ test cuối), nên nhanh.
"""

from __future__ import annotations

import functools
import math

import pytest
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from backend.building.assembly.assembler import Assembly
from backend.design.loader import load
from backend.outputs.drawings.axes import BUBBLE_R, LETTERS, MERGE_DISTANCE, axis_grid, draw_axes, stagger_bubbles
from backend.outputs.drawings.door_schedule import door_figure, door_sheets, door_types
from backend.outputs.drawings.drawing_set import draw_bounds
from backend.outputs.drawings.elements import Panel, RoomLabel, chain
from backend.outputs.drawings.extract import Camera, DrawingError, DrawingPass, drawing_passes, extract
from backend.outputs.drawings.plan_view import _overlap_area, door_swings, door_tags, high_windows, place_room_names
from backend.outputs.drawings.planes import choose_cuts
from backend.outputs.drawings.roof_view import describe_roof, drop_flat_lines, roof_planes, valleys, visible_parts

CAN = ["biet-thu-mau", "chung-cu-mau", "truong-hoc-mau", "van-phong-mau", "nha-xuong-mau", "chua-mau"]


@functools.cache
def can(ten: str) -> Assembly:
    return Assembly(load(f"designs/{ten}.json")).run()


# ───────────────────────── trục định vị ─────────────────────────


@pytest.mark.parametrize("ten", CAN)
def test_every_frame_column_sits_on_two_axes(ten):
    asm = can(ten)
    truc = axis_grid(asm)
    rieng = {c.id for c in asm.bt.cot}
    for c in asm.frame.columns:
        if c.id in rieng:
            continue
        assert min(abs(c.x - t.pos) for t in truc.x) <= MERGE_DISTANCE and min(abs(c.y - t.pos)
                                                                               for t in truc.y) <= MERGE_DISTANCE, c.id
    for ds in (truc.x, truc.y):
        pos = [t.pos for t in ds]
        assert pos == sorted(pos) and all(b - a > 0.15 for a, b in zip(pos, pos[1:], strict=False))
    assert [t.ten for t in truc.x] == [str(i + 1) for i in range(len(truc.x))]
    assert [t.ten for t in truc.y] == list(LETTERS[:len(truc.y)])


def test_villa_axes_skip_the_porch_columns():
    truc = axis_grid(can("biet-thu-mau"))
    assert [t.pos for t in truc.x] == [1.71, 4.91, 10.09, 13.29]  # cột sảnh ở x = 5,75… không thành trục
    assert len(truc.y) == 6


@pytest.mark.parametrize("denom", [100, 200, 500])
def test_axis_bubbles_never_touch(denom):
    k = denom / 1000
    for ten in CAN:
        truc = axis_grid(can(ten))
        for ds, ngang in ((truc.x, True), (truc.y, False)):
            p = Panel("x", "", None)
            draw_axes(p, [(t.ten, t.pos) for t in ds], 0.0, 10.0, k, ngang)
            for i, a in enumerate(p.bubbles):
                for b in p.bubbles[i + 1:]:
                    assert math.dist(a.pos, b.pos) >= 2 * BUBBLE_R * k - 1e-9, (ten, a.text, b.text)
    assert stagger_bubbles([0.0, 0.5, 5.0], 0.1) == [0, 1, 0]


def test_short_dimensions_move_their_numbers_apart():
    dims = chain([0.0, 0.45, 4.35, 4.95, 9.0], 0.0, -1.0, False, 0.2)
    assert [d.dat for d in dims] == [-1, 0, 2, 0, 0]  # đoạn đầu ra ngoài chuỗi, đoạn giữa sang bên kia đường


# ───────────────────────── cửa ─────────────────────────


@pytest.mark.parametrize("ten", CAN)
def test_door_schedule_counts_every_door(ten):
    asm = can(ten)
    ds, ten_cua = door_types(asm)
    els = [e for e in asm.model.elements if e.ifc_class in ("IfcDoor", "IfcWindow")]
    assert set(ten_cua) == {e.id for e in els}
    assert sum(d.tong for d in ds) == len(els)
    assert sum(d.dien_tich for d in ds) == pytest.approx(
        sum(float(e.props["rong_m"]) * float(e.props["cao_m"]) for e in els))
    assert len({d.ten for d in ds}) == len(ds)
    # cùng tên thì cùng kích thước
    size = {d.ten: (d.rong, d.cao) for d in ds}
    for c in asm.bt.cua:
        assert size[ten_cua[c.id]] == (c.rong_m, c.cao_m)
    # mỗi cửa có một tên trên mặt bằng
    assert sum(len(door_tags(asm, t.id, ten_cua)) for t in asm.bt.tang) == len(els)


@pytest.mark.parametrize("ten", CAN)
def test_door_sheets_show_every_type_and_fit_the_page(ten):
    from backend.outputs.drawings.sheet import PAD, _cell

    asm = can(ten)
    ds, _ = door_types(asm)
    sheets = door_sheets(ds, asm)
    assert sorted(b.text for _, p in sheets for b in p.bubbles) == sorted(d.ten for d in ds)
    assert sheets[-1][0] == "Thống kê cửa"
    w, h = _cell(1)
    for _, p in sheets:
        denom = p.scales[0]
        x0, y0, x1, y1 = p.bounds(denom)
        assert (x1 - x0) * 1000 / denom <= w - PAD and (y1 - y0) * 1000 / denom <= h - PAD


@pytest.mark.parametrize("ten", CAN)
def test_door_figures_match_the_opening(ten):
    ds, _ = door_types(can(ten))
    for d in ds:
        pts = [q for p in door_figure(d.mau) for q in p.pts]
        w, h = max(q[0] for q in pts) - min(q[0] for q in pts), max(q[1] for q in pts) - min(q[1] for q in pts)
        du = 0.75 if "cuốn" in d.mo_ta else 0.03  # cửa cuốn có hộp cuốn và ray phủ ra ngoài lỗ
        assert d.rong - 0.03 <= w <= d.rong + du and d.cao - 0.03 <= h <= d.cao + du, (d.ten, w, h)


def test_roller_doors_have_no_swing_and_high_windows_are_dashed():
    asm = can("nha-xuong-mau")
    n = sum(c.mau not in ("cuon", "thang_may") for c in asm.bt.cua if c.loai == "cua_di" and asm.rooms[c.phong].tang ==
            "T1")
    leaves = [p for p in door_swings(asm, "T1") if p.style == "door_leaf"]
    hai_canh = sum(c.rong_m > 1.3 for c in asm.bt.cua if c.mau not in ("cuon", "thang_may") and c.loai == "cua_di"
                   and asm.rooms[c.phong].tang == "T1")
    assert len(leaves) == n + hai_canh
    villa = can("biet-thu-mau")
    cao = [c for c in villa.bt.cua if c.loai == "cua_so" and c.sill >= 1.2 and villa.rooms[c.phong].tang == "T1"]
    assert cao and len(high_windows(villa, "T1")) == 2 * len(cao)


def test_room_names_step_aside_for_door_names():
    lb = RoomLabel((0.0, 0.0), "Hành lang", "20,0 m²", 12.0, 2.4)
    tag = (-0.3, -0.4, 0.3, 0.4)
    (box,) = place_room_names([lb], [(0.0, 0.0)], [(tag, 2.0)], 0.1)
    assert _overlap_area(box, tag) == 0.0 and abs(lb.pos[0]) < 6.0 and lb.pos != (0.0, 0.0)
    place_room_names([lb], [(0.0, 0.0)], [], 0.1)
    assert lb.pos == (0.0, 0.0)  # không vướng gì thì ở giữa phòng


# ───────────────────────── mái ─────────────────────────


@pytest.mark.parametrize("ten", CAN)
def test_visible_roof_parts_cover_the_roof_once(ten):
    mats = roof_planes(can(ten))
    if not mats:
        assert all(r.kieu == "bang" for r in can(ten).bt.mai)
        return
    thay = visible_parts(mats)
    assert sum(g.area for g in thay) == pytest.approx(unary_union([m.poly for m in mats]).area, rel=1e-3)
    for m, g in zip(mats, thay, strict=True):  # điểm giữa phần thấy: không mặt nào khác cao hơn
        if g.area < 0.1:
            continue
        q = g.representative_point()
        assert all(o.z(q.x, q.y) <= m.z(q.x, q.y) + 1e-3 for o in mats if o.poly.contains(q))


def test_l_shaped_roof_gets_its_valley_and_loses_hidden_edges():
    """Trường học chữ L: hai mái cùng cao cắt nhau. Khe mái chạy từ góc trong của mép mái tới nóc; các bờ của mái này
    nằm lọt trong mặt mái kia thì không vẽ."""
    mats = roof_planes(can("truong-hoc-mau"))
    khe = valleys(mats, visible_parts(mats))
    assert len(khe) == 1
    ends = sorted((round(x, 2), round(y, 2)) for x, y in (khe[0][0], khe[0][-1]))
    assert ends == [(39.0, 33.0), (44.8, 38.8)]
    canh = [LineString(m.poly.exterior.coords) for m in mats]
    assert drop_flat_lines([(39.0, 44.6), (44.8, 38.8)], mats, canh) == []  # bờ thừa của mái B
    that = drop_flat_lines([(50.6, 44.6), (44.8, 38.8)], mats, canh)  # bờ thật ở góc ngoài
    assert sum(math.dist(*s) for s in that) == pytest.approx(5.8 * math.sqrt(2), abs=0.02)


def test_slopes_point_down_to_the_nearest_eave():
    asm = can("biet-thu-mau")
    for m in roof_planes(asm):
        r = next(r for r in asm.bt.mai if r.id == m.mai)
        assert math.hypot(m.a, m.b) == pytest.approx(math.tan(math.radians(r.doc_deg)))
        q = m.poly.representative_point()
        x0, y0, x1, y1 = asm.eave_rect(r)
        g = math.hypot(m.a, m.b)
        d = min(q.x - x0, x1 - q.x, q.y - y0, y1 - q.y)
        toi = Point(q.x - m.a / g * d, q.y - m.b / g * d)  # đi xuôi dốc đúng khoảng cách tới mép gần nhất
        assert min(toi.x - x0, x1 - toi.x, toi.y - y0, y1 - toi.y) == pytest.approx(0.0, abs=1e-6)


def test_roof_notes_read_plainly():
    asm = can("biet-thu-mau")
    assert describe_roof(asm, asm.bt.mai[0], "M1") == ("M1: mái chóp, dốc 70,0 % (35°), vươn 800 mm, đỉnh mái +12.851.")
    vp = can("van-phong-mau")
    assert "có vườn" in describe_roof(vp, vp.bt.mai[1], "M2") and "lan can kính" in describe_roof(vp, vp.bt.mai[1],
                                                                                                  "M2")


# ───────────────────────── chạy lõi vẽ ─────────────────────────


def test_passes_cover_all_views_once():
    asm = can("biet-thu-mau")
    luots = drawing_passes(choose_cuts(asm), draw_bounds(asm))
    assert sorted(lu.ten for lu in luots) == ["mai", "mb", "mc-A", "mc-B", "md-phai", "md-sau", "md-trai", "md-truoc"]
    lu = luots[0]
    import dataclasses
    import json

    # qua JSON sang tiến trình con không đổi
    assert DrawingPass.from_dict(json.loads(json.dumps(dataclasses.asdict(lu)))) == lu
    assert isinstance(lu.camera, Camera)
    assert "mai" not in [x.ten for x in drawing_passes([], draw_bounds(asm), roof=False)]


def test_failed_pass_is_reported(tmp_path):
    bad = tmp_path / "hong.ifc"
    bad.write_text("không phải IFC", encoding="utf-8")
    with pytest.raises(DrawingError, match="lõi vẽ hỏng ở lượt"):
        extract(bad, [], (0, 0, 0, 1, 1, 1))
