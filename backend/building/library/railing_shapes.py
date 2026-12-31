"""Hình lan can: con tiện, thép, kính, tường thấp."""

from __future__ import annotations

import math
from collections.abc import Sequence

from backend.building.geometry.mesh import P2, Frame, Mesh, box, revolve, sweep
from backend.building.library.shape_base import Parts, rotate_z


def baluster(height: float, segments: int = 12) -> Mesh:
    """Con tiện: khối vuông ở hai đầu, thân tiện hình bình."""
    blk_b, blk_t = 0.06, 0.05
    L = height - blk_b - blk_t
    fr = [(0.045, 0.0), (0.036, 0.04), (0.042, 0.08), (0.056, 0.25), (0.062, 0.4), (0.052, 0.55), (0.032, 0.74),
          (BALUSTER_NECK_R, 0.82), (0.036, 0.88), (0.03, 0.94), (0.042, 1.0)]
    prof = [(0.0, blk_b)] + [(r, blk_b + z * L) for r, z in fr] + [(0.0, blk_b + L)]
    m = box(-0.055, -0.055, 0.0, 0.055, 0.055, blk_b)
    m.add(revolve(prof, segments))
    m.add(box(-0.05, -0.05, height - blk_t, 0.05, 0.05, height))
    return m.rounded()


BALUSTER_NECK_R = 0.026  # bán kính chỗ thắt nhỏ nhất của thân con tiện
BALUSTER_STEP = 0.12  # khoảng cách tâm tối đa giữa hai con tiện


def baluster_clear_gap(step: float = BALUSTER_STEP) -> float:
    """Khe hở lớn nhất của lan can con tiện: giữa mặt trụ và chỗ thắt của con tiện đầu tiên (lớn hơn khe giữa
    hai con tiện liền nhau)."""
    return round(step - BALUSTER_NECK_R, 4)


