"""Mặt bằng: tên và diện tích phòng, cửa mở, chuỗi kích thước, ranh đất, ký hiệu mặt cắt."""

from __future__ import annotations

import math

from bim_agent.build.assemble import Assembly
from bim_agent.design.check import rect
from bim_agent.drawings.elements import Panel, Poly, RoomLabel, Text, base_polys, chain, fmt_level, text_width
from bim_agent.drawings.extract import V2, View


def plan_panel(view: View, asm: Assembly, cuts: dict[str, tuple[float, View]]) -> Panel:
    bt, s = asm.bt, view.storey
    i = bt.storey_index(s)
    t = bt.tang[i]
    p = Panel(view.key, f"MẶT BẰNG {t.ten.upper()}  (CỐT {fmt_level(bt.elevation(s))})", view)
    p.polys = base_polys(view, None, plan=True) + door_swings(asm, s)
    u0, v0, u1, v1 = view.bounds()
    stairs = [_bbox(e) for e in asm.model.elements if e.ifc_class == "IfcStair" and e.storey == s]
    cols = [_bbox(e) for e in asm.model.elements if e.ifc_class == "IfcColumn" and e.storey == s]
    for room in bt.phong:
        if room.tang != s:
            continue
        clear = asm.clear_rect(room)
        free = _free_part(clear, stairs)
        x0, y0, x1, y1 = free or clear
        pos = _clear_of(((x0 + x1) / 2, (y0 + y1) / 2), cols, (x0, y0, x1, y1))
        p.labels.append(RoomLabel(pos, room.ten,
                                  _area_text((clear[2] - clear[0]) * (clear[3] - clear[1])), x1 - x0, y1 - y0,
                                  mask=free is None))
    for bc in bt.ban_cong:
        if bc.tang == s:
            x0, y0, x1, y1 = rect(bc.hcn)
            p.labels.append(RoomLabel(((x0 + x1) / 2, (y0 + y1) / 2), bc.ten, _area_text((x1 - x0) * (y1 - y0)),
                                      x1 - x0, y1 - y0))
    # kích thước: chuỗi theo mép các khối và kích thước tổng, phía trước và bên trái
    rects = [rect(k.hcn) for k in bt.khoi if bt.storey_index(k.tu_tang) <= i <= bt.storey_index(k.den_tang)]
    xs = sorted({round(v, 4) for r in rects for v in (r[0], r[2])})
    ys = sorted({round(v, 4) for r in rects for v in (r[1], r[3])})
    p.dims += chain(xs, v0 - 1.0, v0 - 1.8, True) + chain(ys, u0 - 1.0, u0 - 1.8, False)
    if i == 0:
        w, d = bt.khu_dat.rong_m, bt.khu_dat.dai_m
        p.polys.append(Poly([(0, 0), (w, 0), (w, d), (0, d)], True, "site"))
        # nhãn ranh đất nằm dưới cả ký hiệu mặt cắt phía trước nhà (đặt ở v0 - 2.7)
        p.texts.append(Text((w / 2, min(-0.45, v0 - 3.5)), "RANH ĐẤT PHÍA ĐƯỜNG", 2.0))
        for label, (pos, sec) in cuts.items():
            p.polys += section_marker(sec, pos, (u0, v0, u1, v1))
            p.texts += section_labels(sec, pos, (u0, v0, u1, v1), label)
    return p


LABEL_CLEAR = 0.9  # tâm tên phòng cách mép cột ít nhất (m): đủ cho hai dòng chữ ở tỉ lệ 1:100


def _clear_of(p: V2, cols: list[tuple[float, float, float, float]], box: tuple[float, float, float, float]) -> V2:
    """Tâm phòng rơi vào cột giữa sàn (lưới cột): dời tên phòng lên hay xuống, về phía còn nhiều chỗ hơn."""
    for c in cols:
        if c[0] - LABEL_CLEAR < p[0] < c[2] + LABEL_CLEAR and c[1] - LABEL_CLEAR < p[1] < c[3] + LABEL_CLEAR:
            below, above = c[1] - LABEL_CLEAR, c[3] + LABEL_CLEAR
            return (p[0], below if below - box[1] >= box[3] - above else above)
    return p


def _area_text(a: float) -> str:
    return f"{a:.1f}".replace(".", ",") + " m²"


def _bbox(e) -> tuple[float, float, float, float]:
    from bim_agent.rules.base import element_points

    pts = list(element_points(e))
    return min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts)


def _free_part(r: tuple[float, float, float, float], obstacles: list[tuple[float, float, float, float]]):
    """Dải lớn nhất của ô r không bị vật cản (cầu thang) che, để đặt tên phòng; None nếu không còn chỗ."""
    x0, y0, x1, y1 = r
    best: tuple[float, float, float, float] | None = r
    for ox0, oy0, ox1, oy1 in obstacles:
        if ox1 <= x0 or ox0 >= x1 or oy1 <= y0 or oy0 >= y1:
            continue
        strips = [(x0, y0, min(x1, ox0), y1), (max(x0, ox1), y0, x1, y1),
                  (x0, y0, x1, min(y1, oy0)), (x0, max(y0, oy1), x1, y1)]
        strips = [q for q in strips if q[2] - q[0] >= 0.6 and q[3] - q[1] >= 0.6]
        best = max(strips, key=lambda q: (q[2] - q[0]) * (q[3] - q[1])) if strips else None
    return best


def door_swings(asm: Assembly, storey: str) -> list[Poly]:
    """Cánh cửa mở 90° vào phòng ghi trong `cua.phong` và cung quét; cửa rộng hơn 1,3 m vẽ hai cánh."""
    out: list[Poly] = []
    for c in asm.bt.cua:
        room = asm.rooms.get(c.phong)
        if c.loai == "cua_di" and room is not None and room.tang == storey:
            out += _swing(c, room, asm.clear_rect(room))
    return out


