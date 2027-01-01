"""Mặt bằng mái: nét nhìn từ trên xuống lấy từ lõi vẽ, thêm hướng dốc, độ dốc, mép tường dưới mái, trục, kích thước và
bảng ghi chú từng mái (loại, độ dốc, độ vươn, cao độ).

Mái dốc được mô tả lại bằng các mặt phẳng (`RoofPlane`) để biết chỗ nào nhìn thấy mặt nào: đặt mũi tên dốc vào phần thấy
được, thêm đường khe mái nơi hai mái cắt nhau (lõi vẽ chỉ vẽ cạnh có sẵn của từng khối nên thiếu đường này), và bỏ các
cạnh thừa nằm lọt trong một mặt phẳng chung của hai mái.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import polylabel, unary_union

from backend.building.assembly.assembler import Assembly
from backend.building.model import MeshItem
from backend.design.queries import rect
from backend.design.schema import Mai
from backend.number_format import fixed
from backend.outputs.drawings.axes import AxisGrid, axis_grid, draw_axes
from backend.outputs.drawings.elements import Panel, Poly, Text, base_polys, fmt_level, text_width
from backend.outputs.drawings.extract import V2, View

EPS = 1e-6
FAR = 1e4


@dataclass
class RoofPlane:
    """Một mặt mái dốc phẳng: z = a·x + b·y + c trên đa giác `poly`."""

    mai: str
    poly: Polygon
    a: float
    b: float
    c: float

    def z(self, x: float, y: float) -> float:
        return self.a * x + self.b * y + self.c


def _hip_planes(mid: str, r: tuple[float, float, float, float], z_mep: float, tan: float) -> list[RoofPlane]:
    """Bốn mặt của mái chóp trên hình chữ nhật mép mái r."""
    x0, y0, x1, y1 = r
    run = min(x1 - x0, y1 - y0) / 2
    if x1 - x0 >= y1 - y0:
        ym = (y0 + y1) / 2
        p, q = (x0 + run, ym), (x1 - run, ym)
        polys = {"truoc": [(x0, y0), (x1, y0), q, p], "sau": [(x1, y1), (x0, y1), p, q],
                 "trai": [(x0, y1), (x0, y0), p], "phai": [(x1, y0), (x1, y1), q]}
    else:
        xm = (x0 + x1) / 2
        p, q = (xm, y0 + run), (xm, y1 - run)
        polys = {"truoc": [(x0, y0), (x1, y0), p], "sau": [(x1, y1), (x0, y1), q],
                 "trai": [(x0, y1), (x0, y0), p, q], "phai": [(x1, y0), (x1, y1), q, p]}
    he_so = {"truoc": (0.0, tan, z_mep - tan * y0), "sau": (0.0, -tan, z_mep + tan * y1),
             "trai": (tan, 0.0, z_mep - tan * x0), "phai": (-tan, 0.0, z_mep + tan * x1)}
    return [RoofPlane(mid, Polygon(polys[s]).buffer(0), *he_so[s]) for s in polys]


def roof_planes(asm: Assembly) -> list[RoofPlane]:
    out: list[RoofPlane] = []
    for r in asm.bt.mai:
        tan = math.tan(math.radians(r.doc_deg))
        outer = asm.eave_rect(r)
        z = asm.bt.top(r.tren_tang, r.hcn.centre) - r.vuon_m * tan
        if r.kieu == "chop":
            out += _cut_at_walls(asm, r, _hip_planes(r.id, outer, z, tan))
        elif r.kieu == "cong" and not r.chong_diem:
            out += _cut_at_walls(asm, r, _hip_planes(r.id, outer, z, tan))
        elif r.kieu == "cong":
            h, lui, v2 = r.hcn, r.lui_m, min(r.vuon_m, 0.8 * r.lui_m)
            inner = box(h.x + lui, h.y + lui, h.x2 - lui, h.y2 - lui)
            low = [RoofPlane(m.mai, m.poly.difference(inner), m.a, m.b, m.c) for m in _hip_planes(r.id, outer, z, tan)]
            z2 = z + (r.vuon_m + lui) * tan + r.co_diem_m
            up = _hip_planes(r.id, (h.x + lui - v2, h.y + lui - v2, h.x2 - lui + v2, h.y2 - lui + v2), z2, tan)
            out += low + up
        elif r.kieu == "ton":
            mr = asm.metal[r.id]
            s0, s1 = -mr.over[0], mr.length + mr.over[1]
            for t_mep in (-mr.half - mr.over[2], mr.half + mr.over[3]):
                ps = [mr.world(s, t, mr.z_under(t)) for s, t in ((s0, t_mep), (s1, t_mep), (s1, 0.0), (s0, 0.0))]
                (xm, ym, zm), (xn, yn, zn) = ps[0], ps[3]
                d = math.dist((xm, ym), (xn, yn))
                g = (zn - zm) / (d * d)
                a, b = (xn - xm) * g, (yn - ym) * g
                out.append(RoofPlane(r.id, Polygon([p[:2] for p in ps]).buffer(0), a, b, zm - a * xm - b * ym))
    return out


def _cut_at_walls(asm: Assembly, r: Mai, mats: list[RoofPlane]) -> list[RoofPlane]:
    """Cạnh tựa vào khối cao hơn: mái cắt đúng mặt tường, không vươn."""
    abut = asm.roof_abutments(r)
    keep = box(r.hcn.x if abut["trai"] else -FAR, r.hcn.y if abut["truoc"] else -FAR,
               r.hcn.x2 if abut["phai"] else FAR, r.hcn.y2 if abut["sau"] else FAR)
    return [RoofPlane(m.mai, g, m.a, m.b, m.c) for m in mats if not (g := m.poly.intersection(keep)).is_empty]


def _half_plane(a: float, b: float, c: float) -> Polygon:
    """Nửa mặt phẳng a·x + b·y + c > 0 (cắt trong ô rất rộng)."""
    n = math.hypot(a, b)
    ux, uy = a / n, b / n
    px, py = -c / n * ux, -c / n * uy
    tx, ty = -uy * FAR, ux * FAR
    return Polygon([(px + tx, py + ty), (px - tx, py - ty), (px - tx + ux * FAR, py - ty + uy * FAR),
                    (px + tx + ux * FAR, py + ty + uy * FAR)])


def visible_parts(mats: list[RoofPlane]) -> list:
    """Phần nhìn thấy từ trên của từng mặt; hai mặt trùng nhau thì tính cho mặt đứng trước trong danh sách."""
    out = []
    for i, m in enumerate(mats):
        g = m.poly
        for j, o in enumerate(mats):
            if i == j or not g.intersects(o.poly):
                continue
            a, b, c = o.a - m.a, o.b - m.b, o.c - m.c
            if math.hypot(a, b) < EPS:
                if c > 1e-4 or (abs(c) <= 1e-4 and j < i):
                    g = g.difference(o.poly)
            else:
                g = g.difference(o.poly.intersection(_half_plane(a, b, c)))
        out.append(g)
    return out


def valleys(mats: list[RoofPlane], thay: list) -> list[list[V2]]:
    """Giao tuyến nhìn thấy được giữa mặt của hai mái khác nhau."""
    out = []
    for i, m in enumerate(mats):
        for j in range(i + 1, len(mats)):
            o = mats[j]
            a, b, c = o.a - m.a, o.b - m.b, o.c - m.c
            if o.mai == m.mai or math.hypot(a, b) < EPS or thay[i].is_empty or thay[j].is_empty:
                continue
            n2 = a * a + b * b
            px, py = -c * a / n2, -c * b / n2
            n = math.sqrt(n2)
            line = LineString([(px - b / n * FAR, py + a / n * FAR), (px + b / n * FAR, py - a / n * FAR)])
            seg = line.intersection(m.poly).intersection(o.poly)
            seg = seg.intersection(thay[i].buffer(1e-4)).intersection(thay[j].buffer(1e-4))
            for g in getattr(seg, "geoms", [seg]):
                if g.geom_type == "LineString" and g.length > 0.02:
                    out.append([(x, y) for x, y in g.coords])
    return out


def drop_flat_lines(pts: list[V2], mats: list[RoofPlane], canh: list) -> list[list[V2]]:
    """Bỏ các đoạn nằm trong một mặt phẳng liền (hai bên đoạn cùng một mặt dốc, không gãy, không lệch cao độ)."""

    def tren_cung(x: float, y: float) -> tuple[float, float, float] | None:
        q = Point(x, y)
        hit = [(m.z(x, y), m.a, m.b) for m in mats if m.poly.covers(q)]
        return max(hit) if hit else None

    out: list[list[V2]] = []
    for p, q in zip(pts, pts[1:], strict=False):
        length = math.dist(p, q)
        if length < 1e-6:
            continue
        ux, uy = (q[0] - p[0]) / length, (q[1] - p[1]) / length
        seg = LineString([p, q])
        cuts = {0.0, length}
        for e in canh:  # chia ở chỗ gặp cạnh các mặt mái
            hit = seg.intersection(e)
            for g in getattr(hit, "geoms", [hit]):
                cuts |= {seg.project(Point(c)) for c in getattr(g, "coords", [])}
        ts = sorted(cuts)
        for t0, t1 in zip(ts, ts[1:], strict=False):
            if t1 - t0 < 1e-4:
                continue
            tm = (t0 + t1) / 2
            x, y, d = p[0] + ux * tm, p[1] + uy * tm, 0.01
            tr, ph = tren_cung(x - uy * d, y + ux * d), tren_cung(x + uy * d, y - ux * d)
            phang = (tr is not None and ph is not None and abs(tr[1] - ph[1]) < 1e-4 and abs(tr[2] - ph[2]) < 1e-4
                     and abs(tr[0] - ph[0]) < 0.03)
            if not phang:
                out.append([(p[0] + ux * t0, p[1] + uy * t0), (p[0] + ux * t1, p[1] + uy * t1)])
    return out


# ───────────────────────── ghi chú ─────────────────────────


def _roof_top(asm: Assembly, r: Mai) -> float | None:
    """Cao độ cao nhất của phần lợp (không tính bờ nóc, đầu đao)."""
    e = next((e for e in asm.model.elements if e.id == r.id), None)
    lop = {asm.m("ton_mai")} if r.kieu == "ton" else {asm.m("mai")}
    zs = [v[2] for it in (e.items if e else []) if isinstance(it, MeshItem) and it.style in lop for v in it.mesh.verts]
    return max(zs) if zs else None


def describe_roof(asm: Assembly, r: Mai, ten: str) -> str:
    bt = asm.bt
    if r.kieu == "bang":
        cao, san = fixed(r.tuong_chan_m, 1), fmt_level(bt.top(r.tren_tang, r.hcn.centre))
        mep = "" if r.tuong_chan_m <= 0 else (f", lan can kính cao {cao} m" if r.lan_can == "kinh" else
                                              f", tường chắn mái cao {cao} m")
        return f"{ten}: mái bằng{', có vườn' if r.vuon else ''}, sàn mái {san}{mep}."
    tan = math.tan(math.radians(r.doc_deg))
    loai = {"chop": "mái chóp", "cong": "mái cong chồng diêm" if r.chong_diem else "mái cong đầu đao",
            "ton": "mái tôn hai dốc" + (", có cửa trời" if r.cua_troi else "")}[r.kieu]
    top = _roof_top(asm, r)
    dinh = f", đỉnh mái {fmt_level(top)}" if top is not None else ""
    return (f"{ten}: {loai}, dốc {fixed(tan * 100)} % ({fixed(r.doc_deg, 2 if r.doc_deg % 1 else 0)}°), "
            f"vươn {round(r.vuon_m * 1000)} mm{dinh}.")


def _label_spot(g) -> tuple[V2, float] | None:
    """(tâm, bán kính) vòng tròn lớn nhất nằm trong phần thấy được."""
    parts = [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and q.area > 0.3]
    if not parts:
        return None
    big = max(parts, key=lambda q: q.area)
    c = polylabel(big, tolerance=0.05)
    r = big.exterior.distance(c)
    # mặt dài và hẹp: vòng tròn lớn nhất trượt dọc được; kéo về gần trọng tâm nếu ở đó vẫn gần rộng bằng
    m = big.centroid
    if big.contains(m) and big.boundary.distance(m) >= 0.85 * r:
        c, r = m, big.boundary.distance(m)
    return (c.x, c.y), r


def roof_panel(view: View, asm: Assembly, truc: AxisGrid | None = None) -> Panel:
    bt = asm.bt
    truc = truc or axis_grid(asm)
    p = Panel("mai", "MẶT BẰNG MÁI", view, "Mặt bằng mái")
    mats = roof_planes(asm)
    phang = [m for m in mats if next(r for r in bt.mai if r.id == m.mai).kieu == "chop"]
    canh = [LineString(list(m.poly.exterior.coords)) for m in phang if m.poly.geom_type == "Polygon"]
    for q in base_polys(view, None):
        pts = [*q.pts, q.pts[0]] if q.closed else q.pts
        if len({m.mai for m in phang}) < 2:
            p.polys.append(q)
        else:
            p.polys += [Poly(s, False, q.style) for s in drop_flat_lines(pts, phang, canh)]
    p.polys += [Poly(s, False, "proj") for s in valleys(phang, visible_parts(phang))]
    # mép tường dưới mái dốc: nét đứt
    doc = [box(*rect(r.hcn)) for r in bt.mai if r.kieu != "bang"]
    if doc:
        g = unary_union(doc)
        for q in getattr(g, "geoms", [g]):
            p.polys += [Poly([(x, y) for x, y in ring.coords[:-1]], True, "hidden") for ring in
                        (q.exterior, *q.interiors)]

    # khối còn tầng phía trên mái thì che phần mái bên dưới nó
    def khoi_tren(tang: str):
        i = bt.storey_index(tang)
        return unary_union([box(*r) for t in bt.tang[i + 1:] for r in asm.footprint(t.id)])

    thay = [g.difference(khoi_tren(next(r for r in bt.mai if r.id == m.mai).tren_tang))
            for m, g in zip(mats, visible_parts(mats), strict=True)]
    ten = {r.id: f"M{n}" for n, r in enumerate(bt.mai, start=1)}
    doc_mep = unary_union([m.poly for m in mats]) if mats else Polygon()
    nhan: list[tuple[V2, str]] = []
    for r in bt.mai:
        if r.kieu == "bang":
            cho = _label_spot(box(*rect(r.hcn)).difference(khoi_tren(r.tren_tang)).difference(doc_mep))
            if cho:
                nhan.append((cho[0], ten[r.id]))
    mui_ten = [(m, cho) for m, g in zip(mats, thay, strict=True) if (cho := _label_spot(g)) is not None]
    u0, v0, u1, v1 = view.bounds()
    ghi_chu = [describe_roof(asm, r, ten[r.id]) for r in bt.mai]
    if any(r.kieu == "bang" for r in bt.mai):
        ghi_chu.append("Mái bằng: độ dốc thoát nước và vị trí phễu thu nước chưa thiết kế, cần kỹ sư bổ sung.")
    if doc:
        ghi_chu.append("Mũi tên chỉ hướng nước chảy. Nét đứt là mép tường bên dưới mái.")
    khoi = [rect(k.hcn) for k in bt.khoi]
    tong_x, tong_y = (min(r[0] for r in khoi), max(r[2] for r in khoi)), (min(r[1] for r in khoi),
                                                                          max(r[3] for r in khoi))

    def annotate(p: Panel, k: float) -> None:
        for (x, y), t in nhan:
            p.texts.append(Text((x, y), t, 2.6, bold=True, mask=True))
        da_ten: set[str] = set()
        for m, ((x, y), r) in sorted(mui_ten, key=lambda q: -q[1][1]):  # tên mái ghi ở mặt rộng nhất của nó
            g = math.hypot(m.a, m.b)
            dx, dy = -m.a / g, -m.b / g  # xuôi dốc
            nua = min(5.0 * k, 0.6 * r)
            if nua < 2.0 * k:
                continue
            p.polys += _arrow((x - dx * nua, y - dy * nua), (x + dx * nua, y + dy * nua), k)
            chu = f"i = {fixed(g * 100)} %"
            nua_chu = text_width(chu, 1.8) / 2
            cach = (1.2 + (nua_chu if abs(dy) > abs(dx) else 1.4)) * k
            if (cach + nua_chu * k <= r + 3 * k) if abs(dy) > abs(dx) else (nua_chu * k <= r + 0.5 * k):
                p.texts.append(Text((x + abs(dy) * cach, y + abs(dx) * cach), chu, 1.8, mask=True))
            if m.mai not in da_ten:
                da_ten.add(m.mai)
                cho = (x - abs(dy) * 6.0 * k, y - abs(dx) * 5.0 * k)
                p.texts.append(Text(cho, ten[m.mai], 2.6, bold=True, mask=True))
        tx, ty = [(t.ten, t.pos) for t in truc.x], [(t.ten, t.pos) for t in truc.y]
        duoi, _ = draw_axes(p, tx, v0, v1 + 4 * k, k, True, tong=tong_x)
        draw_axes(p, ty, u0, u1 + 4 * k, k, False, tong=tong_y)
        for i, t in enumerate(ghi_chu):
            p.texts.append(Text((u0, duoi - (6.0 + 4.0 * i) * k), t, 1.9, ha="left"))

    p.annotate = annotate
    return p


def _arrow(a: V2, b: V2, k: float) -> list[Poly]:
    d = math.dist(a, b)
    ux, uy = (b[0] - a[0]) / d, (b[1] - a[1]) / d
    c = (b[0] - ux * 2.4 * k, b[1] - uy * 2.4 * k)
    return [Poly([a, c], False, "slope"),
            Poly([b, (c[0] - uy * 0.7 * k, c[1] + ux * 0.7 * k), (c[0] + uy * 0.7 * k, c[1] - ux * 0.7 * k)], True,
                 "arrow")]