def balustrade(path: Sequence[P2], height: float, z0: float = 0.0, max_gap: float = BALUSTER_STEP) -> Parts:
    """Lan can con tiện dọc đường gấp khúc trên mặt bằng: trụ ở hai đầu và mỗi góc, gờ dưới, tay vịn trên.

    Toạ độ đầu vào/đầu ra là toạ độ của cấu kiện (gốc tuỳ người gọi), z0 là cao độ chân lan can.
    """
    post, cap = 0.22, 0.28
    rail_b, rail_t = 0.12, 0.1
    parts: Parts = []
    for p in post_points(path, 2.4):
        parts.append((box(p[0] - post / 2, p[1] - post / 2, z0, p[0] + post / 2, p[1] + post / 2, z0 + height - 0.06),
                      "lan_can"))
        parts.append((box(p[0] - cap / 2, p[1] - cap / 2, z0 + height - 0.06, p[0] + cap / 2, p[1] + cap / 2,
                          z0 + height), "lan_can"))
    plane = Frame((0.0, 0.0, z0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    bal_h = height - rail_b - rail_t
    bal = baluster(bal_h)
    for a, b in runs(post_points(path, 2.4)):
        length = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        a2 = (a[0] + ux * post / 2, a[1] + uy * post / 2)
        b2 = (b[0] - ux * post / 2, b[1] - uy * post / 2)
        parts.append((sweep([(-0.08, 0.0), (0.08, 0.0), (0.08, rail_b), (-0.08, rail_b)], [a2, b2], False, plane),
                      "lan_can"))
        top_prof = [(-0.09, height - rail_t), (0.09, height - rail_t), (0.09, height - 0.04), (0.06, height),
                    (-0.06, height), (-0.09, height - 0.04)]
        parts.append((sweep(top_prof, [a2, b2], False, plane), "lan_can"))
        clear = length - post
        n = max(1, math.ceil(clear / max_gap) - 1)
        step = clear / (n + 1)
        ang = math.atan2(uy, ux)
        for k in range(1, n + 1):
            cx, cy = a2[0] + ux * step * k, a2[1] + uy * step * k
            parts.append((rotate_z(bal, ang).moved(cx, cy, z0 + rail_b), "lan_can"))
    return parts


STEEL_POST = 0.05  # trụ thép hộp 50 × 50
STEEL_BAR = 0.02  # song đứng thép vuông 20 × 20
STEEL_STEP = 0.11  # khoảng tâm tối đa giữa hai song (kể cả từ mặt trụ tới tâm song đầu tiên)
STEEL_POST_SPAN = 2.0  # khoảng trụ tối đa


def steel_railing_gap() -> float:
    """Khe hở lớn nhất của lan can song thép: giữa mặt trụ và song đầu tiên (lớn hơn khe giữa hai song)."""
    return round(STEEL_STEP - STEEL_BAR / 2, 4)


def steel_railing(path: Sequence[P2], height: float, z0: float = 0.0, last_post: bool = True) -> Parts:
    """Lan can song thép dọc đường gấp khúc: trụ hộp ở hai đầu, mỗi góc và cách nhau ≤ 2 m, tay vịn liền, thanh dưới
    cách sàn 6 cm, song đứng giữa các trụ. `last_post`: False khi cuối đường đã có trụ của cấu kiện khác."""
    post, bar = STEEL_POST, STEEL_BAR
    rail_h, rail_w = 0.05, 0.06
    bottom = (0.06, 0.1)  # thanh dưới: từ 6 tới 10 cm
    top = height - rail_h
    plane = Frame((0.0, 0.0, z0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    parts: Parts = [(sweep([(-rail_w / 2, top), (rail_w / 2, top), (rail_w / 2, height), (-rail_w / 2, height)],
                           list(path), False, plane), "lan_can_thep")]
    posts = post_points(path, STEEL_POST_SPAN)
    for p in posts if last_post else posts[:-1]:
        parts.append((box(p[0] - post / 2, p[1] - post / 2, z0, p[0] + post / 2, p[1] + post / 2, z0 + top),
                      "lan_can_thep"))
    for a, b in runs(posts):
        length = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        a2 = (a[0] + ux * post / 2, a[1] + uy * post / 2)
        b2 = (b[0] - ux * post / 2, b[1] - uy * post / 2)
        parts.append((sweep([(-bar, bottom[0]), (bar, bottom[0]), (bar, bottom[1]), (-bar, bottom[1])], [a2, b2],
                            False, plane), "lan_can_thep"))
        clear = length - post
        n = max(1, math.ceil(clear / STEEL_STEP - 1e-9) - 1)
        step = clear / (n + 1)
        for k in range(1, n + 1):
            cx, cy = a2[0] + ux * step * k, a2[1] + uy * step * k
            parts.append((box(cx - bar / 2, cy - bar / 2, z0 + bottom[1], cx + bar / 2, cy + bar / 2, z0 + top),
                          "lan_can_thep"))
    return parts


def parapet(path: Sequence[P2], height: float, thickness: float, z0: float = 0.0, closed: bool = False) -> Parts:
    """Tường lửng dọc đường gấp khúc (đường tim tường): lan can tường lửng, tường chắn mái. Gờ đỉnh nhô 3 cm mỗi
    bên."""
    t, cap, over = thickness / 2, 0.06, 0.03
    plane = Frame((0.0, 0.0, z0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    wall = [(-t, 0.0), (t, 0.0), (t, height - cap), (-t, height - cap)]
    coping = [(-t - over, height - cap), (t + over, height - cap), (t + over, height), (-t - over, height)]
    return [(sweep(wall, list(path), closed, plane), "tuong_ngoai"),
            (sweep(coping, list(path), closed, plane), "phao")]


GLASS_POST_SPAN = 1.5  # khoảng trụ tối đa của lan can kính


def glass_railing(path: Sequence[P2], height: float, z0: float = 0.0) -> Parts:
    """Lan can kính: trụ thép hộp ở hai đầu, mỗi góc và cách nhau ≤ 1,5 m, tay vịn thép liền, mỗi nhịp một tấm kính
    dày 12 mm từ 10 cm trên sàn tới sát tay vịn."""
    post, rail_h, rail_w = STEEL_POST, 0.05, 0.06
    top = height - rail_h
    plane = Frame((0.0, 0.0, z0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    parts: Parts = [(sweep([(-rail_w / 2, top), (rail_w / 2, top), (rail_w / 2, height), (-rail_w / 2, height)],
                           list(path), False, plane), "lan_can_thep")]
    posts = post_points(path, GLASS_POST_SPAN)
    for p in posts:
        parts.append((box(p[0] - post / 2, p[1] - post / 2, z0, p[0] + post / 2, p[1] + post / 2, z0 + top),
                      "lan_can_thep"))
    g = 0.006
    for a, b in runs(posts):
        length = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        gap = post / 2 + 0.01
        a2, b2 = (a[0] + ux * gap, a[1] + uy * gap), (b[0] - ux * gap, b[1] - uy * gap)
        parts.append((sweep([(-g, 0.1), (g, 0.1), (g, top - 0.02), (-g, top - 0.02)], [a2, b2], False, plane),
                      "kinh"))
    return parts


def post_points(path: Sequence[P2], max_span: float) -> list[P2]:
    """Vị trí trụ: hai đầu, mỗi góc, và chia đều để nhịp không quá max_span."""
    out = [path[0]]
    for a, b in zip(path, path[1:], strict=False):
        length = math.dist(a, b)
        n = max(1, math.ceil(length / max_span))
        for k in range(1, n + 1):
            out.append((round(a[0] + (b[0] - a[0]) * k / n, 6), round(a[1] + (b[1] - a[1]) * k / n, 6)))
    return out


def runs(points: Sequence[P2]) -> list[tuple[P2, P2]]:
    return list(zip(points, points[1:], strict=False))


def dedupe(pts: list[P2]) -> list[P2]:
    out: list[P2] = []
    for p in pts:
        if not out or math.dist(out[-1], p) > 1e-9:
            out.append((round(p[0], 6), round(p[1], 6)))
    return out
