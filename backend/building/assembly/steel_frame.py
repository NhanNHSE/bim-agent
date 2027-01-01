"""Khung thép: cột chữ I suốt chiều cao khối thông tầng, dầm chữ I dưới sàn, giằng móng."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from backend.building import steel_shapes
from backend.building.assembly.spans import EPS, in_block, mm
from backend.building.frame import Beam, Column
from backend.building.geometry.mesh import P2, Frame
from backend.building.model import Element, Extrusion, unit
from backend.design.queries import crane_span_lines

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly


def add_steel_frame(asm: Assembly, tops: dict[str, float]) -> None:
    """Khung thép: cột chữ I (suốt chiều cao khối thông tầng), dầm chữ I dưới sàn (sàn lửng); giằng móng vẫn là
    BTCT. Dưới mái tôn không có dầm đỉnh tầng: kèo thay (bước mái)."""
    for c in asm.frame.columns:
        if not c.round:
            for run in column_runs(asm, c):
                _add_column(asm, c, run, tops)
    for b in asm.frame.beams:
        if b.level == "mong":
            _add_foundation_tie(asm, b)
        elif _needs_beam(asm, b):
            _add_beam(asm, b)


def _add_column(asm: Assembly, c: Column, run: list[str], tops: dict[str, float]) -> None:
    """Một cột thép chạy suốt các tầng `run`. `tops`: cao độ mặt móng của từng cột."""
    bt, mat = asm.bt, asm.m("thep_ket_cau")
    first, last = run[0], run[-1]
    z0 = tops[c.id] if first == c.storeys[0] and c.id in tops else bt.elevation(first, c.src)
    owner = column_owner(asm, c, first)
    along_x = owner.hcn.rong <= owner.hcn.sau  # khung ngang theo cạnh ngắn: bụng cột theo phương đó
    height = bt.top(last, c.src) - bt.elevation(first, c.src)
    roof = asm.ton_over(last, c.src, c.src)
    if owner.thong_tang or roof is not None:
        lines = crane_span_lines(owner)
        sec = steel_shapes.column_section(max(b - a for a, b in zip(lines, lines[1:], strict=False)), height)
    else:
        sec = steel_shapes.post_section(height)
    dx, dy = (sec.d, sec.b) if along_x else (sec.b, sec.d)
    x, y = _behind_wall(asm, c.src, run, dx, dy)
    if roof is not None:
        z1 = max(bt.top(last, c.src), rafter_bottom(asm, roof, (x, y), rafter_section_of(asm, roof)))
    else:
        z1 = bt.top(last, c.src) - asm.st.t_slab
    cid = f"{c.id}-{first}"
    asm.steel_cols[cid] = (round(x, 6), round(y, 6), dx, dy)
    asm.steel_at += [((c.x, c.y), s, cid) for s in run]
    asm.add(Element(
        id=cid, ifc_class="IfcColumn", predefined="COLUMN", name=f"Cột thép {sec.name}", storey=first,
        material=mat, origin=(round(x, 6), round(y, 6), round(z0, 6)), group="ket_cau",
        xdir=(0.0, -1.0) if along_x else (1.0, 0.0),
        items=[Extrusion(sec.outline(), round(z1 - z0, 6), mat, shape=sec.shape)],
        props={"thep": 1, "tiet_dien": sec.name, "kg_m": sec.kg_m, "cao_m": round(z1 - z0, 3),
               "cot": c.id, "lo_ra": 1},
    ))


def _behind_wall(asm: Assembly, p: P2, run: list[str], dx: float, dy: float) -> P2:
    """Tâm cột trên mép nhà: lùi vào trong, sau lớp tường bao; cột giữa nhà thì giữ nguyên. Chỉ cần một tầng có tường
    bao là lùi: cột xưởng cao suốt đứng cạnh khối thấp thì tầng trên là tường ngoài."""
    near = (-0.05, 0.0, 0.05)

    def outside(side: list[P2]) -> bool:
        return any(not any(inside_building(asm, q, [s]) for q in side) for s in run)

    x, y = p
    for sign in (-1.0, 1.0):
        if outside([(p[0] + sign * 0.05, p[1] + e) for e in near]):
            x -= sign * (asm.st.t_ext + dx / 2)
        if outside([(p[0] + e, p[1] + sign * 0.05) for e in near]):
            y -= sign * (asm.st.t_ext + dy / 2)
    return x, y


def _add_foundation_tie(asm: Assembly, b: Beam) -> None:
    """Giằng móng bê tông cốt thép."""
    u, w, concrete = unit(b.b[0] - b.a[0], b.b[1] - b.a[1]), b.width / 2, asm.m("ket_cau")
    start = (b.a[0] + u[0] * b.cut_a, b.a[1] + u[1] * b.cut_a)
    asm.add(Element(
        id=b.id, ifc_class="IfcBeam", predefined="BEAM", name=f"Giằng móng {mm(b.width)}×{mm(b.depth)}",
        storey=asm.bt.tang[0].id, material=concrete, group="ket_cau",
        origin=(round(start[0], 6), round(start[1], 6), round(b.z_top - b.built_depth, 6)), xdir=u,
        items=[Extrusion([(0, -w), (b.clear, -w), (b.clear, w), (0, w)], b.built_depth, concrete)],
        props={"b_m": b.width, "h_m": b.depth, "nhip_m": b.span, "loai": b.kind},
    ))


def _needs_beam(asm: Assembly, b: Beam) -> bool:
    """Cao độ này là sàn hoặc mái bê tông của một khối chứa dầm; lòng khối thông tầng và dưới mái tôn thì không."""
    i = asm.bt.storey_index(b.level)
    mid = ((b.a[0] + b.b[0]) / 2, (b.a[1] + b.b[1]) / 2)
    if not any(asm.active(k, i) and in_block(mid, k) and not (k.thong_tang and asm.active(k, i + 1))
               for k in asm.bt.khoi):
        return False
    floor_above = any(asm.active(k, i + 1) and in_block(mid, k) for k in asm.bt.khoi)
    # kèo thép thay dầm đỉnh tầng; xét điểm giữa vì dầm ở chỗ hai mái tôn giáp nhau có đầu nằm ngoài từng mái
    return floor_above or asm.ton_over(b.level, mid, mid) is None


def _add_beam(asm: Assembly, b: Beam) -> None:
    """Dầm thép giữa hai cột thép, dài từ mép cột tới mép cột (dầm ở mép ô thang: gác lên hai dầm vuông góc)."""
    end = _on_beam if b.kind == "thang" else steel_column_at
    ca, cb = end(asm, b.a, b.level), end(asm, b.b, b.level)
    if ca is None or cb is None:
        return
    if abs(b.a[1] - b.b[1]) < EPS:  # dầm ngang (theo x)
        line = (ca[1] + cb[1]) / 2
        pa, pb, cut_a, cut_b = (ca[0], line), (cb[0], line), ca[2] / 2, cb[2] / 2
    else:
        line = (ca[0] + cb[0]) / 2
        pa, pb, cut_a, cut_b = (line, ca[1]), (line, cb[1]), ca[3] / 2, cb[3] / 2
    span = math.dist(pa, pb)
    clear = span - cut_a - cut_b
    if clear <= 0.05:
        return
    sec, mat = steel_shapes.beam_section(span), asm.m("thep_ket_cau")
    u = unit(b.b[0] - b.a[0], b.b[1] - b.a[1])
    start = (pa[0] + u[0] * cut_a, pa[1] + u[1] * cut_a)
    asm.add(Element(
        id=b.id, ifc_class="IfcBeam", predefined="BEAM", name=f"Dầm thép {sec.name}", storey=b.level,
        material=mat, group="ket_cau",
        origin=(round(start[0], 6), round(start[1], 6), round(b.z_top, 6)), xdir=u,
        items=[Extrusion(sec.outline(), round(clear, 6), mat,
                         Frame((0.0, 0.0, -sec.d / 2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), shape=sec.shape)],
        props={"thep": 1, "tiet_dien": sec.name, "kg_m": sec.kg_m, "dai_m": round(clear, 3),
               "nhip_m": round(span, 3), "loai": b.kind, "lo_ra": 1},
    ))


def inside_building(asm: Assembly, p: P2, storeys: list[str]) -> bool:
    """Điểm p nằm hẳn trong một khối có mặt ở một trong các tầng."""
    idx = [asm.bt.storey_index(s) for s in storeys]
    return any(any(asm.active(k, i) for i in idx) and k.hcn.x + EPS < p[0] < k.hcn.x2 - EPS
               and k.hcn.y + EPS < p[1] < k.hcn.y2 - EPS for k in asm.bt.khoi)


def column_runs(asm: Assembly, c) -> list[list[str]]:
    """Các đoạn cột liền: tầng kề nhau gộp lại khi ranh giới hai tầng nằm trong lòng một khối thông tầng chứa cột
    (cột thép chạy suốt chiều cao xưởng)."""
    runs = [[c.storeys[0]]]
    for s in c.storeys[1:]:
        i = asm.bt.storey_index(s)
        through = any(k.thong_tang and asm.active(k, i - 1) and asm.active(k, i) and in_block(c.src, k)
                      for k in asm.bt.khoi)
        if through and asm.bt.storey_index(runs[-1][-1]) == i - 1:
            runs[-1].append(s)
        else:
            runs.append([s])
    return runs


def column_owner(asm: Assembly, c, s: str):
    """Khối quyết định tiết diện và hướng cột: khối thông tầng chứa cột nếu có, không thì khối lớn nhất."""
    i = asm.bt.storey_index(s)
    ks = [k for k in asm.bt.khoi if asm.active(k, i) and in_block(c.src, k)]
    return max(ks, key=lambda k: (k.thong_tang, k.hcn.area))


def rafter_bottom(asm: Assembly, roof: steel_shapes.MetalRoof, p: P2, sec: steel_shapes.ISection) -> float:
    """Cao độ mặt dưới kèo (đo đứng) tại điểm p."""
    _, t = roof.st(*p)
    cos = math.cos(math.radians(roof.slope_deg))
    return roof.z_under(t) - steel_shapes.PURLIN[0] - sec.d / cos


def rafter_section_of(asm: Assembly, roof: steel_shapes.MetalRoof) -> steel_shapes.ISection:
    return steel_shapes.rafter_section(2 * roof.half)


def _on_beam(asm: Assembly, p: P2, s: str) -> tuple[float, float, float, float] | None:
    """Chỗ gác của đầu dầm ở mép ô thang, viết như một cột: dầm đỡ chạy theo hàng cột thép nên lệch khỏi tim khung
    bằng đúng độ lệch của cột gần nhất cùng hàng."""
    half = 0.2  # bề rộng cánh dầm đỡ
    row = [(math.dist(c, p), c, cid) for c, storey, cid in asm.steel_at
           if storey == s and min(abs(c[0] - p[0]), abs(c[1] - p[1])) < 0.3]
    if not row:
        return None
    _, c, cid = min(row)
    x, y, _, _ = asm.steel_cols[cid]
    return (x, p[1], half, half) if abs(c[0] - p[0]) < abs(c[1] - p[1]) else (p[0], y, half, half)


def steel_column_at(asm: Assembly, p: P2, s: str) -> tuple[float, float, float, float] | None:
    """Cột thép có tâm BTCT (tính sẵn trong khung) gần điểm p nhất ở tầng s."""
    best, cid = 0.6, None
    for centre, storey, column_id in asm.steel_at:
        if storey == s and math.dist(centre, p) < best:
            best, cid = math.dist(centre, p), column_id
    return asm.steel_cols.get(cid) if cid else None
