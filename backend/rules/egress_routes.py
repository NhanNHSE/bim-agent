"""Luật thoát nạn (QCVN 06:2022): hành lang, cầu thang trên đường thoát, khoảng cách thoát nạn (Bảng G)."""

from __future__ import annotations

import math
from collections.abc import Iterator

from backend.design.queries import rect
from backend.design.schema import Phong
from backend.number_format import trimmed
from backend.rules.base import Context, Hit, error, warning
from backend.rules.egress_base import (
    EPS,
    GROUPED_TYPES,
    SERVICE,
    egress_rule,
    escape_graph,
    escape_graphs,
    group_openings,
    people_in,
    room_groups,
    rooms_label,
    storeys_checked,
)
from backend.rules.egress_exits import flight_reason, required_flight
from backend.rules.fire_safety import CIRCULATION, EscapeGraph, fire_group, occupants, storey_occupants

# ───────────────────────── 3.3.5, 3.3.6: hành lang ─────────────────────────


@egress_rule("hanh_lang_thoat_nan", "Bề rộng và chiều dài hành lang thoát nạn", "qcvn06_3.3.6")
def corridors(ctx: Context):
    bt = ctx.bt
    f1 = (fire_group(bt) or "").startswith("F1")
    graphs = escape_graphs(ctx)
    for s in storeys_checked(ctx):
        g = escape_graph(ctx, s, graphs)
        halls = {p.id: p for p in g.rooms.values() if p.loai == "hanh_lang"}
        if not halls:
            continue
        parent = {i: i for i in halls}

        def root(i: str, parent=parent) -> str:
            while parent[i] != i:
                i = parent[i]
            return i

        for p in halls.values():
            for o in p.mo_thong:
                if o in halls:
                    parent[root(o)] = root(p.id)
        served: dict[str, float] = {}
        for rooms in room_groups(ctx, s):
            ids = {p.id for p in rooms}
            touched = {root(r) for o in group_openings(g, ids) for nid in o.nodes for r in g.nodes[nid].rooms
                       if r in halls}
            for t in touched:
                served[t] = served.get(t, 0.0) + people_in(ctx, rooms)
        for p in halls.values():
            people = served.get(root(p.id), 0.0)
            w = 1.2 if (people > 15 if f1 else people > 50) else 1.0
            x0, y0, x1, y1 = ctx.clear_rect(p)
            width = min(x1 - x0, y1 - y0)
            if width < w - EPS:
                who = "nhà nhóm F1, hơn 15 người" if w == 1.2 and f1 else ("hơn 50 người" if w == 1.2 else
                                                                         "không quá 50 người")
                yield error(f"{p.ten} ({p.id}) rộng {trimmed(width)} m lọt lòng, nhỏ hơn {trimmed(w)} m của hành lang "
                            f"thoát nạn cho khoảng {round(people)} người ({who}, mục 3.3.6)", p.id)
            length = max(p.hcn.rong, p.hcn.sau)
            if p.ho is None and length > 60 + EPS:
                yield warning(f"{p.ten} ({p.id}) dài {trimmed(length)} m, quá 60 m: phải chia bằng vách ngăn cháy loại "
                              "2 hoặc màn ngăn khói thành các đoạn không quá 60 m (mục 3.3.5); bản thiết kế chưa thể "
                              "hiện vách này", p.id)


# ───────────────────────── 3.4.1–3.4.3: vế thang ─────────────────────────


