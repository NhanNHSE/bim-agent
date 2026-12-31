"""Bản thiết kế → mô hình trung gian: suy ra tường, sàn, lỗ mở và lắp cấu kiện từ thư viện.

Mọi bước tất định: thứ tự cấu kiện chỉ phụ thuộc thứ tự trong bản thiết kế và toạ độ.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from bim_agent.build import facade
from bim_agent.build import steel as stl
from bim_agent.build.model import Element, Extrusion, Finding, MeshItem, Model, Opening, Space, Storey, unit
from bim_agent.design.check import (
    crane_rails,
    face_segment,
    footprint_rects,
    ramp_geometry,
    ramp_low_edge,
    rect,
)
from bim_agent.design.findings import MucDo
from bim_agent.design.schema import Bac, BanCong, BanThietKe, Cua, Mai, Phong
from bim_agent.geometry import roof as curved
from bim_agent.geometry.mesh import P2, Frame, Mesh, box, clip, hip_roof, sweep
from bim_agent.geometry.plan import (
    Grid,
    Loop,
    Rect,
    area,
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
RAILING_APARTMENT = 1.4  # lan can ban công, lô gia nhà chung cư cao ít nhất 1,4 m (QCVN 04:2021/BXD mục 2.2.12)
PRIMARY_RISER, PRIMARY_SLOPE = 0.15, 23.0  # cầu thang trường tiểu học: bậc ≤ 150 mm, dốc 22–24° (TCVN 8793 mục 5.1.9)
MONITOR_INSET = 8.0  # cửa trời lùi vào từ đầu hồi khi không tìm được hàng cột ngang (TCVN 4604 mục 4.2.7: một bước cột)
PARAPET_T = 0.11  # bề dày lan can tường lửng
ROOF_LAYER = 0.05  # lớp chống thấm, láng vữa trên sàn mái bằng
BASEMENT_SLAB = 0.3  # bản đáy tầng hầm (khớp FrameRules.basement_slab)
CAR_OPENING_H = 2.4  # cửa xe vào hầm ở chân dốc
BALCONY_TILE = 0.02  # lớp gạch lát trên sàn ban công treo
GARDEN_WALK = 1.2  # vườn trên mái: lối đi lát giữa tường chắn mái (hay khối đứng trên mái) và thảm cỏ
GRASS_T = 0.15  # lớp đất trồng và cỏ
PLANTER = (2.4, 0.6, 0.45)  # bồn cây: dài, rộng, cao
PLANTER_GAP = 2.4  # khoảng hở giữa hai bồn cây cạnh nhau
PLANTER_CLEAR = 0.6  # bồn cây cách góc thảm cỏ
HEDGE_H = 0.5  # cây bụi xén cao hơn miệng bồn
EPS = 1e-6


@dataclass
class WallRef:
    element: Element
    kind: str  # "ngoai" | "trong"
    a: P2  # tường bao: đầu đoạn trên mặt ngoài; tường ngăn: đầu đoạn trên tim tường
    b: P2
    t: float
    storey: str
    # tường nhiều lớp theo chiều cao (khung thép: chân gạch rồi tôn ốp): (cấu kiện, cao độ chân, cao độ đỉnh); lỗ cửa
    # khoét mọi lớp mà nó cắt qua
    parts: list[tuple[Element, float, float]] = field(default_factory=list)

    @property
    def u(self) -> P2:
        return unit(self.b[0] - self.a[0], self.b[1] - self.a[1])


@dataclass
class Clad:
    """Một tấm tôn ốp tường (để đặt xà gồ tường, tránh lỗ cửa)."""

    element: Element
    a: P2  # đầu đoạn trên mặt ngoài
    b: P2
    z0: float
    z1: float
    storey: str
    opens: list[tuple[float, float, float, float]] = field(default_factory=list)  # (x0, x1, z0, z1) dọc đoạn

    @property
    def u(self) -> P2:
        return unit(self.b[0] - self.a[0], self.b[1] - self.a[1])


@dataclass
class GlassRun:
    """Đoạn mặt nhà thay tường bằng vách kính treo (trên mép khối, theo chiều đi của đường bao), ở một tầng."""

    vach: str  # id vách kính
    storey: str
    a: P2
    b: P2
    doors: list[tuple[float, float, float]] = field(default_factory=list)  # (x0, x1, đỉnh cửa) dọc đoạn

    @property
    def u(self) -> P2:
        return unit(self.b[0] - self.a[0], self.b[1] - self.a[1])

    @property
    def length(self) -> float:
        return math.dist(self.a, self.b)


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
            paving=self.st.roles.get("san_truoc"),
        )
        self.walls: dict[str, list[WallRef]] = {}
        self.loops: dict[str, list[Loop]] = {}
        self.open_edges: dict[str, list[OpenEdge]] = {}  # theo phòng hở, dùng cho lan can, luật lối đi
        self.open_runs: dict[str, list[tuple[P2, P2]]] = {}  # các đoạn không tường đã gộp, theo tầng
        self.glass_runs: dict[str, list[GlassRun]] = {}  # các đoạn vách kính treo, theo tầng
        floor_rail = {"nha_o": 0.0, "chung_cu": RAILING_APARTMENT}.get(bt.loai_cong_trinh, RAILING_PUBLIC)
        self.railing_h = max(self.st.railing_h, floor_rail)
        self.rooms = {p.id: p for p in bt.phong}
        self.wood = self.st.frame == "go"  # khung gỗ: cột tròn kê chân tảng, xà gỗ (gói truyền thống)
        self.steel = self.st.frame == "thep"  # khung thép chữ I, tường chân gạch ốp tôn (nhà xưởng)
        self.clads: list[Clad] = []
        self.wall_n: dict[str, int] = {}  # số thứ tự tường bao theo tầng
        self.roof_free: dict[str, tuple[bool, bool, bool, bool]] = {}  # mái tôn: phía nào không giáp mái/khối khác
        self.frame: StructFrame = derive_frame(bt, self.st.t_ext, self.st.t_slab,
                                               wood_d=self.st.wood_d if self.wood else None)
        self.metal: dict[str, stl.MetalRoof] = {r.id: self.metal_roof(r) for r in bt.mai if r.kieu == "ton"}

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
        self.curtain_walls()
        self.fins()
        self.slabs()
        self.roofs()
        self.columns()
        self.structure()
        self.girts()
        self.cranes()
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
        refs: list[WallRef] = []
        t_ext, t_int = self.st.t_ext, self.st.t_int
        open_rooms = [(p.id, rect(p.hcn)) for p in self.bt.phong if p.tang == s and p.ho is not None]
        khoi = {k.id: k for k in self.bt.khoi}
        faces = [(vk.id, face_segment(khoi[vk.khoi], vk.canh)) for vk in self.bt.vach_kinh
                 if s in self.bt.face_storeys(vk)]
        halls = self.halls_at(s)
        self.open_edges[s], self.open_runs[s], self.glass_runs[s] = [], [], []
        for li, loop in enumerate(loops):
            inner = offset_loop(loop, t_ext)
            nk = len(loop)
            edges = [(loop[k], loop[(k + 1) % nk]) for k in range(nk)]
            spans = [_edge_open_spans(a, b, open_rooms) for a, b in edges]
            glass = [_edge_face_spans(a, b, faces) for a, b in edges]
            closed = [_closed_spans(math.dist(a, b), sp + gl, t_int / 2)
                      for (a, b), sp, gl in zip(edges, spans, glass, strict=True)]
            for k, (a, b) in enumerate(edges):
                ai, bi = inner[k], inner[(k + 1) % nk]
                u = unit(b[0] - a[0], b[1] - a[1])
                nrm = (-u[1], u[0])  # pháp tuyến vào trong nhà
                length = math.dist(a, b)
                prev_closed = any(c1 >= math.dist(*edges[k - 1]) - EPS for _, c1 in closed[k - 1])
                next_closed = any(c0 <= EPS for c0, _ in closed[(k + 1) % nk])
                hall_spans = _edge_face_spans(a, b, [(hk.id, seg) for hk in halls for seg in _rect_edges(hk)])
                for c0, c1 in closed[k]:
                    for w0, w1, hid in _split_spans(c0, c1, hall_spans):
                        hall = next((hk for hk in halls if hk.id == hid), None) if hid else None
                        if hall is not None and hall.tu_tang != s:
                            continue  # tường bao khối thông tầng đã dựng liền một mạch ở tầng thấp nhất của khối
                        p = a if w0 <= EPS else _at(a, u, w0)
                        q = b if w1 >= length - EPS else _at(a, u, w1)
                        # góc đường bao giáp tường tiếp theo: cắt vát; đầu tường giáp đoạn hở: cắt vuông
                        pi = ai if w0 <= EPS and prev_closed else _at(p, nrm, t_ext)
                        qi = bi if w1 >= length - EPS and next_closed else _at(q, nrm, t_ext)
                        top = hall.den_tang if hall is not None else s
                        z_top = self.wall_top(top, p, q)
                        ref = self.ext_wall(s, p, q, pi, qi, u, z0, z_top)
                        if hall is None:
                            refs.append(ref)
                        else:  # cửa ở mọi tầng của khối thông tầng tìm thấy tường này
                            for t in self.bt.tang[self.bt.storey_index(hall.tu_tang):
                                                  self.bt.storey_index(hall.den_tang) + 1]:
                                (refs if t.id == s else self.walls.setdefault(t.id, [])).append(ref)
                gaps = _complement(length, closed[k])
                for o0, o1 in gaps:
                    self.open_runs[s].append((_at(a, u, o0), _at(a, u, o1)))
                for lo, hi, vid in glass[k]:
                    for o0, o1 in gaps:
                        g0, g1 = max(lo, o0), min(hi, o1)
                        if g1 - g0 > EPS:
                            self.glass_runs[s].append(GlassRun(vid, s, _at(a, u, g0), _at(a, u, g1)))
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
        h = round(self.bt.top(s) - self.st.t_slab - z0, 6)
        ext_mat = self.ext_material(s)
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
        self.walls.setdefault(s, []).extend(refs)

    def halls_at(self, s: str) -> list:
        """Các khối thông tầng có mặt ở tầng s."""
        i = self.bt.storey_index(s)
        return [k for k in self.bt.khoi if k.thong_tang
                and self.bt.storey_index(k.tu_tang) <= i <= self.bt.storey_index(k.den_tang)]

    def ton_over(self, s: str, p: P2, q: P2) -> stl.MetalRoof | None:
        """Mái tôn đặt trên đỉnh tầng s phủ đoạn tường pq (cả hai đầu nằm trong hoặc trên mép mái)."""
        for r in self.bt.mai:
            if r.kieu == "ton" and r.tren_tang == s:
                x0, y0, x1, y1 = rect(r.hcn)
                if all(x0 - EPS <= v[0] <= x1 + EPS and y0 - EPS <= v[1] <= y1 + EPS for v in (p, q)):
                    return self.metal[r.id]
        return None

    def wall_top(self, s: str, p: P2, q: P2) -> float:
        """Cao độ đỉnh tường tầng s: dưới đáy sàn tầng trên, hoặc lên tới mặt dưới tôn khi mái tôn đặt thẳng trên
        tường (không có sàn mái)."""
        roof = self.ton_over(s, p, q)
        if roof is not None:
            return roof.z0
        return round(self.bt.top(s) - self.st.t_slab, 6)

    def ext_wall(self, s: str, p: P2, q: P2, pi: P2, qi: P2, u: P2, z0: float, z_top: float) -> WallRef:
        """Một đoạn tường bao từ cao độ z0 lên z_top: tường xây, hoặc (khung thép) chân gạch rồi tôn sóng ốp."""
        t_ext = self.st.t_ext
        ext_mat = self.ext_material(s)
        name = "Tường hầm" if self.storey(s).ham else "Tường bao"
        self.wall_n[s] = n = self.wall_n.get(s, 0) + 1
        prof = [_local(p, u, x) for x in (p, q, qi, pi)]
        props = {"day_m": t_ext, "dai_m": round(math.dist(p, q), 3)}
        if not self.steel or self.storey(s).ham:
            e = self.add(Element(
                id=f"{s}-TN{n:02d}", ifc_class="IfcWall", predefined="SOLIDWALL", name=name, storey=s,
                material=ext_mat, origin=(p[0], p[1], z0), xdir=u,
                items=[Extrusion(prof, round(z_top - z0, 6), ext_mat)], props=props,
            ))
            return WallRef(e, "ngoai", p, q, t_ext, s)
        parts: list[tuple[Element, float, float]] = []
        brick = self.st.brick_h if s == self.bt.tang_1 else 0.0
        brick = min(brick, z_top - z0)
        if brick > EPS:
            e = self.add(Element(
                id=f"{s}-TN{n:02d}", ifc_class="IfcWall", predefined="SOLIDWALL", name="Tường gạch chân", storey=s,
                material=ext_mat, origin=(p[0], p[1], z0), xdir=u, items=[Extrusion(prof, round(brick, 6), ext_mat)],
                props={**props, "cao_m": round(brick, 3)},
            ))
            parts.append((e, z0, round(z0 + brick, 6)))
        zc = round(z0 + brick, 6)
        if z_top - zc > EPS:
            mat = self.m("ton_tuong")
            length = math.dist(p, q)
            clad = [(0.0, 0.0), (length, 0.0), (length, stl.CLAD_T), (0.0, stl.CLAD_T)]
            c = self.add(Element(
                id=f"{s}-OT{n:02d}", ifc_class="IfcCovering", predefined="CLADDING", name="Tôn sóng ốp tường",
                storey=s, material=mat, origin=(p[0], p[1], zc), xdir=u,
                items=[Extrusion(clad, round(z_top - zc, 6), mat)],
                props={"dai_m": round(length, 3), "cao_m": round(z_top - zc, 3),
                       "dien_tich_m2": round(length * (z_top - zc), 3)},
            ))
            parts.append((c, zc, round(z_top, 6)))
            self.clads.append(Clad(c, p, q, zc, round(z_top, 6), s))
        return WallRef(parts[0][0], "ngoai", p, q, t_ext, s, parts)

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
        if ref is None and self.glass_door(c, p, centre):
            return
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
        host = self.cut_layers(ref, void, z, z + c.cao_m, centre, c.rong_m)
        if c.mau == "buc_ban":
            parts = lib.panel_door(c.rong_m, c.cao_m, ref.t, exterior=ref.kind == "ngoai")
        elif kind == "cuon":
            parts = lib.roller_door(c.rong_m, c.cao_m, ref.t)
        elif kind == "go":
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
        name = "Cửa bức bàn" if c.mau == "buc_ban" else "Cửa cuốn thép" if kind == "cuon" else name
        main = {"kinh": "khung_cua", "thep": "thang_may", "cuon": "cua_cuon"}.get(kind, "canh_cua")
        self.add(Element(
            id=c.id, ifc_class=cls, predefined="WINDOW" if cls == "IfcWindow" else "DOOR", name=name,
            storey=p.tang, material=self.m(main), origin=origin, xdir=u, fills=void.id,
            items=[MeshItem(mesh, self.m(role)) for mesh, role in parts],
            props={"rong_m": c.rong_m, "cao_m": c.cao_m, "be_cua_m": c.sill, "mau": c.mau,
                   "tuong": host.id, "tuong_bao": int(ref.kind == "ngoai")},
        ))
        if ref.kind == "ngoai" and "chi_cua" in self.st.profiles and kind not in ("thep", "cuon") and not storefront:
            sur = lib.surround(c.rong_m, c.cao_m, rise, self.st.profiles["chi_cua"], sill=c.loai == "cua_so")
            # chỉ chạy quanh lỗ trừ cạnh dưới; cửa sổ có thêm bậu dưới
            run = polyline_length(outline, closed=True) - (0.0 if c.loai == "cua_so" else c.rong_m)
            self.add(Element(
                id=f"CHI-{c.id}", ifc_class="IfcCovering", predefined="MOLDING", name="Phào chỉ quanh cửa",
                storey=p.tang, material=self.m("phao"), origin=origin, xdir=u,
                items=[MeshItem(mesh, self.m(role)) for mesh, role in sur], props={"dai_m": round(run, 3)},
            ))

    def cut_layers(self, ref: WallRef, void: Opening, z0: float, z1: float, centre: P2, width: float) -> Element:
        """Khoét lỗ cửa qua mọi lớp tường mà cửa cắt qua (chân gạch, tôn ốp); trả về lớp mà cửa lấp vào."""
        layers = ref.parts or [(ref.element, -math.inf, math.inf)]
        hit = [e for e, a, b in layers if min(z1, b) - max(z0, a) > EPS] or [layers[0][0]]
        for j, e in enumerate(hit):
            e.openings.append(void if j == 0 else Opening(f"{void.id}{j + 1}", void.origin, void.xdir, void.items))
        u = ref.u
        d = (centre[0] - ref.a[0]) * u[0] + (centre[1] - ref.a[1]) * u[1]
        for cl in self.clads:
            if cl.element in hit:
                cl.opens.append((d - width / 2, d + width / 2, z0, z1))
        return hit[0]

    def glass_door(self, c: Cua, p: Phong, centre: P2) -> bool:
        """Cửa đi nằm trên một đoạn vách kính treo: lắp khung cửa kính thẳng vào vách (không khoét tường)."""
        if c.loai != "cua_di":
            return False
        for run in self.glass_runs.get(p.tang, []):
            u = run.u
            d = (centre[0] - run.a[0]) * u[0] + (centre[1] - run.a[1]) * u[1]
            off = -(centre[0] - run.a[0]) * u[1] + (centre[1] - run.a[1]) * u[0]
            if abs(off) > EPS or not (c.rong_m / 2 + 0.05 <= d + EPS and d + c.rong_m / 2 + 0.05 <= run.length + EPS):
                continue
            top = c.sill + c.cao_m
            room = self.storey(p.tang).cao_m - facade.SPANDREL - facade.TRANSOM
            if top > room + EPS:
                self.finding("loi", "cua_qua_cao", f"cửa {c.id} cao tới {top:g} m, vượt phần kính của vách kính "
                             f"{run.vach} (tối đa {room:g} m trên sàn)".replace(".", ","), c.id)
                return True
            run.doors.append((round(d - c.rong_m / 2, 6), round(d + c.rong_m / 2, 6), round(top, 6)))
            z = self.bt.elevation(p.tang) + c.sill
            parts = lib.glazed_unit(c.rong_m, c.cao_m, 0.0, setback=-facade.DOOR_SETBACK)
            self.add(Element(
                id=c.id, ifc_class="IfcDoor", predefined="DOOR", name="Cửa đi kính", storey=p.tang,
                material=self.m("khung_vach"), origin=(round(centre[0], 6), round(centre[1], 6), round(z, 6)), xdir=u,
                items=[MeshItem(mesh, self.m("khung_vach" if role == "khung_cua" else role)) for mesh, role in parts],
                props={"rong_m": c.rong_m, "cao_m": c.cao_m, "be_cua_m": c.sill, "mau": c.mau, "vach_kinh": run.vach,
                       "tuong_bao": 1},
            ))
            return True
        return False

    def curtain_walls(self) -> None:
        """Mỗi vách kính, mỗi tầng một IfcCurtainWall; đố (IfcMember) và tấm kính (IfcPlate) gộp vào nó."""
        o_rong = {v.id: v.o_rong_m for v in self.bt.vach_kinh}
        kinds = {"doc": ("IfcMember", "MULLION", "khung_vach", "Đố dọc", "D"),
                 "ngang": ("IfcMember", "MEMBER", "khung_vach", "Đố ngang", "N"),
                 "kinh": ("IfcPlate", "CURTAIN_PANEL", "kinh_vach", "Tấm kính", "K"),
                 "bang": ("IfcPlate", "SHEET", "kinh_mo", "Kính mờ che đầu sàn", "B")}
        for t in self.bt.tang:
            groups: dict[str, list[GlassRun]] = {}
            for r in self.glass_runs.get(t.id, []):
                groups.setdefault(r.vach, []).append(r)
            z0, h = self.bt.elevation(t.id), t.cao_m
            for vid, runs in groups.items():
                cid = f"{vid}-{t.id}"
                length = round(sum(r.length for r in runs), 3)
                self.add(Element(
                    id=cid, ifc_class="IfcCurtainWall", predefined="NOTDEFINED", name="Vách kính treo", storey=t.id,
                    material=self.m("khung_vach"), items=[], origin=(runs[0].a[0], runs[0].a[1], z0), xdir=runs[0].u,
                    props={"vach_kinh": vid, "dai_m": length, "cao_m": h, "dien_tich_m2": round(length * h, 3),
                           "o_rong_m": o_rong[vid]},
                ))
                count: dict[str, int] = {}
                for r in runs:
                    for pc in facade.curtain_layout(r.length, h, o_rong[vid], r.doors):
                        cls, pre, role, name, tag = kinds[pc.kind]
                        count[tag] = count.get(tag, 0) + 1
                        mat = self.m(role)
                        self.add(Element(
                            id=f"{cid}-{tag}{count[tag]:03d}", ifc_class=cls, predefined=pre, name=name, storey=t.id,
                            material=mat, origin=(r.a[0], r.a[1], z0), xdir=r.u, parent=cid,
                            items=[Extrusion(facade.piece_profile(pc), round(pc.z1 - pc.z0, 6), mat,
                                             Frame((0.0, 0.0, pc.z0)))],
                            props={"rong_m": round(pc.x1 - pc.x0, 3), "cao_m": round(pc.z1 - pc.z0, 3)},
                        ))

    def fins(self) -> None:
        """Mỗi lam một IfcShadingDevice: các lam nhôm dọc cách đều trên mặt nhà, chạy suốt từ chân tầng đầu tới đỉnh
        tầng cuối. Mặt có vách kính thì lam đứng ngoài đố; đoạn mặt bị khối khác che (không nằm trên đường bao) thì
        bỏ."""
        khoi = {k.id: k for k in self.bt.khoi}
        for lam in self.bt.lam:
            span = self.bt.face_storeys(lam)
            if lam.khoi not in khoi or not span:
                continue
            a, b = face_segment(khoi[lam.khoi], lam.canh)
            if lam.canh in ("sau", "trai"):  # đi theo chiều đường bao (ngược kim đồng hồ): mặt ngoài ở y âm
                a, b = b, a
            u = unit(b[0] - a[0], b[1] - a[1])
            length = math.dist(a, b)
            glass = any(v.khoi == lam.khoi and v.canh == lam.canh and set(self.bt.face_storeys(v)) & set(span)
                        for v in self.bt.vach_kinh)
            y0 = -facade.CW_OUT if glass else 0.0
            xs = [x for x in facade.fin_positions(length, lam.buoc_m, facade.FIN_T)
                  if all(point_on_loops(_at(a, u, x), self.loops.get(s, [])) for s in span)]
            if not xs:
                continue
            z0 = self.bt.elevation(span[0])
            h = round(self.bt.top(span[-1]) - z0, 6)
            mat = self.m("lam")
            self.add(Element(
                id=lam.id, ifc_class="IfcShadingDevice", predefined="USERDEFINED", object_type="LOUVER",
                name="Lam nhôm dọc", storey=span[0], material=mat, origin=(a[0], a[1], z0), xdir=u,
                items=[Extrusion(facade.fin_profile(x, y0, lam.sau_m), h, mat) for x in xs],
                props={"so_lam": len(xs), "buoc_m": lam.buoc_m, "sau_m": lam.sau_m, "cao_m": round(h, 3),
                       "dai_m": round(length, 3)},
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
            # lòng khối thông tầng không có sàn ở giữa; sàn lửng là khối thường chồng trong lòng nó
            hall = {k.id for k in self.bt.khoi if k.thong_tang and self.active(k, i - 1) and self.active(k, i)}
            below = [rect(k.hcn) for k in self.bt.khoi if self.active(k, i - 1) and k.id not in hall]
            # sàn ở ±0.00 trên tầng hầm chỉ phủ phần trên hầm: phần tầng 1 ngoài hầm đã có nền
            above = ([rect(k.hcn) for k in self.bt.khoi if self.active(k, i) and k.id not in hall]
                     if i < len(tang) and i != g else [])
            # mái tôn đặt thẳng lên tường, không có sàn mái (trừ chỗ còn tầng phía trên)
            ton = [rect(r.hcn) for r in self.bt.mai if r.kieu == "ton" and r.tren_tang == tang[i - 1].id]
            level = self.bt.top(tang[i - 1].id)
            storey = tang[i].id if i < len(tang) else tang[-1].id
            holes_extra = self.shaft_holes(i)
            if ton:
                grid = Grid(below + above + ton)
                cells = (set(union_cells(grid, below + above)) - set(union_cells(grid, ton))) | set(
                    union_cells(grid, above))
                loops = loops_from_cells(grid, cells) if cells else []
            else:
                loops = self.storey_loops(below + above)
            for k, (outer, holes) in enumerate(group_loops(loops), start=1):
                is_roof = i == len(tang)
                self.add(Element(
                    id=f"SAN-{storey}-{k}" if not is_roof else f"SAN-MAI-{k}", ifc_class="IfcSlab",
                    predefined="ROOF" if is_roof else "FLOOR",
                    name="Sàn mái" if is_roof else f"Sàn {tang[i].ten.lower()}", storey=storey,
                    material=self.m("san"), origin=(0.0, 0.0, round(level - t, 6)),
                    items=[Extrusion(outer, t, self.m("san"), holes=[*holes, *holes_extra])],
                ))

    def active(self, k, i: int) -> bool:
        """Khối k có mặt ở tầng chỉ số i."""
        return 0 <= i < len(self.bt.tang) and \
            self.bt.storey_index(k.tu_tang) <= i <= self.bt.storey_index(k.den_tang)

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
            if r.kieu == "cong":
                self.curved_roof(r)
                continue
            if r.kieu == "ton":
                self.metal_roof_elements(r)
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

    # ───────────────────────── mái tôn ─────────────────────────

    def metal_roof(self, r: Mai) -> stl.MetalRoof:
        """Hình học mái tôn: mặt dưới tôn ở mép tường nằm trên xà gồ đặt trên đỉnh cột; không vươn ở phía giáp mái tôn
        khác (khe mái) hoặc tựa vào khối cao hơn."""
        x0, y0, x1, y1 = rect(r.hcn)
        along_y = (y1 - y0) >= (x1 - x0)
        # thứ tự (đầu s, cuối s, mép t âm, mép t dương)
        sides = ("truoc", "sau", "trai", "phai") if along_y else ("trai", "phai", "sau", "truoc")
        abut = self.roof_abutments(r)
        shared = self.shared_roof_edges(r)
        free = tuple(not abut[sd] and sd not in shared for sd in sides)
        self.roof_free[r.id] = free  # type: ignore[assignment]
        over = tuple(r.vuon_m if f else 0.0 for f in free)
        length = (y1 - y0) if along_y else (x1 - x0)
        monitor = None
        if r.cua_troi:  # lùi vào một bước cột từ mỗi đầu hồi (TCVN 4604 mục 4.2.7)
            inner = [s for s in self.portal_lines((x0, y0, x1, y1), along_y) if EPS < s < length - EPS]
            fallback = min(MONITOR_INSET, length / 6)
            start = inner[0] if inner and inner[0] <= length / 3 else fallback
            end = inner[-1] if inner and inner[-1] >= 2 * length / 3 else length - fallback
            monitor = (r.cua_troi_rong_m, round(start, 6), round(end, 6))
        return stl.MetalRoof((x0, y0, x1, y1), round(self.bt.top(r.tren_tang) + stl.PURLIN[0], 6), r.doc_deg,
                             over, monitor)  # type: ignore[arg-type]

    def shared_roof_edges(self, r: Mai) -> set[str]:
        """Cạnh của mái tôn r trùng cạnh một mái tôn khác cùng cao độ (hai mái nối nhau ở khe mái)."""
        x0, y0, x1, y1 = rect(r.hcn)
        out = set()
        for o in self.bt.mai:
            if o.id == r.id or o.kieu != "ton" or o.tren_tang != r.tren_tang:
                continue
            a0, b0, a1, b1 = rect(o.hcn)
            if min(y1, b1) - max(y0, b0) > EPS:
                if abs(a1 - x0) < EPS:
                    out.add("trai")
                if abs(a0 - x1) < EPS:
                    out.add("phai")
            if min(x1, a1) - max(x0, a0) > EPS:
                if abs(b1 - y0) < EPS:
                    out.add("truoc")
                if abs(b0 - y1) < EPS:
                    out.add("sau")
        return out

    def frame_lines(self, mr: stl.MetalRoof) -> list[float]:
        """Toạ độ s của các hàng cột ngang (khung cổng) dưới mái: có cột ở cả hai mép dài."""
        return self.portal_lines(mr.rect, mr.along_y)

    def portal_lines(self, rect_: Rect, along_y: bool) -> list[float]:
        """Toạ độ s (dọc nóc, tính từ mép đầu) của các hàng cột có cột ở cả hai mép dài của hình chữ nhật mái."""
        x0, y0, x1, y1 = rect_
        edge_a, edge_b = set(), set()
        for c in self.frame.columns:
            if c.round:
                continue
            x, y = c.src
            if along_y and y0 - EPS <= y <= y1 + EPS:
                if abs(x - x0) < EPS:
                    edge_a.add(round(y - y0, 6))
                if abs(x - x1) < EPS:
                    edge_b.add(round(y - y0, 6))
            elif not along_y and x0 - EPS <= x <= x1 + EPS:
                if abs(y - y0) < EPS:
                    edge_a.add(round(x - x0, 6))
                if abs(y - y1) < EPS:
                    edge_b.add(round(x - x0, 6))
        return sorted(edge_a & edge_b)

    def roof_span(self, mr: stl.MetalRoof) -> float:
        """Nhịp kèo lớn nhất dưới mái: khoảng cách lớn nhất giữa hai cột liền nhau trên một hàng cột ngang."""
        x0, y0, x1, y1 = mr.rect
        ts = sorted({round(mr.st(*c.src)[1], 6) for c in self.frame.columns if not c.round
                     and x0 - EPS <= c.src[0] <= x1 + EPS and y0 - EPS <= c.src[1] <= y1 + EPS})
        gaps = [b - a for a, b in zip(ts, ts[1:], strict=False)]
        return max(gaps) if gaps else 2 * mr.half

    def metal_roof_elements(self, r: Mai) -> None:
        """Mái tôn: tấm tôn sóng (IfcRoof), tôn ốp hai tam giác đầu hồi, kèo thép chữ I trên mỗi hàng cột ngang, xà
        gồ chữ C mỗi khoang, cột cửa trời."""
        mr = self.metal[r.id]
        meshes = mr.meshes()
        ton = self.m("ton_mai")
        items = [MeshItem(meshes["ton"], ton), MeshItem(meshes["up_noc"], ton)]
        if meshes["la_chop"].faces:
            items.append(MeshItem(meshes["la_chop"], self.m("ton_tuong")))
        if meshes["mang"].faces:
            items.append(MeshItem(meshes["mang"], self.m("lan_can_thep")))
        props: dict[str, float | int | str] = {
            "doc_deg": r.doc_deg, "doc_phan_tram": round(mr.tan * 100, 1), "vuon_m": r.vuon_m,
            "dien_tich_m2": mr.top_area(), "cao_do_noc_m": round(mr.ridge + stl.SHEET_T, 3)}
        if mr.monitor is not None:
            props |= {"cua_troi_dai_m": round(mr.monitor[2] - mr.monitor[1], 3), "cua_troi_rong_m": mr.monitor[0]}
        self.add(Element(
            id=r.id, ifc_class="IfcRoof", predefined="GABLE_ROOF",
            name="Mái tôn có cửa trời" if mr.monitor else "Mái tôn", storey=r.tren_tang, material=ton, items=items,
            props=props,
        ))
        # tam giác đầu hồi: ở hai đầu không giáp mái hay khối khác
        free = self.roof_free[r.id]
        for at_start, ok in ((True, free[0]), (False, free[1])):
            if not ok:
                continue
            g = mr.gable(at_start)
            area = mr.half * (mr.ridge - mr.z0)
            self.add(Element(
                id=f"{r.id}-HOI{1 if at_start else 2}", ifc_class="IfcCovering", predefined="CLADDING",
                name="Tôn ốp đầu hồi", storey=r.tren_tang, material=self.m("ton_tuong"),
                items=[MeshItem(g, self.m("ton_tuong"))], props={"dien_tich_m2": round(area, 3)},
            ))
        self.rafters_and_purlins(r, mr)

    def rafters_and_purlins(self, r: Mai, mr: stl.MetalRoof) -> None:
        steel, xg = self.m("thep_ket_cau"), self.m("xa_go")
        a = math.radians(mr.slope_deg)
        ca, sa = math.cos(a), math.sin(a)
        xdir = (1.0, 0.0) if mr.along_y else (0.0, -1.0)  # hướng t tăng trên mặt bằng
        sdir = (0.0, 1.0) if mr.along_y else (1.0, 0.0)  # hướng s tăng
        sec = stl.rafter_section(self.roof_span(mr))
        lines = self.frame_lines(mr)
        free = self.roof_free[r.id]  # mép giáp mái khác (khe mái): kèo chạy tới tim hàng cột giữa
        t_in = [mr.half - (self.st.t_ext if free[2] else 0.0), mr.half - (self.st.t_ext if free[3] else 0.0)]
        n = 0
        for s in lines:
            for side in (-1, 1):
                t_edge = side * t_in[0 if side < 0 else 1]
                ta, tb = (t_edge, 0.0) if side < 0 else (0.0, t_edge)
                rising = side < 0
                z_a = mr.z_under(ta) - stl.PURLIN[0]
                length = (tb - ta) / ca
                v = (-sa, 0.0, ca) if rising else (sa, 0.0, ca)
                off = (-v[0] * sec.d / 2, 0.0, -v[2] * sec.d / 2)
                n += 1
                self.add(Element(
                    id=f"{r.id}-KEO{n:02d}", ifc_class="IfcBeam", predefined="BEAM", name=f"Kèo thép {sec.name}",
                    storey=r.tren_tang, material=steel, group="ket_cau",
                    origin=mr.world(s, ta, z_a), xdir=xdir,
                    items=[Extrusion(sec.outline(), round(length, 6), steel, Frame(off, (0.0, 1.0, 0.0), v),
                                     shape=sec.shape)],
                    props={"thep": 1, "tiet_dien": sec.name, "kg_m": sec.kg_m, "dai_m": round(length, 3),
                           "loai": "keo", "lo_ra": 1},
                ))
        # xà gồ: mỗi hàng trên mỗi mái, mỗi khoang giữa hai hàng cột (khoang đầu, cuối vươn ra theo mái)
        d, b, t, lip = stl.PURLIN
        bounds = [-mr.over[0], *lines[1:-1], mr.length + mr.over[1]] if len(lines) >= 2 else \
            [-mr.over[0], mr.length + mr.over[1]]
        inner = mr.monitor[0] / 2 + 0.15 if mr.monitor else 0.2
        k = 0
        for side in (-1, 1):
            t_out = t_in[0 if side < 0 else 1] - 0.15
            run = (t_out - inner) / ca
            count = max(1, math.ceil(run / r.xa_go_m - 1e-9))
            for j in range(count + 1):
                tp = side * (inner + (t_out - inner) * j / count)
                z_top = mr.z_under(tp)
                for s0, s1 in zip(bounds, bounds[1:], strict=False):
                    if mr.monitor and abs(tp) < mr.monitor[0] / 2 and mr.monitor[1] < (s0 + s1) / 2 < mr.monitor[2]:
                        continue
                    k += 1
                    self.add(Element(
                        id=f"{r.id}-XG{k:03d}", ifc_class="IfcMember", predefined="PURLIN",
                        name="Xà gồ thép C200", storey=r.tren_tang, material=xg, group="ket_cau",
                        origin=mr.world(s0, tp, z_top), xdir=sdir,
                        items=[Extrusion(stl.c_outline(d, b, t, lip), round(s1 - s0, 6), xg,
                                         Frame((0.0, 0.0, -d / 2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                                         shape=stl.c_shape(stl.PURLIN))],
                        props={"thep": 1, "tiet_dien": "C200×70×20×2", "dai_m": round(s1 - s0, 3),
                               "kg_m": round(stl.c_area(stl.PURLIN) * stl.DENSITY_T_M3 * 1000, 2), "loai": "xa_go",
                               "lo_ra": 1},
                    ))
        if mr.monitor is not None:  # cột cửa trời trên mỗi hàng kèo
            w, m0, m1 = mr.monitor
            post = stl.ISection(0.1, 0.1, 0.006, 0.008)
            for s in [x for x in lines if m0 - EPS <= x <= m1 + EPS] or [m0, m1]:
                for side in (-1, 1):
                    tp = side * w / 2
                    z0 = mr.z_under(tp)
                    k += 1
                    self.add(Element(
                        id=f"{r.id}-CT{k:03d}", ifc_class="IfcMember", predefined="POST", name="Cột cửa trời I100",
                        storey=r.tren_tang, material=steel, group="ket_cau", origin=mr.world(s, tp, z0), xdir=sdir,
                        items=[Extrusion(post.outline(), round(mr.monitor_z() - z0, 6), steel, shape=post.shape)],
                        props={"thep": 1, "tiet_dien": "I100×100", "kg_m": post.kg_m,
                               "dai_m": round(mr.monitor_z() - z0, 3), "loai": "cot_cua_troi", "lo_ra": 1},
                    ))

    def girts(self) -> None:
        """Xà gồ tường chữ C phía trong tôn ốp: các hàng cách đều không quá GIRT_STEP, ngắt ở lỗ cửa."""
        d, b, t, lip = stl.GIRT
        mat = self.m("xa_go")
        k = 0
        for cl in self.clads:
            u = unit(cl.b[0] - cl.a[0], cl.b[1] - cl.a[1])
            length = math.dist(cl.a, cl.b)
            for z in stl.levels(cl.z0, cl.z1 - 0.25, stl.GIRT_STEP):
                cuts = [(x0 - 0.1, x1 + 0.1) for x0, x1, z0, z1 in cl.opens if z0 - 0.1 <= z <= z1 + 0.1]
                for g0, g1 in _complement(length, cuts):
                    if g1 - g0 < 0.3:
                        continue
                    k += 1
                    o = _at(cl.a, u, g0)
                    self.add(Element(
                        id=f"XGT{k:03d}", ifc_class="IfcMember", predefined="MEMBER", name="Xà gồ tường C150",
                        storey=cl.storey, material=mat, group="ket_cau",
                        origin=(round(o[0], 6), round(o[1], 6), round(z, 6)), xdir=u,
                        items=[Extrusion(stl.c_outline(d, b, t, lip), round(g1 - g0, 6), mat,
                                         Frame((0.0, stl.CLAD_T + b / 2, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                                         shape=stl.c_shape(stl.GIRT))],
                        props={"thep": 1, "tiet_dien": "C150×65×20×1,8", "dai_m": round(g1 - g0, 3),
                               "kg_m": round(stl.c_area(stl.GIRT) * stl.DENSITY_T_M3 * 1000, 2),
                               "loai": "xa_go_tuong", "lo_ra": 1},
                    ))

    def line_columns(self, u: float, along_y: bool) -> list[tuple[float, float, float, float]]:
        """Các cột thép (x, y, dx, dy) trên hàng cột dọc tại toạ độ u của trục ngắn, xếp theo trục dài."""
        cols = getattr(self, "steel_cols", {})
        src = {f"{c.id}-": c.src for c in self.frame.columns}
        out = []
        for cid, g in cols.items():
            p = src.get(cid[: cid.index("-", 2) + 1])
            if p is not None and abs((p[0] if along_y else p[1]) - u) < EPS:
                out.append(g)
        return sorted(out, key=lambda g: g[1] if along_y else g[0])

    def cranes(self) -> None:
        """Cầu trục: dầm ray thép chữ I mỗi khoang trên vai cột dọc hai hàng cột của nhịp, ray trên dầm, cầu trục dầm
        hộp có palăng giữa xưởng (IfcTransportElement CRANEWAY)."""
        steel = self.m("thep_ket_cau")
        for ct in self.bt.cau_truc:
            rails = crane_rails(self.bt, ct)
            k = next((k for k in self.bt.khoi if k.id == ct.khoi), None)
            if rails is None or k is None:
                continue
            axis, ua, ub, lo, hi = rails
            along_y = axis == "y"
            ca, cb = self.line_columns(ua, along_y), self.line_columns(ub, along_y)
            if not ca or not cb:
                continue
            face_a = max((g[0] + g[2] / 2) if along_y else (g[1] + g[3] / 2) for g in ca)
            face_b = min((g[0] - g[2] / 2) if along_y else (g[1] - g[3] / 2) for g in cb)
            ra, rb = face_a + 0.35, face_b - 0.35  # tim ray cách mặt cột 0,35 m
            vs = [g[1] if along_y else g[0] for g in ca]
            bay = max((b - a for a, b in zip(vs, vs[1:], strict=False)), default=hi - lo)
            sec = stl.runway_section(bay, ct.tai_trong_t)
            z_top = ct.cao_ray_m - 0.1  # ray cao 0,1 m trên mặt dầm
            n = 0
            for r_u in (ra, rb):
                for v0, v1 in zip([lo, *vs[1:-1]], [*vs[1:-1], hi], strict=False):
                    n += 1
                    start = (r_u, v0) if along_y else (v0, r_u)
                    rail = [(-0.03, 0.0), (0.03, 0.0), (0.03, 0.1), (-0.03, 0.1)]
                    self.add(Element(
                        id=f"{ct.id}-DR{n:02d}", ifc_class="IfcBeam", predefined="BEAM",
                        name=f"Dầm ray cầu trục {sec.name}", storey=k.tu_tang, material=steel, group="ket_cau",
                        origin=(round(start[0], 6), round(start[1], 6), round(z_top, 6)),
                        xdir=(0.0, 1.0) if along_y else (1.0, 0.0),
                        items=[Extrusion(sec.outline(), round(v1 - v0, 6), steel,
                                         Frame((0.0, 0.0, -sec.d / 2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
                                         shape=sec.shape),
                               Extrusion(rail, round(v1 - v0, 6), self.m("lan_can_thep"),
                                         Frame((0.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)))],
                        props={"thep": 1, "tiet_dien": sec.name, "kg_m": sec.kg_m, "dai_m": round(v1 - v0, 3),
                               "loai": "dam_ray", "lo_ra": 1},
                    ))
            for g, sign in [(g, 1.0) for g in ca] + [(g, -1.0) for g in cb]:
                n += 1
                x, y = g[0], g[1]
                inner = (g[0] + sign * g[2] / 2) if along_y else (g[1] + sign * g[3] / 2)
                outer = inner + sign * 0.6
                u0, u1 = sorted((inner, outer))
                v = y if along_y else x
                zb = z_top - sec.d
                corbel = box(u0, v - 0.15, zb - 0.5, u1, v + 0.15, zb) if along_y else \
                    box(v - 0.15, u0, zb - 0.5, v + 0.15, u1, zb)
                self.add(Element(
                    id=f"{ct.id}-VC{n:02d}", ifc_class="IfcMember", predefined="MEMBER", name="Vai cột đỡ dầm ray",
                    storey=k.tu_tang, material=steel, group="ket_cau", items=[MeshItem(corbel, steel)],
                    props={"thep": 1, "loai": "vai_cot", "the_tich_m3": round(0.6 * 0.3 * 0.5 * 0.25, 4), "lo_ra": 1},
                ))
            parts = stl.crane_meshes(ra, rb, (lo + hi) / 2, ct.cao_ray_m, ct.tai_trong_t, along_y)
            self.add(Element(
                id=ct.id, ifc_class="IfcTransportElement", predefined="CRANEWAY",
                name=f"Cầu trục dầm đơn {ct.tai_trong_t:g} tấn", storey=k.tu_tang, material=self.m("cau_truc"),
                items=[MeshItem(mesh, self.m(role)) for mesh, role in parts],
                props={"tai_trong_t": ct.tai_trong_t, "khau_do_m": round(rb - ra, 3), "cao_ray_m": ct.cao_ray_m,
                       "nhip": ct.nhip},
            ))

    def eave_rect(self, r: Mai) -> Rect:
        v = 0.0 if r.kieu == "bang" else r.vuon_m
        return (r.hcn.x - v, r.hcn.y - v, r.hcn.x2 + v, r.hcn.y2 + v)

    def free_corners(self, r: Mai, outer: Rect) -> tuple[bool, bool, bool, bool]:
        """Góc mép mái nào được cong vút: không nằm dưới mái dốc khác (chỗ hai toà nối nhau) và không ở cạnh tựa vào
        khối cao hơn."""
        x0, y0, x1, y1 = outer
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        sides = [("truoc", "trai"), ("truoc", "phai"), ("sau", "phai"), ("sau", "trai")]
        abut = self.roof_abutments(r)
        lvl = self.bt.storey_index(r.tren_tang)
        others = [self.eave_rect(o) for o in self.bt.mai
                  if o.id != r.id and o.kieu != "bang" and self.bt.storey_index(o.tren_tang) >= lvl]
        out = []
        for (px, py), (a, b) in zip(pts, sides, strict=True):
            covered = any(e[0] + 0.05 < px < e[2] - 0.05 and e[1] + 0.05 < py < e[3] - 0.05 for e in others)
            out.append(not covered and not abut[a] and not abut[b])
        return tuple(out)

    def curved_roof(self, r: Mai) -> None:
        """Mái cong (quyết định 53, 54): một tầng mái, hoặc chồng diêm — mái vành bao quanh, cổ diêm gỗ trên hình chữ
        nhật lùi vào `lui_m`, tầng mái trên phủ hình chữ nhật đó. Bờ nóc, bờ dải, đầu đao ở các góc cong."""
        v, t, h = r.vuon_m, self.st.t_roof, r.hcn
        zp = self.bt.top(r.tren_tang)
        outer = self.eave_rect(r)
        lifted = self.free_corners(r, outer)
        tiers: list[curved.CurvedRoof] = []
        w_in, d_in = h.rong - 2 * r.lui_m, h.sau - 2 * r.lui_m  # hình chữ nhật cổ diêm (mái chồng diêm)
        extra: list[MeshItem] = []
        if not r.chong_diem:
            run = min(outer[2] - outer[0], outer[3] - outer[1]) / 2
            tiers.append(curved.curved_roof(outer, curved.eave_for(zp + t, v, run, r.doc_deg), r.doc_deg, t,
                                            lifted=lifted))
        else:
            lui = r.lui_m
            inner = (h.x + lui, h.y + lui, h.x2 - lui, h.y2 - lui)
            low = curved.curved_roof(outer, curved.eave_for(zp + t, v, v + lui, r.doc_deg), r.doc_deg, t,
                                     inner=inner, lifted=lifted)
            # co_diem_m là khoảng cổ diêm lộ ra: từ đỉnh mái dưới lên tới mép giữa của tầng mái trên
            v2 = min(v, 0.8 * lui)
            outer2 = (inner[0] - v2, inner[1] - v2, inner[2] + v2, inner[3] + v2)
            up = curved.curved_roof(outer2, low.z_top + r.co_diem_m, r.doc_deg, t)
            tiers += [low, up]
            band, posts = curved.co_diem(inner, low.z_top - 0.3, lambda x, y: up.z_fn(x, y) - t)
            extra += [MeshItem(band, self.m("co_diem")), MeshItem(posts, self.m("khung_go"))]
        items: list[MeshItem] = []
        for tier in tiers:
            items += [MeshItem(tier.mat, self.m("mai")), MeshItem(tier.diem, self.m("diem_mai")),
                      MeshItem(tier.bung, self.m("bung_mai"))]
        bo = Mesh()
        for tier in tiers:
            bo.add(curved.ornaments(tier))
        items.append(MeshItem(bo, self.m("bo_mai")))
        items += extra
        cuts = {"trai": (0, h.x, False), "phai": (0, h.x2, True), "truoc": (1, h.y, False), "sau": (1, h.y2, True)}
        for side, abut in self.roof_abutments(r).items():
            if abut:
                axis, value, below = cuts[side]
                items = [MeshItem(clip(it.mesh, axis, value, below), it.style) for it in items]
        ridges = sum(math.dist(a[:2], b[:2]) for tier in tiers if tier.ridge for a, b in [tier.ridge])
        hips = sum(sum(math.dist(p, q) for p, q in zip(hp, hp[1:], strict=False)) for tier in tiers for hp in tier.hips)
        self.add(Element(
            id=r.id, ifc_class="IfcRoof", predefined="HIP_ROOF",
            name="Mái cong chồng diêm" if r.chong_diem else "Mái cong đầu đao", storey=r.tren_tang,
            material=self.m("mai"), items=[it for it in items if it.mesh.faces],
            props={"doc_deg": r.doc_deg, "vuon_m": v, "kieu": "cong", "chong_diem": int(r.chong_diem),
                   **({"lui_m": r.lui_m, "co_diem_m": r.co_diem_m,
                       "dien_tich_co_diem_m2": round(2 * (w_in + d_in) * r.co_diem_m, 3)} if r.chong_diem else {}),
                   "dien_tich_m2": round(sum(tier.area for tier in tiers), 3),
                   "dai_bo_m": round(ridges + hips, 3),
                   "so_dau_dao": sum(c.lifted for tier in tiers for c in tier.corners)},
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
            props={"tuong_chan_m": r.tuong_chan_m, "lan_can": r.lan_can},
        ))
        if r.vuon:
            self.roof_garden(r, above, z)
        h = r.tuong_chan_m
        if h <= 0:
            return
        # không xây dọc chỗ tựa vào khối cao hơn, hay chỗ giáp một mái bằng khác cùng tầng
        others = [rect(m.hcn) for m in self.bt.mai if m.kieu == "bang" and m.tren_tang == s and m.id != r.id]
        blockers = [("", b) for b in [*above, *others]]
        t = self.st.t_ext
        wall_mat = self.ext_material(s)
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
                blocked = [(lo, hi) for lo, hi, _ in _edge_open_spans(a, b, blockers)]
                for lo, hi in _complement(length, blocked):
                    edges.append(OpenEdge(r.id, _at(a, u, lo), _at(a, u, hi), li, k, lo <= EPS, hi >= length - EPS))
                    total += hi - lo
            if not edges:
                continue
            if r.lan_can == "kinh":
                paths += _chain_paths(loop, li, edges, t / 2)
            elif len(edges) == nk and all(e.from_corner and e.to_corner for e in edges):
                parts += lib.parapet(offset_loop(loop, t / 2), h, t, z, closed=True)
            else:
                for path in _chain_paths(loop, li, edges, t / 2):
                    parts += lib.parapet(path, h, t, z)
        if paths:
            self.add(self.railing(f"{r.id}-LC", s, z, paths, "kinh"))
        if parts:
            self.add(Element(
                id=f"{r.id}-TC", ifc_class="IfcWall", predefined="PARAPET", name="Tường chắn mái", storey=s,
                material=wall_mat,
                items=[MeshItem(mesh, wall_mat if role == "tuong_ngoai" else self.m(role)) for mesh, role in parts],
                props={"cao_m": h, "day_m": t, "dai_m": round(total, 3)},
            ))

    def roof_garden(self, r: Mai, above: list[Rect], z: float) -> None:
        """Vườn trên mái bằng: thảm cỏ lùi khỏi mép trong tường chắn mái (và quanh khối đứng trên mái) một lối đi lát;
        bồn cây bụi xếp đều dọc mép thảm cỏ, chừa góc."""
        x0, y0, x1, y1 = rect(r.hcn)
        d = self.st.t_ext + GARDEN_WALK
        if x1 - x0 <= 2 * d + EPS or y1 - y0 <= 2 * d + EPS:
            return
        w = GARDEN_WALK
        lawn = _difference_loops([(x0 + d, y0 + d, x1 - d, y1 - d)],
                                 [(a0 - w, b0 - w, a1 + w, b1 + w) for a0, b0, a1, b1 in above])
        if not lawn:
            return
        z_lawn = round(z + ROOF_LAYER, 6)
        grass = self.m("co_mai")
        groups = group_loops(lawn)
        self.add(Element(
            id=f"{r.id}-CO", ifc_class="IfcCovering", predefined="ROOFING", name="Thảm cỏ trên mái", storey=r.tren_tang,
            material=grass, origin=(0.0, 0.0, z_lawn),
            items=[Extrusion(outer, GRASS_T, grass, holes=holes) for outer, holes in groups],
            props={"dien_tich_m2": round(sum(area(o) + sum(area(h) for h in hs) for o, hs in groups), 3),
                   "day_m": GRASS_T},
        ))
        length, depth, height = PLANTER
        box_mat, hedge_mat = self.m("bon_cay"), self.m("cay")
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
                    corners = [_at(_at(a, u, s), nrm, q) for s in (s0, s0 + length) for q in (0.0, depth)]
                    bx0, by0 = min(p[0] for p in corners), min(p[1] for p in corners)
                    bx1, by1 = max(p[0] for p in corners), max(p[1] for p in corners)
                    items.append(MeshItem(box(bx0, by0, GRASS_T, bx1, by1, GRASS_T + height), box_mat))
                    g = 0.05
                    items.append(MeshItem(box(bx0 + g, by0 + g, GRASS_T + height - 0.05, bx1 - g, by1 - g,
                                              GRASS_T + height + HEDGE_H), hedge_mat))
        if items:
            self.add(Element(
                id=f"{r.id}-BON", ifc_class="IfcGeographicElement", predefined="NOTDEFINED",
                name="Bồn cây bụi trên mái",
                storey=r.tren_tang, material=box_mat, origin=(0.0, 0.0, z_lawn), items=items,
                props={"so_bon": len(items) // 2, "dai_m": length, "rong_m": depth, "cao_m": height},
            ))

    def columns(self) -> None:
        for c in self.bt.cot:
            z0 = self.bt.elevation(c.tang)
            h = self.bt.top(c.tang) - self.st.t_slab - z0
            if c.mau == "go":
                self.add(Element(
                    id=c.id, ifc_class="IfcColumn", predefined="COLUMN", name="Cột gỗ tròn kê chân tảng",
                    storey=c.tang, material=self.m("khung_go"), origin=(c.x, c.y, z0),
                    items=[MeshItem(mesh, self.m(role)) for mesh, role in lib.wood_column(c.duong_kinh_m, h)],
                    props={"duong_kinh_m": c.duong_kinh_m, "cao_m": round(h, 3), "chan_tang": 1},
                ))
                continue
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
        wood = self.m("khung_go")
        if self.steel:
            self.steel_frame(tops)
            return
        for c in f.columns:
            if c.round:
                continue
            for k, s in enumerate(c.storeys):
                z0 = tops[c.id] if k == 0 and c.id in tops else bt.elevation(s)
                z1 = bt.top(s) - self.st.t_slab
                hx, hy = c.bx / 2, c.by / 2
                # cột ở mép phòng hở lộ ra ngoài: sơn như cột (vật liệu IFC vẫn là bê tông)
                exposed = self.on_open_edge(s, c.src, self.st.t_int / 2)
                if self.wood:  # cột gỗ kê chân tảng trên mặt sàn (móng bê tông vẫn ở dưới nền)
                    z0 = bt.elevation(s)
                    self.add(Element(
                        id=f"{c.id}-{s}", ifc_class="IfcColumn", predefined="COLUMN",
                        name=f"Cột gỗ tròn Ø{_mm(c.bx)} kê chân tảng", storey=s, material=wood,
                        origin=(c.x, c.y, round(z0, 6)), group="ket_cau",
                        items=[MeshItem(mesh, self.m(role)) for mesh, role in lib.wood_column(c.bx, z1 - z0)],
                        props={"duong_kinh_m": c.bx, "cao_m": round(z1 - z0, 3), "cot": c.id, "chan_tang": 1,
                               **({"lo_ra": 1} if exposed else {})},
                    ))
                    continue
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
            go = self.wood and not giang
            look = wood if go else look
            self.add(Element(
                id=b.id, ifc_class="IfcBeam", predefined="BEAM",
                name=("Giằng móng" if giang else "Xà gỗ" if go else "Dầm BTCT") + f" {_mm(b.width)}×{_mm(b.depth)}",
                storey=t1 if giang else b.level, material=wood if go else conc, group="ket_cau",
                origin=(round(start[0], 6), round(start[1], 6), round(b.z_top - b.built_depth, 6)), xdir=u,
                items=[Extrusion([(0, -w), (b.clear, -w), (b.clear, w), (0, w)], b.built_depth, look)],
                props={"b_m": b.width, "h_m": b.depth, "nhip_m": b.span, "loai": b.kind,
                       **({"go": 1} if go else {}), **({"lo_ra": 1} if exposed else {})},
            ))

    # ───────────────────────── khung thép ─────────────────────────

    def inside(self, p: P2, storeys: list[str]) -> bool:
        """Điểm p nằm hẳn trong một khối có mặt ở một trong các tầng."""
        idx = [self.bt.storey_index(s) for s in storeys]
        return any(any(self.active(k, i) for i in idx) and k.hcn.x + EPS < p[0] < k.hcn.x2 - EPS
                   and k.hcn.y + EPS < p[1] < k.hcn.y2 - EPS for k in self.bt.khoi)

    def column_runs(self, c) -> list[list[str]]:
        """Các đoạn cột liền: tầng kề nhau gộp lại khi ranh giới hai tầng nằm trong lòng một khối thông tầng chứa cột
        (cột thép chạy suốt chiều cao xưởng)."""
        runs = [[c.storeys[0]]]
        for s in c.storeys[1:]:
            i = self.bt.storey_index(s)
            through = any(k.thong_tang and self.active(k, i - 1) and self.active(k, i) and _in_closure(c.src, k)
                          for k in self.bt.khoi)
            if through and self.bt.storey_index(runs[-1][-1]) == i - 1:
                runs[-1].append(s)
            else:
                runs.append([s])
        return runs

    def column_owner(self, c, s: str):
        """Khối quyết định tiết diện và hướng cột: khối thông tầng chứa cột nếu có, không thì khối lớn nhất."""
        i = self.bt.storey_index(s)
        ks = [k for k in self.bt.khoi if self.active(k, i) and _in_closure(c.src, k)]
        return max(ks, key=lambda k: (k.thong_tang, k.hcn.area))

    def rafter_bottom(self, roof: stl.MetalRoof, p: P2, sec: stl.ISection) -> float:
        """Cao độ mặt dưới kèo (đo đứng) tại điểm p."""
        _, t = roof.st(*p)
        cos = math.cos(math.radians(roof.slope_deg))
        return roof.z_under(t) - stl.PURLIN[0] - sec.d / cos

    def steel_frame(self, tops: dict[str, float]) -> None:
        """Khung thép: cột chữ I (suốt chiều cao khối thông tầng), dầm chữ I dưới sàn (sàn lửng); giằng móng vẫn là
        BTCT. Dưới mái tôn không có dầm đỉnh tầng: kèo thay (bước mái)."""
        from bim_agent.design.check import crane_span_lines

        f, bt, mat, conc = self.frame, self.bt, self.m("thep_ket_cau"), self.m("ket_cau")
        self.steel_cols: dict[str, tuple[float, float, float, float]] = {}  # id cột khung → (x, y, dx, dy)
        self.steel_at: list[tuple[P2, str]] = []  # tâm cột BTCT tính sẵn → id, để nối dầm
        for c in f.columns:
            if c.round:
                continue
            for run in self.column_runs(c):
                s0, s1 = run[0], run[-1]
                z0 = tops[c.id] if s0 == c.storeys[0] and c.id in tops else bt.elevation(s0)
                own = self.column_owner(c, s0)
                along_x = own.hcn.rong <= own.hcn.sau  # khung ngang theo cạnh ngắn: bụng cột theo phương đó
                height = bt.top(s1) - bt.elevation(s0)
                roof = self.ton_over(s1, c.src, c.src)
                if own.thong_tang or roof is not None:
                    lines = crane_span_lines(own)
                    span = max(b - a for a, b in zip(lines, lines[1:], strict=False))
                    sec = stl.column_section(span, height)
                else:
                    sec = stl.post_section(height)
                dx, dy = (sec.d, sec.b) if along_x else (sec.b, sec.d)
                x, y = c.src
                for axis, half in ((0, dx / 2), (1, dy / 2)):
                    for sign in (-1.0, 1.0):
                        px, py = c.src
                        probes = [(px + sign * 0.05, py + e) if axis == 0 else (px + e, py + sign * 0.05)
                                  for e in (-0.05, 0.0, 0.05)]
                        if not any(self.inside(pr, run) for pr in probes):  # cột trên mép nhà: lùi sau lớp tường
                            if axis == 0:
                                x -= sign * (self.st.t_ext + half)
                            else:
                                y -= sign * (self.st.t_ext + half)
                if roof is not None:
                    z1 = max(bt.top(s1), self.rafter_bottom(roof, (x, y), self.rafter_sec(roof)))
                else:
                    z1 = bt.top(s1) - self.st.t_slab
                cid = f"{c.id}-{s0}"
                self.steel_cols[cid] = (round(x, 6), round(y, 6), dx, dy)
                for s in run:
                    self.steel_at.append(((c.x, c.y, s), cid))  # type: ignore[arg-type]
                self.add(Element(
                    id=cid, ifc_class="IfcColumn", predefined="COLUMN", name=f"Cột thép {sec.name}", storey=s0,
                    material=mat, origin=(round(x, 6), round(y, 6), round(z0, 6)), xdir=(0.0, -1.0) if along_x
                    else (1.0, 0.0), group="ket_cau",
                    items=[Extrusion(sec.outline(), round(z1 - z0, 6), mat, shape=sec.shape)],
                    props={"thep": 1, "tiet_dien": sec.name, "kg_m": sec.kg_m, "cao_m": round(z1 - z0, 3),
                           "cot": c.id, "lo_ra": 1},
                ))
        for b in f.beams:
            u = unit(b.b[0] - b.a[0], b.b[1] - b.a[1])
            if b.level == "mong":  # giằng móng BTCT
                start = (b.a[0] + u[0] * b.cut_a, b.a[1] + u[1] * b.cut_a)
                w = b.width / 2
                self.add(Element(
                    id=b.id, ifc_class="IfcBeam", predefined="BEAM", name=f"Giằng móng {_mm(b.width)}×{_mm(b.depth)}",
                    storey=bt.tang[0].id, material=conc, group="ket_cau",
                    origin=(round(start[0], 6), round(start[1], 6), round(b.z_top - b.built_depth, 6)), xdir=u,
                    items=[Extrusion([(0, -w), (b.clear, -w), (b.clear, w), (0, w)], b.built_depth, conc)],
                    props={"b_m": b.width, "h_m": b.depth, "nhip_m": b.span, "loai": b.kind},
                ))
                continue
            i = bt.storey_index(b.level)
            mid = ((b.a[0] + b.b[0]) / 2, (b.a[1] + b.b[1]) / 2)
            # dầm cần khi cao độ này là sàn hoặc mái của một khối chứa nó (lòng khối thông tầng thì không)
            if not any(self.active(k, i) and _in_closure(mid, k) and not (k.thong_tang and self.active(k, i + 1))
                       for k in bt.khoi):
                continue
            floor_above = any(self.active(k, i + 1) and _in_closure(mid, k) for k in bt.khoi)
            # kèo thép thay dầm đỉnh tầng; xét điểm giữa vì dầm ở chỗ hai mái tôn giáp nhau có đầu nằm ngoài từng mái
            if not floor_above and self.ton_over(b.level, mid, mid) is not None:
                continue
            ca, cb = self.steel_col_at(b.a, b.level), self.steel_col_at(b.b, b.level)
            if ca is None or cb is None:
                continue
            horiz = abs(b.a[1] - b.b[1]) < EPS
            if horiz:
                line = (ca[1] + cb[1]) / 2
                pa, pb = (ca[0], line), (cb[0], line)
                cut_a, cut_b = ca[2] / 2, cb[2] / 2
            else:
                line = (ca[0] + cb[0]) / 2
                pa, pb = (line, ca[1]), (line, cb[1])
                cut_a, cut_b = ca[3] / 2, cb[3] / 2
            span = math.dist(pa, pb)
            clear = span - cut_a - cut_b
            if clear <= 0.05:
                continue
            sec = stl.beam_section(span)
            start = (pa[0] + u[0] * cut_a, pa[1] + u[1] * cut_a)
            self.add(Element(
                id=b.id, ifc_class="IfcBeam", predefined="BEAM", name=f"Dầm thép {sec.name}", storey=b.level,
                material=mat, group="ket_cau",
                origin=(round(start[0], 6), round(start[1], 6), round(b.z_top, 6)), xdir=u,
                items=[Extrusion(sec.outline(), round(clear, 6), mat,
                                 Frame((0.0, 0.0, -sec.d / 2), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), shape=sec.shape)],
                props={"thep": 1, "tiet_dien": sec.name, "kg_m": sec.kg_m, "dai_m": round(clear, 3),
                       "nhip_m": round(span, 3), "loai": b.kind, "lo_ra": 1},
            ))

    def steel_col_at(self, p: P2, s: str) -> tuple[float, float, float, float] | None:
        """Cột thép có tâm BTCT (tính sẵn trong khung) gần điểm p nhất ở tầng s."""
        best, cid = 0.6, None
        for (x, y, t), k in self.steel_at:  # type: ignore[misc]
            if t == s and math.dist((x, y), p) < best:
                best, cid = math.dist((x, y), p), k
        return self.steel_cols.get(cid) if cid else None

    def rafter_sec(self, roof: stl.MetalRoof) -> stl.ISection:
        return stl.rafter_section(2 * roof.half)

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
        if self.bt.storey_index(b.tang) == g:  # sảnh, hiên tầng 1: chừa lối lên ở chỗ có bậc tam cấp
            for s in self.bt.bac:
                paths = _cut_runs(paths, *_steps_top(s), inset + 0.1)
        if not paths:
            return
        self.add(self.railing(f"{b.id}-LC", b.tang, z, paths, b.lan_can))
        if b.co_san and self.bt.storey_index(b.tang) > g and "tang" in self.st.profiles:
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
        primary = self.bt.loai_cong_trinh == "truong_hoc" and self.bt.cap_hoc == "tieu_hoc"
        kw = {"riser_max": PRIMARY_RISER, "slope_deg": PRIMARY_SLOPE} if primary else {}
        for i in range(len(tang) - 1):
            for p in self.bt.phong:
                if p.tang != tang[i].id or p.loai != "thang":
                    continue
                if not any(q.tang == tang[i + 1].id and q.loai == "thang" and rects_overlap(rect(p.hcn), rect(q.hcn))
                           for q in self.bt.phong):
                    continue
                x0, y0, x1, y1 = self.clear_rect(p)
                parts, info = lib.u_stair(x0, y0, x1, y1, tang[i].cao_m, **kw)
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

        def cuts(*storeys: str) -> list[tuple[P2, P2]]:  # phào không chạy qua mặt vách kính
            return [(r.a, r.b) for s in storeys for r in self.glass_runs.get(s, [])]

        def items(key: str, loops: list[Loop], z: float, cut: list[tuple[P2, P2]]) -> tuple[list, float]:
            if key not in prof:  # gói không có phào (công nghiệp)
                return [], 0.0
            plane = Frame((0.0, 0.0, z), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
            paths = [pc for lp in loops for pc in _loop_minus(lp, cut)]
            return ([MeshItem(sweep(prof[key], pts, closed, plane), self.m("phao")) for pts, closed in paths],
                    round(sum(polyline_length(pts, closed=closed) for pts, closed in paths), 3))

        if base:
            its, run = items("chan", base, 0.0, cuts(self.bt.tang_1))
            if its:
                self.add(Element(
                    id="PHAO-CHAN", ifc_class="IfcCovering", predefined="MOLDING", name="Phào chân tường",
                    storey=self.bt.tang_1, material=self.m("phao"), items=its, props={"dai_m": run},
                ))
        for i, t in enumerate(tang):
            loops = self.loops.get(t.id)
            if not loops or t.ham:
                continue
            key = "dinh" if t.id in roofed else "tang"
            above = [tang[i + 1].id] if i + 1 < len(tang) else []
            its, run = items(key, loops, self.bt.top(t.id), cuts(t.id, *above))
            if its:
                self.add(Element(
                    id=f"PHAO-{t.id}", ifc_class="IfcCovering", predefined="MOLDING",
                    name="Phào đỉnh tường" if key == "dinh" else "Phào tầng", storey=t.id, material=self.m("phao"),
                    items=its, props={"dai_m": run},
                ))

    def has_ceiling(self, pid: str) -> bool:
        """Phòng có sàn (hoặc sàn mái) bê tông phía trên: không nằm trong lòng khối thông tầng, không nằm ngay dưới mái
        tôn."""
        p = self.rooms[pid]
        r = rect(p.hcn)
        mid = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
        i = self.bt.storey_index(p.tang)
        above = [k for k in self.bt.khoi if self.active(k, i + 1) and _in_closure(mid, k)]
        if any(not k.thong_tang or k.tu_tang == self.bt.tang[i + 1].id for k in above):
            return True
        if any(k.thong_tang and self.active(k, i) and self.active(k, i + 1) and _in_closure(mid, k)
               for k in self.bt.khoi) and not any(not k.thong_tang and self.active(k, i) and _in_closure(mid, k)
                                                   for k in self.bt.khoi):
            return False  # lòng khối thông tầng
        return self.ton_over(p.tang, mid, mid) is None

    def spaces(self) -> None:
        for p in self.bt.phong:
            r = rect(p.hcn)
            z0 = self.bt.elevation(p.tang)
            top = self.bt.top(p.tang) - self.st.t_slab
            mid = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
            i = self.bt.storey_index(p.tang)
            deck = any(not k.thong_tang and self.active(k, i) and _in_closure(mid, k) for k in self.bt.khoi)
            hall = next((k for k in self.bt.khoi if k.thong_tang and k.tu_tang == p.tang and _in_closure(mid, k)), None)
            if hall is not None and not deck:  # phòng trong lòng khối thông tầng cao suốt tới đỉnh khối
                top = self.wall_top(hall.den_tang, mid, mid)
            self.model.spaces.append(Space(
                id=p.id, name=p.ten, storey=p.tang, loai=p.loai,
                polygon=[(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])], z0=z0, height=round(top - z0, 6),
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


def _loop_minus(loop: Loop, cuts: list[tuple[P2, P2]]) -> list[tuple[list[P2], bool]]:
    """Đường bao trừ các đoạn `cuts` nằm trên nó: các đường gấp khúc còn lại (đường, có khép kín không)."""
    nk = len(loop)
    pieces: list[tuple[int, float, float, float]] = []
    for k in range(nk):
        a, b = loop[k], loop[(k + 1) % nk]
        length = math.dist(a, b)
        covered = [(d0, d1) for d0, d1, _ in _edge_face_spans(a, b, [("", c) for c in cuts])]
        pieces += [(k, c0, c1, length) for c0, c1 in _complement(length, covered)]
    if not pieces:  # mọi mặt đều bị cắt (vách kính cả bốn mặt)
        return []
    if len(pieces) == nk and all(c0 <= EPS and c1 >= ln - EPS for _, c0, c1, ln in pieces):
        return [(list(loop), True)]
    paths: list[list[P2]] = []
    prev = None
    for k, c0, c1, ln in pieces:
        a, b = loop[k], loop[(k + 1) % nk]
        u = unit(b[0] - a[0], b[1] - a[1])
        p, q = _at(a, u, c0), _at(a, u, c1)
        if prev is not None and prev[0] == (k - 1) % nk and prev[2] >= prev[3] - EPS and c0 <= EPS:
            paths[-1].append(q)
        else:
            paths.append([p, q])
        prev = (k, c0, c1, ln)
    first, last = pieces[0], pieces[-1]
    if len(paths) > 1 and first[1] <= EPS and first[0] == 0 and last[0] == nk - 1 and last[2] >= last[3] - EPS:
        paths[0] = [*paths.pop(), *paths[0][1:]]
    return [(pts, False) for pts in paths]


def _edge_face_spans(a: P2, b: P2, faces: list[tuple[str, tuple[P2, P2]]]) -> list[tuple[float, float, str]]:
    """Các khoảng (theo khoảng cách từ a) của cạnh đường bao ab trùng với một mặt có vách kính, kèm id vách."""
    horiz = abs(a[1] - b[1]) < EPS
    out = []
    for vid, (p, q) in faces:
        if horiz != (abs(p[1] - q[1]) < EPS):
            continue
        axis, cross = (0, 1) if horiz else (1, 0)
        if abs(p[cross] - a[cross]) > EPS:
            continue
        lo = max(min(a[axis], b[axis]), min(p[axis], q[axis]))
        hi = min(max(a[axis], b[axis]), max(p[axis], q[axis]))
        if hi - lo > EPS:
            sign = 1.0 if b[axis] > a[axis] else -1.0
            d0, d1 = sorted(((lo - a[axis]) * sign, (hi - a[axis]) * sign))
            out.append((round(d0, 6), round(d1, 6), vid))
    return sorted(out)


def _in_closure(p: P2, k) -> bool:
    """Điểm p nằm trong hoặc trên cạnh khối k."""
    return k.hcn.x - EPS <= p[0] <= k.hcn.x2 + EPS and k.hcn.y - EPS <= p[1] <= k.hcn.y2 + EPS


def _rect_edges(k) -> list[tuple[P2, P2]]:
    """Bốn cạnh của khối k."""
    return [face_segment(k, c) for c in ("truoc", "phai", "sau", "trai")]


def _split_spans(c0: float, c1: float, tagged: list[tuple[float, float, str]]) -> list[tuple[float, float, str | None]]:
    """Chia khoảng [c0, c1] theo các khoảng có nhãn (khoảng đầu tiên phủ thì thắng); phần không phủ mang nhãn None."""
    cuts = sorted({c0, c1, *(v for lo, hi, _ in tagged for v in (lo, hi) if c0 + EPS < v < c1 - EPS)})
    out: list[tuple[float, float, str | None]] = []
    for lo, hi in zip(cuts, cuts[1:], strict=False):
        if hi - lo <= EPS:
            continue
        mid = (lo + hi) / 2
        tag = next((t for a, b, t in tagged if a - EPS <= mid <= b + EPS), None)
        if out and out[-1][2] == tag and abs(out[-1][1] - lo) < EPS:
            out[-1] = (out[-1][0], hi, tag)
        else:
            out.append((lo, hi, tag))
    return out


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


def _steps_top(s: Bac) -> tuple[P2, P2]:
    """Cạnh cao của bậc tam cấp (chỗ bước lên sàn)."""
    x0, y0, x1, y1 = rect(s.hcn)
    return {"truoc": ((x0, y1), (x1, y1)), "sau": ((x0, y0), (x1, y0)),
            "trai": ((x1, y0), (x1, y1)), "phai": ((x0, y0), (x0, y1))}[s.huong_xuong]


def _cut_runs(paths: list[list[P2]], a: P2, b: P2, near: float) -> list[list[P2]]:
    """Bỏ khỏi các đường gấp khúc phần chạy song song và cách đoạn ab không quá `near`; mẩu ngắn hơn 0,3 m bỏ luôn."""
    axis = 0 if abs(a[1] - b[1]) < EPS else 1
    cross = 1 - axis
    lo, hi = sorted((a[axis], b[axis]))
    out: list[list[P2]] = []
    for path in paths:
        cur = [path[0]]
        for p, q in zip(path, path[1:], strict=False):
            u0, u1 = sorted((p[axis], q[axis]))
            c0, c1 = max(u0, lo), min(u1, hi)
            if abs(p[cross] - q[cross]) > EPS or abs(p[cross] - a[cross]) > near or c1 - c0 < EPS:
                cur.append(q)
                continue
            first, last = (c0, c1) if p[axis] < q[axis] else (c1, c0)

            def at(v: float, c: float = p[cross]) -> P2:
                return (v, c) if axis == 0 else (c, v)

            cur.append(at(first))
            out.append(cur)
            cur = [at(last), q]
        out.append(cur)
    out = [[p for i, p in enumerate(r) if i == 0 or math.dist(p, r[i - 1]) > EPS] for r in out]
    return [r for r in out if polyline_length(r) >= 0.3]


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
