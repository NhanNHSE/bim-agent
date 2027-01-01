"""Bản thiết kế → mô hình trung gian: suy ra tường, sàn, lỗ mở và lắp cấu kiện từ thư viện.

Mọi bước tất định: thứ tự cấu kiện chỉ phụ thuộc thứ tự trong bản thiết kế và toạ độ. `Assembly.run` liệt kê các bước
theo thứ tự; mỗi bước nằm trong một module cùng thư mục và chỉ thêm cấu kiện vào mô hình qua `asm.add`.
"""

from __future__ import annotations

import math

from backend.building import steel_shapes
from backend.building.assembly.balconies import add_balcony
from backend.building.assembly.circulation import add_entrance_steps, add_lifts, add_ramps
from backend.building.assembly.concrete_frame import add_declared_columns, add_structure
from backend.building.assembly.cranes import add_cranes
from backend.building.assembly.facades import add_curtain_walls, add_fins
from backend.building.assembly.metal_roof import add_girts, metal_roof_shape
from backend.building.assembly.mouldings import add_mouldings
from backend.building.assembly.openings import add_opening
from backend.building.assembly.railings import add_open_room_railings
from backend.building.assembly.records import Clad, GlassRun, OpenEdge, WallRef
from backend.building.assembly.roofs import add_roofs
from backend.building.assembly.slabs import add_slabs
from backend.building.assembly.spaces import add_spaces
from backend.building.assembly.spans import EPS, in_block
from backend.building.assembly.stair_planning import plan_stairs
from backend.building.assembly.stairs import Stair, add_stairs
from backend.building.assembly.walls import add_storey_walls
from backend.building.frame import Frame as StructFrame
from backend.building.frame import derive_frame
from backend.building.geometry.mesh import P2
from backend.building.geometry.plan import Grid, Loop, Rect, loops_from_cells, point_on_loops, union_cells
from backend.building.library.styles import Style, load_materials, load_style
from backend.building.model import Element, Model, Storey, unit
from backend.design.findings import Finding, Severity
from backend.design.queries import footprint_rects, rect
from backend.design.schema import BanThietKe, Cua, Mai, Phong

RAILING_PUBLIC = 1.1  # lan can công trình không phải nhà ở cao ít nhất 1,1 m
RAILING_APARTMENT = 1.4  # lan can ban công, lô gia nhà chung cư cao ít nhất 1,4 m (QCVN 04:2021/BXD mục 2.2.12)


def assemble(bt: BanThietKe) -> Model:
    return Assembly(bt).run().model


def paved_yard(bt: BanThietKe) -> tuple[float, float, float] | None:
    """Sân lát từ đường vào tới mặt nhà chính, rộng ra tới các nhà phụ đứng trên sân đó. Không có nhà phụ thì bỏ trống:
    lúc render tính theo tường ngoài."""
    main = [k.hcn for k in bt.khoi if not k.outbuilding]
    small = [k.hcn for k in bt.khoi if k.outbuilding]
    if not small or not main:
        return None
    front = min(h.y for h in main)
    beside = [*main, *(h for h in small if h.y < front)]
    return max(0.0, min(h.x for h in beside) - 1.0), min(bt.khu_dat.rong_m, max(h.x2 for h in beside) + 1.0), front


