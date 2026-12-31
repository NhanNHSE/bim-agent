"""Hình học mặt bằng và lưới: các ca có đáp án tính tay."""

from __future__ import annotations

import math

import pytest

from backend.building.geometry.mesh import arch_outline, box, hip_roof, revolve, sweep
from backend.building.geometry.plan import (
    Grid,
    area,
    group_loops,
    interior_boundaries,
    label_cells,
    loops_from_cells,
    offset_loop,
    trim_interior,
    union_cells,
)

L_SHAPE = [(0, 0, 10, 5), (0, 5, 5, 10)]


def loops(rects):
    g = Grid(rects)
    return loops_from_cells(g, union_cells(g, rects))


def signed_volume(m):
    """Thể tích có dấu của lưới kín (dương khi pháp tuyến hướng ra ngoài)."""
    v = 0.0
    for f in m.faces:
        p0 = m.verts[f[0]]
        for i in range(1, len(f) - 1):
            p1, p2 = m.verts[f[i]], m.verts[f[i + 1]]
            v += (p0[0] * (p1[1] * p2[2] - p1[2] * p2[1]) - p0[1] * (p1[0] * p2[2] - p1[2] * p2[0])
                  + p0[2] * (p1[0] * p2[1] - p1[1] * p2[0])) / 6
    return v


def test_l_shape_outline_is_ccw_with_six_corners():
    (lp,) = loops(L_SHAPE)
    assert lp == [(0, 0), (10, 0), (10, 5), (5, 5), (5, 10), (0, 10)]
    assert area(lp) == pytest.approx(75)


def test_ring_gives_outer_loop_and_hole():
    rects = [(0, 0, 9, 3), (0, 6, 9, 9), (0, 3, 3, 6), (6, 3, 9, 6)]
    groups = group_loops(loops(rects))
    assert len(groups) == 1
    outer, holes = groups[0]
    assert area(outer) == pytest.approx(81)
    assert len(holes) == 1 and area(holes[0]) == pytest.approx(-9)


def test_touching_corners_give_two_separate_loops():
    assert len(loops([(0, 0, 1, 1), (1, 1, 2, 2)])) == 2


def test_inward_offset_of_l_shape():
    (lp,) = loops(L_SHAPE)
    assert offset_loop(lp, 0.22) == [(0.22, 0.22), (9.78, 0.22), (9.78, 4.78), (4.78, 4.78), (4.78, 9.78), (0.22, 9.78)]
    assert offset_loop(lp, -0.05)[0] == (-0.05, -0.05)


def test_interior_walls_follow_room_boundaries_and_respect_open_pairs():
    rooms = [("A", (0, 0, 4, 5)), ("B", (4, 0, 10, 5)), ("C", (0, 5, 5, 10))]
    lab, problems = label_cells(L_SHAPE, rooms)
    assert problems == []
    segs = interior_boundaries(lab, set())
    assert [(s.a, s.b) for s in segs] == [((0, 5), (5, 5)), ((4, 0), (4, 5))]
    assert len(interior_boundaries(lab, {frozenset(("A", "B"))})) == 1


def test_interior_wall_ends_trimmed_at_exterior_face_and_t_junction():
    rooms = [("A", (0, 0, 4, 5)), ("B", (4, 0, 10, 5)), ("C", (0, 5, 5, 10))]
    lab, _ = label_cells(L_SHAPE, rooms)
    (lp,) = loops(L_SHAPE)
    t1, t2 = trim_interior(interior_boundaries(lab, set()), [lp], 0.22, 0.11)
    assert (t1.a, t1.b) == ((0.22, 5), (4.78, 5))  # chạm tường bao hai đầu (đầu sau là góc lõm)
    assert (t2.a, t2.b) == ((4, 0.22), (4, 4.945))  # đầu dưới chạm tường bao, đầu trên chữ T


def test_room_problems_detected():
    _, problems = label_cells([(0, 0, 5, 5)], [("A", (0, 0, 3, 5)), ("B", (2, 0, 6, 5))])
    assert any("chồng" in p for p in problems)
    assert any("ngoài khối" in p for p in problems)


def test_closed_meshes_face_outward():
    assert signed_volume(box(0, 0, 0, 2, 3, 4)) == pytest.approx(24)
    cyl = revolve([(0, 0), (1, 0), (1, 2), (0, 2)], segments=64)
    assert signed_volume(cyl) == pytest.approx(2 * math.pi, rel=0.01)
    ring = sweep([(0, 0), (0.1, 0), (0.1, 0.2), (0, 0.2)], [(0, 0), (4, 0), (4, 3), (0, 3)], closed=True)
    # vành hình chữ nhật bao ngoài: (4.2 × 3.2 − 4 × 3) × 0.2
    assert signed_volume(ring) == pytest.approx((4.2 * 3.2 - 12) * 0.2)


def test_hip_roof_ridge_height_and_pyramid():
    parts = hip_roof(0, 0, 10, 6, z_eave=3.0, slope_deg=30, thickness=0.2)
    top = max(v[2] for v in parts["mat"].verts)
    assert top == pytest.approx(3.0 + 3 * math.tan(math.radians(30)), abs=1e-6)
    pyramid = hip_roof(0, 0, 6, 6, 3.0, 45, 0.2)["mat"]
    assert all(len(set(f)) == len(f) for f in pyramid.faces) and len(pyramid.faces) == 4


def test_arch_outline_semicircle():
    pts = arch_outline(1.2, 2.2)
    assert pts[0] == (-0.6, 0.0) and pts[2] == (0.6, 1.6)
    assert max(v for _, v in pts) == pytest.approx(2.2)
    assert area(pts) > 0