def _swing(c, room, clear: tuple[float, float, float, float]) -> list[Poly]:
    x0, y0, x1, y1 = clear
    h = room.hcn
    horizontal = c.canh in ("truoc", "sau")
    edge = h.rong if horizontal else h.sau
    along = (h.x if horizontal else h.y) + (c.cach_m if c.cach_m is not None else edge / 2)
    face = {"truoc": y0, "sau": y1, "trai": x0, "phai": x1}[c.canh]
    inward = 1.0 if c.canh in ("truoc", "trai") else -1.0
    lo, hi = along - c.rong_m / 2, along + c.rong_m / 2

    def pt(a: float, d: float) -> V2:
        return (a, face + inward * d) if horizontal else (face + inward * d, a)

    if c.rong_m > 1.3:
        leaves = [(lo, 1.0, c.rong_m / 2), (hi, -1.0, c.rong_m / 2)]
    else:
        e0, e1 = (x0, x1) if horizontal else (y0, y1)
        leaves = [(lo, 1.0, c.rong_m)] if lo - e0 <= e1 - hi else [(hi, -1.0, c.rong_m)]
    out = []
    for a, sgn, r in leaves:
        out.append(Poly([pt(a, 0.0), pt(a, r)], False, "door_leaf"))
        steps = (math.pi / 2 * i / 16 for i in range(17))
        out.append(Poly([pt(a + sgn * r * math.cos(t), r * math.sin(t)) for t in steps], False, "door_arc"))
    return out


LABEL_SIZES = (2.2, 2.0, 1.8, 1.6, 1.4)


def _split_two(name: str, size: float) -> list[str]:
    words = name.split()
    if len(words) < 2:
        return [name]
    cuts = [(" ".join(words[:i]), " ".join(words[i:])) for i in range(1, len(words))]
    return list(min(cuts, key=lambda c: max(text_width(c[0], size, True), text_width(c[1], size, True))))


def label_texts(lb: RoomLabel, denom: int) -> list[Text]:
    """Tên phòng (đậm) trên, diện tích dưới, căn giữa phần trống của phòng.

    Chọn cỡ chữ lớn nhất vừa ô (một hoặc hai dòng tên, kèm diện tích); ô quá nhỏ thì bỏ dòng diện tích.
    """
    k = 1000 / denom
    avail_w, avail_h = lb.max_w * k - 2.0, lb.max_h * k - 1.0

    def fits(lines: list[str], size: float, area: bool) -> bool:
        h = len(lines) * size * 1.5 + (min(1.8, size) * 1.5 if area else 0.0)
        w = max([text_width(t, size, True) for t in lines] + ([text_width(lb.area, min(1.8, size))] if area else []))
        return w <= avail_w and h <= avail_h

    choice = None
    for area in (True, False):  # chữ có diện tích không nhỏ hơn 1,8 mm; chật quá thì bỏ dòng diện tích trước
        for size in (s for s in LABEL_SIZES if s >= 1.8 or not area):
            for lines in ([lb.name], _split_two(lb.name, size)):
                if fits(lines, size, area):
                    choice = (lines, size, area)
                    break
            if choice:
                break
        if choice:
            break
    lines, size, area = choice or (_split_two(lb.name, LABEL_SIZES[-1]), LABEL_SIZES[-1], False)
    step = size * 1.5 / k  # m giữa hai dòng
    rows = [(t, size, True) for t in lines] + ([(lb.area, min(1.8, size), False)] if area else [])
    top = lb.pos[1] + (len(rows) - 1) * step / 2
    return [Text((lb.pos[0], top - i * step), t, sz, bold=b, mask=lb.mask) for i, (t, sz, b) in enumerate(rows)]


def _marker_ends(sec: View, pos: float, box: tuple[float, float, float, float]) -> list[tuple[V2, V2, V2]]:
    """(đầu mút, hướng vào nhà, hướng nhìn) ở hai đầu đường cắt; đặt ra ngoài các đường kích thước."""
    u0, v0, u1, v1 = box
    if abs(sec.u_axis[0]) > 0.5:  # mặt phẳng y = pos, nhìn về +y
        return [((u0 - 2.7, pos), (1.0, 0.0), (0.0, 1.0)), ((u1 + 1.2, pos), (-1.0, 0.0), (0.0, 1.0))]
    return [((pos, v0 - 2.7), (0.0, 1.0), (1.0, 0.0)), ((pos, v1 + 1.2), (0.0, -1.0), (1.0, 0.0))]


def section_marker(sec: View, pos: float, box: tuple[float, float, float, float]) -> list[Poly]:
    out = []
    for e, inward, look in _marker_ends(sec, pos, box):
        out.append(Poly([e, (e[0] + inward[0] * 0.9, e[1] + inward[1] * 0.9)], False, "marker"))
        a = (e[0] + look[0] * 0.75, e[1] + look[1] * 0.75)
        side = (look[1] * 0.16, -look[0] * 0.16)
        base = (e[0] + look[0] * 0.35, e[1] + look[1] * 0.35)
        out.append(Poly([e, base], False, "marker"))
        out.append(Poly([a, (base[0] + side[0], base[1] + side[1]), (base[0] - side[0], base[1] - side[1])],
                        True, "arrow"))
    return out


def section_labels(sec: View, pos: float, box: tuple[float, float, float, float], label: str) -> list[Text]:
    out = []
    for e, _inward, look in _marker_ends(sec, pos, box):
        out.append(Text((e[0] + look[0] * 1.15, e[1] + look[1] * 1.15), label, 3.0, bold=True))
    return out
