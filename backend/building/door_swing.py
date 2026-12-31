"""Cánh cửa đi khi mở: bản lề ở đâu, cánh dài bao nhiêu, quét vào phía nào. Bản vẽ mặt bằng và bộ luật dùng chung."""

from __future__ import annotations

import math
from dataclasses import dataclass

from backend.building.geometry.mesh import P2
from backend.building.geometry.plan import Rect
from backend.design.schema import Cua, Phong

DOUBLE_LEAF_W = 1.3  # cửa rộng hơn mức này có hai cánh
NO_SWING = ("cuon", "thang_may")  # cửa cuốn, cửa lùa thang máy: không có cánh quét vào phòng


@dataclass(frozen=True)
class Leaf:
    """Một cánh cửa, mở 90° vào phòng."""

    hinge: P2  # bản lề, trên mặt tường phía trong phòng
    along: P2  # chiều từ bản lề dọc tường khi cửa đóng
    into: P2  # chiều cánh chỉ khi mở 90°
    r: float  # bề rộng cánh

    def at(self, r: float, angle: float) -> P2:
        """Điểm cách bản lề `r` khi cánh đã mở `angle` (rad, 0 là đóng)."""
        c, s = r * math.cos(angle), r * math.sin(angle)
        return (self.hinge[0] + c * self.along[0] + s * self.into[0],
                self.hinge[1] + c * self.along[1] + s * self.into[1])


def leaf_radius(c: Cua) -> float:
    """Bề rộng một cánh của cửa đi; 0 nếu cửa không có cánh quét."""
    if c.loai != "cua_di" or c.mau in NO_SWING:
        return 0.0
    return c.rong_m / 2 if c.rong_m > DOUBLE_LEAF_W else c.rong_m


def door_leaves(c: Cua, room: Phong, clear: Rect) -> list[Leaf]:
    """Các cánh của cửa `c` mở vào phòng `room` (`clear`: phần lọt lòng). Cửa một cánh: bản lề ở phía gần góc phòng."""
    r = leaf_radius(c)
    if not r:
        return []
    x0, y0, x1, y1 = clear
    horizontal = c.canh in ("truoc", "sau")
    edge = room.hcn.rong if horizontal else room.hcn.sau
    at = (room.hcn.x if horizontal else room.hcn.y) + (c.cach_m if c.cach_m is not None else edge / 2)
    face = {"truoc": y0, "sau": y1, "trai": x0, "phai": x1}[c.canh]
    inward = 1.0 if c.canh in ("truoc", "trai") else -1.0
    lo, hi = at - c.rong_m / 2, at + c.rong_m / 2
    if c.rong_m > DOUBLE_LEAF_W:
        ends = [(lo, 1.0), (hi, -1.0)]
    else:
        e0, e1 = (x0, x1) if horizontal else (y0, y1)
        ends = [(lo, 1.0)] if lo - e0 <= e1 - hi else [(hi, -1.0)]
    if horizontal:
        return [Leaf((a, face), (sgn, 0.0), (0.0, inward), r) for a, sgn in ends]
    return [Leaf((face, a), (0.0, sgn), (inward, 0.0), r) for a, sgn in ends]
