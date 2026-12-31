"""Mặt bằng: tên và diện tích phòng, cửa mở và tên cửa, trục định vị, kích thước, ranh đất, ký hiệu mặt cắt."""

from __future__ import annotations

import math
from dataclasses import dataclass

from backend.building.assembly.assembler import Assembly
from backend.design.queries import rect
from backend.outputs.drawings.axes import AxisGrid, axis_grid, draw_axes
from backend.outputs.drawings.elements import Panel, Poly, RoomLabel, Text, base_polys, chain, fmt_level, text_width
from backend.outputs.drawings.extract import V2, View


def plan_panel(view: View, asm: Assembly, cuts: dict[str, tuple[float, View]], truc: AxisGrid | None = None,
               ten_cua: dict[str, str] | None = None) -> Panel:
    truc = truc or axis_grid(asm)
    bt, s = asm.bt, view.storey
    i = bt.storey_index(s)
    t = bt.tang[i]
    p = Panel(view.key, f"MẶT BẰNG {t.ten.upper()}  (CỐT {fmt_level(bt.elevation(s))})", view)
    canh_mo = door_swings(asm, s)
    p.polys = base_polys(view, None, plan=True) + canh_mo + high_windows(asm, s)
    u0, v0, u1, v1 = view.bounds()
    stairs = [_bbox(e) for e in asm.model.elements if e.ifc_class == "IfcStair" and e.storey == s]
    cols = [_bbox(e) for e in asm.model.elements if e.ifc_class == "IfcColumn" and e.storey == s]
    for room in bt.phong:
        if room.tang != s:
            continue
        clear = asm.clear_rect(room)
        free = _free_part(clear, stairs)
        x0, y0, x1, y1 = free or clear
        pos = ((x0 + x1) / 2, (y0 + y1) / 2)
        p.labels.append(RoomLabel(pos, room.ten,
                                  _area_text((clear[2] - clear[0]) * (clear[3] - clear[1])), x1 - x0, y1 - y0,
                                  mask=True))
    for bc in bt.ban_cong:
        if bc.tang == s:
            x0, y0, x1, y1 = rect(bc.hcn)
            p.labels.append(RoomLabel(((x0 + x1) / 2, (y0 + y1) / 2), bc.ten, _area_text((x1 - x0) * (y1 - y0)),
                                      x1 - x0, y1 - y0, mask=True))
    rects = [rect(k.hcn) for k in bt.khoi if bt.storey_index(k.tu_tang) <= i <= bt.storey_index(k.den_tang)]
    xs = sorted({round(v, 4) for r in rects for v in (r[0], r[2])})
    ys = sorted({round(v, 4) for r in rects for v in (r[1], r[3])})
    tx, ty = truc.on_storey(s)
    tags = door_tags(asm, s, ten_cua or {})
    tang_1 = i == bt.ground_index
    w, d = bt.khu_dat.rong_m, bt.khu_dat.dai_m
    if tang_1:
        p.polys.append(Poly([(0, 0), (w, 0), (w, d), (0, d)], True, "site"))

    goc = [lb.pos for lb in p.labels]
    can = [(c, 1.0) for c in cols] + [(_points_box(q.pts), 0.4) for q in canh_mo if q.style == "door_arc"]

    def annotate(p: Panel, k: float) -> None:
        chu = [tag_text(t, k) for t in tags]
        khung = [_text_box([t], k) for t in chu]
        o_ten = place_room_names(p.labels, goc, can + [(b, 2.0) for b in khung], k)
        for i_tag, (t, b) in enumerate(zip(tags, khung, strict=True)):
            if any(_overlap_area(b, o) > 0.05 * k * k for o in o_ten):  # vd ban công hẹp: tên cửa dời vào phía cánh mở
                chu[i_tag] = tag_text(t, k, trong=True)
        p.texts += chu
        duoi, vong_x = _axis_side(p, tx, xs, v0, v1 + 4 * k, k, True)
        _, vong_y = _axis_side(p, ty, ys, u0, u1 + 4 * k, k, False)
        if tang_1:
            for label, (pos, sec) in cuts.items():
                ngang = abs(sec.u_axis[0]) > 0.5
                xa = _marker_offset(pos, vong_y if ngang else vong_x, u0 if ngang else v0, k)
                p.polys += section_marker(sec, pos, (u0, v0, u1, v1), xa, k)
                p.texts += section_labels(sec, pos, (u0, v0, u1, v1), xa, k, label)
                if not ngang:
                    duoi = min(duoi, xa)
            p.texts.append(Text((w / 2, min(0.0, duoi) - 4.5 * k), "RANH ĐẤT PHÍA ĐƯỜNG", 2.0))

    p.annotate = annotate
    return p


