"""Bản thiết kế → mô hình trung gian: suy ra tường, sàn, lỗ mở và lắp cấu kiện từ thư viện.

Mọi bước tất định: thứ tự cấu kiện chỉ phụ thuộc thứ tự trong bản thiết kế và toạ độ.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from bim_agent.build.model import Element, Extrusion, Finding, MeshItem, Model, Opening, Space, Storey, unit
from bim_agent.design.check import footprint_rects, rect
from bim_agent.design.findings import MucDo
from bim_agent.design.schema import BanCong, BanThietKe, Cua, Phong
from bim_agent.geometry.mesh import P2, Frame, clip, hip_roof, sweep
from bim_agent.geometry.plan import (
    Grid,
    Loop,
    Rect,
    group_loops,
    interior_boundaries,
    label_cells,
    loops_from_cells,
    offset_loop,
    point_on_loops,
    polyline_length,
    rects_overlap,
    trim_interior,
    union_cells,
)
from bim_agent.library import components as lib
from bim_agent.library.styles import Style, load_materials, load_style
from bim_agent.structure.frame import Frame as StructFrame
from bim_agent.structure.frame import derive_frame

FLAT = Frame()


@dataclass
class WallRef:
    element: Element
    kind: str  # "ngoai" | "trong"
    a: P2  # tường bao: đầu đoạn trên mặt ngoài; tường ngăn: đầu đoạn trên tim tường
    b: P2
    t: float
    storey: str

    @property
    def u(self) -> P2:
        return unit(self.b[0] - self.a[0], self.b[1] - self.a[1])


def assemble(bt: BanThietKe) -> Model:
    return Assembly(bt).run().model


class Assembly:
    """Lắp mô hình từ bản thiết kế. Sau `run()`, các bước kiểm tra đọc lại tường, đường bao và khung ở đây."""

    def __init__(self, bt: BanThietKe):
        from bim_agent.design.typical import expand

        bt = expand(bt)  # tầng điển hình: dựng trên bản đã nở; các bước sau đọc lại self.bt
        self.bt = bt
        self.st: Style = load_style(bt.phong_cach.goi, bt.phong_cach.vat_lieu)
        self.model = Model(
            name=bt.ten,
            title=bt.tieu_de,
            description=bt.mo_ta,
            storeys=[Storey(t.id, t.ten, bt.elevation(t.id), t.cao_m) for t in bt.tang],
            assumptions=list(bt.gia_dinh),
            site=(bt.khu_dat.rong_m, bt.khu_dat.dai_m, bt.khu_dat.cot_san_m),
        )
        self.walls: dict[str, list[WallRef]] = {}
        self.loops: dict[str, list[Loop]] = {}
        self.rooms = {p.id: p for p in bt.phong}
        self.frame: StructFrame = derive_frame(bt, self.st.t_ext, self.st.t_slab)

    # ───────────────────────── tiện ích ─────────────────────────

    def m(self, role: str) -> str:
        return self.st.mat(role)

    def add(self, e: Element) -> Element:
        self.model.elements.append(e)
        return e

    def finding(self, muc: MucDo, ma: str, msg: str, *ids: str) -> None:
        self.model.findings.append(Finding(muc, ma, msg, ids))

    def footprint(self, storey: str) -> list[Rect]:
        return footprint_rects(self.bt, storey)

    def storey_loops(self, rects: list[Rect]) -> list[Loop]:
        if not rects:
            return []
        g = Grid(rects)
        return loops_from_cells(g, union_cells(g, rects))

    # ───────────────────────── các bước ─────────────────────────

    def run(self) -> Assembly:
        for t in self.bt.tang:
            self.storey_walls(t.id)
        for c in self.bt.cua:
            self.opening(c)
        self.slabs()
        self.roofs()
        self.columns()
        self.structure()
        for b in self.bt.ban_cong:
            self.balcony(b)
        self.steps()
        self.stairs()
        self.mouldings()
        self.spaces()
        mats = load_materials()
        els = self.model.elements
        used = sorted({it.style for e in els for it in e.items} | {e.material for e in els})
        self.model.materials = {k: mats[k] for k in used}
        return self

    def storey_walls(self, s: str) -> None:
        fp = self.footprint(s)
        if not fp:
            return
        rooms = [(p.id, rect(p.hcn)) for p in self.bt.phong if p.tang == s]
        lab, _ = label_cells(fp, rooms)
        loops = loops_from_cells(lab.grid, lab.footprint)
        self.loops[s] = loops
        z0 = self.bt.elevation(s)
        h = next(t.cao_m for t in self.bt.tang if t.id == s) - self.st.t_slab
        refs: list[WallRef] = []
        n = 0
        for loop in loops:
            inner = offset_loop(loop, self.st.t_ext)
            for k in range(len(loop)):
                a, b = loop[k], loop[(k + 1) % len(loop)]
                ai, bi = inner[k], inner[(k + 1) % len(loop)]
                u = unit(b[0] - a[0], b[1] - a[1])
                prof = [_local(a, u, p) for p in (a, b, bi, ai)]
                n += 1
                e = self.add(Element(
                    id=f"{s}-TN{n:02d}", ifc_class="IfcWall", predefined="SOLIDWALL", name="Tường bao",
                    storey=s, material=self.m("tuong_ngoai"), origin=(a[0], a[1], z0), xdir=u,
                    items=[Extrusion(prof, h, self.m("tuong_ngoai"))],
                    props={"day_m": self.st.t_ext, "dai_m": round(math.dist(a, b), 3)},
                ))
                refs.append(WallRef(e, "ngoai", a, b, self.st.t_ext, s))
        open_pairs = {frozenset((p.id, o)) for p in self.bt.phong if p.tang == s for o in p.mo_thong}
        segs = interior_boundaries(lab, open_pairs)
        trimmed = trim_interior(segs, loops, self.st.t_ext, self.st.t_int)
        t = self.st.t_int
        for k, (raw, seg) in enumerate(zip(segs, trimmed, strict=True), start=1):
            u = unit(seg.b[0] - seg.a[0], seg.b[1] - seg.a[1])
            length = math.dist(seg.a, seg.b)
            e = self.add(Element(
                id=f"{s}-TT{k:02d}", ifc_class="IfcWall", predefined="PARTITIONING", name="Tường ngăn",
                storey=s, material=self.m("tuong_trong"), origin=(seg.a[0], seg.a[1], z0), xdir=u,
                items=[Extrusion([(0, -t / 2), (length, -t / 2), (length, t / 2), (0, t / 2)], h,
                                 self.m("tuong_trong"))],
                props={"day_m": t, "dai_m": round(length, 3)},
            ))
            refs.append(WallRef(e, "trong", raw.a, raw.b, t, s))
        self.walls[s] = refs

    def opening(self, c: Cua) -> None:
        p = self.rooms[c.phong]
        ref, centre = self.find_wall(p, c)
        if ref is None:
            self.finding("loi", "khong_co_tuong", f"cửa {c.id}: cạnh {c.canh} của phòng {p.id} không có tường "
                         "đủ dài ở vị trí này", c.id)
            return
        u = ref.u
        left = (-u[1], u[0])
        if ref.kind == "ngoai":
            base = centre
        else:
            base = (centre[0] - left[0] * ref.t / 2, centre[1] - left[1] * ref.t / 2)
        z = self.bt.elevation(p.tang) + c.sill
        origin = (round(base[0], 6), round(base[1], 6), round(z, 6))
        if c.loai == "cua_so":
            kind, ratio = "kinh", lib.WINDOW_TEMPLATES[c.mau]
        else:
            kind, ratio = lib.DOOR_TEMPLATES[c.mau]
        rise = lib.rise_of(c.rong_m, ratio)
        rise = min(rise, c.cao_m - 0.3)
        outline = lib.opening_outline(c.rong_m, c.cao_m, rise)
        void = Opening(f"{c.id}-LO", origin, u, [Extrusion(
            outline, ref.t + 0.1, "", Frame((0.0, ref.t + 0.05, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))])
        ref.element.openings.append(void)
        if kind == "go":
            parts = lib.wood_door(c.rong_m, c.cao_m, rise, ref.t, exterior=ref.kind == "ngoai")
        else:
            setback = 0.05 if ref.kind == "ngoai" else (ref.t - 0.07) / 2
            parts = lib.glazed_unit(c.rong_m, c.cao_m, rise, setback=setback)
        cls = "IfcWindow" if c.loai == "cua_so" else "IfcDoor"
        name = {"IfcWindow": "Cửa sổ", "IfcDoor": "Cửa đi"}[cls] + (" vòm" if rise > 0 else "")
        main = "khung_cua" if kind == "kinh" else "canh_cua"
        self.add(Element(
            id=c.id, ifc_class=cls, predefined="WINDOW" if cls == "IfcWindow" else "DOOR", name=name,
            storey=p.tang, material=self.m(main), origin=origin, xdir=u, fills=void.id,
            items=[MeshItem(mesh, self.m(role)) for mesh, role in parts],
            props={"rong_m": c.rong_m, "cao_m": c.cao_m, "be_cua_m": c.sill, "mau": c.mau,
                   "tuong": ref.element.id, "tuong_bao": int(ref.kind == "ngoai")},
        ))
        if ref.kind == "ngoai":
            sur = lib.surround(c.rong_m, c.cao_m, rise, self.st.profiles["chi_cua"], sill=c.loai == "cua_so")
            # chỉ chạy quanh lỗ trừ cạnh dưới; cửa sổ có thêm bậu dưới
            run = polyline_length(outline, closed=True) - (0.0 if c.loai == "cua_so" else c.rong_m)
            self.add(Element(
                id=f"CHI-{c.id}", ifc_class="IfcCovering", predefined="MOLDING", name="Phào chỉ quanh cửa",
                storey=p.tang, material=self.m("phao"), origin=origin, xdir=u,
                items=[MeshItem(mesh, self.m(role)) for mesh, role in sur], props={"dai_m": round(run, 3)},
            ))

    def find_wall(self, p: Phong, c: Cua) -> tuple[WallRef | None, P2]:
        h = p.hcn
        horizontal = c.canh in ("truoc", "sau")
        edge_len = h.rong if horizontal else h.sau
        along = (h.x if horizontal else h.y) + (c.cach_m if c.cach_m is not None else edge_len / 2)
        line = {"truoc": h.y, "sau": h.y2, "trai": h.x, "phai": h.x2}[c.canh]
        centre = (along, line) if horizontal else (line, along)
        lo, hi = along - c.rong_m / 2, along + c.rong_m / 2
        for ref in self.walls.get(p.tang, []):
            is_h = abs(ref.a[1] - ref.b[1]) < 1e-6
            if is_h != horizontal:
                continue
            coord = ref.a[1] if is_h else ref.a[0]
            if abs(coord - line) > 1e-6:
                continue
            a, b = (ref.a[0], ref.b[0]) if is_h else (ref.a[1], ref.b[1])
            margin = self.st.t_ext + 0.05 if ref.kind == "ngoai" else 0.05
            if min(a, b) + margin <= lo + 1e-9 and hi <= max(a, b) - margin + 1e-9:
                return ref, centre
        return None, centre

    def slabs(self) -> None:
        tang = self.bt.tang
        t = self.st.t_slab
        # nền tầng 1: từ cốt sân lên ±0.00, nhô ra 5 cm làm chân nhà
        base = self.footprint(tang[0].id)
        z_san = self.bt.khu_dat.cot_san_m
        for k, (outer, holes) in enumerate(group_loops(self.storey_loops(base)), start=1):
            self.add(Element(
                id=f"NEN-{k}", ifc_class="IfcSlab", predefined="BASESLAB", name="Nền tầng 1", storey=tang[0].id,
                material=self.m("nen"), origin=(0.0, 0.0, z_san),
                items=[Extrusion(offset_loop(outer, -0.05), -z_san, self.m("nen"),
                                 holes=[offset_loop(h, -0.05) for h in holes])],
            ))
        for i in range(1, len(tang) + 1):
            below = self.footprint(tang[i - 1].id)
            above = self.footprint(tang[i].id) if i < len(tang) else []
            level = self.bt.top(tang[i - 1].id)
            storey = tang[i].id if i < len(tang) else tang[-1].id
            holes_extra = self.stair_holes(i)
            for k, (outer, holes) in enumerate(group_loops(self.storey_loops(below + above)), start=1):
                is_roof = i == len(tang)
                self.add(Element(
                    id=f"SAN-{storey}-{k}" if not is_roof else f"SAN-MAI-{k}", ifc_class="IfcSlab",
                    predefined="ROOF" if is_roof else "FLOOR",
                    name="Sàn mái" if is_roof else f"Sàn {tang[i].ten.lower()}", storey=storey,
                    material=self.m("san"), origin=(0.0, 0.0, round(level - t, 6)),
                    items=[Extrusion(outer, t, self.m("san"), holes=[*holes, *holes_extra])],
                ))

    def stair_holes(self, i: int) -> list[list[P2]]:
        """Lỗ sàn ở cao độ đỉnh tầng i−1 cho cầu thang đi từ tầng i−1 lên tầng i."""
        tang = self.bt.tang
        if i >= len(tang):
            return []
        out = []
        for p in self.bt.phong:
            if p.tang != tang[i - 1].id or p.loai != "thang":
                continue
            for q in self.bt.phong:
                if q.tang == tang[i].id and q.loai == "thang" and rects_overlap(rect(p.hcn), rect(q.hcn)):
                    x0, y0, x1, y1 = self.clear_rect(p)
                    out.append([(x0, y0), (x0, y1), (x1, y1), (x1, y0)])
                    break
        return out

    def clear_rect(self, p: Phong) -> Rect:
        """Phần lọt lòng của phòng: trừ bề dày tường bao hoặc nửa bề dày tường ngăn ở mỗi cạnh."""
        h = p.hcn
        loops = self.loops.get(p.tang, [])

        def inset(a: P2, b: P2) -> float:
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            return self.st.t_ext if point_on_loops(mid, loops) else self.st.t_int / 2

        return (
            round(h.x + inset((h.x, h.y), (h.x, h.y2)), 6),
            round(h.y + inset((h.x, h.y), (h.x2, h.y)), 6),
            round(h.x2 - inset((h.x2, h.y), (h.x2, h.y2)), 6),
            round(h.y2 - inset((h.x, h.y2), (h.x2, h.y2)), 6),
        )

    def roof_abutments(self, r) -> dict[str, bool]:
        """Cạnh nào của mái tựa vào khối cao hơn (khối còn tầng phía trên mái)."""
        above = self.bt.storey_index(r.tren_tang) + 1
        tall = [rect(k.hcn) for k in self.bt.khoi
                if self.bt.storey_index(k.tu_tang) <= above <= self.bt.storey_index(k.den_tang)]
        x0, y0, x1, y1 = rect(r.hcn)
        sides = {"trai": ("x", x0, y0, y1), "phai": ("x", x1, y0, y1), "truoc": ("y", y0, x0, x1),
                 "sau": ("y", y1, x0, x1)}
        out = {}
        for name, (axis, line, lo, hi) in sides.items():
            touch = False
            for k in tall:
                k_lo, k_hi, k_a, k_b = (k[1], k[3], k[0], k[2]) if axis == "x" else (k[0], k[2], k[1], k[3])
                if (abs(k_a - line) < 1e-6 or abs(k_b - line) < 1e-6) and min(hi, k_hi) - max(lo, k_lo) > 1e-6:
                    touch = True
            out[name] = touch
        return out

    def roofs(self) -> None:
        for r in self.bt.mai:
            v = r.vuon_m
            zp = self.bt.top(r.tren_tang)
            t = self.st.t_roof
            z_eave = zp + t - v * math.tan(math.radians(r.doc_deg))
            parts = hip_roof(r.hcn.x - v, r.hcn.y - v, r.hcn.x2 + v, r.hcn.y2 + v, z_eave, r.doc_deg, t)
            # cạnh tựa tường khối cao hơn: cắt mái đúng mặt tường, không vươn vào trong khối đó
            cuts = {"trai": (0, r.hcn.x, False), "phai": (0, r.hcn.x2, True), "truoc": (1, r.hcn.y, False),
                    "sau": (1, r.hcn.y2, True)}
            for side, abut in self.roof_abutments(r).items():
                if abut:
                    axis, value, below = cuts[side]
                    parts = {k: clip(m, axis, value, below) for k, m in parts.items()}
            self.add(Element(
                id=r.id, ifc_class="IfcRoof", predefined="HIP_ROOF", name="Mái chóp", storey=r.tren_tang,
                material=self.m("mai"),
                items=[MeshItem(parts["mat"], self.m("mai")), MeshItem(parts["diem"], self.m("diem_mai")),
                       MeshItem(parts["bung"], self.m("bung_mai"))],
                props={"doc_deg": r.doc_deg, "vuon_m": v},
            ))

    def columns(self) -> None:
        for c in self.bt.cot:
            z0 = self.bt.elevation(c.tang)
            h = self.bt.top(c.tang) - self.st.t_slab - z0
            self.add(Element(
                id=c.id, ifc_class="IfcColumn", predefined="COLUMN", name="Cột tròn", storey=c.tang,
                material=self.m("cot"), origin=(c.x, c.y, z0),
                items=[MeshItem(mesh, self.m(role)) for mesh, role in lib.classical_column(c.duong_kinh_m, h)],
                props={"duong_kinh_m": c.duong_kinh_m, "cao_m": round(h, 3)},
            ))

    def structure(self) -> None:
        """Khung BTCT tự sinh: móng, cột theo từng tầng, dầm dưới sàn, giằng móng (structure/frame.py)."""
        f, bt, conc = self.frame, self.bt, self.m("ket_cau")
        t1 = bt.tang[0].id
        tops = {m.column: round(m.z_bottom + m.thickness, 6) for m in f.footings}
        for m in f.footings:
            h = m.size / 2
            self.add(Element(
                id=m.id, ifc_class="IfcFooting", predefined="PAD_FOOTING", name=f"Móng đơn {_mm(m.size)}×{_mm(m.size)}",
                storey=t1, material=conc, origin=(m.x, m.y, m.z_bottom), group="ket_cau",
                items=[Extrusion([(-h, -h), (h, -h), (h, h), (-h, h)], m.thickness, conc)],
                props={"rong_m": m.size, "day_m": m.thickness, "cot": m.column},
            ))
        for c in f.columns:
            if c.round:
                continue
            for k, s in enumerate(c.storeys):
                z0 = tops[c.id] if k == 0 and c.id in tops else bt.elevation(s)
                z1 = bt.top(s) - self.st.t_slab
                hx, hy = c.bx / 2, c.by / 2
                self.add(Element(
                    id=f"{c.id}-{s}", ifc_class="IfcColumn", predefined="COLUMN",
                    name=f"Cột BTCT {_mm(c.bx)}×{_mm(c.by)}", storey=s, material=conc,
                    origin=(c.x, c.y, round(z0, 6)), group="ket_cau",
                    items=[Extrusion([(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)], round(z1 - z0, 6), conc)],
                    props={"b_m": c.bx, "h_m": c.by, "cot": c.id},
                ))
        for b in f.beams:
            u = unit(b.b[0] - b.a[0], b.b[1] - b.a[1])
            start = (b.a[0] + u[0] * b.cut_a, b.a[1] + u[1] * b.cut_a)
            w = b.width / 2
            giang = b.level == "mong"
            self.add(Element(
                id=b.id, ifc_class="IfcBeam", predefined="BEAM",
                name=("Giằng móng" if giang else "Dầm BTCT") + f" {_mm(b.width)}×{_mm(b.depth)}",
                storey=t1 if giang else b.level, material=conc, group="ket_cau",
                origin=(round(start[0], 6), round(start[1], 6), round(b.z_top - b.built_depth, 6)), xdir=u,
                items=[Extrusion([(0, -w), (b.clear, -w), (b.clear, w), (0, w)], b.built_depth, conc)],
                props={"b_m": b.width, "h_m": b.depth, "nhip_m": b.span, "loai": b.kind},
            ))

    def balcony(self, b: BanCong) -> None:
        z = self.bt.elevation(b.tang)
        r = rect(b.hcn)
        corners = [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]
        if b.co_san:
            ground = self.bt.storey_index(b.tang) == 0
            z0 = self.bt.khu_dat.cot_san_m if ground else z - self.st.t_slab
            self.add(Element(
                id=f"{b.id}-SAN", ifc_class="IfcSlab", predefined="FLOOR", name=f"Sàn {b.ten.lower()}",
                storey=b.tang, material=self.m("san_ngoai"), origin=(0.0, 0.0, round(z0, 6)),
                items=[Extrusion(corners, round(z - z0, 6), self.m("san_ngoai"))],
            ))
        else:  # sân thượng nằm trên sàn sẵn có: chỉ thêm lớp gạch lát ngoài trời
            self.add(Element(
                id=f"{b.id}-LAT", ifc_class="IfcCovering", predefined="FLOORING", name=f"Lát nền {b.ten.lower()}",
                storey=b.tang, material=self.m("san_ngoai"), origin=(0.0, 0.0, round(z, 6)),
                items=[Extrusion(corners, 0.02, self.m("san_ngoai"))],
            ))
        fp = self.footprint(b.tang)
        names = ["truoc", "phai", "sau", "trai"]
        edges = list(zip(corners, corners[1:] + corners[:1], strict=True))
        if b.canh_lan_can is not None:
            is_open = [n in b.canh_lan_can for n in names]
        else:
            is_open = [not _touches(e, fp) for e in edges]
        if b.lan_can == "khong" or not any(is_open):
            return
        inset = 0.12
        x0 = r[0] + (inset if is_open[3] else 0)
        x1 = r[2] - (inset if is_open[1] else 0)
        y0 = r[1] + (inset if is_open[0] else 0)
        y1 = r[3] - (inset if is_open[2] else 0)
        ic = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        paths = _open_runs(ic, is_open)
        parts = []
        for path in paths:
            parts += lib.balustrade(path, self.st.railing_h)
        self.add(Element(
            id=f"{b.id}-LC", ifc_class="IfcRailing", predefined="BALUSTRADE", name="Lan can con tiện",
            storey=b.tang, material=self.m("lan_can"), origin=(0.0, 0.0, z),
            items=[MeshItem(mesh, self.m(role)) for mesh, role in parts],
            props={"cao_m": self.st.railing_h, "khe_ho_m": lib.baluster_clear_gap(),
                   "dai_m": round(sum(polyline_length(pth) for pth in paths), 3)},
        ))
        if b.co_san and self.bt.storey_index(b.tang) > 0:
            plane = Frame((0.0, 0.0, z), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
            runs = _open_runs(corners, is_open)
            items = [MeshItem(sweep(self.st.profiles["tang"], path, False, plane), self.m("phao")) for path in runs]
            self.add(Element(
                id=f"{b.id}-PHAO", ifc_class="IfcCovering", predefined="MOLDING", name="Phào chỉ mép ban công",
                storey=b.tang, material=self.m("phao"), items=items,
                props={"dai_m": round(sum(polyline_length(r) for r in runs), 3)},
            ))

    def steps(self) -> None:
        for s in self.bt.bac:
            r = rect(s.hcn)
            parts = lib.entrance_steps(*r, s.huong_xuong, self.bt.khu_dat.cot_san_m)
            self.add(Element(
                id=s.id, ifc_class="IfcStair", predefined="STRAIGHT_RUN_STAIR", name="Bậc tam cấp",
                storey=self.bt.tang[0].id, material=self.m("bac"),
                items=[MeshItem(mesh, self.m(role)) for mesh, role in parts],
            ))

    def stairs(self) -> None:
        tang = self.bt.tang
        for i in range(len(tang) - 1):
            for p in self.bt.phong:
                if p.tang != tang[i].id or p.loai != "thang":
                    continue
                if not any(q.tang == tang[i + 1].id and q.loai == "thang" and rects_overlap(rect(p.hcn), rect(q.hcn))
                           for q in self.bt.phong):
                    continue
                x0, y0, x1, y1 = self.clear_rect(p)
                parts, info = lib.u_stair(x0, y0, x1, y1, tang[i].cao_m)
                self.add(Element(
                    id=f"CT-{p.id}", ifc_class="IfcStair", predefined="HALF_TURN_STAIR", name="Cầu thang chữ U",
                    storey=p.tang, material=self.m("cau_thang"), origin=(0.0, 0.0, self.bt.elevation(p.tang)),
                    items=[MeshItem(mesh, self.m(role)) for mesh, role in parts], props=info,
                ))

    def mouldings(self) -> None:
        tang = self.bt.tang
        prof = self.st.profiles
        roofed = {r.tren_tang for r in self.bt.mai}
        base = self.storey_loops(self.footprint(tang[0].id))
        if base:
            plane = Frame((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
            self.add(Element(
                id="PHAO-CHAN", ifc_class="IfcCovering", predefined="MOLDING", name="Phào chân tường",
                storey=tang[0].id, material=self.m("phao"),
                items=[MeshItem(sweep(prof["chan"], lp, True, plane), self.m("phao")) for lp in base],
                props={"dai_m": round(sum(polyline_length(lp, closed=True) for lp in base), 3)},
            ))
        for t in tang:
            loops = self.loops.get(t.id)
            if not loops:
                continue
            z = self.bt.top(t.id)
            key = "dinh" if t.id in roofed else "tang"
            plane = Frame((0.0, 0.0, z), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
            self.add(Element(
                id=f"PHAO-{t.id}", ifc_class="IfcCovering", predefined="MOLDING",
                name="Phào đỉnh tường" if key == "dinh" else "Phào tầng", storey=t.id, material=self.m("phao"),
                items=[MeshItem(sweep(prof[key], lp, True, plane), self.m("phao")) for lp in loops],
                props={"dai_m": round(sum(polyline_length(lp, closed=True) for lp in loops), 3)},
            ))

    def spaces(self) -> None:
        for p in self.bt.phong:
            r = rect(p.hcn)
            self.model.spaces.append(Space(
                id=p.id, name=p.ten, storey=p.tang, loai=p.loai,
                polygon=[(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])],
                z0=self.bt.elevation(p.tang),
                height=round(next(t.cao_m for t in self.bt.tang if t.id == p.tang) - self.st.t_slab, 6),
            ))
        for b in self.bt.ban_cong:
            r = rect(b.hcn)
            self.model.spaces.append(Space(
                id=b.id, name=b.ten, storey=b.tang, loai="ngoai_troi",
                polygon=[(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])],
                z0=self.bt.elevation(b.tang), height=2.4,
            ))


def _mm(v: float) -> int:
    return round(v * 1000)


def _local(origin: P2, u: P2, p: P2) -> P2:
    dx, dy = p[0] - origin[0], p[1] - origin[1]
    return (round(dx * u[0] + dy * u[1], 6), round(-dx * u[1] + dy * u[0], 6))


def _touches(edge: tuple[P2, P2], rects: list[Rect]) -> bool:
    """Cạnh ban công nằm sát khối nhà (trung điểm cạnh nằm trong hoặc trên biên một khối)."""
    (ax, ay), (bx, by) = edge
    mx, my = (ax + bx) / 2, (ay + by) / 2
    return any(r[0] - 1e-6 <= mx <= r[2] + 1e-6 and r[1] - 1e-6 <= my <= r[3] + 1e-6 for r in rects)


def _open_runs(corners: list[P2], is_open: list[bool]) -> list[list[P2]]:
    """Các đường gấp khúc nối các cạnh hở liên tiếp của hình chữ nhật (cạnh k đi từ góc k tới góc k+1)."""
    if all(is_open):
        return [[*corners, corners[0]]]
    start = next(k for k in range(4) if not is_open[k])
    runs: list[list[P2]] = []
    cur: list[P2] = []
    for j in range(1, 5):
        k = (start + j) % 4
        if is_open[k]:
            if not cur:
                cur = [corners[k]]
            cur.append(corners[(k + 1) % 4])
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return runs

