"""Cầu thang trong nhà: chia bậc theo từng ô thang, khoét lỗ sàn, dựng vế thang và lan can.

Mỗi cầu thang đi từ phòng thang tầng dưới lên phòng thang ngay trên nó. Lan can gồm hai cấu kiện: "CT-<phòng>-LC" đi
theo hai vế (và các cạnh ô thang không có tường), thuộc tầng dưới; "CT-<phòng>-LCT" chắn mép lỗ sàn, thuộc tầng trên.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from backend.building.assembly.spans import EPS
from backend.building.geometry.mesh import P2
from backend.building.geometry.plan import area, point_on_loops, polyline_length, rects_overlap
from backend.building.library import railing_shapes, u_stair
from backend.building.library.shape_base import Parts
from backend.building.library.u_stair import GAP, INSET, StairLayout
from backend.building.model import Element, MeshItem
from backend.design.queries import rect
from backend.design.schema import BanThietKe, Phong

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

PRIMARY_RISER, PRIMARY_SLOPE = 0.15, 23.0  # cầu thang trường tiểu học: bậc ≤ 150 mm, dốc 22–24° (TCVN 8793 mục 5.1.9)
EDGE_RAIL_H = 1.1  # lan can mép lỗ sàn không cần cao hơn mức này (lan can ban công chung cư 1,4 m là chuyện khác)
MIN_OPEN = 0.3  # khe giữa hai đoạn tường ngắn hơn mức này không cần lan can


@dataclass(frozen=True)
class Stair:
    """Một cầu thang nối hai tầng liền nhau."""

    room: Phong
    above: Phong
    lay: StairLayout

    @property
    def id(self) -> str:
        return f"CT-{self.room.id}"


def step_limits(bt: BanThietKe) -> dict[str, float]:
    """Giới hạn bậc riêng của loại công trình, truyền vào `u_stair.layout`."""
    primary = bt.loai_cong_trinh == "truong_hoc" and bt.cap_hoc == "tieu_hoc"
    return {"riser_max": PRIMARY_RISER, "slope_deg": PRIMARY_SLOPE} if primary else {}


def plan_stairs(asm: Assembly) -> dict[str, Stair]:
    """Id phòng thang tầng dưới → cầu thang đi lên từ phòng đó, xếp theo tầng."""
    tang, kw = asm.bt.tang, step_limits(asm.bt)
    out = {}
    for lower, upper in zip(tang, tang[1:], strict=False):
        for p in asm.bt.phong:
            if p.tang != lower.id or p.loai != "thang":
                continue
            q = next((q for q in asm.bt.phong if q.tang == upper.id and q.loai == "thang"
                      and rects_overlap(rect(p.hcn), rect(q.hcn))), None)
            if q is not None:
                out[p.id] = Stair(p, q, u_stair.layout(*asm.clear_rect(p), lower.cao_m, **kw))
    return out


def next_foot(asm: Assembly, st: Stair) -> float | None:
    """Chiếu tới (s, tính trong ô thang `st`) của cầu thang đi tiếp lên từ tầng trên; None nếu `st` là thang cuối."""
    nxt = asm.stairs.get(st.above.id)
    if nxt is None or nxt.lay.along_x != st.lay.along_x:
        return None
    i = 0 if st.lay.along_x else 1
    return nxt.lay.foot + nxt.lay.origin[i] - st.lay.origin[i]


def stair_hole(asm: Assembly, st: Stair) -> list[P2]:
    """Lỗ ở sàn tầng trên: chừa chiếu tới của thang lên (`st`) và của thang đi tiếp, sâu nông có thể khác nhau."""
    lay = st.lay
    foot1 = lay.foot
    foot0 = next_foot(asm, st)
    if foot0 is None:
        foot0 = foot1
    split = lay.flight_w + (GAP if foot0 < foot1 else 0.0)  # khe giữa luôn để trống
    pts = [(foot0, 0.0), (foot0, split), (foot1, split), (foot1, lay.span), (lay.length, lay.span), (lay.length, 0.0)]
    if abs(foot0 - foot1) < EPS:
        pts = [pts[0], *pts[3:]]
    loop = [lay.xy(s, t) for s, t in pts]
    return loop if area(loop) < 0 else loop[::-1]  # lỗ đi thuận chiều kim đồng hồ


def floor_landings(asm: Assembly) -> float:
    """Diện tích phần sàn (chiếu tới) nằm trong các ô thang, m²."""
    arriving = {st.above.id for st in asm.stairs.values()}
    total = sum(st.lay.foot * st.lay.span for st in asm.stairs.values() if st.room.id not in arriving)
    return total + sum(st.lay.length * st.lay.span + area(stair_hole(asm, st)) for st in asm.stairs.values())


# ───────────────────────── cạnh ô thang không có tường ─────────────────────────


def open_spans(asm: Assembly, p: Phong, horizontal: bool, line: float, lo: float,
               hi: float) -> list[tuple[float, float]]:
    """Các đoạn không tường của cạnh phòng nằm trên đường `line`, từ lo tới hi (toạ độ mô hình)."""
    mid = ((lo + hi) / 2, line) if horizontal else (line, (lo + hi) / 2)
    if point_on_loops(mid, asm.loops.get(p.tang, [])):
        return []  # mặt ngoài nhà: tường bao, vách kính, hoặc phòng hở đã có lan can riêng
    # khung thép: tường xưởng cao suốt nhiều tầng ghi ở tầng dưới cùng
    refs = [w for s, ws in asm.walls.items() if s == p.tang or asm.steel for w in ws]
    i = 0 if horizontal else 1
    walls = sorted((min(w.a[i], w.b[i]), max(w.a[i], w.b[i])) for w in refs
                   if abs(w.a[1 - i] - line) < EPS and abs(w.b[1 - i] - line) < EPS)
    out, at = [], lo
    for a, b in [*walls, (hi, hi)]:
        if min(a, hi) - at > MIN_OPEN:
            out.append((at, min(a, hi)))
        at = max(at, b)
    return out


def open_sides(asm: Assembly, p: Phong, lay: StairLayout) -> dict[str, list[tuple[float, float]]]:
    """Đoạn không tường ở ba cạnh ô thang: "ve_1", "ve_2" (dọc hai vế, theo s) và "chieu_nghi" (cuối ô, theo t)."""
    h, (ox, oy) = p.hcn, lay.origin
    if lay.along_x:
        spans = {"ve_1": (True, h.y, h.x, h.x2, ox), "ve_2": (True, h.y2, h.x, h.x2, ox),
                 "chieu_nghi": (False, h.x2, h.y, h.y2, oy)}
    else:
        spans = {"ve_1": (False, h.x, h.y, h.y2, oy), "ve_2": (False, h.x2, h.y, h.y2, oy),
                 "chieu_nghi": (True, h.y2, h.x, h.x2, ox)}
    return {k: [(a - o, b - o) for a, b in open_spans(asm, p, horiz, line, lo, hi)]
            for k, (horiz, line, lo, hi, o) in spans.items()}


def _clip(spans: list[tuple[float, float]], lo: float, hi: float) -> list[tuple[float, float]]:
    return [(max(a, lo), min(b, hi)) for a, b in spans if min(b, hi) - max(a, lo) > MIN_OPEN]


# ───────────────────────── cấu kiện ─────────────────────────


def add_stairs(asm: Assembly) -> None:
    arriving = {st.above.id for st in asm.stairs.values()}
    for st in asm.stairs.values():
        lay = st.lay
        asm.add(Element(
            id=st.id, ifc_class="IfcStair", predefined="HALF_TURN_STAIR", name="Cầu thang chữ U",
            storey=st.room.tang, material=asm.m("cau_thang"), origin=(0.0, 0.0, asm.bt.elevation(st.room.tang)),
            items=[MeshItem(mesh, asm.m(role)) for mesh, role in u_stair.flights(lay)], props=lay.props(),
        ))
        _add_flight_rail(asm, st, st.room.id in arriving)
        _add_edge_rail(asm, st)


def edge_rail_height(asm: Assembly) -> float:
    return min(asm.railing_h, EDGE_RAIL_H)


def _add_flight_rail(asm: Assembly, st: Stair, arriving: bool) -> None:
    """Lan can dọc khe giữa hai vế, thêm các cạnh ngoài không có tường."""
    lay = st.lay
    parts, length = u_stair.well_rail(lay, edge_rail_height(asm) if arriving else 0.0)
    gap = u_stair.bar_step(lay)
    sides = open_sides(asm, st.room, lay)
    runs: list[tuple[Parts, float]] = []
    for flight, key, t, lo in ((1, "ve_1", INSET, u_stair.start_post(lay.foot)),
                               (2, "ve_2", lay.span - INSET, u_stair.top_post(lay))):
        runs += [u_stair.flight_rail(lay, flight, t, a, b) for a, b in _clip(sides[key], lo, lay.length - INSET)]
    for a, b in _clip(sides["chieu_nghi"], INSET, lay.span - INSET):
        runs.append(u_stair.cross_rail(lay, lay.length - INSET, a, b, lay.height / 2, posts=True))
    if runs:
        gap = railing_shapes.STEEL_STEP
        parts += [x for more, _ in runs for x in more]
        length += sum(n for _, n in runs)
    _rail_element(asm, f"{st.id}-LC", "Lan can cầu thang", st.room.tang, parts, u_stair.RAIL_H,
                  gap - railing_shapes.STEEL_BAR, length)


def edge_rail_paths(asm: Assembly, st: Stair) -> tuple[list[P2], list[list[P2]]]:
    """Tim lan can chắn mép lỗ sàn ở tầng trên, theo (s, t): đường chính nối đầu trên vế 2 sang chân thang đi tiếp, ở
    tầng cuối thì chắn ngang chỗ vế 1 tới tường; và các đường dọc cạnh ô thang không có tường."""
    lay = st.lay
    t0, t1 = lay.lanes
    foot0 = next_foot(asm, st)
    turn = u_stair.start_post(lay.foot if foot0 is None else min(foot0, lay.foot))
    path = [(u_stair.top_post(lay), t1), (turn, t1)]
    if foot0 is None:
        path.append((turn, INSET))
    else:
        path.append((turn, t0))
        if u_stair.start_post(foot0) - turn > EPS:
            path.append((u_stair.start_post(foot0), t0))
    sides = open_sides(asm, st.above, lay)
    half = railing_shapes.STEEL_POST / 2
    more = [[(a + half, lay.span + INSET), (b - half, lay.span + INSET)]
            for a, b in _clip(sides["ve_2"], lay.foot + lay.tread, lay.length)]
    more += [[(lay.length + INSET, a + half), (lay.length + INSET, b - half)]
             for a, b in _clip(sides["chieu_nghi"], 0.0, lay.span)]
    if foot0 is None:
        more += [[(a + half, -INSET), (b - half, -INSET)] for a, b in _clip(sides["ve_1"], lay.foot, lay.length)]
    return path, more


def _add_edge_rail(asm: Assembly, st: Stair) -> None:
    h = edge_rail_height(asm)
    path, more = edge_rail_paths(asm, st)
    main, *others = [[st.lay.xy(s, t) for s, t in p] for p in [path, *more]]
    parts = railing_shapes.steel_railing(main, h, last_post=next_foot(asm, st) is None)
    parts += [x for p in others for x in railing_shapes.steel_railing(p, h)]
    _rail_element(asm, f"{st.id}-LCT", "Lan can mép ô thang", st.above.tang, parts, h,
                  railing_shapes.steel_railing_gap(), sum(polyline_length(p) for p in [main, *others]))


def _rail_element(asm: Assembly, eid: str, name: str, storey: str, parts: Parts, h: float, gap: float,
                  length: float) -> None:
    asm.add(Element(
        id=eid, ifc_class="IfcRailing", predefined="GUARDRAIL", name=name, storey=storey,
        material=asm.m("lan_can_thep"), origin=(0.0, 0.0, asm.bt.elevation(storey)),
        items=[MeshItem(mesh, asm.m(role)) for mesh, role in parts],
        props={"cao_m": h, "khe_ho_m": round(gap, 4), "dai_m": round(length, 3), "kieu": "song_thep", "o_thang": 1},
    ))
