"""Hình dùng chung cho các cấu kiện mẫu: thanh chữ nhật, đường bao, chia trụ theo nhịp."""

from __future__ import annotations

import math

from backend.building.geometry.mesh import P2, Frame, Mesh, extrude

Parts = list[tuple[Mesh, str]]

WALL_PLANE = Frame((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))  # pháp tuyến (0, −1, 0): hướng ra ngoài
GROUND_PLANE = Frame()


def bar(p0: P2, p1: P2, width: float, y0: float, y1: float) -> Mesh:
    """Thanh thẳng trong mặt phẳng tường (x, z) từ p0 tới p1, bề rộng width, dày từ y0 tới y1."""
    dx, dz = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dz)
    nx, nz = -dz / length * width / 2, dx / length * width / 2
    quad = [(p0[0] - nx, p0[1] - nz), (p1[0] - nx, p1[1] - nz), (p1[0] + nx, p1[1] + nz), (p0[0] + nx, p0[1] + nz)]
    return extrude(quad, WALL_PLANE, -y1, -y0)


def rect_outline(x0: float, z0: float, x1: float, z1: float) -> list[P2]:
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def rotate_z(m: Mesh, ang: float) -> Mesh:
    c, s = math.cos(ang), math.sin(ang)
    return Mesh([(x * c - y * s, x * s + y * c, z) for x, y, z in m.verts], list(m.faces))