def _axis_side(p: Panel, truc, mep: list[float], at: float, xa: float, k: float, horizontal: bool):
    """Trục và kích thước một phía: khoảng cách trục, rồi kích thước tổng tới mặt ngoài tường. Tầng không có hàng cột
    nào thì ghi theo mép các khối như trước."""
    if len(truc) < 2:
        p.dims += chain(mep, at - 10 * k, at - 17 * k, horizontal, k)
        return at - 17 * k, []
    return draw_axes(p, [(t.ten, t.pos) for t in truc], at, xa, k, horizontal, tong=(mep[0], mep[-1]))


def _marker_offset(pos: float, vong: list[tuple[float, float]], at: float, k: float) -> float:
    """Chỗ đặt ký hiệu mặt cắt: cùng hàng vòng tròn trục nếu không vướng vòng nào, vướng thì ra ngoài mọi vòng."""
    hang = sorted({round(c, 6) for _, c in vong}, reverse=True) or [at - 23.5 * k]
    for c in hang:
        if all(q < pos - 6 * k or q > pos + 18 * k for q, cq in vong if abs(cq - c) < 8 * k):
            return c
    return hang[-1] - 10 * k


@dataclass(frozen=True)
class DoorTag:
    pos: V2  # điểm trên mặt tường
    ra: V2  # hướng đặt chữ (phía không có cánh mở)
    text: str
    canh_mo: float = 0.0  # cánh cửa quét vào phòng bao xa (m), kể cả bề dày tường


def door_tags(asm: Assembly, storey: str, ten_cua: dict[str, str]) -> list[DoorTag]:
    """Tên loại cửa đặt cạnh cửa, phía ngoài phòng ghi trong `cua.phong` (cánh mở vào trong phòng đó)."""
    out = []
    for c in asm.bt.cua:
        room = asm.rooms.get(c.phong)
        if room is None or room.tang != storey or c.id not in ten_cua:
            continue
        h = room.hcn
        horizontal = c.canh in ("truoc", "sau")
        along = (h.x if horizontal else h.y) + (c.cach_m if c.cach_m is not None
                                                else (h.rong if horizontal else h.sau) / 2)
        line = {"truoc": h.y, "sau": h.y2, "trai": h.x, "phai": h.x2}[c.canh]
        sgn = -1.0 if c.canh in ("truoc", "trai") else 1.0
        # nửa bề dày tường ngăn, hoặc phào chỉ nhô ra ngoài tường bao
        out.append(DoorTag((along, line + sgn * 0.12) if horizontal else (line + sgn * 0.12, along),
                           (0.0, sgn) if horizontal else (sgn, 0.0), ten_cua[c.id], 0.35 + _leaf_radius(c)))
    return out


TAG_SIZE = 1.6


def _leaf_radius(c) -> float:
    if c.loai != "cua_di" or c.mau in NO_SWING:
        return 0.0
    return c.rong_m / 2 if c.rong_m > DOUBLE_LEAF_W else c.rong_m


def tag_text(t: DoorTag, k: float, trong: bool = False) -> Text:
    """Chữ tên cửa phía ngoài phòng; `trong`: phía trong phòng, bên kia cung quét của cánh cửa."""
    d = -t.canh_mo - (1.0 + (text_width(t.text, TAG_SIZE, True) / 2 if t.ra[0] else TAG_SIZE * 0.7)) * k
    if not trong:
        d = -d - t.canh_mo
    return Text((t.pos[0] + t.ra[0] * d, t.pos[1] + t.ra[1] * d), t.text, TAG_SIZE, bold=True, mask=True)


def _overlap_area(a, b) -> float:
    """Diện tích phần đè nhau của hai hình chữ nhật (x0, y0, x1, y1)."""
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def _text_box(ts: list[Text], k: float) -> tuple[float, float, float, float]:
    w = max(text_width(t.text, t.size, t.bold) for t in ts) * k / 2
    x = ts[0].pos[0]
    return x - w, min(t.pos[1] - t.size * 0.8 * k for t in ts), x + w, max(t.pos[1] + t.size * 0.8 * k for t in ts)


Box = tuple[float, float, float, float]


def place_room_names(labels: list[RoomLabel], goc: list[V2], vat_can: list[tuple[Box, float]], k: float) -> list[Box]:
    """Dời tên phòng trong ô của nó, ít nhất có thể, để không đè tên cửa, cột, cánh cửa mở. Trả khung chữ từng tên.

    goc: tâm ô; vat_can: (hình chữ nhật, trọng số).
    """
    out = []
    for lb, (x, y) in zip(labels, goc, strict=True):
        lb.pos = (x, y)
        b = _text_box(label_texts(lb, round(k * 1000)), k)
        rx, ry = max(0.0, (lb.max_w - (b[2] - b[0])) / 2 - 1.5 * k), max(0.0, (lb.max_h - (b[3] - b[1])) / 2 - k)
        n = max(16, min(60, math.ceil(rx / (1.5 * k))))  # hành lang dài: vẫn dò từng 1,5 mm giấy
        ho = 0.8 * k  # chừa một khe nhỏ quanh chữ, không chỉ vừa đủ khỏi đè
        best = None
        for i in range(-n, n + 1):
            for j in range(-6, 7):
                dx, dy = rx * i / n, ry * j / 6
                q = (b[0] + dx, b[1] + dy, b[2] + dx, b[3] + dy)
                rong = (q[0] - ho, q[1], q[2] + ho, q[3])
                cost = sum(w * (_overlap_area(q, o) + 0.5 * _overlap_area(rong, o)) for o, w in vat_can) / (k * k)
                cost += 0.05 * math.hypot(dx, dy) / k
                if best is None or cost < best[0] - 1e-9:
                    best = (cost, (x + dx, y + dy), q)
        lb.pos = best[1]
        out.append(best[2])
    return out


