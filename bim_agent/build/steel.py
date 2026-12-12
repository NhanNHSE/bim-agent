"""Khung thép nhà xưởng (đợt 5 bước 5): tiết diện chữ I và chữ C, kích thước theo nhịp, hình học mái tôn có cửa trời,
cầu trục.

Toạ độ mái tôn: hệ (s, t) trên mặt bằng — s dọc nóc từ đầu mái, t ngang nóc (nóc ở t = 0, hai mép tường ở t = ±W/2).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from bim_agent.geometry.mesh import P2, V3, Mesh, box

DENSITY_T_M3 = 7.85  # thép
PURLIN = (0.2, 0.07, 0.002, 0.02)  # xà gồ C200×70×20×2 (chiều cao, cánh, bề dày, mép gấp)
GIRT = (0.15, 0.065, 0.0018, 0.02)  # xà gồ tường C150
CLAD_T = 0.03  # tôn sóng ốp tường (kể cả chiều cao sóng)
SHEET_T = 0.04  # tôn sóng lợp mái
GIRT_STEP = 1.8  # khoảng cách xà gồ tường
MONITOR_H = 1.0  # chiều cao lá chớp cửa trời
MONITOR_EAVE = 0.5  # mái cửa trời vươn ra ngoài lá chớp
LOUVRE_STEP = 0.14
GUTTER_W, GUTTER_H = 0.3, 0.25  # máng xối tôn: rộng, sâu
EPS = 1e-6


def _up(v: float, step: float = 0.05) -> float:
    return round(math.ceil(v / step - 1e-9) * step, 6)


@dataclass(frozen=True)
class ISection:
    """Tiết diện chữ I đối xứng: bề rộng cánh b, chiều cao d, bề dày bụng tw, bề dày cánh tf (m)."""

    b: float
    d: float
    tw: float
    tf: float

    @property
    def area(self) -> float:
        return 2 * self.b * self.tf + (self.d - 2 * self.tf) * self.tw

    @property
    def kg_m(self) -> float:
        return round(self.area * DENSITY_T_M3 * 1000, 1)

    @property
    def name(self) -> str:
        return f"I{round(self.d * 1000)}×{round(self.b * 1000)}"

    @property
    def shape(self) -> tuple[str, tuple[float, ...]]:
        return ("I", (self.b, self.d, self.tw, self.tf))

    def outline(self) -> list[P2]:
        return i_outline(self.b, self.d, self.tw, self.tf)


def _i(b: float, d: float) -> ISection:
    tw = 0.006 if d < 0.4 else 0.008 if d < 0.65 else 0.010
    tf = 0.010 if d < 0.4 else 0.012 if d < 0.65 else 0.016
    return ISection(b, d, tw, tf)


def column_section(span: float, height: float) -> ISection:
    """Cột khung cổng: cao theo nhịp và chiều cao cột."""
    d = min(0.9, max(0.3, _up(0.25 + span / 100 + height / 60)))
    return _i(0.25 if d >= 0.5 else 0.2, d)


def rafter_section(span: float) -> ISection:
    """Kèo: chiều cao ≈ nhịp / 50 (tối thiểu 0,35 m)."""
    d = min(0.9, max(0.35, _up(0.2 + span / 60)))
    return _i(0.25 if d >= 0.5 else 0.2, d)


def beam_section(span: float) -> ISection:
    """Dầm sàn lửng, dầm khung thường: chiều cao ≈ nhịp / 18."""
    d = min(0.6, max(0.3, _up(span / 18)))
    return _i(0.15 if d < 0.4 else 0.2, d)


def post_section(height: float) -> ISection:
    """Cột khung thường (nhà thép nhiều tầng, văn phòng trong xưởng): chữ H cánh rộng."""
    d = 0.3 if height <= 5 else 0.35
    return _i(d, d)


def runway_section(span_along: float, tonnes: float) -> ISection:
    """Dầm ray cầu trục: nhịp là bước cột."""
    d = min(0.9, max(0.4, _up(span_along / 18 + tonnes / 80)))
    return _i(0.25 if d >= 0.5 else 0.2, d)


def i_outline(b: float, d: float, tw: float, tf: float) -> list[P2]:
    """Đường bao chữ I, tâm ở gốc, bụng theo trục y, ngược chiều kim đồng hồ."""
    hb, hd, ht = b / 2, d / 2, tw / 2
    pts = [(-hb, -hd), (hb, -hd), (hb, -hd + tf), (ht, -hd + tf), (ht, hd - tf), (hb, hd - tf), (hb, hd),
           (-hb, hd), (-hb, hd - tf), (-ht, hd - tf), (-ht, -hd + tf), (-hb, -hd + tf)]
    return [(round(x, 6), round(y, 6)) for x, y in pts]


def c_outline(d: float, b: float, t: float, lip: float) -> list[P2]:
    """Đường bao chữ C có mép gấp, tâm hình bao ở gốc, bụng ở phía x âm, ngược chiều kim đồng hồ."""
    hb, hd = b / 2, d / 2
    pts = [(-hb, -hd), (hb, -hd), (hb, -hd + lip), (hb - t, -hd + lip), (hb - t, -hd + t), (-hb + t, -hd + t),
           (-hb + t, hd - t), (hb - t, hd - t), (hb - t, hd - lip), (hb, hd - lip), (hb, hd), (-hb, hd)]
    return [(round(x, 6), round(y, 6)) for x, y in pts]


def c_shape(sec: tuple[float, float, float, float]) -> tuple[str, tuple[float, ...]]:
    return ("C", sec)


def c_area(sec: tuple[float, float, float, float]) -> float:
    d, b, t, lip = sec
    return t * (d + 2 * b + 2 * lip)


def levels(z0: float, z1: float, step: float) -> list[float]:
    """Các cao độ chia đều trong khoảng (z0, z1], khoảng cách không quá step, kể cả z1."""
    if z1 - z0 <= EPS:
        return []
    n = max(1, math.ceil((z1 - z0) / step - 1e-9))
    return [round(z0 + (z1 - z0) * j / n, 6) for j in range(1, n + 1)]


# ───────────────────────── mái tôn ─────────────────────────


@dataclass(frozen=True)
class MetalRoof:
    """Mái tôn hai mái trên hình chữ nhật mép tường (x0, y0, x1, y1), nóc dọc cạnh dài.

    `z0`: mặt dưới tôn ở mép tường. `over`: độ vươn mỗi phía theo thứ tự (đầu s âm, cuối s, mép t âm, mép t dương);
    0 ở phía giáp mái khác (khe mái, máng xối giữa). `monitor`: (bề rộng, s đầu, s cuối) của cửa trời hoặc None.
    """

    rect: tuple[float, float, float, float]
    z0: float
    slope_deg: float
    over: tuple[float, float, float, float]
    monitor: tuple[float, float, float] | None = None

    @property
    def along_y(self) -> bool:
        x0, y0, x1, y1 = self.rect
        return (y1 - y0) >= (x1 - x0)

    @property
    def length(self) -> float:
        x0, y0, x1, y1 = self.rect
        return (y1 - y0) if self.along_y else (x1 - x0)

    @property
    def half(self) -> float:
        x0, y0, x1, y1 = self.rect
        return ((x1 - x0) if self.along_y else (y1 - y0)) / 2

    @property
    def tan(self) -> float:
        return math.tan(math.radians(self.slope_deg))

    def world(self, s: float, t: float, z: float) -> V3:
        x0, y0, x1, y1 = self.rect
        if self.along_y:
            return (round((x0 + x1) / 2 + t, 6), round(y0 + s, 6), round(z, 6))
        return (round(x0 + s, 6), round((y0 + y1) / 2 - t, 6), round(z, 6))

    def st(self, x: float, y: float) -> tuple[float, float]:
        """Toạ độ (s, t) của một điểm mặt bằng."""
        x0, y0, x1, y1 = self.rect
        if self.along_y:
            return (y - y0, x - (x0 + x1) / 2)
        return (x - x0, (y0 + y1) / 2 - y)

    def z_under(self, t: float) -> float:
        """Cao độ mặt dưới tôn ở toạ độ t (ngoài mép tường thì tiếp tục dốc xuống)."""
        return self.z0 + (self.half - abs(t)) * self.tan

    @property
    def ridge(self) -> float:
        return self.z_under(0.0)

    def monitor_z(self) -> float:
        """Mặt dưới tôn mái cửa trời ở mép lá chớp."""
        assert self.monitor is not None
        return self.z_under(self.monitor[0] / 2) + MONITOR_H

    def sheet_spans(self, side: int) -> list[tuple[float, float, float, float]]:
        """Các tấm tôn của một mái (side −1: t âm, +1: t dương): (s0, s1, |t| trong, |t| ngoài)."""
        s_lo, s_hi = -self.over[0], self.length + self.over[1]
        t_out = self.half + (self.over[2] if side < 0 else self.over[3])
        if self.monitor is None:
            return [(s_lo, s_hi, 0.0, t_out)]
        w, m0, m1 = self.monitor
        out = []
        if m0 - s_lo > EPS:
            out.append((s_lo, m0, 0.0, t_out))
        out.append((m0, m1, w / 2, t_out))
        if s_hi - m1 > EPS:
            out.append((m1, s_hi, 0.0, t_out))
        return out

    def top_area(self) -> float:
        """Diện tích tôn lợp (theo mặt dốc), kể cả mái cửa trời."""
        c = math.cos(math.radians(self.slope_deg))
        a = sum((s1 - s0) * (t1 - t0) for side in (-1, 1) for s0, s1, t0, t1 in self.sheet_spans(side)) / c
        if self.monitor is not None:
            w, m0, m1 = self.monitor
            a += 2 * (m1 - m0) * (w / 2 + MONITOR_EAVE) / c
        return round(a, 3)

    def meshes(self) -> dict[str, Mesh]:
        """'ton': các tấm tôn (mái chính, mái cửa trời); 'la_chop': lá chớp hai bên cửa trời; 'up_noc': tôn úp nóc."""
        ton, louvre, cap = Mesh(), Mesh(), Mesh()
        for side in (-1, 1):
            for s0, s1, ti, to in self.sheet_spans(side):
                ton.add(self._slab(s0, s1, side * ti, side * to, lambda t: self.z_under(t)))
        if self.monitor is not None:
            w, m0, m1 = self.monitor
            zm = self.monitor_z()
            out = w / 2 + MONITOR_EAVE
            for side in (-1, 1):
                ton.add(self._slab(m0 - MONITOR_EAVE, m1 + MONITOR_EAVE, 0.0, side * out,
                                   lambda t, zm=zm: zm + (w / 2 - abs(t)) * self.tan))
                louvre.add(self._louvres(m0, m1, side * w / 2))
            for s in (m0, m1):  # bịt hai đầu cửa trời: tấm tôn đứng hình ngũ giác
                ton.add(self._monitor_end(s, w, s == m0))
            cap.add(self._cap(m0 - MONITOR_EAVE, m1 + MONITOR_EAVE, zm + w / 2 * self.tan + SHEET_T))
        s_lo, s_hi = -self.over[0], self.length + self.over[1]
        ridge_top = self.ridge + SHEET_T
        if self.monitor is None:
            cap.add(self._cap(s_lo, s_hi, ridge_top))
        else:
            _, m0, m1 = self.monitor
            if m0 - s_lo > EPS:
                cap.add(self._cap(s_lo, m0, ridge_top))
            if s_hi - m1 > EPS:
                cap.add(self._cap(m1, s_hi, ridge_top))
        return {"ton": ton, "la_chop": louvre, "up_noc": cap, "mang": self.gutters()}

    def gutters(self) -> Mesh:
        """Máng xối dọc mép mái: ở mép vươn ra treo dưới mép tôn; ở mép không vươn (khe giữa hai mái, giáp khối khác)
        là máng xối giữa nằm trên mép tường. Khe giữa hai mái chỉ mái phía t dương dựng máng để khỏi trùng."""
        out = Mesh()
        s0, s1 = -self.over[0], self.length + self.over[1]
        for side, ov in ((-1, self.over[2]), (1, self.over[3])):
            if ov > EPS:
                t_edge = side * (self.half + ov)
                z = self.z_under(abs(t_edge))
                a, b = sorted((t_edge - side * 0.05, t_edge + side * GUTTER_W))
                out.add(self._box(s0, s1, a, b, z - GUTTER_H, z + 0.02))
            elif side > 0:
                a, b = self.half - GUTTER_W, self.half + GUTTER_W
                out.add(self._box(s0, s1, a, b, self.z0 - GUTTER_H, self.z0 + 0.01))
        return out

    def _box(self, s0: float, s1: float, t0: float, t1: float, z0: float, z1: float) -> Mesh:
        pts = [(s0, t0), (s1, t0), (s1, t1), (s0, t1)]
        return _prism([self.world(s, t, z0) for s, t in pts], [self.world(s, t, z1) for s, t in pts])

    def gable(self, at_start: bool) -> Mesh:
        """Tam giác đầu hồi ốp tôn, trên mặt tường đầu hồi (mép ngoài trùng mép tường)."""
        s = 0.0 if at_start else self.length
        inward = CLAD_T if at_start else -CLAD_T
        pts = [(-self.half, self.z0), (self.half, self.z0), (0.0, self.ridge)]
        return _prism([self.world(s, t, z) for t, z in pts], [self.world(s + inward, t, z) for t, z in pts])

    def _slab(self, s0: float, s1: float, ta: float, tb: float, z_of) -> Mesh:
        """Tấm phẳng theo dốc giữa t = ta và t = tb, dày SHEET_T (theo phương đứng), mặt dưới tại z_of(t)."""
        lo, hi = sorted((ta, tb))
        corners = [(s0, lo), (s1, lo), (s1, hi), (s0, hi)]
        bot = [self.world(s, t, z_of(t)) for s, t in corners]
        top = [self.world(s, t, z_of(t) + SHEET_T) for s, t in corners]
        return _hexa(bot, top)

    def _louvres(self, m0: float, m1: float, t_face: float) -> Mesh:
        out = Mesh()
        z_base = self.z_under(t_face)
        side = 1 if t_face > 0 else -1
        z = z_base + LOUVRE_STEP
        while z < z_base + MONITOR_H - 0.02:
            t_in, t_outer = t_face - side * 0.04, t_face + side * 0.08
            corners = [(m0, t_in), (m1, t_in), (m1, t_outer), (m0, t_outer)]
            if side < 0:
                corners = [(m0, t_outer), (m1, t_outer), (m1, t_in), (m0, t_in)]

            def zz(t, z=z, t_in=t_in):
                return z - abs(t - t_in) * 0.6  # lá chớp nghiêng xuống phía ngoài

            bot = [self.world(s, t, zz(t)) for s, t in corners]
            top = [self.world(s, t, zz(t) + 0.015) for s, t in corners]
            out.add(_hexa(bot, top))
            z += LOUVRE_STEP
        return out

    def _monitor_end(self, s: float, w: float, at_start: bool) -> Mesh:
        zm = self.monitor_z()
        pts = [(-w / 2, self.z_under(w / 2) + SHEET_T), (w / 2, self.z_under(w / 2) + SHEET_T), (w / 2, zm),
               (0.0, zm + w / 2 * self.tan), (-w / 2, zm)]
        d = CLAD_T if at_start else -CLAD_T
        return _prism([self.world(s, t, z) for t, z in pts], [self.world(s + d, t, z) for t, z in pts])

    def _cap(self, s0: float, s1: float, z: float) -> Mesh:
        """Tôn úp nóc: thanh chữ V ngược phủ đỉnh mái."""
        w, h = 0.25, 0.05
        bot = [self.world(s0, -w, z - w * self.tan), self.world(s1, -w, z - w * self.tan),
               self.world(s1, w, z - w * self.tan), self.world(s0, w, z - w * self.tan)]
        top = [(x, y, zz + h) for x, y, zz in bot]
        return _hexa(bot, top)


def _hexa(bot: list[V3], top: list[V3]) -> Mesh:
    """Khối sáu mặt từ bốn đỉnh dưới và bốn đỉnh trên tương ứng, pháp tuyến hướng ra ngoài."""
    return _prism(bot, top)


def _prism(a: list[V3], b: list[V3]) -> Mesh:
    """Lăng trụ nối đa giác a với đa giác b (cùng số đỉnh, tương ứng từng đỉnh); pháp tuyến hướng ra ngoài."""
    n = len(a)
    faces: list[tuple[int, ...]] = [tuple(reversed(range(n))), tuple(range(n, 2 * n))]
    faces += [(k, (k + 1) % n, n + (k + 1) % n, n + k) for k in range(n)]
    m = Mesh([*a, *b], faces)
    if signed_volume(m) < 0:
        m.faces = [tuple(reversed(f)) for f in m.faces]
    return m


def signed_volume(m: Mesh) -> float:
    v = 0.0
    for f in m.faces:
        p0 = m.verts[f[0]]
        for i in range(1, len(f) - 1):
            p1, p2 = m.verts[f[i]], m.verts[f[i + 1]]
            v += (p0[0] * (p1[1] * p2[2] - p1[2] * p2[1]) - p0[1] * (p1[0] * p2[2] - p1[2] * p2[0])
                  + p0[2] * (p1[0] * p2[1] - p1[1] * p2[0])) / 6
    return v


# ───────────────────────── cầu trục ─────────────────────────


def crane_meshes(a: float, b: float, s_mid: float, rail_z: float, tonnes: float,
                 along_y: bool) -> list[tuple[Mesh, str]]:
    """Cầu trục dầm hộp đặt ngang nhịp giữa hai ray (toạ độ a < b trên trục ngắn), ở vị trí s_mid dọc xưởng.

    Trả về (lưới, vai trò vật liệu): dầm cầu và hai đầu xe màu vàng, xe con palăng và móc màu xám.
    """
    girder_h = max(0.6, min(1.4, (b - a) / 25 + tonnes / 50))
    girder_w = 0.5
    truck_l, truck_w, truck_h = 3.0, 0.45, 0.5
    parts: list[tuple[Mesh, str]] = []

    def bx(u0, u1, v0, v1, z0, z1) -> Mesh:  # u trên trục ngắn, v dọc xưởng
        if along_y:
            return box(u0, v0, z0, u1, v1, z1)
        return box(v0, u0, z0, v1, u1, z1)

    z_truck = rail_z + 0.1
    for u in (a, b):
        parts.append((bx(u - truck_w / 2, u + truck_w / 2, s_mid - truck_l / 2, s_mid + truck_l / 2, z_truck,
                         z_truck + truck_h), "cau_truc"))
    zg = z_truck + truck_h * 0.4
    parts.append((bx(a, b, s_mid - girder_w / 2, s_mid + girder_w / 2, zg, zg + girder_h), "cau_truc"))
    hoist_u = a + (b - a) * 0.4
    zt = zg + girder_h
    parts.append((bx(hoist_u - 0.8, hoist_u + 0.8, s_mid - 0.7, s_mid + 0.7, zt, zt + 0.6), "lan_can_thep"))
    parts.append((bx(hoist_u - 0.03, hoist_u + 0.03, s_mid - 0.03, s_mid + 0.03, zg - 2.5, zg), "lan_can_thep"))
    parts.append((bx(hoist_u - 0.15, hoist_u + 0.15, s_mid - 0.1, s_mid + 0.1, zg - 2.9, zg - 2.5), "cau_truc"))
    return parts
