"""Mặt tường ngoài nhìn sang nhà bên cạnh, theo QCVN 06:2022 mục E.3: phần không được bảo vệ chống cháy (cửa, vách
kính, tôn ốp, cạnh để hở) chiếm bao nhiêu phần trăm, và tường phải cách đường ranh giới bao xa.

Giả định: tường xây của mô hình đạt E 120 (gạch dày từ 100 mm, Bảng F.1), đủ cho mọi ô của Bảng E.3 với nhà ở, nhà công
cộng và nhà hạng C. Tôn ốp và kính thường không có giới hạn chịu lửa nên tính là phần không được bảo vệ.
"""

from __future__ import annotations

import math
from bisect import bisect_right
from dataclasses import dataclass

from backend.building.geometry.plan import Pt, area
from backend.design.queries import rect
from backend.design.schema import Khoi
from backend.rules.base import Context

EPS = 1e-6
CONTACT = 0.01  # m
# Hướng nhìn ra ngoài của mặt tường
SIDES: dict[str, Pt] = {"truoc": (0, -1), "sau": (0, 1), "trai": (-1, 0), "phai": (1, 0)}

# Bảng E.4a, E.4b: tỷ lệ lớn nhất (%) của phần không được bảo vệ, theo diện tích mặt tường (m²) và khoảng cách tới đường
# ranh giới (m). Xa hơn 3 m thì Bảng E.3 không đòi giới hạn chịu lửa nữa, tỷ lệ không bị khống chế.
AREAS = (9, 14, 19, 23, 28, 37, 47, 56, 65, 74, 84, 93, 140, 186, 233, 326, 465, 930, 1860)
FREE_FROM = 3.0
_ZERO = (0,) * len(AREAS)
LIMITS_INDUSTRY: dict[float, tuple[float, ...]] = {  # E.4a: nhà sản xuất, nhà kho, gara (hạng C)
    0.0: _ZERO,
    0.9: _ZERO,
    1.2: (4,) * len(AREAS),
    1.5: (6, 5, 5, 5, 5, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4),
    1.8: (9, 7, 7, 6, 6, 5, 5, 5, 5, 4, 4, 4, 4, 4, 4, 4, 4, 4, 4),
    2.1: (12, 10, 8, 8, 7, 6, 6, 5, 5, 5, 5, 5, 4, 4, 4, 4, 4, 4, 4),
    2.4: (17, 13, 11, 9, 9, 7, 7, 6, 6, 6, 5, 5, 5, 4, 4, 4, 4, 4, 4),
    2.7: (21, 16, 13, 12, 10, 9, 8, 7, 7, 7, 6, 6, 5, 5, 5, 4, 4, 4, 4),
    3.0: (27, 20, 16, 14, 12, 11, 9, 8, 8, 7, 7, 7, 6, 5, 5, 5, 4, 4, 4),
}
LIMITS_OTHER: dict[float, tuple[float, ...]] = {  # E.4b: nhà ở, nhà công cộng
    0.0: _ZERO,
    0.9: _ZERO,
    1.2: (9, 8, 8, 8, 8, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7),
    1.5: (12, 11, 10, 9, 9, 9, 8, 8, 8, 8, 8, 8, 7, 7, 7, 7, 7, 7, 7),
    1.8: (18, 15, 13, 12, 11, 10, 10, 9, 9, 9, 9, 8, 8, 8, 8, 7, 7, 7, 7),
    2.1: (25, 20, 17, 15, 14, 12, 11, 11, 10, 10, 10, 9, 9, 8, 8, 8, 8, 7, 7),
    2.4: (33, 25, 21, 19, 17, 15, 14, 13, 12, 11, 11, 11, 10, 9, 9, 8, 8, 7, 7),  # bản in ghi "2.5" ở cột 14 m²
    2.7: (43, 32, 27, 23, 21, 18, 16, 15, 14, 13, 12, 12, 11, 10, 9, 9, 8, 8, 7),
    3.0: (55, 40, 33, 28, 25, 21, 19, 17, 16, 15, 14, 13, 12, 11, 10, 9, 9, 8, 7),
}


def _between(x: float, x0: float, x1: float, y0: float, y1: float) -> float:
    return y0 if x1 - x0 < EPS else y0 + (y1 - y0) * (x - x0) / (x1 - x0)