@egress_rule("ve_thang_thoat_nan", "Vế thang, bậc thang và chiếu thang thoát nạn", "qcvn06_3.4.1")
def flights(ctx: Context):
    req = required_flight(ctx)
    for e in ctx.model.by_class("IfcStair"):
        if "rong_ve_m" not in e.props:
            continue
        w, r, t = float(e.props["rong_ve_m"]), float(e.props["cao_bac_m"]), float(e.props["rong_bac_m"])
        room = e.id.removeprefix("CT-")
        widest = max((c for c in ctx.bt.cua if c.phong == room and c.loai == "cua_di"), key=lambda c: c.rong_m,
                     default=None)
        if w < req - EPS:
            yield error(f"{e.name} {e.id}: vế thang rộng {trimmed(w)} m, nhỏ hơn {trimmed(req)} m "
                        f"({flight_reason(req)}, mục 3.4.1); cần phòng thang rộng hơn", e.id)
        elif widest is not None and w < widest.rong_m - EPS:
            yield error(f"{e.name} {e.id}: vế thang rộng {trimmed(w)} m, hẹp hơn cửa {widest.id} rộng "
                        f"{trimmed(widest.rong_m)} m mở vào nó (mục 3.4.1)", e.id)
        if t < 0.25 - EPS:
            yield error(f"{e.name} {e.id}: mặt bậc rộng {trimmed(t * 1000, 0)} mm, nhỏ hơn 250 mm (mục 3.4.2)", e.id)
        if not 0.05 - EPS <= r <= 0.22 + EPS:
            yield error(f"{e.name} {e.id}: bậc cao {trimmed(r * 1000, 0)} mm, ngoài khoảng 50–220 mm (mục 3.4.2)", e.id)
        landing = float(e.props.get("sau_chieu_nghi_m", w))
        if landing < w - EPS:
            yield error(f"{e.name} {e.id}: chiếu thang sâu {trimmed(landing)} m, hẹp hơn vế thang {trimmed(w)} m (mục "
                        "3.4.3)",
                        e.id)


# ───────────────────────── Phụ lục G: khoảng cách thoát nạn ─────────────────────────

G2A = [(2, 60, 30), (3, 50, 25), (4, 40, 20), (5, 35, 15), (math.inf, 20, 10)]  # bậc I–III
G3_C = [(15, (100, 60, 40)), (30, (145, 85, 60)), (40, (160, 95, 65)), (50, (180, 105, 75)), (60, (200, 110, 85)),
        (80, (240, 140, 100))]  # hạng C1–C3, bậc I–IV, S0; khối tích nghìn m³
G4_C = {True: [(2, 120), (3, 95), (4, 80), (5, 65)], False: [(2, 30), (3, 25), (4, 20), (5, 15)]}


def g2a_limit(density: float) -> tuple[int, int]:
    """Bảng G.2a, bậc chịu lửa I–III: (cửa ở giữa hai lối ra, cửa ở hành lang cụt), m."""
    return next((a, b) for top, a, b in G2A if density <= top + EPS)


def g3_limit(volume_m3: float, height: float, density: float) -> float:
    """Bảng G.3 hạng C, S0: từ chỗ làm việc xa nhất tới lối ra gần nhất, m. Nội suy theo khối tích (G.1.3.2); phòng
    cao hơn 6 m tăng 20 / 30 / 40 % (G.1.3.3), không quá 240 m."""
    col = 0 if density <= 1 + EPS else (1 if density <= 3 + EPS else 2)
    v = volume_m3 / 1000
    pts = [(k, row[col]) for k, row in G3_C]
    if v <= pts[0][0]:
        base = float(pts[0][1])
    elif v >= pts[-1][0]:
        base = float(pts[-1][1])
    else:
        (v0, d0), (v1, d1) = next((a, b) for a, b in zip(pts, pts[1:], strict=False) if a[0] <= v <= b[0])
        base = d0 + (d1 - d0) * (v - v0) / (v1 - v0)
    if height > 6 + EPS:
        base *= 1.2 if height <= 12 + EPS else (1.3 if height <= 18 + EPS else 1.4)
    return min(base, 240.0)


def g4_limit(between: bool, density: float) -> int:
    """Bảng G.4 hạng C, S0: từ cửa gian phòng sản xuất (≤ 1 000 m²) tới lối ra gần nhất, m."""
    return next(d for top, d in G4_C[between] if density <= top + EPS) if density <= 5 + EPS else G4_C[between][-1][1]


def room_height(ctx: Context, p: Phong) -> float:
    """Chiều cao lòng phòng: phòng trong khối thông tầng cao suốt tới đỉnh khối."""
    cx, cy = p.hcn.x + p.hcn.rong / 2, p.hcn.y + p.hcn.sau / 2
    for k in ctx.bt.khoi:
        x0, y0, x1, y1 = rect(k.hcn)
        if k.thong_tang and k.tu_tang == p.tang and x0 < cx < x1 and y0 < cy < y1:
            return ctx.bt.top(k.den_tang) - ctx.bt.elevation(p.tang) - ctx.style.t_slab
    return ctx.clear_height(p.tang)


MEASURED_SKIP = SERVICE | CIRCULATION | {"thang_may"}


