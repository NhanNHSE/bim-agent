"""Mái bằng: lớp chống thấm, tường chắn mái hoặc lan can kính, vườn trên mái."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from backend.building.assembly.railings import make_railing
from backend.building.assembly.records import OpenEdge
from backend.building.assembly.spans import EPS, chain_paths, complement, difference_loops, point_at, spans_beside_rooms
from backend.building.geometry.mesh import P2, box
from backend.building.geometry.plan import Rect, area, group_loops, offset_loop
from backend.building.library import railing_shapes
from backend.building.model import Element, Extrusion, MeshItem, unit
from backend.design.queries import rect
from backend.design.schema import Mai

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

ROOF_LAYER = 0.05  # lớp chống thấm, láng vữa trên sàn mái bằng
GARDEN_WALK = 1.2  # vườn trên mái: lối đi lát giữa tường chắn mái (hay khối đứng trên mái) và thảm cỏ
GRASS_T = 0.15  # lớp đất trồng và cỏ
PLANTER = (2.4, 0.6, 0.45)  # bồn cây: dài, rộng, cao
PLANTER_GAP = 2.4  # khoảng hở giữa hai bồn cây cạnh nhau
PLANTER_CLEAR = 0.6  # bồn cây cách góc thảm cỏ
HEDGE_H = 0.5  # cây bụi xén cao hơn miệng bồn


def add_flat_roof(asm: Assembly, r: Mai) -> None:
    """Mái bằng: lớp chống thấm trên sàn mái (trừ chỗ có khối cao hơn), tường chắn mái theo mép ngoài."""
    s = r.tren_tang
    i = asm.bt.storey_index(s)
    z = asm.bt.top(s, r.hcn.centre)
    above = asm.footprint(asm.bt.tang[i + 1].id) if i + 1 < len(asm.bt.tang) else []
    loops = difference_loops([rect(r.hcn)], above)
    if not loops:
        return
    layer = asm.m("mai_bang")
    asm.add(Element(
        id=r.id, ifc_class="IfcRoof", predefined="FLAT_ROOF", name="Mái bằng", storey=s, material=layer,
        origin=(0.0, 0.0, z),
        items=[Extrusion(outer, ROOF_LAYER, layer, holes=holes) for outer, holes in group_loops(loops)],
        props={"tuong_chan_m": r.tuong_chan_m, "lan_can": r.lan_can},
    ))
    if r.vuon:
        add_roof_garden(asm, r, above, z)
    h = r.tuong_chan_m
    if h <= 0:
        return
    # không xây dọc chỗ tựa vào khối cao hơn, hay chỗ giáp một mái bằng khác cùng tầng
    others = [rect(m.hcn) for m in asm.bt.mai if m.kieu == "bang" and m.tren_tang == s and m.id != r.id]
    blockers = [("", b) for b in [*above, *others]]
    t = asm.st.t_ext
    wall_mat = asm.ext_material(s)
    parts: list[tuple] = []
    paths: list[list[P2]] = []
    total = 0.0
    for li, loop in enumerate(loops):
        nk = len(loop)
        edges: list[OpenEdge] = []
        for k in range(nk):
            a, b = loop[k], loop[(k + 1) % nk]
            length = math.dist(a, b)
            u = unit(b[0] - a[0], b[1] - a[1])
            blocked = [(lo, hi) for lo, hi, _ in spans_beside_rooms(a, b, blockers)]
            for lo, hi in complement(length, blocked):
                edges.append(OpenEdge(r.id, point_at(a, u, lo), point_at(a, u, hi), li, k, lo <= EPS,
                                      hi >= length - EPS))
                total += hi - lo
        if not edges:
            continue
        if r.lan_can == "kinh":
            paths += chain_paths(loop, li, edges, t / 2)
        elif len(edges) == nk and all(e.from_corner and e.to_corner for e in edges):
            parts += railing_shapes.parapet(offset_loop(loop, t / 2), h, t, z, closed=True)
        else:
            for path in chain_paths(loop, li, edges, t / 2):
                parts += railing_shapes.parapet(path, h, t, z)
    if paths:
        asm.add(make_railing(asm, f"{r.id}-LC", s, z, paths, "kinh"))
    if parts:
        asm.add(Element(
            id=f"{r.id}-TC", ifc_class="IfcWall", predefined="PARAPET", name="Tường chắn mái", storey=s,
            material=wall_mat,
            items=[MeshItem(mesh, wall_mat if role == "tuong_ngoai" else asm.m(role)) for mesh, role in parts],
            props={"cao_m": h, "day_m": t, "dai_m": round(total, 3)},
        ))


def add_roof_garden(asm: Assembly, r: Mai, above: list[Rect], z: float) -> None:
    """Vườn trên mái bằng: thảm cỏ lùi khỏi mép trong tường chắn mái (và quanh khối đứng trên mái) một lối đi lát;
    bồn cây bụi xếp đều dọc mép thảm cỏ, chừa góc."""
    x0, y0, x1, y1 = rect(r.hcn)
    d = asm.st.t_ext + GARDEN_WALK
    if x1 - x0 <= 2 * d + EPS or y1 - y0 <= 2 * d + EPS:
        return
    w = GARDEN_WALK
    lawn = difference_loops([(x0 + d, y0 + d, x1 - d, y1 - d)],
                             [(a0 - w, b0 - w, a1 + w, b1 + w) for a0, b0, a1, b1 in above])
    if not lawn:
        return
    z_lawn = round(z + ROOF_LAYER, 6)
    grass = asm.m("co_mai")
    groups = group_loops(lawn)
    asm.add(Element(
        id=f"{r.id}-CO", ifc_class="IfcCovering", predefined="ROOFING", name="Thảm cỏ trên mái", storey=r.tren_tang,
        material=grass, origin=(0.0, 0.0, z_lawn),
        items=[Extrusion(outer, GRASS_T, grass, holes=holes) for outer, holes in groups],
        props={"dien_tich_m2": round(sum(area(o) + sum(area(h) for h in hs) for o, hs in groups), 3),
               "day_m": GRASS_T},
    ))
    length, depth, height = PLANTER
    box_mat, hedge_mat = asm.m("bon_cay"), asm.m("cay")
    items: list[MeshItem] = []
    for loop in lawn:  # đi theo chiều đường bao: thảm cỏ ở bên trái
        for k in range(len(loop)):
            a, b = loop[k], loop[(k + 1) % len(loop)]
            edge = math.dist(a, b)
            n = int((edge - 2 * PLANTER_CLEAR + PLANTER_GAP) // (length + PLANTER_GAP))
            if n < 1:
                continue
            u = unit(b[0] - a[0], b[1] - a[1])
            nrm = (-u[1], u[0])
            start = (edge - (n * length + (n - 1) * PLANTER_GAP)) / 2
            for i in range(n):
                s0 = start + i * (length + PLANTER_GAP)
                corners = [point_at(point_at(a, u, s), nrm, q) for s in (s0, s0 + length) for q in (0.0, depth)]
                bx0, by0 = min(p[0] for p in corners), min(p[1] for p in corners)
                bx1, by1 = max(p[0] for p in corners), max(p[1] for p in corners)
                items.append(MeshItem(box(bx0, by0, GRASS_T, bx1, by1, GRASS_T + height), box_mat))
                g = 0.05
                items.append(MeshItem(box(bx0 + g, by0 + g, GRASS_T + height - 0.05, bx1 - g, by1 - g,
                                          GRASS_T + height + HEDGE_H), hedge_mat))
    if items:
        asm.add(Element(
            id=f"{r.id}-BON", ifc_class="IfcGeographicElement", predefined="NOTDEFINED",
            name="Bồn cây bụi trên mái",
            storey=r.tren_tang, material=box_mat, origin=(0.0, 0.0, z_lawn), items=items,
            props={"so_bon": len(items) // 2, "dai_m": length, "rong_m": depth, "cao_m": height},
        ))
