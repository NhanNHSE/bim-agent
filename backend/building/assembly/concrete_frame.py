"""Khung bê tông cốt thép (hoặc khung gỗ) tự sinh, và cột khai báo riêng."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.building.assembly.spans import EPS, mm
from backend.building.assembly.steel_frame import add_steel_frame
from backend.building.geometry.mesh import P2
from backend.building.library import column_shapes
from backend.building.model import Element, Extrusion, MeshItem, unit

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

def add_declared_columns(asm: Assembly) -> None:
    for c in asm.bt.cot:
        z0 = asm.bt.elevation(c.tang, (c.x, c.y))
        h = asm.bt.top(c.tang, (c.x, c.y)) - asm.st.t_slab - z0
        if c.mau == "go":
            asm.add(Element(
                id=c.id, ifc_class="IfcColumn", predefined="COLUMN", name="Cột gỗ tròn kê chân tảng",
                storey=c.tang, material=asm.m("khung_go"), origin=(c.x, c.y, z0),
                items=[MeshItem(mesh, asm.m(role)) for mesh, role in column_shapes.wood_column(c.duong_kinh_m, h)],
                props={"duong_kinh_m": c.duong_kinh_m, "cao_m": round(h, 3), "chan_tang": 1},
            ))
            continue
        if c.mau == "vuong":
            asm.add(Element(
                id=c.id, ifc_class="IfcColumn", predefined="COLUMN", name="Cột vuông", storey=c.tang,
                material=asm.m("cot"), origin=(c.x, c.y, z0),
                items=[MeshItem(mesh, asm.m(role)) for mesh, role in column_shapes.square_column(c.duong_kinh_m, h)],
                props={"canh_m": c.duong_kinh_m, "cao_m": round(h, 3)},
            ))
            continue
        asm.add(Element(
            id=c.id, ifc_class="IfcColumn", predefined="COLUMN", name="Cột tròn", storey=c.tang,
            material=asm.m("cot"), origin=(c.x, c.y, z0),
            items=[MeshItem(mesh, asm.m(role)) for mesh, role in column_shapes.classical_column(c.duong_kinh_m, h)],
            props={"duong_kinh_m": c.duong_kinh_m, "cao_m": round(h, 3)},
        ))


def add_structure(asm: Assembly) -> None:
    """Khung BTCT tự sinh: móng, cột theo từng tầng, dầm dưới sàn, giằng móng (building/frame.py)."""
    f, bt, conc = asm.frame, asm.bt, asm.m("ket_cau")
    t1 = bt.tang[0].id
    tops = {m.column: round(m.z_bottom + m.thickness, 6) for m in f.footings}
    for m in f.footings:
        h = m.size / 2
        asm.add(Element(
            id=m.id, ifc_class="IfcFooting", predefined="PAD_FOOTING", name=f"Móng đơn {mm(m.size)}×{mm(m.size)}",
            storey=t1, material=conc, origin=(m.x, m.y, m.z_bottom), group="ket_cau",
            items=[Extrusion([(-h, -h), (h, -h), (h, h), (-h, h)], m.thickness, conc)],
            props={"rong_m": m.size, "day_m": m.thickness, "cot": m.column},
        ))
    wood = asm.m("khung_go")
    if asm.steel:
        add_steel_frame(asm, tops)
        return
    for c in f.columns:
        if c.round:
            continue
        for k, s in enumerate(c.storeys):
            z0 = tops[c.id] if k == 0 and c.id in tops else bt.elevation(s, c.src)
            z1 = bt.top(s, c.src) - asm.st.t_slab
            hx, hy = c.bx / 2, c.by / 2
            # cột ở mép phòng hở lộ ra ngoài: sơn như cột (vật liệu IFC vẫn là bê tông)
            exposed = asm.on_open_edge(s, c.src, asm.st.t_int / 2)
            if asm.wood:  # cột gỗ kê chân tảng trên mặt sàn (móng bê tông vẫn ở dưới nền)
                z0 = bt.elevation(s, c.src)
                asm.add(Element(
                    id=f"{c.id}-{s}", ifc_class="IfcColumn", predefined="COLUMN",
                    name=f"Cột gỗ tròn Ø{mm(c.bx)} kê chân tảng", storey=s, material=wood,
                    origin=(c.x, c.y, round(z0, 6)), group="ket_cau",
                    items=[MeshItem(mesh, asm.m(role)) for mesh, role in column_shapes.wood_column(c.bx, z1 - z0)],
                    props={"duong_kinh_m": c.bx, "cao_m": round(z1 - z0, 3), "cot": c.id, "chan_tang": 1,
                           **({"lo_ra": 1} if exposed else {})},
                ))
                continue
            look = asm.m("cot") if exposed else conc
            asm.add(Element(
                id=f"{c.id}-{s}", ifc_class="IfcColumn", predefined="COLUMN",
                name=f"Cột BTCT {mm(c.bx)}×{mm(c.by)}", storey=s, material=conc,
                origin=(c.x, c.y, round(z0, 6)), group="ket_cau",
                items=[Extrusion([(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)], round(z1 - z0, 6), look)],
                props={"b_m": c.bx, "h_m": c.by, "cot": c.id, **({"lo_ra": 1} if exposed else {})},
            ))
    for b in f.beams:
        u = unit(b.b[0] - b.a[0], b.b[1] - b.a[1])
        start = (b.a[0] + u[0] * b.cut_a, b.a[1] + u[1] * b.cut_a)
        w = b.width / 2
        giang = b.level == "mong"
        exposed = b.kind == "bien" and beam_exposed(asm, b.a, b.b, b.level)
        look = asm.m("cot") if exposed else conc
        go = asm.wood and not giang
        look = wood if go else look
        asm.add(Element(
            id=b.id, ifc_class="IfcBeam", predefined="BEAM",
            name=("Giằng móng" if giang else "Xà gỗ" if go else "Dầm BTCT") + f" {mm(b.width)}×{mm(b.depth)}",
            storey=t1 if giang else b.level, material=wood if go else conc, group="ket_cau",
            origin=(round(start[0], 6), round(start[1], 6), round(b.z_top - b.built_depth, 6)), xdir=u,
            items=[Extrusion([(0, -w), (b.clear, -w), (b.clear, w), (0, w)], b.built_depth, look)],
            props={"b_m": b.width, "h_m": b.depth, "nhip_m": b.span, "loai": b.kind,
                   **({"go": 1} if go else {}), **({"lo_ra": 1} if exposed else {})},
        ))


def beam_exposed(asm: Assembly, a: P2, b: P2, s: str) -> bool:
    """Dầm biên (tim dầm lùi vào nửa bề dày tường) nằm trên một đoạn không tường của tầng s."""
    half = asm.st.t_ext / 2
    horiz = abs(a[1] - b[1]) < EPS
    for p, q in asm.open_runs.get(s, []):
        if horiz != (abs(p[1] - q[1]) < EPS):
            continue
        axis, cross = (0, 1) if horiz else (1, 0)
        if abs(abs(a[cross] - p[cross]) - half) > EPS:
            continue
        lo = max(min(a[axis], b[axis]), min(p[axis], q[axis]))
        hi = min(max(a[axis], b[axis]), max(p[axis], q[axis]))
        if hi - lo > EPS:
            return True
    return False
