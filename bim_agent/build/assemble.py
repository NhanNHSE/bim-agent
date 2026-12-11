"""Bản thiết kế → mô hình trung gian: suy ra tường, sàn, lỗ mở và lắp cấu kiện từ thư viện.

Mọi bước tất định: thứ tự cấu kiện chỉ phụ thuộc thứ tự trong bản thiết kế và toạ độ.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from bim_agent.build.model import Element, Extrusion, Finding, MeshItem, Model, Opening, Space, Storey, unit
from bim_agent.design.check import footprint_rects, ramp_geometry, ramp_low_edge, rect
from bim_agent.design.findings import MucDo
from bim_agent.design.schema import BanCong, BanThietKe, Cua, Mai, Phong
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
    on_segment,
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
RAILING_PUBLIC = 1.1  # lan can công trình không phải nhà ở cao ít nhất 1,1 m
PARAPET_T = 0.11  # bề dày lan can tường lửng
ROOF_LAYER = 0.05  # lớp chống thấm, láng vữa trên sàn mái bằng
BASEMENT_SLAB = 0.3  # bản đáy tầng hầm (khớp FrameRules.basement_slab)
CAR_OPENING_H = 2.4  # cửa xe vào hầm ở chân dốc
BALCONY_TILE = 0.02  # lớp gạch lát trên sàn ban công treo
EPS = 1e-6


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


@dataclass(frozen=True)
class OpenEdge:
    """Đoạn đường bao không xây tường vì giáp phòng hở `room` (đoạn trên mặt ngoài, theo chiều đi của đường bao)."""

    room: str
    a: P2
    b: P2
    loop: int  # chỉ số đường bao trong tầng
    edge: int  # chỉ số cạnh trong đường bao
    from_corner: bool  # a là góc của đường bao
    to_corner: bool  # b là góc của đường bao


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
        self.open_edges: dict[str, list[OpenEdge]] = {}  # theo phòng hở, dùng cho lan can, luật lối đi
        self.open_runs: dict[str, list[tuple[P2, P2]]] = {}  # các đoạn không tường đã gộp, theo tầng
        self.railing_h = self.st.railing_h if bt.loai_cong_trinh == "nha_o" else max(self.st.railing_h, RAILING_PUBLIC)
        self.rooms = {p.id: p for p in bt.phong}
        self.frame: StructFrame = derive_frame(bt, self.st.t_ext, self.st.t_slab)

    # ───────────────────────── tiện ích ─────────────────────────

    def m(self, role: str) -> str:
        return self.st.mat(role)

    def ext_material(self, s: str) -> str:
        """Vật liệu tường ngoài của tầng s: tường hầm là bê tông; tầng ghi `vat_lieu_tuong` thì theo đó."""
        t = self.storey(s)
        if t.ham:
            return self.m("tuong_ham")
        return t.vat_lieu_tuong or self.m("tuong_ngoai")

    def storey(self, s: str):
        return next(t for t in self.bt.tang if t.id == s)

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
        self.open_railings()
        self.steps()
        self.ramps()
        self.stairs()
        self.lifts()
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
        t_ext, t_int = self.st.t_ext, self.st.t_int
        ext_mat = self.ext_material(s)
        open_rooms = [(p.id, rect(p.hcn)) for p in self.bt.phong if p.tang == s and p.ho is not None]
        self.open_edges[s], self.open_runs[s] = [], []
        for li, loop in enumerate(loops):
            inner = offset_loop(loop, t_ext)
            nk = len(loop)
            edges = [(loop[k], loop[(k + 1) % nk]) for k in range(nk)]
            spans = [_edge_open_spans(a, b, open_rooms) for a, b in edges]
            closed = [_closed_spans(math.dist(a, b), sp, t_int / 2) for (a, b), sp in zip(edges, spans, strict=True)]
            for k, (a, b) in enumerate(edges):
                ai, bi = inner[k], inner[(k + 1) % nk]
                u = unit(b[0] - a[0], b[1] - a[1])
                nrm = (-u[1], u[0])  # pháp tuyến vào trong nhà
                length = math.dist(a, b)
                prev_closed = any(c1 >= math.dist(*edges[k - 1]) - EPS for _, c1 in closed[k - 1])
                next_closed = any(c0 <= EPS for c0, _ in closed[(k + 1) % nk])
                for c0, c1 in closed[k]:
                    p = a if c0 <= EPS else _at(a, u, c0)
                    q = b if c1 >= length - EPS else _at(a, u, c1)
                    # góc đường bao giáp tường tiếp theo: cắt vát; đầu tường giáp đoạn hở: cắt vuông
                    pi = ai if c0 <= EPS and prev_closed else _at(p, nrm, t_ext)
                    qi = bi if c1 >= length - EPS and next_closed else _at(q, nrm, t_ext)
                    prof = [_local(p, u, x) for x in (p, q, qi, pi)]
                    n += 1
                    e = self.add(Element(
                        id=f"{s}-TN{n:02d}", ifc_class="IfcWall", predefined="SOLIDWALL",
                        name="Tường hầm" if self.storey(s).ham else "Tường bao",
                        storey=s, material=ext_mat, origin=(p[0], p[1], z0), xdir=u,
                        items=[Extrusion(prof, h, ext_mat)],
                        props={"day_m": t_ext, "dai_m": round(math.dist(p, q), 3)},
                    ))
                    refs.append(WallRef(e, "ngoai", p, q, t_ext, s))
                for o0, o1 in _complement(length, closed[k]):
                    self.open_runs[s].append((_at(a, u, o0), _at(a, u, o1)))
                for lo, hi, rid in spans[k]:
                    for c0, c1 in closed[k]:  # phần tường bao kéo dài sang đoạn hở
                        if c0 < lo < c1:
                            lo = c1
                        if c0 < hi < c1:
                            hi = c0
                    if hi - lo > EPS:
                        self.open_edges[s].append(OpenEdge(rid, _at(a, u, lo), _at(a, u, hi), li, k, lo <= EPS,
                                                           hi >= length - EPS))
        open_pairs = {frozenset((p.id, o)) for p in self.bt.phong if p.tang == s for o in p.mo_thong}
        segs = interior_boundaries(lab, open_pairs)
        trimmed = trim_interior(segs, loops, t_ext, t_int)
        t = t_int
        for k, (raw, seg) in enumerate(zip(segs, trimmed, strict=True), start=1):
            if self.open_runs[s]:  # đầu tường ngăn nằm giữa đoạn không tường: chạy tới tận mép ngoài
                ends = [r if _inside_runs(r, self.open_runs[s]) else x for r, x in ((raw.a, seg.a), (raw.b, seg.b))]
                seg = type(seg)(ends[0], ends[1])
            u = unit(seg.b[0] - seg.a[0], seg.b[1] - seg.a[1])
            length = math.dist(seg.a, seg.b)
            mat = ext_mat if any(_borders(raw.a, raw.b, r) for _, r in open_rooms) else self.m("tuong_trong")
            e = self.add(Element(
                id=f"{s}-TT{k:02d}", ifc_class="IfcWall", predefined="PARTITIONING", name="Tường ngăn",
                storey=s, material=mat, origin=(seg.a[0], seg.a[1], z0), xdir=u,
                items=[Extrusion([(0, -t / 2), (length, -t / 2), (length, t / 2), (0, t / 2)], h, mat)],
                props={"day_m": t, "dai_m": round(length, 3)},
            ))
            refs.append(WallRef(e, "trong", raw.a, raw.b, t, s))
        self.walls[s] = refs

    def on_open_edge(self, s: str, p: P2, slack: float = 0.0) -> bool:
        """Điểm p nằm trên một đoạn đường bao không xây tường của tầng s (nới mỗi đầu thêm `slack`)."""
        for a, b in self.open_runs.get(s, []):
            u = unit(b[0] - a[0], b[1] - a[1])
            along = (p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1]
            off = -(p[0] - a[0]) * u[1] + (p[1] - a[1]) * u[0]
            if abs(off) < EPS and -slack - EPS <= along <= math.dist(a, b) + slack + EPS:
                return True
        return False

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
        storefront = c.mau == "mat_kinh"
        rise = lib.rise_of(c.rong_m, ratio)
        rise = min(rise, c.cao_m - 0.3)
        outline = lib.opening_outline(c.rong_m, c.cao_m, rise)
        void = Opening(f"{c.id}-LO", origin, u, [Extrusion(
            outline, ref.t + 0.1, "", Frame((0.0, ref.t + 0.05, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))])
        ref.element.openings.append(void)
        if kind == "go":
            parts = lib.wood_door(c.rong_m, c.cao_m, rise, ref.t, exterior=ref.kind == "ngoai")
        elif kind == "thep":
            parts = lib.lift_door(c.rong_m, c.cao_m, ref.t)
        elif storefront:
            parts = lib.storefront(c.rong_m, c.cao_m, setback=0.05 if ref.kind == "ngoai" else (ref.t - 0.1) / 2)
        else:
            setback = 0.05 if ref.kind == "ngoai" else (ref.t - 0.07) / 2
            parts = lib.glazed_unit(c.rong_m, c.cao_m, rise, setback=setback)
        cls = "IfcWindow" if c.loai == "cua_so" else "IfcDoor"
        name = {"IfcWindow": "Cửa sổ", "IfcDoor": "Cửa đi"}[cls] + (" vòm" if rise > 0 else "")
        name = {"thep": "Cửa thang máy"}.get(kind, "Vách kính" if storefront else name)
        main = {"kinh": "khung_cua", "thep": "thang_may"}.get(kind, "canh_cua")
        self.add(Element(
            id=c.id, ifc_class=cls, predefined="WINDOW" if cls == "IfcWindow" else "DOOR", name=name,
            storey=p.tang, material=self.m(main), origin=origin, xdir=u, fills=void.id,
            items=[MeshItem(mesh, self.m(role)) for mesh, role in parts],
            props={"rong_m": c.rong_m, "cao_m": c.cao_m, "be_cua_m": c.sill, "mau": c.mau,
                   "tuong": ref.element.id, "tuong_bao": int(ref.kind == "ngoai")},
        ))
        if ref.kind == "ngoai" and "chi_cua" in self.st.profiles and kind != "thep" and not storefront:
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
        g = self.bt.ground_index
        # nền tầng 1: từ cốt sân lên ±0.00, nhô ra 5 cm làm chân nhà; phần nằm trên tầng hầm đã có sàn
        base = self.footprint(tang[g].id)
        basement = self.footprint(tang[g - 1].id) if g > 0 else []
        z_san = self.bt.khu_dat.cot_san_m
        loops = _difference_loops(base, basement) if basement else self.storey_loops(base)
        for k, (outer, holes) in enumerate(group_loops(loops), start=1):
            self.add(Element(
                id=f"NEN-{k}", ifc_class="IfcSlab", predefined="BASESLAB", name="Nền tầng 1", storey=tang[g].id,
                material=self.m("nen"), origin=(0.0, 0.0, z_san),
                items=[Extrusion(offset_loop(outer, -0.05), -z_san, self.m("nen"),
                                 holes=[offset_loop(h, -0.05) for h in holes])],
            ))
        if g > 0:  # bản đáy BTCT dưới tầng hầm thấp nhất
            z_h = self.bt.elevation(tang[0].id)
            for k, (outer, holes) in enumerate(group_loops(self.storey_loops(self.footprint(tang[0].id))), start=1):
                self.add(Element(
                    id=f"NEN-{tang[0].id}-{k}", ifc_class="IfcSlab", predefined="BASESLAB", name="Bản đáy hầm",
                    storey=tang[0].id, material=self.m("san"), origin=(0.0, 0.0, round(z_h - BASEMENT_SLAB, 6)),
                    items=[Extrusion(outer, BASEMENT_SLAB, self.m("san"), holes=holes)],
                ))
        for i in range(1, len(tang) + 1):
            below = self.footprint(tang[i - 1].id)
            # sàn ở ±0.00 trên tầng hầm chỉ phủ phần trên hầm: phần tầng 1 ngoài hầm đã có nền
            above = self.footprint(tang[i].id) if i < len(tang) and i != g else []
            level = self.bt.top(tang[i - 1].id)
            storey = tang[i].id if i < len(tang) else tang[-1].id
            holes_extra = self.shaft_holes(i)
            for k, (outer, holes) in enumerate(group_loops(self.storey_loops(below + above)), start=1):
                is_roof = i == len(tang)
                self.add(Element(
                    id=f"SAN-{storey}-{k}" if not is_roof else f"SAN-MAI-{k}", ifc_class="IfcSlab",
                    predefined="ROOF" if is_roof else "FLOOR",
                    name="Sàn mái" if is_roof else f"Sàn {tang[i].ten.lower()}", storey=storey,
                    material=self.m("san"), origin=(0.0, 0.0, round(level - t, 6)),
                    items=[Extrusion(outer, t, self.m("san"), holes=[*holes, *holes_extra])],
                ))

    def shaft_holes(self, i: int) -> list[list[P2]]:
        """Lỗ sàn ở cao độ đỉnh tầng i−1 cho cầu thang bộ và giếng thang máy đi từ tầng i−1 lên tầng i."""
        tang = self.bt.tang
        if i >= len(tang):
            return []
        out = []
        for loai in ("thang", "thang_may"):
            for p in self.bt.phong:
                if p.tang != tang[i - 1].id or p.loai != loai:
                    continue
                for q in self.bt.phong:
                    if q.tang == tang[i].id and q.loai == loai and rects_overlap(rect(p.hcn), rect(q.hcn)):
                        x0, y0, x1, y1 = self.clear_rect(p)
                        out.append([(x0, y0), (x0, y1), (x1, y1), (x1, y0)])
                        break
        return out

    def shaft_stacks(self, loai: str) -> list[list[Phong]]:
        """Các chồng phòng cùng loại (thang bộ, thang máy) nối nhau qua các tầng liền kề, từ dưới lên."""
        tang = [t.id for t in self.bt.tang]
        rooms = [p for p in self.bt.phong if p.loai == loai]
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
            if r.kieu == "bang":
                self.flat_roof(r)
                continue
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

    def flat_roof(self, r: Mai) -> None:
        """Mái bằng: lớp chống thấm trên sàn mái (trừ chỗ có khối cao hơn), tường chắn mái theo mép ngoài."""
        s = r.tren_tang
        i = self.bt.storey_index(s)
        z = self.bt.top(s)
        above = self.footprint(self.bt.tang[i + 1].id) if i + 1 < len(self.bt.tang) else []
        loops = _difference_loops([rect(r.hcn)], above)
        if not loops:
            return
        layer = self.m("mai_bang")
        self.add(Element(
            id=r.id, ifc_class="IfcRoof", predefined="FLAT_ROOF", name="Mái bằng", storey=s, material=layer,
            origin=(0.0, 0.0, z),
            items=[Extrusion(outer, ROOF_LAYER, layer, holes=holes) for outer, holes in group_loops(loops)],
            props={"tuong_chan_m": r.tuong_chan_m},
        ))
        h = r.tuong_chan_m
        if h <= 0:
            return
        # không xây dọc chỗ tựa vào khối cao hơn, hay chỗ giáp một mái bằng khác cùng tầng
        others = [rect(m.hcn) for m in self.bt.mai if m.kieu == "bang" and m.tren_tang == s and m.id != r.id]
        blockers = [("", b) for b in [*above, *others]]
        t = self.st.t_ext
        wall_mat = self.ext_material(s)
        parts: list[tuple] = []
        total = 0.0
        for li, loop in enumerate(loops):
            nk = len(loop)
            edges: list[OpenEdge] = []
            for k in range(nk):
                a, b = loop[k], loop[(k + 1) % nk]
                length = math.dist(a, b)
                u = unit(b[0] - a[0], b[1] - a[1])
                blocked = [(lo, hi) for lo, hi, _ in _edge_open_spans(a, b, blockers)]
                for lo, hi in _complement(length, blocked):
                    edges.append(OpenEdge(r.id, _at(a, u, lo), _at(a, u, hi), li, k, lo <= EPS, hi >= length - EPS))
                    total += hi - lo
            if not edges:
                continue
            if len(edges) == nk and all(e.from_corner and e.to_corner for e in edges):
                parts += lib.parapet(offset_loop(loop, t / 2), h, t, z, closed=True)
            else:
                for path in _chain_paths(loop, li, edges, t / 2):
                    parts += lib.parapet(path, h, t, z)
        if parts:
            self.add(Element(
                id=f"{r.id}-TC", ifc_class="IfcWall", predefined="PARAPET", name="Tường chắn mái", storey=s,
                material=wall_mat,
                items=[MeshItem(mesh, wall_mat if role == "tuong_ngoai" else self.m(role)) for mesh, role in parts],
                props={"cao_m": h, "day_m": t, "dai_m": round(total, 3)},
            ))

    def columns(self) -> None:
        for c in self.bt.cot:
            z0 = self.bt.elevation(c.tang)
            h = self.bt.top(c.tang) - self.st.t_slab - z0
            if c.mau == "vuong":
                self.add(Element(
                    id=c.id, ifc_class="IfcColumn", predefined="COLUMN", name="Cột vuông", storey=c.tang,
                    material=self.m("cot"), origin=(c.x, c.y, z0),
                    items=[MeshItem(mesh, self.m(role)) for mesh, role in lib.square_column(c.duong_kinh_m, h)],
                    props={"canh_m": c.duong_kinh_m, "cao_m": round(h, 3)},
                ))
                continue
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
                # cột ở mép phòng hở lộ ra ngoài: sơn như cột (vật liệu IFC vẫn là bê tông)
                exposed = self.on_open_edge(s, c.src, self.st.t_int / 2)
                look = self.m("cot") if exposed else conc
                self.add(Element(
                    id=f"{c.id}-{s}", ifc_class="IfcColumn", predefined="COLUMN",
                    name=f"Cột BTCT {_mm(c.bx)}×{_mm(c.by)}", storey=s, material=conc,
                    origin=(c.x, c.y, round(z0, 6)), group="ket_cau",
                    items=[Extrusion([(-hx, -hy), (hx, -hy), (hx, hy), (-hx, hy)], round(z1 - z0, 6), look)],
                    props={"b_m": c.bx, "h_m": c.by, "cot": c.id, **({"lo_ra": 1} if exposed else {})},
                ))
        for b in f.beams:
            u = unit(b.b[0] - b.a[0], b.b[1] - b.a[1])
            start = (b.a[0] + u[0] * b.cut_a, b.a[1] + u[1] * b.cut_a)
            w = b.width / 2
            giang = b.level == "mong"
            exposed = b.kind == "bien" and self.beam_exposed(b.a, b.b, b.level)
            look = self.m("cot") if exposed else conc
            self.add(Element(
                id=b.id, ifc_class="IfcBeam", predefined="BEAM",
                name=("Giằng móng" if giang else "Dầm BTCT") + f" {_mm(b.width)}×{_mm(b.depth)}",
                storey=t1 if giang else b.level, material=conc, group="ket_cau",
                origin=(round(start[0], 6), round(start[1], 6), round(b.z_top - b.built_depth, 6)), xdir=u,
                items=[Extrusion([(0, -w), (b.clear, -w), (b.clear, w), (0, w)], b.built_depth, look)],
                props={"b_m": b.width, "h_m": b.depth, "nhip_m": b.span, "loai": b.kind,
                       **({"lo_ra": 1} if exposed else {})},
            ))

    def balcony(self, b: BanCong) -> None:
        z = self.bt.elevation(b.tang)
        r = rect(b.hcn)
        corners = [(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])]
        g = self.bt.ground_index
        if b.co_san:
            ground = self.bt.storey_index(b.tang) == g
            z0 = self.bt.khu_dat.cot_san_m if ground else z - self.st.t_slab
            if ground:
                items = [Extrusion(corners, round(z - z0, 6), self.m("san_ngoai"))]
            else:  # sàn treo: thân sàn sơn như tường ngoài (thấy mặt dưới, mép), chỉ mặt trên lát gạch
                body = round(z - z0 - BALCONY_TILE, 6)
                items = [Extrusion(corners, body, self.m("tuong_ngoai")),
                         Extrusion(corners, BALCONY_TILE, self.m("san_ngoai"), Frame((0.0, 0.0, body)))]
            self.add(Element(
                id=f"{b.id}-SAN", ifc_class="IfcSlab", predefined="FLOOR", name=f"Sàn {b.ten.lower()}",
                storey=b.tang, material=self.m("san_ngoai"), origin=(0.0, 0.0, round(z0, 6)), items=items,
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
        self.add(self.railing(f"{b.id}-LC", b.tang, z, paths, b.lan_can))
        if b.co_san and self.bt.storey_index(b.tang) > g:
            plane = Frame((0.0, 0.0, z), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
            runs = _open_runs(corners, is_open)
            items = [MeshItem(sweep(self.st.profiles["tang"], path, False, plane), self.m("phao")) for path in runs]
            self.add(Element(
                id=f"{b.id}-PHAO", ifc_class="IfcCovering", predefined="MOLDING", name="Phào chỉ mép ban công",
                storey=b.tang, material=self.m("phao"), items=items,
                props={"dai_m": round(sum(polyline_length(r) for r in runs), 3)},
            ))

    def railing(self, eid: str, storey: str, z: float, paths: list[list[P2]], kind: str) -> Element:
        """Lan can theo kiểu (con tiện, song thép, tường lửng) dọc các đường gấp khúc, chân ở cao độ z."""
        h = self.railing_h
        if kind == "song_thep":
            parts = [x for pth in paths for x in lib.steel_railing(pth, h)]
            name, mat, pre = "Lan can song thép", self.m("lan_can_thep"), "GUARDRAIL"
            props: dict[str, float | int | str] = {"cao_m": h, "khe_ho_m": lib.steel_railing_gap()}
        elif kind == "tuong_lung":
            parts = [x for pth in paths for x in lib.parapet(pth, h, PARAPET_T)]
            name, mat, pre = "Lan can tường lửng", self.m("tuong_ngoai"), "GUARDRAIL"
            props = {"cao_m": h, "day_m": PARAPET_T}
        elif kind == "kinh":
            parts = [x for pth in paths for x in lib.glass_railing(pth, h)]
            name, mat, pre = "Lan can kính", self.m("lan_can_thep"), "GUARDRAIL"
            props = {"cao_m": h}
        else:
            parts = [x for pth in paths for x in lib.balustrade(pth, h)]
            name, mat, pre = "Lan can con tiện", self.m("lan_can"), "BALUSTRADE"
            props = {"cao_m": h, "khe_ho_m": lib.baluster_clear_gap()}
        props |= {"dai_m": round(sum(polyline_length(pth) for pth in paths), 3), "kieu": kind}
        return Element(
            id=eid, ifc_class="IfcRailing", predefined=pre, name=name, storey=storey, material=mat,
            origin=(0.0, 0.0, z), items=[MeshItem(mesh, self.m(role)) for mesh, role in parts], props=props,
        )

    def beam_exposed(self, a: P2, b: P2, s: str) -> bool:
        """Dầm biên (tim dầm lùi vào nửa bề dày tường) nằm trên một đoạn không tường của tầng s."""
        half = self.st.t_ext / 2
        horiz = abs(a[1] - b[1]) < EPS
        for p, q in self.open_runs.get(s, []):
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

    def open_railings(self) -> None:
        """Lan can dọc các cạnh không tường của phòng hở, từ tầng 2 trở lên (tầng 1 đi thẳng ra sân)."""
        for t in self.bt.tang[self.bt.ground_index + 1:]:
            edges = self.open_edges.get(t.id, [])
            for p in self.bt.phong:
                if p.tang != t.id or p.ho in (None, "khong"):
                    continue
                mine = [e for e in edges if e.room == p.id]
                if mine:
                    paths = self.railing_paths(t.id, mine, self.st.t_ext / 2)
                    self.add(self.railing(f"{p.id}-LC", t.id, self.bt.elevation(t.id), paths, p.ho))

    def railing_paths(self, s: str, edges: list[OpenEdge], d: float) -> list[list[P2]]:
        """Nối các đoạn không tường liền nhau qua góc thành đường gấp khúc, lùi vào trong khoảng d."""
        out: list[list[P2]] = []
        for li in sorted({e.loop for e in edges}):
            out += _chain_paths(self.loops[s][li], li, edges, d)
        return out

    def steps(self) -> None:
        for s in self.bt.bac:
            r = rect(s.hcn)
            parts = lib.entrance_steps(*r, s.huong_xuong, self.bt.khu_dat.cot_san_m)
            self.add(Element(
                id=s.id, ifc_class="IfcStair", predefined="STRAIGHT_RUN_STAIR", name="Bậc tam cấp",
                storey=self.bt.tang_1, material=self.m("bac"),
                items=[MeshItem(mesh, self.m(role)) for mesh, role in parts],
            ))

    def ramps(self) -> None:
        """Dốc xe xuống hầm: bản dốc và hai tường chắn; khoét cửa xe ở tường hầm chỗ chân dốc."""
        ups = {"truoc": (0.0, 1.0), "sau": (0.0, -1.0), "trai": (1.0, 0.0), "phai": (-1.0, 0.0)}
        for d in self.bt.doc_xe:
            run, drop, slope = ramp_geometry(self.bt, d)
            a, b = ramp_low_edge(d)
            width = math.dist(a, b)
            z_low, z_high = self.bt.elevation(d.tang), self.bt.khu_dat.cot_san_m
            parts = lib.ramp((a, b), ups[d.huong_xuong], run, z_high, z_low)
            self.add(Element(
                id=d.id, ifc_class="IfcRamp", predefined="STRAIGHT_RUN_RAMP", name="Dốc xe xuống hầm", storey=d.tang,
                material=self.m("doc_xe"), items=[MeshItem(mesh, self.m(role)) for mesh, role in parts],
                props={"doc_phan_tram": round(slope * 100, 2), "dai_m": round(run, 3), "rong_m": round(width, 3),
                       "dien_tich_m2": round(width * math.hypot(run, drop), 3)},
            ))
            ref = self.wall_on(d.tang, a, b)
            if ref is None:
                continue
            w = width - 2 * lib.RAMP_WALL
            h = min(CAR_OPENING_H, self.storey(d.tang).cao_m - self.st.t_slab - 0.3)
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            ref.element.openings.append(Opening(f"{d.id}-LO", (round(mid[0], 6), round(mid[1], 6), z_low), ref.u, [
                Extrusion(lib.opening_outline(w, h, 0.0), ref.t + 0.1, "",
                          Frame((0.0, ref.t + 0.05, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))]))

    def wall_on(self, s: str, a: P2, b: P2, kind: str = "ngoai") -> WallRef | None:
        """Tường (bao hoặc ngăn) của tầng s chứa trọn đoạn ab."""
        horizontal = abs(a[1] - b[1]) < EPS
        line = a[1] if horizontal else a[0]
        lo, hi = sorted((a[0], b[0]) if horizontal else (a[1], b[1]))
        for ref in self.walls.get(s, []):
            is_h = abs(ref.a[1] - ref.b[1]) < EPS
            if ref.kind != kind or is_h != horizontal or abs((ref.a[1] if is_h else ref.a[0]) - line) > EPS:
                continue
            wa, wb = sorted((ref.a[0], ref.b[0]) if is_h else (ref.a[1], ref.b[1]))
            if wa - EPS <= lo and hi <= wb + EPS:
                return ref
        return None

    def lifts(self) -> None:
        """Mỗi chồng phòng thang máy một thang máy (IfcTransportElement), cabin đặt ở tầng thấp nhất."""
        for stack in self.shaft_stacks("thang_may"):
            p = stack[0]
            x0, y0, x1, y1 = self.clear_rect(p)
            z0 = self.bt.elevation(p.tang)
            self.add(Element(
                id=f"TM-{p.id}", ifc_class="IfcTransportElement", predefined="ELEVATOR", name="Thang máy",
                storey=p.tang, material=self.m("thang_may"),
                items=[MeshItem(mesh, self.m(role)) for mesh, role in lib.lift_cabin(x0, y0, x1, y1, z0)],
                props={"so_tang": len(stack), "hanh_trinh_m": round(self.bt.elevation(stack[-1].tang) - z0, 3)},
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
        roofed = {r.tren_tang for r in self.bt.mai if r.kieu == "chop"}  # mái bằng: phào tầng ở cốt sàn mái
        base = self.storey_loops(self.footprint(self.bt.tang_1))
        if base:
            plane = Frame((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
            self.add(Element(
                id="PHAO-CHAN", ifc_class="IfcCovering", predefined="MOLDING", name="Phào chân tường",
                storey=self.bt.tang_1, material=self.m("phao"),
                items=[MeshItem(sweep(prof["chan"], lp, True, plane), self.m("phao")) for lp in base],
                props={"dai_m": round(sum(polyline_length(lp, closed=True) for lp in base), 3)},
            ))
        for t in tang:
            loops = self.loops.get(t.id)
            if not loops or t.ham:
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


def _at(p: P2, u: P2, d: float) -> P2:
    return (round(p[0] + u[0] * d, 6), round(p[1] + u[1] * d, 6))


def _edge_open_spans(a: P2, b: P2, rooms: list[tuple[str, Rect]]) -> list[tuple[float, float, str]]:
    """Các khoảng (theo khoảng cách từ a) của cạnh đường bao ab nằm sát một phòng hở, kèm id phòng."""
    horiz = abs(a[1] - b[1]) < EPS
    out = []
    for rid, r in rooms:
        if horiz:
            if not (abs(r[1] - a[1]) < EPS or abs(r[3] - a[1]) < EPS):
                continue
            lo, hi = max(min(a[0], b[0]), r[0]), min(max(a[0], b[0]), r[2])
            start, sign = a[0], 1.0 if b[0] > a[0] else -1.0
        else:
            if not (abs(r[0] - a[0]) < EPS or abs(r[2] - a[0]) < EPS):
                continue
            lo, hi = max(min(a[1], b[1]), r[1]), min(max(a[1], b[1]), r[3])
            start, sign = a[1], 1.0 if b[1] > a[1] else -1.0
        if hi - lo > EPS:
            d0, d1 = sorted(((lo - start) * sign, (hi - start) * sign))
            out.append((round(d0, 6), round(d1, 6), rid))
    return sorted(out)


def _complement(length: float, spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out, cur = [], 0.0
    for lo, hi in sorted(spans):
        if lo - cur > EPS:
            out.append((cur, lo))
        cur = max(cur, hi)
    if length - cur > EPS:
        out.append((cur, length))
    return out


def _closed_spans(length: float, opens: list[tuple[float, float, str]], extend: float) -> list[tuple[float, float]]:
    """Các khoảng xây tường bao của một cạnh: phần còn lại ngoài các khoảng hở. Đầu tường giáp khoảng hở (không phải
    góc) kéo dài thêm `extend` (nửa bề dày tường ngăn) để che kín đầu tường ngăn ở đó."""
    closed = _complement(length, [(lo, hi) for lo, hi, _ in opens])
    return [(c0 if c0 <= EPS else max(0.0, c0 - extend), c1 if c1 >= length - EPS else min(length, c1 + extend))
            for c0, c1 in closed]


def _inside_runs(p: P2, runs: list[tuple[P2, P2]]) -> bool:
    """p nằm hẳn bên trong (không ở hai đầu) một đoạn không tường."""
    return any(on_segment(p, a, b, strict=True) for a, b in runs)


def _borders(a: P2, b: P2, r: Rect) -> bool:
    """Đoạn tường ngăn ab chạy dọc một cạnh của hình chữ nhật r (có phần chung dài hơn 0)."""
    if abs(a[1] - b[1]) < EPS:
        on = abs(r[1] - a[1]) < EPS or abs(r[3] - a[1]) < EPS
        return on and min(max(a[0], b[0]), r[2]) - max(min(a[0], b[0]), r[0]) > EPS
    on = abs(r[0] - a[0]) < EPS or abs(r[2] - a[0]) < EPS
    return on and min(max(a[1], b[1]), r[3]) - max(min(a[1], b[1]), r[1]) > EPS


def _joins(prev: OpenEdge, nxt: OpenEdge, nk: int) -> bool:
    """Đoạn nxt nối tiếp đoạn prev qua một góc của đường bao."""
    return prev.to_corner and nxt.from_corner and nxt.edge == (prev.edge + 1) % nk


def _difference_loops(a: list[Rect], b: list[Rect]) -> list[Loop]:
    """Đường bao của phần thuộc các hình chữ nhật a mà không thuộc b."""
    g = Grid([*a, *b])
    cells = union_cells(g, a) - union_cells(g, b)
    return loops_from_cells(g, cells) if cells else []


def _chain_paths(loop: Loop, li: int, edges: list[OpenEdge], d: float) -> list[list[P2]]:
    """Nối các đoạn liền nhau qua góc của đường bao `loop` (chỉ số li) thành đường gấp khúc, lùi vào trong khoảng d."""
    nk = len(loop)
    off = offset_loop(loop, d)
    chains: list[tuple[list[P2], OpenEdge, OpenEdge]] = []  # (đường, đoạn đầu, đoạn cuối)
    for e in sorted((e for e in edges if e.loop == li), key=lambda e: (e.edge, math.dist(loop[e.edge], e.a))):
        u = unit(e.b[0] - e.a[0], e.b[1] - e.a[1])
        nrm = (-u[1], u[0])
        start = off[e.edge] if e.from_corner else _at(e.a, nrm, d)
        end = off[(e.edge + 1) % nk] if e.to_corner else _at(e.b, nrm, d)
        if chains and _joins(chains[-1][2], e, nk):
            path, first, _ = chains[-1]
            chains[-1] = ([*path, end], first, e)
        else:
            chains.append(([start, end], e, e))
    if len(chains) > 1 and _joins(chains[-1][2], chains[0][1], nk):
        path, first, _ = chains.pop()
        chains[0] = ([*path, *chains[0][0][1:]], first, chains[0][2])
    return [c[0] for c in chains]
