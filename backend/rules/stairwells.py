"""Luật buồng thang: chỗ đứng trước bậc đầu (chiếu tới), cửa vào buồng thang, khoảng trống trên đầu.

Số đo lấy từ cầu thang đã dựng (`asm.stairs`) và khối 3D quanh nó. Hệ (s, t) của ô thang: s đi từ chân thang vào cuối
ô, vế 1 (đi lên) ở t nhỏ, vế 2 (lên tới tầng trên) ở t lớn. Nhà ở theo TCVN 13967:2024 mục 5.11, loại khác theo QCVN
06:2022 mục 3.4.3, 3.3.6.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass

from backend.building.assembly.stairs import Stair, next_foot, open_spans, step_limits
from backend.building.door_swing import Leaf, door_leaves
from backend.building.geometry.mesh import V3
from backend.building.geometry.plan import Rect
from backend.building.library import u_stair
from backend.building.library.u_stair import GAP, WAIST, StairLayout
from backend.building.model import Element
from backend.building.overhead import Overhead
from backend.design.queries import rect
from backend.design.schema import Cua, Phong
from backend.number_format import metres, trimmed
from backend.rules.base import NHA_O, Context, Hit, element_points, error, lower_first, rule, warning
from backend.rules.egress_base import egress_rule, storey_name
from backend.rules.egress_exits import required_flight
from backend.rules.functional import door_centre, door_target
from backend.rules.structural import HEADROOM

TOL = 0.005
STAND = 0.3  # ngay sau cửa phải có sàn sâu ít nhất ngần này
DOORWAY = 0.6  # chỗ thông hẹp hơn mức này thì không lách qua được
GRID = 0.05  # bước đo ngang lối đi
FINE = 5  # sát ngưỡng thì chia nhỏ mỗi bước đo thành ngần này phần
OVERLAP = 0.05  # cửa lấn vào chỗ không đứng được ít hơn mức này thì bỏ qua
FLIGHT_HOUSE = 0.7  # bề rộng vế tối thiểu của nhà ở (TCVN 13967:2024 mục 5.11)
OPPOSITE = {"truoc": "sau", "sau": "truoc", "trai": "phai", "phai": "trai"}
SIDE = {"truoc": "trước", "sau": "sau", "trai": "trái", "phai": "phải"}
COVERS = ("IfcBeam", "IfcColumn", "IfcSlab", "IfcRoof", "IfcStair", "IfcWall")
COVER_NAMES = {"IfcBeam": "dầm", "IfcColumn": "cột", "IfcSlab": "sàn", "IfcRoof": "mái",
               "IfcStair": "vế thang phía trên", "IfcWall": "tường"}


# ───────────────────────── chỗ không đứng được trong buồng thang ─────────────────────────


@dataclass(frozen=True)
class Block:
    """Phần buồng thang không đứng được ở một tầng."""

    rect: Rect
    why: str  # "bậc thang" | "lỗ sàn" | "gầm thang"


@dataclass(frozen=True)
class Well:
    """Buồng thang ở một tầng: thang đi lên từ đó (`up`) và thang từ tầng dưới lên tới đó (`down`)."""

    room: Phong
    up: Stair | None
    down: Stair | None
    blocks: tuple[Block, ...]

    @property
    def lay(self) -> StairLayout:
        return (self.up or self.down).lay

    @property
    def lanes(self) -> list[tuple[StairLayout, float, float]]:
        """Các vế có người bước lên xuống ở tầng này: (cầu thang, t đầu, t cuối)."""
        out = []
        if self.up is not None:
            out.append((self.up.lay, 0.0, self.up.lay.flight_w))
        if self.down is not None:
            out.append((self.down.lay, self.down.lay.flight_w + GAP, self.down.lay.span))
        return out


def _rect(lay: StairLayout, s0: float, s1: float, t0: float, t1: float) -> Rect:
    (x0, y0), (x1, y1) = lay.xy(s0, t0), lay.xy(s1, t1)
    return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)


def _under_limit(lay: StairLayout) -> float:
    """Đi được dưới vế 2 tới vị trí s nào (gầm cao từ HEADROOM); qua hết ô nếu chiếu nghỉ cũng đủ cao."""
    half, slope = lay.height / 2, lay.rise / lay.tread
    if half - WAIST >= HEADROOM:
        return lay.length
    return min(lay.land, max(lay.foot, lay.land - (HEADROOM + WAIST * math.hypot(1, slope) - half) / slope))


def wells(ctx: Context) -> list[Well]:
    asm = ctx.asm
    down = {st.above.id: st for st in asm.stairs.values()}
    out = []
    for p in ctx.bt.phong:
        up, dn = asm.stairs.get(p.id), down.get(p.id)
        blocks = []
        if up is not None:
            blocks.append(Block(_rect(up.lay, up.lay.foot, up.lay.length, 0.0, up.lay.flight_w), "bậc thang"))
            limit = _under_limit(up.lay)
            if dn is None and limit < up.lay.length - TOL:
                blocks.append(Block(_rect(up.lay, limit, up.lay.length, up.lay.flight_w, up.lay.span), "gầm thang"))
        if dn is not None:
            lay, foot = dn.lay, next_foot(asm, dn)
            blocks.append(Block(_rect(lay, lay.foot, lay.length, lay.flight_w, lay.span), "lỗ sàn"))
            blocks.append(Block(_rect(lay, lay.foot if foot is None else foot, lay.length, 0.0, lay.flight_w + GAP),
                                "lỗ sàn"))
        if blocks:
            out.append(Well(p, up, dn, tuple(blocks)))
    return out


# ───────────────────────── chiếu tới ─────────────────────────


def _ahead(ctx: Context, lay: StairLayout, storey: str, t0: float, t1: float) -> float:
    """Khoảng trống từ chân thang về phía trước tới bức tường gần nhất chắn ngang vế đang xét, m."""
    asm, i = ctx.asm, 0 if lay.along_x else 1
    near = -math.inf
    for s, walls in asm.walls.items():
        if s != storey and not asm.steel:
            continue
        for w in walls:
            if abs(w.a[i] - w.b[i]) > TOL:
                continue
            lo, hi = sorted((w.a[1 - i] - lay.origin[1 - i], w.b[1 - i] - lay.origin[1 - i]))
            face = w.a[i] - lay.origin[i] + (w.t if w.kind == "ngoai" else w.t / 2)
            if min(hi, t1) - max(lo, t0) > 0.1 and face <= lay.foot + TOL:
                near = max(near, face)
    return lay.foot - near


def _front_side(lay: StairLayout) -> str:
    return "trai" if lay.along_x else "truoc"


def _resized(ctx: Context, st: Stair, dl: float = 0.0, dw: float = 0.0) -> StairLayout:
    lay = st.lay
    return u_stair.layout(0.0, 0.0, lay.length + dl, lay.span - dw, lay.height, **step_limits(ctx.bt))


def _remedy(ctx: Context, st: Stair, extra: float, narrowest: float, storeys: list[str]) -> str:
    """Cách sửa có số: dài thêm, hẹp bớt, hoặc mở thông phía trước. `extra`: sàn trống trước ô thang khi không tường."""

    def enough(lay: StairLayout) -> bool:
        return lay.along_x and lay.foot + extra >= lay.flight_w - TOL

    steps = [round(0.05 * k, 2) for k in range(1, 101)]
    ways = []
    dl = next((d for d in steps if enough(_resized(ctx, st, dl=d))), None)
    if dl is not None:
        ways.append(f"kéo dài phòng thang thêm {trimmed(dl)} m")
    for d in steps:
        if (st.lay.span - d - GAP) / 2 < narrowest - TOL:
            break
        lay = _resized(ctx, st, dw=d)
        if enough(lay):
            ways.append(f"thu hẹp bề ngang bớt {trimmed(d)} m (vế còn {trimmed(lay.flight_w)} m)")
            break
    front = _opens_to(ctx, st, storeys)
    if front is not None:
        ways.append(f"bỏ tường ở chân thang, cho thông với {lower_first(front.ten)} (ghi mo_thong)")
    return ", hoặc ".join(ways) if ways else "cần phòng thang dài hơn"


def _opens_to(ctx: Context, st: Stair, storeys: list[str]) -> Phong | None:
    """Phòng trước chân thang có thể mở thông: nhà ở thì phòng nào cũng được; loại khác chỉ hành lang hở (hành lang bên
    dẫn trực tiếp vào cầu thang bộ loại 2, QCVN 06 mục 3.2.1b)."""
    lay = st.lay
    out = None
    for s in storeys:
        p = ctx.room_at(s, lay.xy(-0.4, lay.span / 2))
        if p is None or p.loai not in ("hanh_lang", "sanh", "khach", "sinh_hoat"):
            return None
        if ctx.bt.loai_cong_trinh != "nha_o" and p.ho is None:
            return None
        x0, y0, x1, y1 = ctx.clear_rect(p)
        if lay.foot + (x1 - x0 if lay.along_x else y1 - y0) < lay.flight_w - TOL:
            return None
        out = out or p
    return out


def _landings(ctx: Context, narrowest: float, clause: str) -> Iterator[Hit]:
    for e in ctx.model.by_class("IfcStair"):
        st = ctx.asm.stairs.get(e.id.removeprefix("CT-"))
        if st is None:
            continue
        lay = st.lay
        ends = [(st.room.tang, _ahead(ctx, lay, st.room.tang, 0.0, lay.flight_w)),
                (st.above.tang, _ahead(ctx, lay, st.above.tang, lay.flight_w + GAP, lay.span))]
        short = [(s, d) for s, d in ends if d < lay.flight_w - TOL]
        if not short:
            continue
        depth = min(d for _, d in short)
        at = " và ".join(lower_first(storey_name(ctx, s)) for s, _ in short)
        rooms = {st.room.id, st.above.id}
        doors = max((c.rong_m for c in ctx.bt.cua if c.phong in rooms and c.loai == "cua_di"), default=0.0)
        yield error(f"{e.name} {e.id}: chiếu tới (chỗ trống trước bậc đầu) sâu {trimmed(depth)} m ở {at}, hẹp hơn vế "
                    f"thang {trimmed(lay.flight_w)} m{clause}; "
                    + _remedy(ctx, st, depth - lay.foot, max(narrowest, doors), [s for s, _ in short]), e.id)


@rule("chieu_toi_thang", "quy_chuan", "Chiếu tới của cầu thang", "tcvn13967_5.11", loai=NHA_O)
def landings(ctx: Context):
    yield from _landings(ctx, FLIGHT_HOUSE, "")


@egress_rule("chieu_toi_thoat_nan", "Chiếu tới của cầu thang thoát nạn", "qcvn06_3.4.1")
def landings_escape(ctx: Context):
    yield from _landings(ctx, required_flight(ctx), " (mục 3.4.3)")


# ───────────────────────── cửa vào buồng thang ─────────────────────────


@dataclass(frozen=True)
class WellDoor:
    """Cửa đi trên tường buồng thang: `canh` là cạnh của buồng thang; `leaves` chỉ có khi cửa mở vào buồng thang."""

    cua: Cua
    canh: str
    lo: float  # hai mép cửa, toạ độ dọc tường
    hi: float
    leaves: tuple[Leaf, ...]


def _doors(ctx: Context, well: Well) -> list[WellDoor]:
    rooms = {p.id: p for p in ctx.bt.phong}
    out = []
    for c in ctx.bt.cua:
        if c.loai != "cua_di" or c.id not in ctx.elements or rooms[c.phong].tang != well.room.tang:
            continue
        own = c.phong == well.room.id
        if not own and door_target(ctx, c) != well.room.id:
            continue
        canh = c.canh if own else OPPOSITE[c.canh]
        x, y = door_centre(rooms[c.phong], c)
        at = x if canh in ("truoc", "sau") else y
        leaves = door_leaves(c, well.room, ctx.clear_rect(well.room)) if own else []
        out.append(WellDoor(c, canh, at - c.rong_m / 2, at + c.rong_m / 2, tuple(leaves)))
    return out


def _strip(clear: Rect, canh: str, lo: float, hi: float) -> Rect:
    """Dải sàn sâu STAND ngay trong buồng thang, dọc đoạn lo–hi của cạnh `canh`."""
    x0, y0, x1, y1 = clear
    return {"truoc": (lo, y0, hi, y0 + STAND), "sau": (lo, y1 - STAND, hi, y1),
            "trai": (x0, lo, x0 + STAND, hi), "phai": (x1 - STAND, lo, x1, hi)}[canh]


def _standing(well: Well, strip: Rect, canh: str) -> tuple[float, str]:
    """(đoạn dài nhất của dải còn đứng được, chỗ không đứng được chiếm nhiều nhất là gì)."""
    i = 0 if canh in ("truoc", "sau") else 1
    lost = []
    for b in well.blocks:
        lo, hi = [max(strip[k], b.rect[k]) for k in (0, 1)], [min(strip[k], b.rect[k]) for k in (2, 3)]
        if min(hi[0] - lo[0], hi[1] - lo[1]) > TOL:
            lost.append((lo[i], hi[i], b.why))
    free, at = 0.0, strip[i]
    for a, b, _ in [*sorted(lost), (strip[i + 2], strip[i + 2], "")]:
        free, at = max(free, a - at), max(at, b)
    return free, max(lost, key=lambda x: x[1] - x[0])[2] if lost else ""


def _sweeps(leaf: Leaf, r: Rect) -> bool:
    """Cánh cửa quét qua hình chữ nhật r khi mở từ 0° tới 90°."""
    pts = (leaf.at(leaf.r * k / 10, math.pi / 36 * a) for k in range(1, 11) for a in range(19))
    return any(r[0] + 0.02 < x < r[2] - 0.02 and r[1] + 0.02 < y < r[3] - 0.02 for x, y in pts)


def _flipped(ctx: Context, d: WellDoor) -> str | None:
    """Cách ghi cửa để cánh mở ra phía ngoài buồng thang."""
    other = next((p for p in ctx.bt.phong if p.id == door_target(ctx, d.cua)), None)
    if other is None:
        return None
    at = (d.lo + d.hi) / 2 - (other.hcn.x if d.canh in ("truoc", "sau") else other.hcn.y)
    return f"phong = {other.id}, canh = {OPPOSITE[d.canh]}, cach_m = {trimmed(at, 3)}"


NO_FLOOR = {
    "bậc thang": "mở vào giữa bậc thang của {room}, chỗ đó không có sàn để đứng",
    "lỗ sàn": "mở vào khoảng trống của {room} (lỗ sàn cho thang từ tầng dưới lên), chỗ đó không có sàn để đứng",
    "gầm thang": "mở vào gầm thang của {room}, chỗ đó cao chưa tới 2 m",
}


@rule("loi_vao_thang", "cong_nang", "Cửa và lối vào buồng thang", "nguyen_tac")
def stair_doors(ctx: Context):
    for well in wells(ctx):
        room, clear = well.room, ctx.clear_rect(well.room)
        name = f"{lower_first(room.ten)} ({room.id})"
        front, foot = _front_side(well.lay), min(lay.foot for lay, _, _ in well.lanes)
        doors, usable = _doors(ctx, well), False
        blocked = False
        for d in doors:
            free, why = _standing(well, _strip(clear, d.canh, d.lo, d.hi), d.canh)
            if d.canh != front and free < d.hi - d.lo - OVERLAP:
                blocked = True
                fix = ("dời cửa sang tường khác" if foot < d.hi - d.lo else
                       f"dời cửa về chỗ chiếu tới (trong {trimmed(foot)} m đầu, tính từ mặt trong tường {SIDE[front]})")
                yield error(f"cửa {d.cua.id} {NO_FLOOR[why].format(room=name)}; {fix} hoặc cho mở sang phòng khác",
                            d.cua.id, room.id)
                continue
            usable = True
            hit = next((leaf for leaf in d.leaves if any(_sweeps(leaf, b.rect) for b in well.blocks)), None)
            if hit is not None:
                yield error(f"cửa {d.cua.id} mở vào {name}: cánh dài {trimmed(hit.r)} m quét trúng bậc thang, trước "
                            f"bậc chỉ trống {trimmed(foot)} m; {_swing_fix(ctx, d, well, hit)}", d.cua.id, room.id)
        spans = _openings(ctx, well)
        if blocked or not (doors or spans):  # đã báo ở cửa; hoặc phòng thang bít kín, luật loi_di lo
            continue
        if not usable and all(_standing(well, _strip(clear, k, a, b), k)[0] < DOORWAY - TOL for k, a, b in spans):
            sides = " và ".join(SIDE[k] for k in dict.fromkeys(k for k, _, _ in spans))
            yield error(f"{room.ten} ({room.id}) chỉ thông ra ở cạnh {sides}, còn chân thang nằm sát tường cạnh "
                        f"{SIDE[front]}: không có chỗ bước lên, bước xuống thang. Đặt phòng thang sao cho cạnh "
                        f"{SIDE[front]} giáp hành lang, sảnh rồi ghi mo_thong hoặc thêm cửa ở cạnh đó", room.id)


def _openings(ctx: Context, well: Well) -> list[tuple[str, float, float]]:
    """Các đoạn không tường quanh buồng thang: (cạnh, đầu, cuối), toạ độ dọc tường."""
    x0, y0, x1, y1 = rect(well.room.hcn)
    sides = {"truoc": (True, y0, x0, x1), "sau": (True, y1, x0, x1), "trai": (False, x0, y0, y1),
             "phai": (False, x1, y0, y1)}
    return [(k, a, b) for k, v in sides.items() for a, b in open_spans(ctx.asm, well.room, *v) if b - a > DOORWAY]


def _swing_fix(ctx: Context, d: WellDoor, well: Well, leaf: Leaf) -> str:
    deeper = f"cần chiếu tới sâu từ {trimmed(leaf.r)} m"
    if ctx.bt.loai_cong_trinh != "nha_o":
        deeper = f"cần chiếu tới sâu từ {trimmed(leaf.r + required_flight(ctx))} m"
        if well.room.tang != ctx.bt.tang_1:  # tầng trên thoát nạn vào buồng thang: cửa mở theo chiều đó (3.2.10)
            return deeper
    flipped = _flipped(ctx, d)
    return f"{deeper}, hoặc cho cửa mở ra ngoài buồng thang ({flipped})" if flipped else deeper


@egress_rule("canh_cua_thang", "Cánh cửa mở vào buồng thang không lấn chiếu thang", "qcvn06_3.4.1")
def leaves_on_landings(ctx: Context):
    """Cánh vẽ mở 90°. Bản thiết kế không ghi cửa mở được tới 180° (áp vào tường) hay không nên chỉ cảnh báo."""
    need = required_flight(ctx)
    for well in wells(ctx):
        for d in _doors(ctx, well):
            if any(_sweeps(leaf, b.rect) for leaf in d.leaves for b in well.blocks):
                continue  # đã báo lỗi ở loi_vao_thang
            left = math.inf
            for leaf in d.leaves:
                ends = [leaf.hinge, leaf.at(leaf.r, math.pi / 2)]
                for lay, t0, t1 in well.lanes:
                    i = 0 if lay.along_x else 1
                    s0, s1 = sorted(p[i] - lay.origin[i] for p in ends)
                    a, b = sorted(p[1 - i] - lay.origin[1 - i] for p in ends)
                    if b < 0.1 or a > lay.span - 0.1:
                        continue  # cánh áp sát tường bên
                    if min(b, t1) - max(a, t0) >= 0 and s0 < lay.foot:
                        left = min(left, lay.foot - s1)
            if left < need - TOL:
                yield warning(f"cửa {d.cua.id} mở 90° vào {lower_first(well.room.ten)} ({well.room.id}) thì trước bậc "
                              f"thang chỉ còn {trimmed(left)} m, nhỏ hơn {trimmed(need)} m (mục 3.4.3); nới chiếu tới, "
                              "dời cửa, hoặc dùng cửa mở được 180° áp vào tường", d.cua.id, well.room.id)


# ───────────────────────── khoảng trống trên đầu ─────────────────────────


def _rows(st: Stair, z: float) -> Iterator[list[tuple[float, float, float]]]:
    """Các hàng điểm đặt chân, từ sàn dưới (cao độ z) lên sàn trên: mỗi hàng là một nhát cắt ngang lối đi, các điểm cách
    nhau GRID. Trên vế thang nhát cắt đi ngang vế; trên chiếu nghỉ đi dọc chiều sâu, từ giữa vế 1 sang giữa vế 2."""
    lay, w = st.lay, st.lay.flight_w
    for flight, t0 in ((1, 0.0), (2, w + GAP)):
        for a, b, h in lay.steps(flight):
            for s in (a + 0.02, (a + b) / 2, b - 0.02):
                yield [(*lay.xy(s, t0 + t), z + h) for t in _grid(w)]
    for t in _grid(lay.span - w):
        yield [(*lay.xy(lay.land + s, w / 2 + t), z + lay.height / 2) for s in _grid(lay.length - lay.land)]


def _grid(size: float) -> list[float]:
    n = max(1, round(size / GRID))
    return [size * (k + 0.5) / n for k in range(n)]


def _finer(row: list[V3]) -> list[V3]:
    """Hàng điểm đo mịn gấp FINE lần, phủ đúng bề rộng cũ."""
    (x0, y0, _), (x1, y1, _) = row[:2]
    parts = [(k + 0.5) / FINE - 0.5 for k in range(FINE)]
    return [(x + (x1 - x0) * p, y + (y1 - y0) * p, z) for x, y, z in row for p in parts]


def _free_width(over: Overhead, row: list[V3], need: float) -> tuple[float, tuple[float, str] | None]:
    """Bề rộng liền còn cao từ HEADROOM trên một hàng, và (khoảng trống, id) của khối vướng thấp nhất."""
    for points in (row, _finer(row)):
        hits = over.below(points, HEADROOM - TOL)
        free = _longest_free(hits) * math.dist(points[0], points[1])
        if abs(free - need) > 2 * GRID:
            break
    return free, min((h for h in hits if h is not None), default=None)


def _headroom(ctx: Context, need: float, why: str) -> Iterator[Hit]:
    """Lối đi cao từ HEADROOM phải rộng ít nhất `need`: dầm, cột nhô vào sát tường thì được, chắn ngang thì không."""
    covers = [(e, _bounds(e)) for e in ctx.model.elements if e.ifc_class in COVERS]
    for st in ctx.asm.stairs.values():
        lay, z0 = st.lay, ctx.bt.elevation(st.room.tang)
        x0, y0, x1, y1 = _rect(lay, 0.0, lay.length, 0.0, lay.span)
        over = Overhead((e for e, (lo, hi) in covers if e.id != st.id and lo[0] < x1 and hi[0] > x0 and lo[1] < y1
                         and hi[1] > y0 and lo[2] < z0 + lay.height + HEADROOM and hi[2] > z0), (x0, y0, x1, y1))
        worst = None
        for row in _rows(st, z0):
            free, low = _free_width(over, row, need)
            if low and free < need - GRID / FINE:
                worst = min(filter(None, (worst, (round(free, 2), *low))))
        if worst:
            free, clear, oid = worst
            cls = ctx.elements[oid].ifc_class
            if free > 2 * GRID:
                above = f" (cách mặt bậc {metres(clear)})" if clear > TOL else ""
                yield error(f"Cầu thang {st.id}: {COVER_NAMES[cls]} {oid} nhô vào ô thang{above}, lối đi cao từ "
                            f"{metres(HEADROOM)} chỉ còn rộng {trimmed(free)} m, nhỏ hơn {trimmed(need)} m{why}; "
                            "nới bề ngang phòng thang", st.id, oid)
                continue
            fix = ("xếp phòng thang hoặc các khối nhà sao cho dầm chạy theo mép phòng thang" if cls == "IfcBeam"
                   else "tăng chiều cao tầng hoặc dời phòng thang")
            yield error(f"Cầu thang {st.id}: từ mặt bậc lên {COVER_NAMES[cls]} {oid} chỉ còn {metres(clear)}, thấp hơn "
                        f"{metres(HEADROOM)}{why}, đi lên bị vướng đầu; {fix}", st.id, oid)


def _bounds(e: Element) -> tuple[V3, V3]:
    xs, ys, zs = zip(*element_points(e), strict=True)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def _longest_free(hits: list) -> int:
    best = run = 0
    for h in hits:
        run = 0 if h is not None else run + 1
        best = max(best, run)
    return best


@rule("tren_dau_thang", "quy_chuan", "Khoảng trống phía trên bậc thang", "tcvn13967_5.11", loai=NHA_O)
def stair_headroom(ctx: Context):
    yield from _headroom(ctx, FLIGHT_HOUSE, "")


@egress_rule("tren_dau_thoat_nan", "Khoảng trống phía trên cầu thang thoát nạn", "qcvn06_3.3.6")
def stair_headroom_escape(ctx: Context):
    yield from _headroom(ctx, required_flight(ctx), " của đường thoát nạn (mục 3.3.6)")
