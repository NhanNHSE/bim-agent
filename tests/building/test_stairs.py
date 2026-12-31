"""Cầu thang (quyết định 92): chiếu tới ở chân thang, lỗ sàn, lan can, dầm không chạy qua lòng ô thang.

Mẫu thử: ô thang 2,49 × 5,89 m lọt lòng, tầng cao 3,3 m; các số kỳ vọng tính tay.
"""

from __future__ import annotations

import copy
import math
from collections import Counter

import pytest

from backend.building.assembly.assembler import Assembly
from backend.building.assembly.stairs import floor_landings, stair_hole
from backend.building.geometry.plan import area
from backend.building.library import u_stair
from backend.design.loader import load
from backend.design.schema import BanThietKe
from backend.paths import DESIGNS
from backend.rules.base import element_points


def _hcn(x, y, rong, sau):
    return {"x": x, "y": y, "rong": rong, "sau": sau}


def house(floors: int = 3, heights=(3.6, 3.3, 3.3), mo: bool = False) -> dict:
    """Khối 8 × 6 m (x 1–9, y 1–7), ô thang 2,7 × 6 m bên trái; `mo`: ô thang thông với phòng bên phải ở tầng trên."""
    ids = [f"T{i + 1}" for i in range(floors)]
    phong = []
    for s in ids:
        phong += [{"id": f"P{s}", "ten": "Thang", "tang": s, "loai": "thang", "hcn": _hcn(1, 1, 2.7, 6),
                   **({"mo_thong": [f"K{s}"]} if mo and s == ids[-1] else {})},
                  {"id": f"K{s}", "ten": "Khách", "tang": s, "loai": "khach", "hcn": _hcn(3.7, 1, 5.3, 6)}]
    return {
        "ten": "nha-thang", "tieu_de": "Nhà thử thang", "khu_dat": {"rong_m": 10, "dai_m": 10},
        "tang": [{"id": s, "ten": f"Tầng {i + 1}", "cao_m": heights[i]} for i, s in enumerate(ids)],
        "khoi": [{"id": "K", "hcn": _hcn(1, 1, 8, 6), "tu_tang": "T1", "den_tang": ids[-1]}],
        "phong": phong, "cua": [], "mai": [{"id": "MAI", "hcn": _hcn(1, 1, 8, 6), "tren_tang": ids[-1]}],
    }


def build(raw: dict) -> Assembly:
    return Assembly(BanThietKe.model_validate(copy.deepcopy(raw))).run()


@pytest.fixture(scope="module")
def asm() -> Assembly:
    return build(house())


def _box(e) -> list[tuple[float, float]]:
    pts = list(element_points(e))
    return [(min(p[i] for p in pts), max(p[i] for p in pts)) for i in range(3)]


def _closed(mesh) -> bool:
    edges = Counter((f[i], f[(i + 1) % len(f)]) for f in mesh.faces for i in range(len(f)))
    return all(n == 1 and edges.get((b, a)) == 1 for (a, b), n in edges.items())


# ───────────────────────── chia bậc ─────────────────────────


def test_spare_length_goes_to_the_foot_of_the_stair():
    # 3,3 m / 0,175 = 18,9 → 20 bậc cao 165, mỗi vế 10 bậc × 280 = 2,8; vế rộng (2,49 − 0,1) / 2 = 1,195, chiếu nghỉ 1,2
    lay = u_stair.layout(0, 0, 2.49, 5.89, 3.3)
    assert (lay.n1, lay.tread, lay.along_x) == (10, 0.28, False)
    assert lay.rise == pytest.approx(0.165)
    assert lay.foot == pytest.approx(1.89)  # 5,89 − 2,8 − 1,2
    assert lay.props()["sau_chieu_nghi_m"] == pytest.approx(1.2)


def test_short_well_narrows_the_tread_and_has_no_foot_landing():
    lay = u_stair.layout(0, 0, 4.0, 2.5, 3.3)  # chiều dài theo x; (4,0 − 1,2 − 0,05) / 10 = 0,275
    assert lay.along_x and lay.tread == pytest.approx(0.275) and lay.foot == 0.0
    assert lay.length - lay.land >= lay.flight_w  # chiếu nghỉ không hẹp hơn vế


@pytest.mark.parametrize("ends", [(2.49, 5.89), (5.89, 2.49)])
def test_flights_climb_in_equal_steps_and_meshes_are_closed(ends):
    lay = u_stair.layout(0, 0, *ends, 3.3)
    levels = [z for flight in (1, 2) for _, _, z in lay.steps(flight)]
    assert levels == pytest.approx([0.165 * (k + 1) for k in range(20)])
    parts = u_stair.flights(lay)
    assert all(_closed(m) for m, _ in parts)
    lo, hi = zip(*(m.bbox() for m, _ in parts), strict=True)
    assert max(p[2] for p in hi) == pytest.approx(3.3)
    assert (max(p[0] for p in hi), max(p[1] for p in hi)) == pytest.approx(ends)
    assert min(p[1 if ends[0] < ends[1] else 0] for p in lo) == pytest.approx(lay.foot)


def test_flight_slab_is_twelve_centimetres_thick():
    lay = u_stair.layout(0, 0, 2.49, 5.89, 3.3)
    pts = [(y, z) for x, y, z in u_stair.flights(lay)[0][0].verts if abs(x) < 1e-9]
    # góc trong của bậc giữa (s, z) = (foot + 5 × 280, 5 × 165) tới mặt đáy bản thang
    low = sorted(pts, key=lambda p: p[1] - (p[0] - lay.foot) * lay.rise / lay.tread)[:2]
    (s0, z0), (s1, z1) = low
    s, z = lay.foot + 5 * lay.tread, 5 * lay.rise
    d = abs((s1 - s0) * (z0 - z) - (s0 - s) * (z1 - z0)) / math.dist((s0, z0), (s1, z1))
    assert d == pytest.approx(0.12, abs=1e-4)


