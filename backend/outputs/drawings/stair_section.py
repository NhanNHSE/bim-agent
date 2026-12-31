"""Mặt cắt dọc thang và chi tiết bậc, lan can.

Mặt cắt lấy từ lõi vẽ (lượt `ct-<số>` của stair_groups). Chồng thang có nhiều tầng giống hệt nhau thì cắt lược: bỏ
đúng một số nguyên lần chiều cao tầng, nên hai nửa còn lại vẫn nối liền; cao độ ghi ở mỗi nửa là cao độ thật.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from backend.building.assembly.assembler import Assembly
from backend.building.library.railing_shapes import STEEL_BAR, STEEL_POST
from backend.building.library.styles import load_materials
from backend.building.library.u_stair import (
    RAIL_H,
    RAIL_T,
    RAIL_W,
    WAIST,
    StairLayout,
    bar_step,
)
from backend.outputs.drawings.axes import BUBBLE_R, AxisGrid
from backend.outputs.drawings.elements import (
    Bubble,
    Dim,
    Level,
    Panel,
    Poly,
    Text,
    base_polys,
    clip_box,
    wrap_text,
)
from backend.outputs.drawings.extract import V2, View
from backend.outputs.drawings.stair_groups import ABOVE, AFTER, BEFORE, BELOW, Stack
from backend.outputs.drawings.stair_plan import dim_chain, run_text, step_mm

TALLEST = 11.5  # chồng thang cao hơn mức này (m) không vừa tờ A3 ở 1:50 nên mới cắt lược
SEAM = 1.2  # chỗ cắt lược nằm cao ngần này trên sàn, ở giữa vế 1
MIN_CLEAR = 0.3  # vật trên đầu gần hơn mức này là chính bậc kế tiếp, không phải trần


@dataclass(frozen=True)
class Cutout:
    """Đoạn cao độ z0–z1 bị lược khỏi hình."""

    z0: float
    z1: float
    storeys: str  # "Tầng 2 đến tầng 7"


class Squeeze:
    """Đổi cao độ thật ↔ cao độ trên hình đã lược các tầng giống nhau."""

    def __init__(self, cuts: list[Cutout]):
        self.cuts = cuts

    def __call__(self, z: float) -> float | None:
        """Cao độ trên hình; None nếu nằm trong đoạn bị lược."""
        drop = 0.0
        for c in self.cuts:
            if c.z0 + 1e-6 < z < c.z1 - 1e-6:
                return None
            if z >= c.z1 - 1e-6:
                drop += c.z1 - c.z0
        return z - drop

    def polys(self, polys: list[Poly]) -> list[Poly]:
        edges = [-1e4, *(z for c in self.cuts for z in (c.z0, c.z1)), 1e4]
        out = []
        for lo, hi in zip(edges[::2], edges[1::2], strict=True):
            drop = sum(c.z1 - c.z0 for c in self.cuts if c.z1 <= lo + 1e-6)
            out += [Poly([(u, v - drop) for u, v in p.pts], p.closed, p.style, p.ifc_class)
                    for p in clip_box(polys, (-1e4, lo, 1e4, hi))]
        return out


def storeys_text(asm: Assembly, first: str, last: str) -> str:
    ten = {t.id: t.ten for t in asm.bt.tang}
    return ten[first] if first == last else f"{ten[first]} đến {ten[last][:1].lower()}{ten[last][1:]}"


def cutouts(asm: Assembly, stack: Stack) -> list[Cutout]:
    out = []
    if asm.bt.elevation(stack.stairs[-1].above.tang) - asm.bt.elevation(stack.stairs[0].room.tang) <= TALLEST:
        return out
    for g in stack.groups:
        if len(g.stairs) > 1:
            z = asm.bt.elevation(g.first.room.tang) + SEAM
            out.append(Cutout(z, z + (len(g.stairs) - 1) * g.first.lay.height,
                              storeys_text(asm, g.first.room.tang, g.last.room.tang)))
    return out


def headroom(polys: list[Poly], points: list[V2]) -> tuple[V2, float] | None:
    """(chân đo, khoảng trống) nhỏ nhất từ các điểm (u, v) thẳng lên bê tông hoặc tường bị cắt phía trên."""
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union

    solid = unary_union([Polygon(p.pts).buffer(0) for p in polys if p.closed and len(p.pts) > 2
                         and p.style in ("cut_conc", "cut_wall")])
    best = None
    for u, v in points:
        hit = LineString([(u, v + MIN_CLEAR), (u, v + 20.0)]).intersection(solid)
        if hit.is_empty:
            continue
        d = hit.bounds[1] - v
        if best is None or d < best[1] - 1e-6:
            best = (u, v), d
    return best


def section_panel(view: View, asm: Assembly, stack: Stack, grid: AxisGrid, title: str) -> Panel:
    lay0, bt = stack.stairs[0].lay, asm.bt
    i = 0 if lay0.along_x else 1

    def u_of(lay: StairLayout, s: float) -> float:
        w = lay.origin[i] + s
        return view.to_view((w, 0.0, 0.0) if lay.along_x else (0.0, w, 0.0))[0]

    lo, hi = sorted((u_of(lay0, -BEFORE), u_of(lay0, lay0.length + AFTER)))
    z_lo, z_hi = bt.elevation(stack.stairs[0].room.tang) - BELOW, bt.elevation(stack.stairs[-1].above.tang) + ABOVE
    squeeze = Squeeze(cutouts(asm, stack))
    full = base_polys(view, None)
    p = Panel(view.key, title, view, name="mặt cắt", scales=(50, 100))
    p.polys = squeeze.polys(clip_box(full, (lo, z_lo, hi, z_hi)))

    # khoảng trống trên đầu: theo mũi bậc vế 2 (mặt cắt đi qua vế này), mỗi kiểu tầng một số
    clear: list[Dim] = []
    for g in stack.groups:
        for st in (g.first, g.last):  # tầng giữa có thể đã bị lược khỏi hình
            z0 = bt.elevation(st.room.tang)
            pts = [(u_of(st.lay, b - 0.02), z0 + z) for _, b, z in st.lay.steps(2)]
            found = headroom(full, pts)
            if found is None:
                continue
            (u, v), d = found
            a = squeeze(v)
            if a is not None and v + d <= z_hi:  # tầng trên bị lược thì tầng thế chỗ nó giống hệt, vẫn đúng khoảng d
                clear.append(Dim(a, a + d, u, False, text=f"thông thủy {round(d * 1000)}", mask=True))
                break

    def annotate(p: Panel, k: float) -> None:
        p.dims += clear
        _heights(p, asm, stack, squeeze, lo, hi, k)
        lay = lay0
        marks = [(0.0, ""), (lay.foot + lay.tread, run_text(lay.n1 - 1, lay.tread)), (lay.land, ""), (lay.length, "")]
        us = [u_of(lay, s) for s, _ in marks]
        texts = [marks[1][1] if j == 1 else "" for j in range(3)]
        if us[0] > us[-1]:
            us, texts = us[::-1], texts[::-1]
        p.dims += dim_chain(us, texts, z_lo - 6 * k, True, k)
        for ax in grid.x if lay.along_x else grid.y:
            u = view.to_view((ax.pos, 0.0, 0.0) if lay.along_x else (0.0, ax.pos, 0.0))[0]
            if lo <= u <= hi:
                p.polys.append(Poly([(u, z_lo - 9 * k), (u, squeeze(z_hi))], False, "axis"))
                p.bubbles.append(Bubble((u, z_lo - (9 + BUBBLE_R) * k), ax.ten, BUBBLE_R))
        _break(p, (lo - 3 * k, squeeze(z_hi)), (hi + 3 * k, squeeze(z_hi)), k)
        for c in squeeze.cuts:
            _seam(p, squeeze(c.z0), lo, hi, k, c.storeys)

    p.annotate = annotate
    return p


def _heights(p: Panel, asm: Assembly, stack: Stack, squeeze: Squeeze, lo: float, hi: float, k: float) -> None:
    """Chuỗi chiều cao từng vế bên trái, cao độ sàn và chiếu nghỉ bên phải."""
    marks: dict[float, tuple[float, str]] = {}  # cao độ trên hình → (cao độ thật, chữ cho đoạn phía trên)
    for st in stack.stairs:
        z0, lay = asm.bt.elevation(st.room.tang), st.lay
        for z in (z0, z0 + lay.height / 2, z0 + lay.height):
            v = squeeze(z)
            if v is None:
                continue
            text = run_text(lay.n1, lay.rise) if z < z0 + lay.height - 1e-6 else ""
            old = marks.get(round(v, 6))
            marks[round(v, 6)] = (z, text or (old[1] if old else ""))
    vs = sorted(marks)
    p.dims += dim_chain(vs, [marks[v][1] for v in vs[:-1]], lo - 6 * k, False, k)
    p.levels += [Level(hi + 8 * k, v, hi + 1.5 * k, z=marks[v][0]) for v in vs]


def _break(p: Panel, a: V2, b: V2, k: float) -> None:
    """Nét cắt bỏ (hình còn tiếp phía sau): đường thẳng gãy khúc ở giữa."""
    n = math.dist(a, b)
    du, dv = (b[0] - a[0]) / n, (b[1] - a[1]) / n
    m = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    pts = [(m[0] + (s * du - t * dv) * k, m[1] + (s * dv + t * du) * k)
           for s, t in ((-2.4, 0.0), (-0.9, 2.4), (0.9, -2.4), (2.4, 0.0))]
    p.polys.append(Poly([a, *pts, b], False, "anno"))


def _seam(p: Panel, v: float, lo: float, hi: float, k: float, text: str) -> None:
    """Hai đường cắt lược ngang hình, chữ cho biết những tầng nào giống nhau."""
    for d in (-0.7 * k, 0.7 * k):
        _break(p, (lo - 3 * k, v + d), (hi + 3 * k, v + d), k)
    for n, line in enumerate(wrap_text(f"{text} giống nhau", 1.8, False, 20.0)):  # 20 mm: bằng cột cao độ
        p.texts.append(Text((hi + 4 * k, v - 3.2 * n * k), line, 1.8, "left", mask=True))


# ───────────────────────── chi tiết bậc, lan can ─────────────────────────

SHOWN = 3  # số bậc vẽ ở chi tiết


def detail_panel(asm: Assembly, lay: StairLayout, title: str) -> Panel:
    """Ba bậc ở giữa vế 1 cắt dọc, kèm lan can: cao bậc, rộng bậc, bề dày bản thang, chiều cao tay vịn, song đứng."""
    p = Panel(f"ct_bac_{round(lay.rise * 1e4)}_{round(lay.tread * 1e4)}", title, None, name="chi tiết bậc",
              scales=(10, 20), shrinks=True)
    r, w, h = lay.rise, lay.tread, RAIL_H
    slope = (w * w + r * r) ** 0.5
    drop = WAIST * slope / w
    x1 = SHOWN * w
    top = [(0.0, 0.0)]
    for j in range(SHOWN):
        top += [(j * w, (j + 1) * r), ((j + 1) * w, (j + 1) * r)]
    p.polys.append(Poly([*top, (x1, x1 * r / w - drop), (0.0, -drop)], True, "cut_conc", "IfcStair"))
    rail = [(s, r + s * r / w + h) for s in (0.0, x1)]
    p.polys.append(Poly([rail[0], rail[1], (rail[1][0], rail[1][1] - RAIL_T), (rail[0][0], rail[0][1] - RAIL_T)], True,
                        "cut", "IfcRailing"))
    step, b = bar_step(lay), STEEL_BAR / 2
    n = round(w / step)
    for j in range(SHOWN):
        for m in range(n):
            s = j * w + (m + 0.5) * step
            p.polys += [Poly([(u, (j + 1) * r), (u, r + u * r / w + h - RAIL_T)], False, "cut", "IfcRailing")
                        for u in (s - b, s + b)]

    def annotate(p: Panel, k: float) -> None:
        j = 1  # bậc giữa để ghi kích thước
        p.dims.append(Dim(j * w, (j + 1) * w, -drop - 6 * k, True, text=step_mm(w)))
        p.dims.append(Dim((j + 1) * r, (j + 2) * r, -7 * k, False, text=step_mm(r)))
        nose = (2 * w, 3 * r)  # mũi bậc trên cùng: tay vịn cao đo thẳng đứng từ đây
        p.dims.append(Dim(nose[1], nose[1] + h, x1 + 7 * k, False))
        p.polys += [Poly(line, False, "anno") for line in ([(2 * w, 3 * r), (x1 + 9 * k, 3 * r)],
                                                           [(2 * w, 3 * r + h), (x1 + 9 * k, 3 * r + h)],
                                                           [(-8 * k, 2 * r), (w, 2 * r)],
                                                           [(-8 * k, 3 * r), (2 * w, 3 * r)])]
        for s in (w, 2 * w):
            p.polys.append(Poly([(s, s * r / w - drop - 1 * k), (s, -drop - 7 * k)], False, "anno"))
        # khe hở giữa hai song
        p.dims.append(Dim(w + 0.5 * step + b, w + 1.5 * step - b, 2 * r + 0.42 * h, True, mask=True))
        for u, foot, head in ((0.0, -drop, r + h), (x1, x1 * r / w - drop, r + x1 * r / w + h)):
            _break(p, (u, foot - 4 * k), (u, head + 4 * k), k)
        _notes(p, asm, lay, x1, k)

    p.annotate = annotate
    return p


NOTE_W = 32.0  # bề rộng cột ghi chú (mm giấy)


def _notes(p: Panel, asm: Assembly, lay: StairLayout, x1: float, k: float) -> None:
    """Các ghi chú có nét dẫn, xếp thành cột bên phải hình."""
    r, w, step = lay.rise, lay.tread, bar_step(lay)
    mats, st = load_materials(), asm.st
    hop, vuong, song, tru, ban = (round(v * 1000) for v in (RAIL_W, RAIL_T, STEEL_BAR, STEEL_POST, WAIST))
    stair, steel = mats[st.mat("cau_thang")].ten, mats[st.mat("lan_can_thep")].ten
    u_rail, u_bar = x1 - 0.5 * w, x1 - step / 2
    rows = [((u_rail, r + u_rail * r / w + RAIL_H - RAIL_T / 2), f"Tay vịn thép hộp {hop} x {vuong}",
             f"cao {round(RAIL_H * 1000)} tính từ mũi bậc"),
            ((u_bar, 3 * r + 0.7 * RAIL_H), f"Song thép vuông {song}",
             f"tim cách nhau {step_mm(step)}; trụ hai đầu vế {tru} x {tru}; {steel[:1].lower()}{steel[1:]}"),
            ((2.5 * w, 2.7 * r), f"Bản thang dày {ban}",
             f"bê tông cốt thép; mặt hoàn thiện: {stair[:1].lower()}{stair[1:]}")]
    x = x1 + 11.5 * k
    for (u, v), name, more in rows:
        p.polys.append(Poly([(u, v), (x, v)], False, "anno"))
        at = v + 1.6 * k
        for size, text in ((1.8, name), (1.6, more)):
            for line in wrap_text(text, size, False, NOTE_W):
                p.texts.append(Text((x + 1 * k, at), line, size, "left"))
                at -= 3.0 * k
