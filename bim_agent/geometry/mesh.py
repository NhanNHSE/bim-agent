"""Lưới đa giác thuần Python: hộp, tiện tròn, quét profile theo đường, mái chóp, đường bao vòm.

Mặt đa giác liệt kê đỉnh ngược chiều kim đồng hồ khi nhìn từ phía ngoài (pháp tuyến hướng ra).
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

V3 = tuple[float, float, float]
P2 = tuple[float, float]


def _r(v: float) -> float:
    return round(v + 0.0, 6)


@dataclass
class Mesh:
    verts: list[V3] = field(default_factory=list)
    faces: list[tuple[int, ...]] = field(default_factory=list)

    def add(self, other: Mesh) -> Mesh:
        n = len(self.verts)
        self.verts.extend(other.verts)
        self.faces.extend(tuple(i + n for i in f) for f in other.faces)
        return self

    def moved(self, dx: float = 0.0, dy: float = 0.0, dz: float = 0.0) -> Mesh:
        return Mesh([(_r(x + dx), _r(y + dy), _r(z + dz)) for x, y, z in self.verts], list(self.faces))

    def rounded(self) -> Mesh:
        return Mesh([(_r(x), _r(y), _r(z)) for x, y, z in self.verts], list(self.faces))

    def bbox(self) -> tuple[V3, V3]:
        xs, ys, zs = zip(*self.verts, strict=True)
        return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def box(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float) -> Mesh:
    v = [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0), (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return Mesh(v, f).rounded()


def prism(poly: Sequence[P2], z0: float, z1: float) -> Mesh:
    """Đùn đa giác (ngược chiều kim đồng hồ) từ z0 lên z1."""
    n = len(poly)
    v = [(x, y, z0) for x, y in poly] + [(x, y, z1) for x, y in poly]
    f: list[tuple[int, ...]] = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    f += [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
    return Mesh(v, f).rounded()


def extrude(poly: Sequence[P2], frame: Frame, h0: float, h1: float) -> Mesh:
    """Đùn đa giác (ngược chiều kim đồng hồ trong hệ u, v của frame) theo pháp tuyến n, từ h0 tới h1."""
    n = len(poly)
    v = [frame.at(u, w, h0) for u, w in poly] + [frame.at(u, w, h1) for u, w in poly]
    f: list[tuple[int, ...]] = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    f += [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
    return Mesh(v, f)


def revolve(profile: Sequence[P2], segments: int = 24) -> Mesh:
    """Tiện tròn quanh trục z. profile: các điểm (bán kính, z) từ dưới lên; bán kính 0 là điểm trên trục."""
    m = Mesh()
    rings: list[list[int]] = []
    for r, z in profile:
        if r <= 1e-9:
            m.verts.append((0.0, 0.0, _r(z)))
            rings.append([len(m.verts) - 1] * segments)
            continue
        ring = []
        for s in range(segments):
            a = 2 * math.pi * s / segments
            m.verts.append((_r(r * math.cos(a)), _r(r * math.sin(a)), _r(z)))
            ring.append(len(m.verts) - 1)
        rings.append(ring)
    for k in range(len(rings) - 1):
        lo, hi = rings[k], rings[k + 1]
        for s in range(segments):
            t = (s + 1) % segments
            quad = (lo[s], lo[t], hi[t], hi[s])
            uniq = tuple(dict.fromkeys(quad))
            if len(uniq) >= 3:
                m.faces.append(uniq)
    if profile[0][0] > 1e-9:
        m.faces.append(tuple(reversed(rings[0])))
    if profile[-1][0] > 1e-9:
        m.faces.append(tuple(rings[-1]))
    return m


@dataclass(frozen=True)
class Frame:
    """Mặt phẳng trong không gian: gốc, trục u, trục v. Pháp tuyến n = u × v."""

    origin: V3 = (0.0, 0.0, 0.0)
    u: V3 = (1.0, 0.0, 0.0)
    v: V3 = (0.0, 1.0, 0.0)

    @property
    def n(self) -> V3:
        (a1, a2, a3), (b1, b2, b3) = self.u, self.v
        return (a2 * b3 - a3 * b2, a3 * b1 - a1 * b3, a1 * b2 - a2 * b1)

    def at(self, u: float, v: float, w: float = 0.0) -> V3:
        o, uu, vv, nn = self.origin, self.u, self.v, self.n
        x, y, z = (o[i] + u * uu[i] + v * vv[i] + w * nn[i] for i in range(3))
        return (_r(x), _r(y), _r(z))


def sweep(profile: Sequence[P2], path: Sequence[P2], closed: bool, frame: Frame = Frame()) -> Mesh:
    """Quét profile dọc đường trong mặt phẳng `frame`, góc nối vát chéo.

    path: các điểm (u, v) trên mặt phẳng. profile: các điểm (o, h), o là độ lệch trong mặt phẳng về bên phải
    chiều đi của đường, h là độ lệch theo pháp tuyến của mặt phẳng. Profile là đa giác đơn, ngược chiều kim
    đồng hồ trong hệ (o, h).
    """
    n = len(path)
    rights = []
    for k in range(n - 1 if not closed else n):
        a, b = path[k], path[(k + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        length = math.hypot(dx, dy)
        rights.append((dy / length, -dx / length))
    miters = []
    for k in range(n):
        if closed:
            r1, r2 = rights[k - 1], rights[k]
        elif k == 0:
            r1 = r2 = rights[0]
        elif k == n - 1:
            r1 = r2 = rights[-1]
        else:
            r1, r2 = rights[k - 1], rights[k]
        dot = r1[0] * r2[0] + r1[1] * r2[1]
        s = 1.0 / (1.0 + dot)
        miters.append(((r1[0] + r2[0]) * s, (r1[1] + r2[1]) * s))
    m = Mesh()
    np_ = len(profile)
    for k in range(n):
        p, mt = path[k], miters[k]
        for o, h in profile:
            m.verts.append(frame.at(p[0] + o * mt[0], p[1] + o * mt[1], h))
    segs = n if closed else n - 1
    for k in range(segs):
        a, b = k * np_, ((k + 1) % n) * np_
        for j in range(np_):
            j2 = (j + 1) % np_
            m.faces.append((a + j, b + j, b + j2, a + j2))
    if not closed:
        m.faces.append(tuple(range(np_)))
        last = (n - 1) * np_
        m.faces.append(tuple(last + j for j in reversed(range(np_))))
    return m


def hip_roof(x0: float, y0: float, x1: float, y1: float, z_eave: float, slope_deg: float,
             thickness: float) -> dict[str, Mesh]:
    """Mái chóp trên hình chữ nhật mép mái (đã tính vươn). z_eave: cao độ mặt trên tại mép mái.

    Trả ba phần để gán vật liệu riêng: 'mat' (mặt lợp), 'diem' (diềm quanh mép), 'bung' (bụng mái phía dưới).
    """
    w, d = x1 - x0, y1 - y0
    t = math.tan(math.radians(slope_deg))
    if w >= d:
        h = d / 2 * t
        ra, rb = (x0 + d / 2, (y0 + y1) / 2), (x1 - d / 2, (y0 + y1) / 2)
    else:
        h = w / 2 * t
        ra, rb = ((x0 + x1) / 2, y0 + w / 2), ((x0 + x1) / 2, y1 - w / 2)
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]

    def layer(dz: float) -> list[V3]:
        return [(_r(x), _r(y), _r(z_eave + dz)) for x, y in corners] + [
            (_r(ra[0]), _r(ra[1]), _r(z_eave + h + dz)),
            (_r(rb[0]), _r(rb[1]), _r(z_eave + h + dz)),
        ]

    top = layer(0.0)
    if w >= d:
        faces = [(0, 1, 5, 4), (1, 2, 5), (2, 3, 4, 5), (3, 0, 4)]
    else:
        faces = [(0, 1, 4), (1, 2, 5, 4), (2, 3, 5), (3, 0, 4, 5)]
    if math.dist(ra, rb) < 1e-6:  # chóp đều: hai đỉnh nóc trùng nhau
        faces = [tuple(dict.fromkeys(i if i != 5 else 4 for i in f)) for f in faces]
    mat = Mesh(top, faces)
    bung = Mesh(layer(-thickness), [tuple(reversed(f)) for f in faces])
    bot = layer(-thickness)
    diem = Mesh(
        [top[i] for i in range(4)] + [bot[i] for i in range(4)],
        [(4 + k, 4 + (k + 1) % 4, (k + 1) % 4, k) for k in range(4)],
    )
    return {"mat": mat, "diem": diem, "bung": bung}


def clip(mesh: Mesh, axis: int, value: float, keep_below: bool) -> Mesh:
    """Cắt lưới bằng mặt phẳng toạ độ[axis] = value, giữ phần ≤ value (keep_below) hoặc ≥ value.

    Mỗi mặt được cắt theo Sutherland–Hodgman; đỉnh mới trên mặt cắt dùng chung giữa các mặt kề nhau.
    """
    def inside(p: V3) -> bool:
        return p[axis] <= value + 1e-9 if keep_below else p[axis] >= value - 1e-9

    out = Mesh()
    index: dict[V3, int] = {}

    def vid(p: V3) -> int:
        q = (_r(p[0]), _r(p[1]), _r(p[2]))
        if q not in index:
            index[q] = len(out.verts)
            out.verts.append(q)
        return index[q]

    for f in mesh.faces:
        poly = [mesh.verts[i] for i in f]
        res: list[V3] = []
        for k, cur in enumerate(poly):
            prev = poly[k - 1]
            if inside(cur):
                if not inside(prev):
                    res.append(_cut(prev, cur, axis, value))
                res.append(cur)
            elif inside(prev):
                res.append(_cut(prev, cur, axis, value))
        ids = list(dict.fromkeys(vid(p) for p in res))
        if len(ids) >= 3:
            out.faces.append(tuple(ids))
    return out


def _cut(a: V3, b: V3, axis: int, value: float) -> V3:
    t = (value - a[axis]) / (b[axis] - a[axis])
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))  # type: ignore[return-value]


def arch_outline(width: float, height: float, rise: float | None = None, segments: int = 16) -> list[P2]:
    """Đường bao lỗ cửa đầu vòm, gốc ở giữa chân cửa, ngược chiều kim đồng hồ trong hệ (u ngang, v đứng).

    rise: độ cao phần vòm; mặc định nửa bề rộng (vòm bán nguyệt). rise = 0 là cửa chữ nhật.
    """
    half = width / 2
    rise = half if rise is None else rise
    spring = height - rise
    pts: list[P2] = [(-half, 0.0), (half, 0.0), (half, spring)]
    if rise > 1e-6:
        pts += arc_points(half, spring, rise, segments)[1:-1]
    pts.append((-half, spring))
    return [(_r(u), _r(v)) for u, v in pts]


def arc_points(half: float, spring: float, rise: float, segments: int = 16) -> list[P2]:
    """Các điểm cung vòm đi từ chân phải (half, spring) qua đỉnh tới chân trái (−half, spring)."""
    radius = (half * half + rise * rise) / (2 * rise)
    cy = spring + rise - radius
    a0 = math.atan2(spring - cy, half)
    a1 = math.pi - a0
    angles = [a0 + (a1 - a0) * i / segments for i in range(segments + 1)]
    return [(_r(radius * math.cos(a)), _r(cy + radius * math.sin(a))) for a in angles]