# ───────────────────────── lỗ sàn ─────────────────────────


def test_hole_keeps_the_landing_of_both_the_arriving_and_the_leaving_stair(asm):
    # lòng ô: x 1,22–3,645; y 1,22–6,78 (5,56 m); chiếu nghỉ 1,17 m. T1 cao 3,6: vế 11 × 280 = 3,08 → chiếu tới
    # 1,31 m; T2 cao 3,3: vế 10 × 280 = 2,8 → 1,59 m
    one, two = asm.stairs["PT1"], asm.stairs["PT2"]
    fw = (2.425 - 0.1) / 2
    assert (one.lay.foot, two.lay.foot) == pytest.approx((1.31, 1.59))
    hole = stair_hole(asm, one)
    y1, y2 = 1.22 + one.lay.foot, 1.22 + two.lay.foot
    want = [(1.22, y2), (1.22 + fw, y2), (1.22 + fw, y1), (3.645, y1), (3.645, 6.78), (1.22, 6.78)]
    assert {(round(x, 4), round(y, 4)) for x, y in hole} == {(round(x, 4), round(y, 4)) for x, y in want}
    assert area(hole) < 0
    assert len(stair_hole(asm, two)) == 4  # thang cuối: lỗ chữ nhật
    slab = next(e for e in asm.model.by_class("IfcSlab") if e.id == "SAN-T2-1")
    assert any(len(h) == 6 for h in slab.items[0].holes)


def test_floor_inside_the_well_is_counted_once_per_storey(asm):
    one, two = asm.stairs["PT1"].lay, asm.stairs["PT2"].lay
    w, fw = 2.425, (2.425 - 0.1) / 2
    want = one.foot * w + (two.foot * fw + one.foot * (w - fw)) + two.foot * w  # tầng 1, tầng 2 (lệch), tầng 3
    assert floor_landings(asm) == pytest.approx(want, abs=1e-6)


# ───────────────────────── lan can ─────────────────────────


def test_handrail_is_ninety_centimetres_above_every_nosing():
    lay = u_stair.layout(0, 0, 2.49, 5.89, 3.3)
    for flight in (1, 2):
        for a, b, z in lay.steps(flight):
            nose = a if flight == 1 else b
            assert lay.rail_z(flight, nose) - z == pytest.approx(0.9)


def test_rails_leave_the_gap_between_flights_clear(asm):
    lay = asm.stairs["PT1"].lay
    e = next(e for e in asm.model.by_class("IfcRailing") if e.id == "CT-PT1-LC")
    assert e.storey == "T1" and e.props["cao_m"] == 0.9 and e.props["khe_ho_m"] <= 0.1
    g0, g1 = 1.22 + lay.flight_w, 1.22 + lay.flight_w + 0.1
    for it in e.items:
        (x0, y0, _), (x1, _, _) = it.mesh.bbox()
        assert x1 <= g0 + 1e-6 or x0 >= g1 - 1e-6 or y0 - 1.22 >= lay.land - 1e-6  # chỉ vắt qua khe ở trên chiếu nghỉ


def test_top_floor_rail_closes_the_hole_from_flight_to_wall(asm):
    e = next(e for e in asm.model.by_class("IfcRailing") if e.id == "CT-PT2-LCT")
    lay = asm.stairs["PT2"].lay
    (x0, x1), (y0, y1), (z0, _) = _box(e)
    assert e.storey == "T3" and z0 == pytest.approx(6.9)
    assert x0 == pytest.approx(1.22, abs=0.02) and x1 == pytest.approx(1.22 + lay.flight_w + 0.1 + 0.06)
    assert y0 < 1.22 + lay.foot < y1


def test_well_open_to_a_room_gets_a_rail_along_that_side():
    a = build(house(mo=True))
    e = next(e for e in a.model.by_class("IfcRailing") if e.id == "CT-PT2-LCT")
    lay = a.stairs["PT2"].lay
    (_, x1), (_, y1), _ = _box(e)
    assert x1 > 3.645 and y1 == pytest.approx(6.78, abs=0.25)  # chạy dọc cạnh mở tới cuối ô thang
    assert e.props["dai_m"] > lay.length - lay.foot - lay.tread


# ───────────────────────── dầm ─────────────────────────


def test_no_built_beam_crosses_a_stair_well():
    for name in ("biet-thu", "truong-hoc", "chung-cu", "van-phong", "nha-xuong"):
        a = Assembly(load(DESIGNS / f"{name}-mau.json")).run()
        beams = [e for e in a.model.by_class("IfcBeam")]
        for st in a.stairs.values():
            lay = st.lay
            (x0, y0), (x1, y1) = lay.xy(lay.foot, 0.2), lay.xy(lay.length - 0.2, lay.span - 0.2)
            for e in beams:
                if e.storey == st.room.tang and e.props["loai"] != "giang":
                    (bx0, bx1), (by0, by1), _ = _box(e)
                    assert not (bx0 < x1 and bx1 > x0 and by0 < y1 and by1 > y0), (name, st.id, e.id)


def test_villa_cross_beam_moves_to_the_foot_of_the_stair():
    f = Assembly(load(DESIGNS / "biet-thu-mau.json")).frame
    b = next(b for b in f.beams if b.id == "D-T1-22")
    assert (b.a, b.b, b.kind) == ((4.91, 11.0), (10.09, 11.0), "thang")  # trước ở y = 12,6, giữa lòng ô thang
