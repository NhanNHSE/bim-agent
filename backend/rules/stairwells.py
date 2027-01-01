"""Luật buồng thang: chỗ đứng trước bậc đầu (chiếu tới), cửa vào buồng thang.

Số đo lấy từ cầu thang đã dựng (`asm.stairs`); chỗ nào đứng được, cửa nào vướng: `building/stairwell.py`. Hệ (s, t) của
ô thang: s đi từ chân thang vào cuối ô, vế 1 (đi lên) ở t nhỏ, vế 2 (lên tới tầng trên) ở t lớn. Nhà ở theo TCVN
13967:2024 mục 5.11, loại khác theo QCVN 06:2022 mục 3.4.3.
"""

from __future__ import annotations

import math
from collections.abc import Iterator

from backend.building.assembly.stairs import Stair, open_spans, step_limits
from backend.building.door_swing import Leaf
from backend.building.library import u_stair
from backend.building.library.u_stair import GAP, StairLayout
from backend.building.stairwell import (
    OPPOSITE,
    Well,
    WellDoor,
    doors_into,
    landing_left,
    leaf_on_steps,
    no_floor,
    standing,
    wells,
)
from backend.design.queries import rect
from backend.design.schema import Phong
from backend.number_format import trimmed
from backend.rules.base import NHA_O, Context, Hit, error, lower_first, rule, warning
from backend.rules.egress_base import egress_rule, storey_name
from backend.rules.egress_exits import required_flight
from backend.rules.functional import door_target

TOL = 0.005
DOORWAY = 0.6  # chỗ thông hẹp hơn mức này thì không lách qua được
FLIGHT_HOUSE = 0.7  # bề rộng vế tối thiểu của nhà ở (TCVN 13967:2024 mục 5.11)
SIDE = {"truoc": "trước", "sau": "sau", "trai": "trái", "phai": "phải"}


# ───────────────────────── chiếu tới ─────────────────────────


def _ahead(ctx: Context, lay: StairLayout, storey: str, t0: float, t1: float) -> float:
    """Khoảng trống từ chân thang về phía trước tới bức tường gần nhất chắn ngang vế đang xét, m."""
    asm, i = ctx.asm, lay.axis
    near = -math.inf
    for s, walls in asm.walls.items():
        if s != storey and not asm.steel:
            continue
        for w in walls:
            if abs(w.a[i] - w.b[i]) > TOL:
                continue
            lo, hi = sorted((lay.t_of(w.a[1 - i]), lay.t_of(w.b[1 - i])))
            face = lay.s_of(w.a[i]) + (w.t if w.kind == "ngoai" else w.t / 2)
            if min(hi, t1) - max(lo, t0) > 0.1 and face <= lay.foot + TOL:
                near = max(near, face)
    return lay.foot - near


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


def _wells(ctx: Context) -> list[Well]:
    order = [p.id for p in ctx.bt.phong]
    clear = {p.id: ctx.clear_rect(p) for p in ctx.bt.phong if p.loai == "thang"}
    return sorted(wells(ctx.asm.stairs, clear), key=lambda w: order.index(w.room.id))


def _doors(ctx: Context, well: Well) -> list[WellDoor]:
    return doors_into(well, {p.id: p for p in ctx.bt.phong}, [c for c in ctx.bt.cua if c.id in ctx.elements])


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
    for well in _wells(ctx):
        room, front = well.room, well.front
        name = f"{lower_first(room.ten)} ({room.id})"
        foot = min(lay.foot for lay, _, _ in well.lanes)
        doors, usable = _doors(ctx, well), False
        blocked = False
        for d in doors:
            why = no_floor(well, d)
            if why:
                blocked = True
                fix = ("dời cửa sang tường khác" if foot < d.hi - d.lo else
                       f"dời cửa về chỗ chiếu tới (trong {trimmed(foot)} m đầu, tính từ mặt trong tường {SIDE[front]})")
                yield error(f"cửa {d.cua.id} {NO_FLOOR[why].format(room=name)}; {fix} hoặc cho mở sang phòng khác",
                            d.cua.id, room.id)
                continue
            usable = True
            hit = leaf_on_steps(well, d)
            if hit is not None:
                yield error(f"cửa {d.cua.id} mở vào {name}: cánh dài {trimmed(hit.r)} m quét trúng bậc thang, trước "
                            f"bậc chỉ trống {trimmed(foot)} m; {_swing_fix(ctx, d, well, hit)}", d.cua.id, room.id)
        spans = _openings(ctx, well)
        if blocked or not (doors or spans):  # đã báo ở cửa; hoặc phòng thang bít kín, luật loi_di lo
            continue
        if not usable and all(standing(well, k, a, b)[0] < DOORWAY - TOL for k, a, b in spans):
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
    for well in _wells(ctx):
        for d in _doors(ctx, well):
            if leaf_on_steps(well, d):
                continue  # đã báo lỗi ở loi_vao_thang
            left = landing_left(well, d)
            if left < need - TOL:
                yield warning(f"cửa {d.cua.id} mở 90° vào {lower_first(well.room.ten)} ({well.room.id}) thì trước bậc "
                              f"thang chỉ còn {trimmed(left)} m, nhỏ hơn {trimmed(need)} m (mục 3.4.3); nới chiếu tới, "
                              "dời cửa, hoặc dùng cửa mở được 180° áp vào tường", d.cua.id, well.room.id)
