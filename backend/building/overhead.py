"""Đo khoảng trống phía trên một điểm, trên khối 3D thật của các cấu kiện (dầm, sàn, mái, vế thang, tường).

Cột tính theo khung bao: khe giữa hai cánh cột thép chữ H không phải chỗ đi được.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from backend.building.geometry.mesh import P2, V3, extrude
from backend.building.geometry.plan import Rect
from backend.building.model import Element, Extrusion

HEADROOM = 2.0  # chỗ đi lại phải cao ít nhất (m): TCVN 13967:2024 mục 5.14; QCVN 06:2022 mục 3.3.6
FLAT = 1e-6  # mặt có pháp tuyến nằm ngang (mặt đứng) thì đường thẳng đứng không cắt

Face = tuple[list[P2], list[list[P2]], tuple[float, float, float]]  # đường bao, các lỗ, (a, b, c): z = a·x + b·y + c


@dataclass(frozen=True)
class Solid:
    id: str
    box: Rect
    z: tuple[float, float]
    faces: list[Face]


class Overhead:
    """Các khối nằm trên vùng mặt bằng `area`, gom sẵn một lần để đo nhiều điểm."""

    def __init__(self, elements: Iterable[Element], area: Rect):
        self.solids: list[Solid] = []
        for e in elements:
            for it in e.items:
                if isinstance(it, Extrusion):
                    mesh = extrude(it.profile, it.frame, 0.0, it.depth)
                    holes = [[e.to_world(it.frame.at(u, v))[:2] for u, v in h] for h in it.holes]
                else:
                    mesh, holes = it.mesh, []
                verts = [e.to_world(v) for v in mesh.verts]
                xs, ys, zs = zip(*verts, strict=True)
                box = min(xs), min(ys), max(xs), max(ys)
                if box[0] >= area[2] or box[2] <= area[0] or box[1] >= area[3] or box[3] <= area[1]:
                    continue
                if e.ifc_class == "IfcColumn":
                    x0, y0, x1, y1 = box
                    faces = [([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], [], (0.0, 0.0, z)) for z in (min(zs), max(zs))]
                else:
                    faces = [(f[0], holes, f[1]) for ids in mesh.faces if (f := _face([verts[i] for i in ids]))]
                self.solids.append(Solid(e.id, box, (min(zs), max(zs)), faces))

    def below(self, row: list[V3], limit: float, skip: float = 0.02) -> list[tuple[float, str] | None]:
        """Với từng điểm của một hàng cùng cao độ: (khoảng trống, id cấu kiện) lên khối gần nhất nếu ngắn hơn `limit`,
        không thì None; 0 nếu điểm nằm trong khối. Khối kết thúc ngay ở điểm (cao hơn không quá `skip`) là chính mặt
        đang đứng, không tính."""
        z = row[0][2]
        (x0, x1), (y0, y1) = ((min(p[i] for p in row), max(p[i] for p in row)) for i in (0, 1))
        near = [o for o in self.solids if o.z[1] > z + skip and o.z[0] < z + limit
                and o.box[0] < x1 and o.box[2] > x0 and o.box[1] < y1 and o.box[3] > y0]
        return [_nearest(near, x, y, z, limit, skip) if near else None for x, y, _ in row]


def _nearest(solids: list[Solid], x: float, y: float, z: float, limit: float, skip: float) -> tuple[float, str] | None:
    best = None
    for o in solids:
        if not (o.box[0] < x < o.box[2] and o.box[1] < y < o.box[3]):
            continue
        zs = sorted(a * x + b * y + c for loop, holes, (a, b, c) in o.faces
                    if _inside(x, y, loop) and not any(_inside(x, y, h) for h in holes))
        above = [v for v in zs if v > z + skip]
        if not above:
            continue
        d = 0.0 if len(zs) % 2 == 0 and len(above) % 2 else above[0] - z
        if d < limit and (best is None or d < best[0]):
            best = d, o.id
    return best


def _inside(x: float, y: float, loop: list[P2]) -> bool:
    """Như `plan.point_in_loop` nhưng không xét điểm nằm đúng trên cạnh: nhanh hơn, đủ cho phép đo theo lưới điểm."""
    inside = False
    x0, y0 = loop[-1]
    for x1, y1 in loop:
        if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
            inside = not inside
        x0, y0 = x1, y1
    return inside


def _face(pts: list[V3]) -> tuple[list[P2], tuple[float, float, float]] | None:
    """Hình chiếu bằng và phương trình của một mặt; None nếu là mặt đứng."""
    nx = ny = nz = 0.0
    for (x0, y0, z0), (x1, y1, z1) in zip(pts, [*pts[1:], pts[0]], strict=True):
        nx += (y0 - y1) * (z0 + z1)
        ny += (z0 - z1) * (x0 + x1)
        nz += (x0 - x1) * (y0 + y1)
    if abs(nz) < FLAT:
        return None
    a, b = -nx / nz, -ny / nz
    x, y, z = pts[0]
    return [(p[0], p[1]) for p in pts], (a, b, z - a * x - b * y)
