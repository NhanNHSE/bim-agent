"""Tường: tường bao theo đường bao tầng (chừa đoạn hở, đoạn vách kính), tường ngăn giữa các phòng."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

from backend.building import steel_shapes
from backend.building.assembly.records import Clad, GlassRun, OpenEdge, WallRef
from backend.building.assembly.spans import (
    EPS,
    block_edges,
    closed_spans,
    complement,
    inside_runs,
    point_at,
    runs_along_rect,
    spans_beside_rooms,
    spans_on_faces,
    split_spans,
    to_local,
)
from backend.building.geometry.mesh import P2
from backend.building.geometry.plan import (
    Labels,
    Loop,
    Rect,
    interior_boundaries,
    label_cells,
    loops_from_cells,
    offset_loop,
    trim_interior,
)
from backend.building.model import Element, Extrusion, unit
from backend.design.queries import face_segment, rect

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly



def add_storey_walls(asm: Assembly, s: str) -> None:
    footprint = asm.footprint(s)
    if not footprint:
        return
    cells, _ = label_cells(footprint, [(p.id, rect(p.hcn)) for p in asm.bt.phong if p.tang == s])
    asm.loops[s] = loops_from_cells(cells.grid, cells.footprint)
    asm.open_edges[s], asm.open_runs[s], asm.glass_runs[s] = [], [], []
    refs: list[WallRef] = []
    for i, loop in enumerate(asm.loops[s]):
        edges = _loop_edges(asm, s, loop)
        for k, edge in enumerate(edges):
            corners = (edges[k - 1].solid_at_end, edges[(k + 1) % len(edges)].solid_at_start)
            refs += _walls_on_edge(asm, s, edge, corners)
            _record_gaps(asm, s, edge, i, k)
    refs += _partitions(asm, s, cells)
    asm.walls.setdefault(s, []).extend(refs)


@dataclass
class _Edge:
    """Một cạnh a → b của đường bao tầng. Đoạn trên cạnh ghi bằng khoảng cách từ a."""

    a: P2
    b: P2
    inner: tuple[P2, P2]  # hai đầu cạnh lùi vào một bề dày tường, đã cắt vát ở góc
    open_spans: list[tuple[float, float, str]]  # (đầu, cuối, id phòng hở)
    glass_spans: list[tuple[float, float, str]]  # (đầu, cuối, id vách kính)
    solid: list[tuple[float, float]]  # các đoạn phải xây tường

    @property
    def length(self) -> float:
        return math.dist(self.a, self.b)

    @property
    def direction(self) -> P2:
        return unit(self.b[0] - self.a[0], self.b[1] - self.a[1])

    @property
    def solid_at_start(self) -> bool:
        return any(lo <= EPS for lo, _ in self.solid)

    @property
    def solid_at_end(self) -> bool:
        return any(hi >= self.length - EPS for _, hi in self.solid)

    def at(self, distance: float) -> P2:
        return point_at(self.a, self.direction, distance)


def _loop_edges(asm: Assembly, s: str, loop: Loop) -> list[_Edge]:
    bt = asm.bt
    open_rooms = _open_rooms(asm, s)
    blocks = {k.id: k for k in bt.khoi}
    glass_faces = [(v.id, face_segment(blocks[v.khoi], v.canh)) for v in bt.vach_kinh if s in bt.face_storeys(v)]
    inner = offset_loop(loop, asm.st.t_ext)
    edges = []
    for k, a in enumerate(loop):
        nxt = (k + 1) % len(loop)
        b = loop[nxt]
        open_spans, glass_spans = spans_beside_rooms(a, b, open_rooms), spans_on_faces(a, b, glass_faces)
        solid = closed_spans(math.dist(a, b), open_spans + glass_spans, asm.st.t_int / 2)
        edges.append(_Edge(a, b, (inner[k], inner[nxt]), open_spans, glass_spans, solid))
    return edges


def _open_rooms(asm: Assembly, s: str) -> list[tuple[str, Rect]]:
    return [(p.id, rect(p.hcn)) for p in asm.bt.phong if p.tang == s and p.ho is not None]


def _walls_on_edge(asm: Assembly, s: str, edge: _Edge, corners: tuple[bool, bool]) -> list[WallRef]:
    """Tường bao trên một cạnh. `corners`: tường của cạnh trước, cạnh sau có chạy tới hai góc của cạnh này không."""
    bt, t_ext, u = asm.bt, asm.st.t_ext, edge.direction
    inward = (-u[1], u[0])
    halls = {h.id: h for h in asm.halls_at(s)}
    hall_spans = spans_on_faces(edge.a, edge.b, [(h.id, seg) for h in halls.values() for seg in block_edges(h)])
    # tường bao khối thông tầng dựng liền một mạch từ tầng thấp nhất; ở tầng trên chỉ còn phần đứng trên nóc khối thấp
    # áp vào nó
    built = spans_on_faces(edge.a, edge.b, [("", (w.a, w.b)) for w in asm.walls.get(s, []) if w.kind == "ngoai"])
    refs = []
    for lo, hi, hall_id in (w for solid in edge.solid for w in split_spans(*solid, built + hall_spans)):
        if hall_id == "":
            continue
        hall = halls.get(hall_id) if hall_id else None
        above_annex = hall is not None and hall.tu_tang != s
        at_start, at_end = lo <= EPS, hi >= edge.length - EPS
        p, q = edge.a if at_start else edge.at(lo), edge.b if at_end else edge.at(hi)
        # góc đường bao giáp tường tiếp theo: cắt vát; đầu tường giáp đoạn hở: cắt vuông
        pi = edge.inner[0] if at_start and corners[0] else point_at(p, inward, t_ext)
        qi = edge.inner[1] if at_end and corners[1] else point_at(q, inward, t_ext)
        top = asm.wall_top(hall.den_tang if hall is not None else s, p, q)
        # tường ngăn với khối thấp dừng ở đáy sàn mái của khối đó
        bottom = round(bt.elevation(s) - asm.st.t_slab, 6) if above_annex else bt.elevation(s, p)
        ref = add_exterior_wall(asm, s, p, q, pi, qi, u, bottom, top)
        refs.append(ref)
        if hall is not None:  # cửa ở mọi tầng của khối thông tầng tìm thấy tường này
            for t in bt.tang[bt.storey_index(s) + 1:bt.storey_index(hall.den_tang) + 1]:
                asm.walls.setdefault(t.id, []).append(ref)
    return refs


def _record_gaps(asm: Assembly, s: str, edge: _Edge, loop_index: int, k: int) -> None:
    """Ghi lại các đoạn không xây tường của cạnh thứ k: mép phòng hở, vách kính (lan can, vách kính, luật đọc lại)."""
    gaps = complement(edge.length, edge.solid)
    asm.open_runs[s] += [(edge.at(lo), edge.at(hi)) for lo, hi in gaps]
    for lo, hi, glass_id in edge.glass_spans:
        for gap_lo, gap_hi in gaps:
            g0, g1 = max(lo, gap_lo), min(hi, gap_hi)
            if g1 - g0 > EPS:
                asm.glass_runs[s].append(GlassRun(glass_id, s, edge.at(g0), edge.at(g1)))
    for lo, hi, room_id in edge.open_spans:
        for c0, c1 in edge.solid:  # phần tường bao kéo dài sang đoạn hở
            if c0 < lo < c1:
                lo = c1
            if c0 < hi < c1:
                hi = c0
        if hi - lo > EPS:
            asm.open_edges[s].append(OpenEdge(room_id, edge.at(lo), edge.at(hi), loop_index, k, lo <= EPS,
                                              hi >= edge.length - EPS))


def _partitions(asm: Assembly, s: str, cells: Labels) -> list[WallRef]:
    """Tường ngăn giữa hai phòng, trừ cặp phòng mở thông nhau."""
    t = asm.st.t_int
    open_rooms, open_runs = _open_rooms(asm, s), asm.open_runs[s]
    open_pairs = {frozenset((p.id, other)) for p in asm.bt.phong if p.tang == s for other in p.mo_thong}
    lines = interior_boundaries(cells, open_pairs)
    refs = []
    for k, (line, wall) in enumerate(zip(lines, trim_interior(lines, asm.loops[s], asm.st.t_ext, t), strict=True), 1):
        # đầu tường ngăn nằm giữa đoạn không tường: chạy tới tận mép ngoài
        a = line.a if open_runs and inside_runs(line.a, open_runs) else wall.a
        b = line.b if open_runs and inside_runs(line.b, open_runs) else wall.b
        length = math.dist(a, b)
        z0 = asm.bt.elevation(s, line.a)
        height = round(asm.bt.top(s, line.a) - asm.st.t_slab - z0, 6)
        outside = any(runs_along_rect(line.a, line.b, r) for _, r in open_rooms)  # giáp hiên, hành lang hở
        mat = asm.ext_material(s) if outside else asm.m("tuong_trong")
        e = asm.add(Element(
            id=f"{s}-TT{k:02d}", ifc_class="IfcWall", predefined="PARTITIONING", name="Tường ngăn",
            storey=s, material=mat, origin=(a[0], a[1], z0), xdir=unit(b[0] - a[0], b[1] - a[1]),
            items=[Extrusion([(0, -t / 2), (length, -t / 2), (length, t / 2), (0, t / 2)], height, mat)],
            props={"day_m": t, "dai_m": round(length, 3)},
        ))
        refs.append(WallRef(e, "trong", line.a, line.b, t, s))
    return refs


def add_exterior_wall(asm: Assembly, s: str, p: P2, q: P2, pi: P2, qi: P2, u: P2, z0: float, z_top: float) -> WallRef:
    """Một đoạn tường bao từ cao độ z0 lên z_top: tường xây, hoặc (khung thép) chân gạch rồi tôn sóng ốp."""
    t_ext = asm.st.t_ext
    ext_mat = asm.ext_material(s)
    name = "Tường hầm" if asm.storey(s).ham else "Tường bao"
    asm.wall_n[s] = n = asm.wall_n.get(s, 0) + 1
    prof = [to_local(p, u, x) for x in (p, q, qi, pi)]
    props = {"day_m": t_ext, "dai_m": round(math.dist(p, q), 3)}
    if not asm.steel or asm.storey(s).ham:
        e = asm.add(Element(
            id=f"{s}-TN{n:02d}", ifc_class="IfcWall", predefined="SOLIDWALL", name=name, storey=s,
            material=ext_mat, origin=(p[0], p[1], z0), xdir=u,
            items=[Extrusion(prof, round(z_top - z0, 6), ext_mat)], props=props,
        ))
        return WallRef(e, "ngoai", p, q, t_ext, s)
    parts: list[tuple[Element, float, float]] = []
    brick = asm.st.brick_h if s == asm.bt.tang_1 else 0.0
    brick = min(brick, z_top - z0)
    if brick > EPS:
        e = asm.add(Element(
            id=f"{s}-TN{n:02d}", ifc_class="IfcWall", predefined="SOLIDWALL", name="Tường gạch chân", storey=s,
            material=ext_mat, origin=(p[0], p[1], z0), xdir=u, items=[Extrusion(prof, round(brick, 6), ext_mat)],
            props={**props, "cao_m": round(brick, 3)},
        ))
        parts.append((e, z0, round(z0 + brick, 6)))
    zc = round(z0 + brick, 6)
    if z_top - zc > EPS:
        mat = asm.m("ton_tuong")
        length = math.dist(p, q)
        clad = [(0.0, 0.0), (length, 0.0), (length, steel_shapes.CLAD_T), (0.0, steel_shapes.CLAD_T)]
        c = asm.add(Element(
            id=f"{s}-OT{n:02d}", ifc_class="IfcCovering", predefined="CLADDING", name="Tôn sóng ốp tường",
            storey=s, material=mat, origin=(p[0], p[1], zc), xdir=u,
            items=[Extrusion(clad, round(z_top - zc, 6), mat)],
            props={"dai_m": round(length, 3), "cao_m": round(z_top - zc, 3),
                   "dien_tich_m2": round(length * (z_top - zc), 3)},
        ))
        parts.append((c, zc, round(z_top, 6)))
        asm.clads.append(Clad(c, p, q, zc, round(z_top, 6), s))
    return WallRef(parts[0][0], "ngoai", p, q, t_ext, s, parts)