def distance_needed(share: float, wall_area: float, industry: bool) -> float:
    """Khoảng cách nhỏ nhất (m) từ mặt tường tới đường ranh giới để tỷ lệ `share` (%) được phép; nội suy giữa các ô của
    bảng. Tỷ lệ vượt cả hàng 3 m thì phải đứng xa hơn 3 m."""
    if share < EPS:
        return 0.0
    k = min(max(bisect_right(AREAS, wall_area) - 1, 0), len(AREAS) - 2)
    at = min(max(wall_area, AREAS[0]), AREAS[-1])
    before = 0.0, 0.0
    for d, row in (LIMITS_INDUSTRY if industry else LIMITS_OTHER).items():
        allowed = _between(at, AREAS[k], AREAS[k + 1], row[k], row[k + 1])
        if share <= allowed:
            return _between(share, before[1], allowed, before[0], d)
        before = d, allowed
    return FREE_FROM + 0.001


@dataclass
class Facade:
    """Các mảng tường liền nhau trên cùng một mặt phẳng, cùng nhìn về một phía."""

    side: str
    at: float  # toạ độ của mặt phẳng trên trục vuông góc với tường
    lo: float
    hi: float
    area: float = 0.0
    exposed: float = 0.0  # m² không được bảo vệ chống cháy

    @property
    def share(self) -> float:
        return 100 * min(self.exposed / self.area, 1.0) if self.area > EPS else 0.0


def _piece(a: Pt, b: Pt, height: float, exposed: float) -> Facade:
    """Một mảng tường từ a tới b, đi theo chiều đường bao (phía ngoài nằm bên phải)."""
    length = math.dist(a, b)
    out = ((b[1] - a[1]) / length, -(b[0] - a[0]) / length)
    side = max(SIDES, key=lambda s: SIDES[s][0] * out[0] + SIDES[s][1] * out[1])
    along, across = (0, 1) if side in ("truoc", "sau") else (1, 0)
    return Facade(side, round(a[across], 3), min(a[along], b[along]), max(a[along], b[along]), length * height, exposed)


def _pieces(ctx: Context) -> list[Facade]:
    asm, bt, out, seen = ctx.asm, ctx.bt, [], set()
    for t in bt.tang:
        if t.ham:
            continue
        for w in asm.walls.get(t.id, []):
            if w.kind != "ngoai" or w.element.id in seen:
                continue
            seen.add(w.element.id)  # tường cao suốt của xưởng ghi lại ở mọi tầng nó đi qua
            for e in [part for part, _, _ in w.parts] or [w.element]:
                height = e.items[0].depth
                holes = sum(abs(area(o.items[0].profile)) for o in e.openings)
                masonry = e.ifc_class == "IfcWall"
                out.append(_piece(w.a, w.b, height, holes if masonry else math.dist(w.a, w.b) * height))
        for run in [*asm.glass_runs.get(t.id, []), *asm.open_edges.get(t.id, [])]:
            height = bt.top(t.id, run.a) - bt.elevation(t.id, run.a)
            out.append(_piece(run.a, run.b, height, math.dist(run.a, run.b) * height))
    return out


def facades(ctx: Context) -> list[Facade]:
    """Các mặt tường ngoài phía trên mặt đất của nhà trong `ctx`, mảng liền nhau gộp làm một."""
    out: list[Facade] = []
    for p in sorted(_pieces(ctx), key=lambda p: (p.side, p.at, p.lo)):
        last = out[-1] if out else None
        if last and (last.side, last.at) == (p.side, p.at) and p.lo <= last.hi + CONTACT:
            last.hi, last.area, last.exposed = max(last.hi, p.hi), last.area + p.area, last.exposed + p.exposed
        else:
            out.append(p)
    return out


def facade_of(walls: list[Facade], k: Khoi, side: str) -> Facade | None:
    """Mặt tường chứa cạnh `side` của khối `k`; None khi cả cạnh đó giáp khối khác."""
    x0, y0, x1, y1 = rect(k.hcn)
    at = {"truoc": y0, "sau": y1, "trai": x0, "phai": x1}[side]
    lo, hi = (x0, x1) if side in ("truoc", "sau") else (y0, y1)
    near = [w for w in walls if w.side == side and abs(w.at - at) < CONTACT and min(w.hi, hi) - max(w.lo, lo) > CONTACT]
    return max(near, key=lambda w: w.area, default=None)