def _area_text(a: float) -> str:
    return f"{a:.1f}".replace(".", ",") + " m²"


def _points_box(pts: list[V2]) -> tuple[float, float, float, float]:
    return min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts)


def _bbox(e) -> tuple[float, float, float, float]:
    from backend.rules.base import element_points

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


DOUBLE_LEAF_W = 1.3  # cửa rộng hơn mức này vẽ hai cánh
CUT_HEIGHT = 1.2  # mặt bằng cắt ở cao này trên sàn; cửa sổ có bệ cao hơn thì không bị cắt qua
NO_SWING = ("cuon", "thang_may")  # cửa cuốn, cửa lùa thang máy: không có cánh quét vào phòng


def high_windows(asm: Assembly, storey: str) -> list[Poly]:
    """Cửa sổ nằm trên mặt cắt (cửa thông gió, WC, đầu cầu thang): vẽ nét đứt trên tường để biết chỗ."""
    out = []
    for c in asm.bt.cua:
        room = asm.rooms.get(c.phong)
        if c.loai != "cua_so" or c.sill < CUT_HEIGHT or room is None or room.tang != storey:
            continue
        ref, (x, y) = asm.find_wall(room, c)
        if ref is None:
            continue
        ux, uy = ref.u
        lo, hi = (0.0, ref.t) if ref.kind == "ngoai" else (-ref.t / 2, ref.t / 2)
        h = c.rong_m / 2
        out.append(Poly([(x + ux * a - uy * d, y + uy * a + ux * d) for a, d in ((-h, lo), (h, lo), (h, hi), (-h, hi))],
                        True, "hidden"))
        m = (lo + hi) / 2
        out.append(Poly([(x + ux * a - uy * m, y + uy * a + ux * m) for a in (-h, h)], False, "hidden"))
    return out


def door_swings(asm: Assembly, storey: str) -> list[Poly]:
    """Cánh cửa mở 90° vào phòng ghi trong `cua.phong` và cung quét; cửa rộng hơn 1,3 m vẽ hai cánh."""
    out: list[Poly] = []
    for c in asm.bt.cua:
        room = asm.rooms.get(c.phong)
        if c.mau in NO_SWING:
            continue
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

    if c.rong_m > DOUBLE_LEAF_W:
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


def _marker_ends(sec: View, pos: float, box: tuple[float, float, float, float], xa: float,
                 k: float) -> list[tuple[V2, V2, V2]]:
    """(đầu mút, hướng vào nhà, hướng nhìn) ở hai đầu đường cắt; `xa`: toạ độ đầu mút phía có kích thước và trục."""
    _, _, u1, v1 = box
    if abs(sec.u_axis[0]) > 0.5:  # mặt phẳng y = pos, nhìn về +y
        return [((xa, pos), (1.0, 0.0), (0.0, 1.0)), ((u1 + 12 * k, pos), (-1.0, 0.0), (0.0, 1.0))]
    return [((pos, xa), (0.0, 1.0), (1.0, 0.0)), ((pos, v1 + 12 * k), (0.0, -1.0), (1.0, 0.0))]


def section_marker(sec: View, pos: float, box: tuple[float, float, float, float], xa: float, k: float) -> list[Poly]:
    out = []
    for e, inward, look in _marker_ends(sec, pos, box, xa, k):
        out.append(Poly([e, (e[0] + inward[0] * 5 * k, e[1] + inward[1] * 5 * k)], False, "marker"))
        a = (e[0] + look[0] * 7.5 * k, e[1] + look[1] * 7.5 * k)
        side = (look[1] * 1.6 * k, -look[0] * 1.6 * k)
        base = (e[0] + look[0] * 3.5 * k, e[1] + look[1] * 3.5 * k)
        out.append(Poly([e, base], False, "marker"))
        out.append(Poly([a, (base[0] + side[0], base[1] + side[1]), (base[0] - side[0], base[1] - side[1])],
                        True, "arrow"))
    return out


def section_labels(sec: View, pos: float, box: tuple[float, float, float, float], xa: float, k: float,
                   label: str) -> list[Text]:
    return [Text((e[0] + look[0] * 11.5 * k, e[1] + look[1] * 11.5 * k), label, 3.0, bold=True, mask=True)
            for e, _inward, look in _marker_ends(sec, pos, box, xa, k)]
