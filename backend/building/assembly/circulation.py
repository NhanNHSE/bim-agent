"""Lối đi lên xuống: bậc tam cấp, dốc xe, cầu thang, thang máy."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from backend.building.assembly.records import WallRef
from backend.building.assembly.spans import EPS
from backend.building.geometry.mesh import P2, Frame
from backend.building.geometry.plan import rects_overlap
from backend.building.library import door_shapes, stair_shapes
from backend.building.model import Element, Extrusion, MeshItem, Opening
from backend.design.queries import ramp_geometry, ramp_low_edge, rect
from backend.design.schema import Phong

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

PRIMARY_RISER, PRIMARY_SLOPE = 0.15, 23.0  # cầu thang trường tiểu học: bậc ≤ 150 mm, dốc 22–24° (TCVN 8793 mục 5.1.9)
CAR_OPENING_H = 2.4  # cửa xe vào hầm ở chân dốc


def add_entrance_steps(asm: Assembly) -> None:
    for s in asm.bt.bac:
        r = rect(s.hcn)
        parts = stair_shapes.entrance_steps(*r, s.huong_xuong, asm.bt.khu_dat.cot_san_m)
        asm.add(Element(
            id=s.id, ifc_class="IfcStair", predefined="STRAIGHT_RUN_STAIR", name="Bậc tam cấp",
            storey=asm.bt.tang_1, material=asm.m("bac"),
            items=[MeshItem(mesh, asm.m(role)) for mesh, role in parts],
        ))


def add_ramps(asm: Assembly) -> None:
    """Dốc xe xuống hầm: bản dốc và hai tường chắn; khoét cửa xe ở tường hầm chỗ chân dốc."""
    ups = {"truoc": (0.0, 1.0), "sau": (0.0, -1.0), "trai": (1.0, 0.0), "phai": (-1.0, 0.0)}
    for d in asm.bt.doc_xe:
        run, drop, slope = ramp_geometry(asm.bt, d)
        a, b = ramp_low_edge(d)
        width = math.dist(a, b)
        z_low, z_high = asm.bt.elevation(d.tang), asm.bt.khu_dat.cot_san_m
        parts = stair_shapes.ramp((a, b), ups[d.huong_xuong], run, z_high, z_low)
        asm.add(Element(
            id=d.id, ifc_class="IfcRamp", predefined="STRAIGHT_RUN_RAMP", name="Dốc xe xuống hầm", storey=d.tang,
            material=asm.m("doc_xe"), items=[MeshItem(mesh, asm.m(role)) for mesh, role in parts],
            props={"doc_phan_tram": round(slope * 100, 2), "dai_m": round(run, 3), "rong_m": round(width, 3),
                   "dien_tich_m2": round(width * math.hypot(run, drop), 3)},
        ))
        ref = wall_on(asm, d.tang, a, b)
        if ref is None:
            continue
        w = width - 2 * stair_shapes.RAMP_WALL
        h = min(CAR_OPENING_H, asm.storey(d.tang).cao_m - asm.st.t_slab - 0.3)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        ref.element.openings.append(Opening(f"{d.id}-LO", (round(mid[0], 6), round(mid[1], 6), z_low), ref.u, [
            Extrusion(door_shapes.opening_outline(w, h, 0.0), ref.t + 0.1, "",
                      Frame((0.0, ref.t + 0.05, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))]))


def wall_on(asm: Assembly, s: str, a: P2, b: P2, kind: str = "ngoai") -> WallRef | None:
    """Tường (bao hoặc ngăn) của tầng s chứa trọn đoạn ab."""
    horizontal = abs(a[1] - b[1]) < EPS
    line = a[1] if horizontal else a[0]
    lo, hi = sorted((a[0], b[0]) if horizontal else (a[1], b[1]))
    for ref in asm.walls.get(s, []):
        is_h = abs(ref.a[1] - ref.b[1]) < EPS
        if ref.kind != kind or is_h != horizontal or abs((ref.a[1] if is_h else ref.a[0]) - line) > EPS:
            continue
        wa, wb = sorted((ref.a[0], ref.b[0]) if is_h else (ref.a[1], ref.b[1]))
        if wa - EPS <= lo and hi <= wb + EPS:
            return ref
    return None


def shaft_stacks(asm: Assembly, loai: str) -> list[list[Phong]]:
    """Các chồng phòng cùng loại (thang bộ, thang máy) nối nhau qua các tầng liền kề, từ dưới lên."""
    tang = [t.id for t in asm.bt.tang]
    rooms = [p for p in asm.bt.phong if p.loai == loai]
    nxt: dict[str, Phong] = {}
    has_prev: set[str] = set()
    for i in range(len(tang) - 1):
        for p in rooms:
            if p.tang != tang[i]:
                continue
            q = next((q for q in rooms if q.tang == tang[i + 1] and q.id not in has_prev
                      and rects_overlap(rect(p.hcn), rect(q.hcn))), None)
            if q is not None:
                nxt[p.id] = q
                has_prev.add(q.id)
    stacks = []
    for p in sorted(rooms, key=lambda r: tang.index(r.tang)):
        if p.id in has_prev:
            continue
        chain = [p]
        while chain[-1].id in nxt:
            chain.append(nxt[chain[-1].id])
        stacks.append(chain)
    return stacks


def add_lifts(asm: Assembly) -> None:
    """Mỗi chồng phòng thang máy một thang máy (IfcTransportElement), cabin đặt ở tầng thấp nhất."""
    for stack in shaft_stacks(asm, "thang_may"):
        p = stack[0]
        x0, y0, x1, y1 = asm.clear_rect(p)
        z0 = asm.bt.elevation(p.tang)
        asm.add(Element(
            id=f"TM-{p.id}", ifc_class="IfcTransportElement", predefined="ELEVATOR", name="Thang máy",
            storey=p.tang, material=asm.m("thang_may"),
            items=[MeshItem(mesh, asm.m(role)) for mesh, role in door_shapes.lift_cabin(x0, y0, x1, y1, z0)],
            props={"so_tang": len(stack), "hanh_trinh_m": round(asm.bt.elevation(stack[-1].tang) - z0, 3)},
        ))


def add_stairs(asm: Assembly) -> None:
    tang = asm.bt.tang
    primary = asm.bt.loai_cong_trinh == "truong_hoc" and asm.bt.cap_hoc == "tieu_hoc"
    kw = {"riser_max": PRIMARY_RISER, "slope_deg": PRIMARY_SLOPE} if primary else {}
    for i in range(len(tang) - 1):
        for p in asm.bt.phong:
            if p.tang != tang[i].id or p.loai != "thang":
                continue
            if not any(q.tang == tang[i + 1].id and q.loai == "thang" and rects_overlap(rect(p.hcn), rect(q.hcn))
                       for q in asm.bt.phong):
                continue
            x0, y0, x1, y1 = asm.clear_rect(p)
            parts, info = stair_shapes.u_stair(x0, y0, x1, y1, tang[i].cao_m, **kw)
            asm.add(Element(
                id=f"CT-{p.id}", ifc_class="IfcStair", predefined="HALF_TURN_STAIR", name="Cầu thang chữ U",
                storey=p.tang, material=asm.m("cau_thang"), origin=(0.0, 0.0, asm.bt.elevation(p.tang)),
                items=[MeshItem(mesh, asm.m(role)) for mesh, role in parts], props=info,
            ))