class Assembly:
    """Lắp mô hình từ bản thiết kế. Sau `run()`, các bước kiểm tra đọc lại tường, đường bao và khung ở đây."""

    def __init__(self, bt: BanThietKe):
        from backend.design.typical import expand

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
            yard=paved_yard(bt),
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
        self.steel_cols: dict[str, tuple[float, float, float, float]] = {}  # id cột thép → (x, y, dx, dy)
        self.steel_at: list[tuple[P2, str, str]] = []  # (tâm cột tính sẵn trong khung, tầng, id cột), để nối dầm
        self.stairs: dict[str, Stair] = {}  # id phòng thang tầng dưới → cầu thang đi lên từ đó
        self.wall_n: dict[str, int] = {}  # số thứ tự tường bao theo tầng
        self.roof_free: dict[str, tuple[bool, bool, bool, bool]] = {}  # mái tôn: phía nào không giáp mái/khối khác
        self.frame: StructFrame = derive_frame(bt, self.st.t_ext, self.st.t_slab,
                                               wood_d=self.st.wood_d if self.wood else None)
        self.metal: dict[str,
                         steel_shapes.MetalRoof] = {r.id: metal_roof_shape(self, r) for r in bt.mai if r.kieu == "ton"}

    def run(self) -> Assembly:
        for t in self.bt.tang:
            add_storey_walls(self, t.id)
        self.stairs = plan_stairs(self)
        for c in self.bt.cua:
            add_opening(self, c)
        add_curtain_walls(self)
        add_fins(self)
        add_slabs(self)
        add_roofs(self)
        add_declared_columns(self)
        add_structure(self)
        add_girts(self)
        add_cranes(self)
        for b in self.bt.ban_cong:
            add_balcony(self, b)
        add_open_room_railings(self)
        add_entrance_steps(self)
        add_ramps(self)
        add_stairs(self)
        add_lifts(self)
        add_mouldings(self)
        add_spaces(self)
        mats = load_materials()
        els = self.model.elements
        used = sorted({it.style for e in els for it in e.items} | {e.material for e in els})
        self.model.materials = {k: mats[k] for k in used}
        return self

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

    def finding(self, muc: Severity, ma: str, msg: str, *ids: str) -> None:
        self.model.findings.append(Finding(muc, ma, msg, ids))

    def footprint(self, storey: str) -> list[Rect]:
        return footprint_rects(self.bt, storey)

    def storey_loops(self, rects: list[Rect]) -> list[Loop]:
        if not rects:
            return []
        g = Grid(rects)
        return loops_from_cells(g, union_cells(g, rects))

    def halls_at(self, s: str) -> list:
        """Các khối thông tầng có mặt ở tầng s."""
        i = self.bt.storey_index(s)
        return [k for k in self.bt.khoi if k.thong_tang
                and self.bt.storey_index(k.tu_tang) <= i <= self.bt.storey_index(k.den_tang)]

    def ton_over(self, s: str, p: P2, q: P2) -> steel_shapes.MetalRoof | None:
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
        return round(self.bt.top(s, p) - self.st.t_slab, 6)

    def on_open_edge(self, s: str, p: P2, slack: float = 0.0) -> bool:
        """Điểm p nằm trên một đoạn đường bao không xây tường của tầng s (nới mỗi đầu thêm `slack`)."""
        for a, b in self.open_runs.get(s, []):
            u = unit(b[0] - a[0], b[1] - a[1])
            along = (p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1]
            off = -(p[0] - a[0]) * u[1] + (p[1] - a[1]) * u[0]
            if abs(off) < EPS and -slack - EPS <= along <= math.dist(a, b) + slack + EPS:
                return True
        return False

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

    def active(self, k, i: int) -> bool:
        """Khối k có mặt ở tầng chỉ số i."""
        return 0 <= i < len(self.bt.tang) and \
            self.bt.storey_index(k.tu_tang) <= i <= self.bt.storey_index(k.den_tang)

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

    def eave_rect(self, r: Mai) -> Rect:
        v = 0.0 if r.kieu == "bang" else r.vuon_m
        return (r.hcn.x - v, r.hcn.y - v, r.hcn.x2 + v, r.hcn.y2 + v)

    def has_ceiling(self, pid: str) -> bool:
        """Phòng có sàn (hoặc sàn mái) bê tông phía trên: không nằm trong lòng khối thông tầng, không nằm ngay dưới mái
        tôn."""
        p = self.rooms[pid]
        r = rect(p.hcn)
        mid = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
        i = self.bt.storey_index(p.tang)
        above = [k for k in self.bt.khoi if self.active(k, i + 1) and in_block(mid, k)]
        if any(not k.thong_tang or k.tu_tang == self.bt.tang[i + 1].id for k in above):
            return True
        if any(k.thong_tang and self.active(k, i) and self.active(k, i + 1) and in_block(mid, k)
               for k in self.bt.khoi) and not any(not k.thong_tang and self.active(k, i) and in_block(mid, k)
                                                   for k in self.bt.khoi):
            return False  # lòng khối thông tầng
        return self.ton_over(p.tang, mid, mid) is None
