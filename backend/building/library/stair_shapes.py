"""Hình bậc tam cấp, dốc xe xuống hầm."""

from __future__ import annotations

import math

from backend.building.geometry.mesh import P2, Frame, box, extrude
from backend.building.library.shape_base import Parts

RAMP_SLAB = 0.25  # bản dốc BTCT
RAMP_WALL = 0.2  # tường chắn hai bên dốc
RAMP_WALL_ABOVE = 0.9  # tường chắn nhô lên khỏi mặt sân


def ramp(low: tuple[P2, P2], up: P2, run: float, z_high: float, z_low: float) -> Parts:
    """Dốc xe thẳng: bản dốc BTCT giữa hai tường chắn. `low` là cạnh đầu thấp (hai đầu theo thứ tự bất kỳ), `up` là
    véc tơ đơn vị từ cạnh thấp đi lên dọc dốc, `run` là chiều dài dốc đo trên mặt bằng."""
    (ax, ay), (bx, by) = low
    width = math.dist((ax, ay), (bx, by))
    n = (up[1], -up[0])  # pháp tuyến của mặt phẳng (up, z): hướng đùn ngang qua dốc
    if n[0] * (bx - ax) + n[1] * (by - ay) < 0:  # gốc ở đầu cạnh thấp mà từ đó n chỉ vào trong dốc
        ax, ay = bx, by
    return _ramp_parts((ax, ay), up, width, run, z_high, z_low)


def _ramp_parts(origin: P2, u: P2, width: float, run: float, z_high: float, z_low: float) -> Parts:
    t, w = RAMP_SLAB, RAMP_WALL
    top = z_high + RAMP_WALL_ABOVE
    plane = Frame((origin[0], origin[1], 0.0), (u[0], u[1], 0.0), (0.0, 0.0, 1.0))
    slab = [(0.0, z_low - t), (run, z_high - t), (run, z_high), (0.0, z_low)]
    wall = [(0.0, z_low - t), (run, z_high - t), (run, top), (0.0, top)]
    return [(extrude(slab, plane, w, width - w), "doc_xe"),
            (extrude(wall, plane, 0.0, w), "tuong_ngoai"),
            (extrude(wall, plane, width - w, width), "tuong_ngoai")]


def entrance_steps(x0: float, y0: float, x1: float, y1: float, down: str, z_bottom: float,
                   riser_max: float = 0.16) -> Parts:
    """Bậc tam cấp từ cao độ z_bottom (âm) lên 0, đi xuống về phía `down`."""
    n = max(1, math.ceil(-z_bottom / riser_max))
    rise = -z_bottom / n
    parts: Parts = []
    for k in range(n):
        top = z_bottom + (k + 1) * rise
        frac = (n - k) / n  # phần chiều sâu (tính từ phía nhà) mà bậc thứ k phủ
        if down == "truoc":
            r = (x0, y1 - (y1 - y0) * frac, x1, y1)
        elif down == "sau":
            r = (x0, y0, x1, y0 + (y1 - y0) * frac)
        elif down == "trai":
            r = (x1 - (x1 - x0) * frac, y0, x1, y1)
        else:
            r = (x0, y0, x0 + (x1 - x0) * frac, y1)
        parts.append((box(r[0], r[1], z_bottom, r[2], r[3], top), "bac"))
    return parts
