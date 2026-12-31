"""Mái cong truyền thống Bắc Bộ (quyết định 53): mặt mái võng nhẹ, bốn góc cong vút, bờ nóc, bờ dải, đầu đao.

Mặt mái là trường độ cao trên mặt bằng, dựng theo từng mái (bốn mặt của mái chóp, hoặc bốn mặt của mái vành bao
quanh cổ diêm ở mái chồng diêm):
- **Võng:** cao độ theo khoảng cách tới mép mái không đổi đều mà theo `(1 − SAG)·s + SAG·s²` (s từ 0 ở mép tới 1 ở
  nóc): mái thoải ở mép, dốc dần lên nóc.
- **Góc cong:** quanh mỗi góc mép mái có vùng bán kính R (đo theo |dx| + |dy|): điểm trong vùng được nâng lên
  `H·w` và vươn ra ngoài theo đường chéo `F·w`, với w = (1 − (|dx| + |dy|)/R)². Hàm chỉ phụ thuộc vị trí trên mặt
  bằng nên hai mặt mái chung một đường bờ dải luôn khớp nhau.
Mỗi mái trả về ba lớp như mái chóp phẳng (mặt lợp, diềm mép, bụng mái) và các đường bờ để gắn bờ nóc, bờ dải,
đầu đao (`ornaments`).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field

from backend.building.geometry.mesh import P2, V3, Mesh, _r

Rect = tuple[float, float, float, float]

SAG = 0.15  # độ võng: dốc ở mép = 0,85 × dốc danh nghĩa, ở nóc = 1,15 × (mái chùa Bắc Bộ gần như thẳng)
LIFT_R_MAX = 2.8  # bán kính tối đa của vùng cong ở góc mái: mép mái thẳng, chỉ vểnh gấp ở gian chái
LIFT_H = 0.3  # góc mái vểnh lên H = LIFT_H × R
FLARE = 0.13  # góc mái vươn thêm ra ngoài F = FLARE × R (theo mỗi trục)
STEP = 0.3  # bước lưới mặt mái

RIDGE_W, RIDGE_H = 0.42, 0.55  # bờ nóc
HIP_W, HIP_H = 0.3, 0.32  # bờ dải
TIP_W = 0.14  # ngọn đầu đao


@dataclass
class Corner:
    p: V3  # góc mép mái (đã vểnh, đã vươn)
    out: P2  # hướng ra ngoài theo đường chéo (vectơ đơn vị trên mặt bằng)
    lifted: bool  # góc có cong vút và đầu đao


@dataclass
class CurvedRoof:
    mat: Mesh  # mặt lợp
    bung: Mesh  # bụng mái
    diem: Mesh  # diềm mép mái (và mép trong của mái vành)
    ridge: tuple[V3, V3] | None  # bờ nóc; None với chóp đều và mái vành
    hips: list[list[V3]]  # bờ dải: từ trên xuống tới góc mép mái
    corners: list[Corner]
    z_top: float  # cao độ mặt lợp ở nóc (mái vành: ở mép trong)
    lift_r: float
    apex: V3 | None = None  # đỉnh chóp đều
    slope_deg: float = 30.0
    area: float = field(default=0.0)  # diện tích mặt lợp thật
    z_fn: Callable[[float, float], float] | None = field(default=None, repr=False)  # cao độ mặt lợp tại (x, y)


def profile(s: float, sag: float = SAG) -> float:
    return (1 - sag) * s + sag * s * s


def eave_for(z_at: float, d: float, run: float, slope_deg: float, sag: float = SAG) -> float:
    """Cao độ mép mái để mặt lợp đi qua cao độ `z_at` ở khoảng cách `d` tính từ mép (vd mặt tường)."""
    return z_at - math.tan(math.radians(slope_deg)) * run * profile(min(d / run, 1.0), sag)


def lift_radius(outer: Rect, inner: Rect | None = None) -> float:
    w, d = outer[2] - outer[0], outer[3] - outer[1]
    r = min(LIFT_R_MAX, 0.5 * min(w, d))
    if inner is not None:
        r = min(r, 1.8 * (inner[0] - outer[0]))
    return r


def curved_roof(outer: Rect, z_eave: float, slope_deg: float, thickness: float, *, inner: Rect | None = None,
                lifted: Sequence[bool] = (True, True, True, True), sag: float = SAG, step: float = STEP) -> CurvedRoof:
    """Mái cong trên hình chữ nhật mép mái `outer` (đã tính vươn). `inner`: mái vành (tầng dưới của mái chồng diêm),
    mặt lợp đi từ mép ngoài lên tới hình chữ nhật trong, lùi đều mọi phía. `lifted`: góc nào cong vút (theo thứ tự
    trước-trái, trước-phải, sau-phải, sau-trái)."""
    x0, y0, x1, y1 = outer
    w, d = x1 - x0, y1 - y0
    corners = [(x0, y0, -1.0, -1.0), (x1, y0, 1.0, -1.0), (x1, y1, 1.0, 1.0), (x0, y1, -1.0, 1.0)]
    ridge_plan: tuple[P2, P2] | None = None
    if inner is None:
        run = min(w, d) / 2
        if w >= d:
            ra, rb = (x0 + run, (y0 + y1) / 2), (x1 - run, (y0 + y1) / 2)
            tops = [ra, rb, rb, ra]
        else:
            ra, rb = ((x0 + x1) / 2, y0 + run), ((x0 + x1) / 2, y1 - run)
            tops = [ra, ra, rb, rb]
        if math.dist(ra, rb) > 1e-6:
            ridge_plan = (ra, rb)
    else:
        ix0, iy0, ix1, iy1 = inner
        run = ix0 - x0
        if min(iy0 - y0, x1 - ix1, y1 - iy1) < run - 1e-6 or max(iy0 - y0, x1 - ix1, y1 - iy1) > run + 1e-6:
            raise ValueError("mái vành phải lùi đều mọi phía")
        tops = [(ix0, iy0), (ix1, iy0), (ix1, iy1), (ix0, iy1)]
    h = math.tan(math.radians(slope_deg)) * run
    r_lift = lift_radius(outer, inner)
    lift_h, flare = LIFT_H * r_lift, FLARE * r_lift
    nv = max(6, math.ceil(run / step))

    def deform(px: float, py: float) -> tuple[float, float, float]:
        dx = dy = dz = 0.0
        for (cx, cy, sx, sy), on in zip(corners, lifted, strict=True):
            if not on:
                continue
            s = (abs(px - cx) + abs(py - cy)) / r_lift
            if s < 1.0:
                wgt = (1.0 - s) ** 2
                dz += lift_h * wgt
                dx += sx * flare * wgt
                dy += sy * flare * wgt
        return dx, dy, dz

    def at(p: P2, v: float, dz_layer: float = 0.0) -> V3:
        dx, dy, dz = deform(*p)
        return (_r(p[0] + dx), _r(p[1] + dy), _r(z_eave + h * profile(v, sag) + dz + dz_layer))

    def z_fn(px: float, py: float) -> float:
        """Cao độ mặt lợp trên điểm mặt bằng (chưa vươn góc) trong phạm vi mái."""
        dist = min(px - x0, x1 - px, py - y0, y1 - py)
        return z_eave + h * profile(max(0.0, min(dist / run, 1.0)), sag) + deform(px, py)[2]

    top, bot = Mesh(), Mesh()
    ids_t: dict[V3, int] = {}
    ids_b: dict[V3, int] = {}

    def vid(m: Mesh, ids: dict[V3, int], p: V3) -> int:
        if p not in ids:
            ids[p] = len(m.verts)
            m.verts.append(p)
        return ids[p]

    hips: list[list[V3]] = []
    outer_loop: list[tuple[V3, V3]] = []  # (trên, dưới) dọc mép ngoài, ngược chiều kim đồng hồ
    inner_loop: list[tuple[V3, V3]] = []
    area = 0.0
    for k in range(4):
        p0, p1 = corners[k][:2], corners[(k + 1) % 4][:2]
        q0, q1 = tops[k], tops[(k + 1) % 4]
        nu = max(2, math.ceil(math.dist(p0, p1) / step))
        plan = [[_lerp(_lerp(p0, p1, i / nu), _lerp(q0, q1, i / nu), j / nv) for j in range(nv + 1)]
                for i in range(nu + 1)]
        grid_t = [[at(plan[i][j], j / nv) for j in range(nv + 1)] for i in range(nu + 1)]
        grid_b = [[at(plan[i][j], j / nv, -thickness) for j in range(nv + 1)] for i in range(nu + 1)]
        for i in range(nu):
            for j in range(nv):
                quad = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                ft = tuple(dict.fromkeys(vid(top, ids_t, grid_t[a][b]) for a, b in quad))
                fb = tuple(dict.fromkeys(vid(bot, ids_b, grid_b[a][b]) for a, b in reversed(quad)))
                if len(ft) >= 3:
                    top.faces.append(ft)
                    area += _poly_area([grid_t[a][b] for a, b in quad])
                if len(fb) >= 3:
                    bot.faces.append(fb)
        hips.append([grid_t[0][j] for j in reversed(range(nv + 1))])
        outer_loop += [(grid_t[i][0], grid_b[i][0]) for i in range(nu)]
        if inner is not None:
            inner_loop += [(grid_t[i][nv], grid_b[i][nv]) for i in range(nu)]
    diem = Mesh()
    ids_d: dict[V3, int] = {}
    for loop, flip in ((outer_loop, False), (inner_loop, True)):
        n = len(loop)
        for k in range(n):
            (ta, ba), (tb, bb) = loop[k], loop[(k + 1) % n]
            f = [ba, bb, tb, ta]
            diem.faces.append(tuple(vid(diem, ids_d, p) for p in (reversed(f) if flip else f)))
    out_corners = []
    for (cx, cy, sx, sy), on in zip(corners, lifted, strict=True):
        out_corners.append(Corner(at((cx, cy), 0.0), (sx / math.sqrt(2), sy / math.sqrt(2)), on))
    z_top = _r(z_eave + h * profile(1.0, sag))
    ridge = None
    apex = None
    if ridge_plan is not None:
        ridge = (at(ridge_plan[0], 1.0), at(ridge_plan[1], 1.0))
    elif inner is None:
        apex = at(tops[0], 1.0)
    return CurvedRoof(top, bot, diem, ridge, hips, out_corners, z_top, r_lift, apex, slope_deg, round(area, 3), z_fn)


# ───────────────────────────── cổ diêm ─────────────────────────────

CO_DIEM_T = 0.12  # bề dày cổ diêm
CO_DIEM_POST = 0.7  # khoảng trụ gỗ trên cổ diêm


def co_diem(rect: Rect, z0: float, top: Callable[[float, float], float], step: float = STEP) -> tuple[Mesh, Mesh]:
    """Cổ diêm: dải ván gỗ đứng quanh hình chữ nhật `rect` (mặt ngoài đúng cạnh), chân ở z0, đỉnh bám theo bụng
    tầng mái trên (`top`). Trả (ván, trụ gỗ nổi ra mặt ngoài)."""
    x0, y0, x1, y1 = rect
    cs = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    loop: list[P2] = []
    for k in range(4):
        a, b = cs[k], cs[(k + 1) % 4]
        n = max(1, math.ceil(math.dist(a, b) / step))
        loop += [_lerp(a, b, i / n) for i in range(n)]
    tt = CO_DIEM_T
    inner = [(min(max(x, x0 + tt), x1 - tt), min(max(y, y0 + tt), y1 - tt)) for x, y in loop]
    n = len(loop)
    m = Mesh()
    for k in range(n):
        (ox, oy), (ix, iy) = loop[k], inner[k]
        zt = top(ox, oy)
        m.verts += [(_r(ox), _r(oy), _r(z0)), (_r(ox), _r(oy), _r(zt)), (_r(ix), _r(iy), _r(zt)),
                    (_r(ix), _r(iy), _r(z0))]
    for k in range(n):
        a, b = 4 * k, 4 * ((k + 1) % n)
        m.faces += [(a, b, b + 1, a + 1), (a + 1, b + 1, b + 2, a + 2), (a + 2, b + 2, b + 3, a + 3),
                    (a + 3, b + 3, b, a)]
    posts = Mesh()
    for k in range(4):
        a, b = cs[k], cs[(k + 1) % 4]
        out = (b[1] - a[1], -(b[0] - a[0]))
        ln = math.dist(a, b)
        out = (out[0] / ln, out[1] / ln)
        cnt = max(2, math.ceil(ln / CO_DIEM_POST))
        for i in range(cnt + 1):
            px, py = _lerp(a, b, i / cnt)
            zt = top(px, py)
            ux, uy = (b[0] - a[0]) / ln, (b[1] - a[1]) / ln
            q = [(px - ux * 0.05, py - uy * 0.05), (px + ux * 0.05, py + uy * 0.05)]
            q += [(qx + out[0] * 0.05, qy + out[1] * 0.05) for qx, qy in (q[1], q[0])]
            xs, ys = [p[0] for p in q], [p[1] for p in q]
            posts.add(_box(min(xs), min(ys), z0, max(xs), max(ys), zt - 0.02))
    return m, posts


def _box(x0: float, y0: float, z0: float, x1: float, y1: float, z1: float) -> Mesh:
    from backend.building.geometry.mesh import box

    return box(x0, y0, z0, x1, y1, z1)


# ───────────────────────────── bờ nóc, bờ dải, đầu đao ─────────────────────────────


def ornaments(roof: CurvedRoof, *, hips: bool = True) -> Mesh:
    """Bờ nóc (có đầu kìm hai đầu), bờ dải theo mọi đường bờ, đầu đao ở các góc cong vút, bầu ở đỉnh chóp đều."""
    m = Mesh()
    drop_r = RIDGE_W / 2 * math.tan(math.radians(roof.slope_deg)) * 1.4 + 0.03
    drop_h = HIP_W / 2 * math.tan(math.radians(roof.slope_deg)) * 1.4 + 0.03
    horn = min(1.5, max(0.8, 0.45 * roof.lift_r))
    if roof.ridge is not None:
        a, b = roof.ridge
        m.add(tube([a, b], [RIDGE_W, RIDGE_W], [RIDGE_H, RIDGE_H], drop_r))
        axis = _unit2((b[0] - a[0], b[1] - a[1]))
        for end, out in ((b, axis), (a, (-axis[0], -axis[1]))):
            base = (end[0], end[1], end[2] + RIDGE_H * 0.5)
            m.add(curl(base, out, 0.6 * horn, RIDGE_W * 0.9, RIDGE_H * 0.8))
    if roof.apex is not None:
        x, y, z = roof.apex
        m.add(tube([(x, y, z - 0.1), (x, y, z + 0.5), (x, y, z + 0.9)], [0.5, 0.36, 0.12], [0.5, 0.36, 0.12], 0.0,
                   side=(1.0, 0.0)))
    if hips:
        for path in roof.hips:
            m.add(tube(path, [HIP_W] * len(path), [HIP_H] * len(path), drop_h))
    for c in roof.corners:
        if c.lifted:
            m.add(curl(c.p, c.out, horn, HIP_W, HIP_H))
    return m


def curl(p: V3, out: P2, length: float, w0: float, h0: float, n: int = 14) -> Mesh:
    """Đầu đao: đi ra ngoài theo `out`, cong vút lên rồi quặp vào ở ngọn, thon dần."""
    pts = [p]
    x, y, z = p
    for k in range(1, n + 1):
        t = k / n
        ang = math.radians(12 + 93 * t ** 1.3)
        ds = length / n * (1.2 - 0.4 * t)
        x += out[0] * math.cos(ang) * ds
        y += out[1] * math.cos(ang) * ds
        z += math.sin(ang) * ds
        pts.append((x, y, z))
    ws = [w0 * 1.15 + (TIP_W - w0 * 1.15) * (k / n) ** 1.5 for k in range(n + 1)]
    hs = [h0 * 1.25 + (TIP_W - h0 * 1.25) * (k / n) ** 1.5 for k in range(n + 1)]
    return tube(pts, ws, hs, 0.04, side=(-out[1], out[0]))


def tube(path: Sequence[V3], widths: Sequence[float], heights: Sequence[float], drop: float,
         side: P2 | None = None) -> Mesh:
    """Thanh quét dọc đường 3D: tiết diện vát đỉnh, đáy hạ `drop` dưới đường (để phủ kín nếp mái hai bên).
    `side`: hướng ngang cố định (đường thẳng đứng hoặc nằm trong một mặt phẳng đứng)."""
    n = len(path)
    m = Mesh()
    prev_s: V3 | None = None
    for i, p in enumerate(path):
        a, b = path[max(i - 1, 0)], path[min(i + 1, n - 1)]
        t = _unit3((b[0] - a[0], b[1] - a[1], b[2] - a[2]))
        if side is not None:
            s = (side[0], side[1], 0.0)
        else:
            c = _cross(t, (0.0, 0.0, 1.0))
            s = _unit3(c) if math.hypot(*c) > 1e-6 else (prev_s or (1.0, 0.0, 0.0))
        u = _cross(t, s)
        if u[2] < 0:
            s = (-s[0], -s[1], -s[2])
            u = (-u[0], -u[1], -u[2])
        prev_s = s
        wh, hh = widths[i] / 2, heights[i]
        prof = [(-wh, -drop), (wh, -drop), (wh, 0.6 * hh), (0.35 * wh, hh), (-0.35 * wh, hh), (-wh, 0.6 * hh)]
        for o, v in prof:
            m.verts.append(tuple(_r(p[k] + s[k] * o + u[k] * v) for k in range(3)))
    k = 6
    for i in range(n - 1):
        a, b = i * k, (i + 1) * k
        for j in range(k):
            j2 = (j + 1) % k
            m.faces.append((a + j, a + j2, b + j2, b + j))
    m.faces.append(tuple(reversed(range(k))))
    m.faces.append(tuple((n - 1) * k + j for j in range(k)))
    return m


# ───────────────────────────── tiện ích ─────────────────────────────


def _lerp(a: P2, b: P2, t: float) -> P2:
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def _unit2(v: P2) -> P2:
    n = math.hypot(*v)
    return (v[0] / n, v[1] / n)


def _unit3(v: V3) -> V3:
    n = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2)
    return (v[0] / n, v[1] / n, v[2] / n)


def _cross(a: V3, b: V3) -> V3:
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _poly_area(pts: list[V3]) -> float:
    pts = list(dict.fromkeys(pts))
    if len(pts) < 3:
        return 0.0
    sx = sy = sz = 0.0
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        sx += a[1] * b[2] - a[2] * b[1]
        sy += a[2] * b[0] - a[0] * b[2]
        sz += a[0] * b[1] - a[1] * b[0]
    return 0.5 * math.sqrt(sx * sx + sy * sy + sz * sz)