@egress_rule("khoang_cach_thoat_nan", "Khoảng cách tới lối ra thoát nạn gần nhất", "qcvn06_g", loai=GROUPED_TYPES)
def escape_distance(ctx: Context):
    bt = ctx.bt
    group = fire_group(bt)
    graphs = escape_graphs(ctx)
    for s in storeys_checked(ctx):
        g = escape_graph(ctx, s, graphs)
        people = storey_occupants(ctx, s)[0]
        route_area = sum(ctx.clear_area(p) for p in g.rooms.values() if p.loai in ("hanh_lang", "sanh"))
        density = people / route_area if route_area > 0 else 0.0
        wide: EscapeGraph | None = None
        for rooms in room_groups(ctx, s):
            if all(p.loai in MEASURED_SKIP for p in rooms):
                continue
            if group == "F1.3" and not any(p.loai == "can_ho" for p in rooms):
                continue
            ids = {p.id for p in rooms}
            if group == "F5.1" and any(p.loai == "xuong" for p in rooms) and \
                    sum(ctx.clear_area(p) for p in rooms) > 1000:
                yield from _workshop(ctx, s, rooms)
                continue
            ops = group_openings(g, ids)
            routes = [(o, g.from_door(o.nodes[0])) for o in ops]
            if not any(r for _, r in routes):  # chỉ ra được qua gian phòng liền kề (3.2.1c)
                if wide is None:
                    wide = EscapeGraph(ctx, s, through=[p.id for p in g.rooms.values() if p.loai not in SERVICE])
                routes = [(o, wide.from_door(o.nodes[0])) for o in ops]
            routes = [(o, r) for o, r in routes if r is not None]
            if not routes:
                continue
            checks = []
            for o, r in routes:
                lim, table = _limit(group, bt.cap_hoc, r.between, density)
                checks.append((r.dist - lim, o, r, lim, table))
            excess, o, r, lim, table = min(checks, key=lambda c: c[0])
            if excess > EPS:
                where = "nằm giữa hai lối ra" if r.between else "ở hành lang cụt"
                yield error(f"từ cửa {o.id} của {rooms_label(rooms)} tới lối ra thoát nạn gần nhất ({r.exit}) "
                            f"dài {trimmed(r.dist, 1)} m, quá {lim} m cho cửa {where} ({table})", o.id)


def _limit(group: str | None, school: str | None, between: bool, density: float) -> tuple[float, str]:
    if group == "F1.3":
        return (40 if between else 25), "Bảng G.1, bậc chịu lửa I–II, S0"
    if group == "F4.1":
        return (50 if between else 25), "Bảng G.2a cột (3) cho trường phổ thông, bậc chịu lửa I–III"
    if group == "F5.1":
        return g4_limit(between, density), f"Bảng G.4, hạng C, S0, mật độ {trimmed(density, 1)} người/m²"
    a, b = g2a_limit(density)
    why = f"Bảng G.2a, bậc chịu lửa I–III, mật độ trên đường thoát nạn {trimmed(density, 1)} người/m²"
    return (a if between else b), why


def _workshop(ctx: Context, s: str, rooms: list[Phong]) -> Iterator[Hit]:
    ids = [p.id for p in rooms]
    g = EscapeGraph(ctx, s, through=ids)
    dist, pt, rid = g.farthest(ids, step=1.0)
    if pt is None:
        return
    area = sum(ctx.clear_area(p) for p in rooms)
    volume = sum(ctx.clear_area(p) * room_height(ctx, p) for p in rooms)
    height = max(room_height(ctx, p) for p in rooms)
    workers = sum(occupants(ctx, p) or 0.0 for p in rooms) if ctx.bt.so_cong_nhan is not None else None
    density = workers / area if workers else 0.0
    lim = g3_limit(volume, height, density)
    if dist > lim + EPS:
        yield error(f"{rooms_label(rooms)}: chỗ xa nhất ({trimmed(pt[0], 1)}; {trimmed(pt[1], 1)}) cách lối ra thoát "
                    f"nạn gần nhất {trimmed(dist, 1)} m, quá {trimmed(lim, 0)} m (Bảng G.3, hạng C, khối tích "
                    f"{trimmed(volume / 1000, 1)} nghìn m³, cao {trimmed(height, 1)} m)", *ids)
