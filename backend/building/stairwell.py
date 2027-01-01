"""Buồng thang ở từng tầng: chỗ nào đứng được, cửa nào mở vào, cánh cửa quét tới đâu.

Bước chia bậc dùng để chọn cách xếp vế ít vướng cửa nhất, bộ luật dùng để báo chỗ vướng.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass

from backend.building.assembly.stairs import Stair, next_foot
from backend.building.door_swing import Leaf, door_leaves
from backend.building.geometry.plan import Rect
from backend.building.library.u_stair import GAP, WAIST, StairLayout
from backend.building.overhead import HEADROOM
from backend.design.queries import edge_line, opening_segment
from backend.design.schema import Cua, Phong

TOL = 0.005
STAND = 0.3  # ngay sau cửa phải có sàn sâu ít nhất ngần này
OVERLAP = 0.05  # cửa lấn vào chỗ không đứng được ít hơn mức này thì bỏ qua
OPPOSITE = {"truoc": "sau", "sau": "truoc", "trai": "phai", "phai": "trai"}


@dataclass(frozen=True)
class Block:
    """Phần buồng thang không đứng được ở một tầng."""

    rect: Rect
    why: str  # "bậc thang" | "lỗ sàn" | "gầm thang"


@dataclass(frozen=True)
class Well:
    """Buồng thang ở một tầng: thang đi lên từ đó (`up`) và thang từ tầng dưới lên tới đó (`down`)."""

    room: Phong
    clear: Rect  # phần lọt lòng
    up: Stair | None
    down: Stair | None
    blocks: tuple[Block, ...]

    @property
    def lay(self) -> StairLayout:
        return (self.up or self.down).lay

    @property
    def front(self) -> str:
        """Cạnh có chân thang."""
        return (("trai", "phai") if self.lay.along_x else ("truoc", "sau"))[self.lay.flip]

    @property
    def lanes(self) -> list[tuple[StairLayout, float, float]]:
        """Các vế có người bước lên xuống ở tầng này: (cầu thang, t đầu, t cuối)."""
        out = []
        if self.up is not None:
            out.append((self.up.lay, 0.0, self.up.lay.flight_w))
        if self.down is not None:
            out.append((self.down.lay, self.down.lay.flight_w + GAP, self.down.lay.span))
        return out


@dataclass(frozen=True)
class WellDoor:
    """Cửa đi trên tường buồng thang: `canh` là cạnh của buồng thang; `leaves` chỉ có khi cửa mở vào buồng thang."""

    cua: Cua
    canh: str
    lo: float  # hai mép cửa, toạ độ dọc tường
    hi: float
    leaves: tuple[Leaf, ...]


def _under_limit(lay: StairLayout) -> float:
    """Đi được dưới vế 2 tới vị trí s nào (gầm cao từ HEADROOM); qua hết ô nếu chiếu nghỉ cũng đủ cao."""
    half, slope = lay.height / 2, lay.rise / lay.tread
    if half - WAIST >= HEADROOM:
        return lay.length
    return min(lay.land, max(lay.foot, lay.land - (HEADROOM + WAIST * math.hypot(1, slope) - half) / slope))


def wells(stairs: dict[str, Stair], clear: dict[str, Rect]) -> list[Well]:
    """Buồng thang từng tầng của các cầu thang `stairs`. `clear`: phần lọt lòng theo id phòng."""
    down = {st.above.id: st for st in stairs.values()}
    rooms = {p.id: p for st in stairs.values() for p in (st.room, st.above)}
    out = []
    for p in rooms.values():
        up, dn = stairs.get(p.id), down.get(p.id)
        blocks = []
        if up is not None:
            lay = up.lay
            blocks.append(Block(lay.rect(lay.foot, lay.length, 0.0, lay.flight_w), "bậc thang"))
            limit = _under_limit(lay)
            if dn is None and limit < lay.length - TOL:
                blocks.append(Block(lay.rect(limit, lay.length, lay.flight_w, lay.span), "gầm thang"))
        if dn is not None:
            lay, foot = dn.lay, next_foot(stairs, dn)
            blocks.append(Block(lay.rect(lay.foot, lay.length, lay.flight_w, lay.span), "lỗ sàn"))
            blocks.append(Block(lay.rect(lay.foot if foot is None else foot, lay.length, 0.0, lay.flight_w + GAP),
                                "lỗ sàn"))
        out.append(Well(p, clear[p.id], up, dn, tuple(blocks)))
    return out


def doors_into(well: Well, rooms: dict[str, Phong], doors: Iterable[Cua]) -> list[WellDoor]:
    """Các cửa đi thông vào buồng thang, kể cả cửa khai ở phòng bên cạnh."""
    out = []
    for c in doors:
        owner = rooms[c.phong]
        if c.loai != "cua_di" or owner.tang != well.room.tang:
            continue
        own = owner.id == well.room.id
        canh = c.canh if own else OPPOSITE[c.canh]
        i = 0 if canh in ("truoc", "sau") else 1
        a, b = opening_segment(owner, c)
        lo, hi = a[i], b[i]
        if not own:
            (_, line), start = edge_line(well.room.hcn, canh)
            length = well.room.hcn.rong if i == 0 else well.room.hcn.sau
            if abs(a[1 - i] - line) > TOL or not start < (lo + hi) / 2 < start + length:
                continue
        leaves = door_leaves(c, well.room, well.clear) if own else []
        out.append(WellDoor(c, canh, lo, hi, tuple(leaves)))
    return out


def standing(well: Well, canh: str, lo: float, hi: float) -> tuple[float, str]:
    """Dải sàn sâu STAND ngay trong buồng thang, dọc đoạn lo–hi của cạnh `canh`: (đoạn dài nhất còn đứng được, chỗ không
    đứng được chiếm nhiều nhất là gì)."""
    x0, y0, x1, y1 = well.clear
    strip = {"truoc": (lo, y0, hi, y0 + STAND), "sau": (lo, y1 - STAND, hi, y1),
             "trai": (x0, lo, x0 + STAND, hi), "phai": (x1 - STAND, lo, x1, hi)}[canh]
    i = 0 if canh in ("truoc", "sau") else 1
    lost = []
    for b in well.blocks:
        low, high = [max(strip[k], b.rect[k]) for k in (0, 1)], [min(strip[k], b.rect[k]) for k in (2, 3)]
        if min(high[0] - low[0], high[1] - low[1]) > TOL:
            lost.append((low[i], high[i], b.why))
    free, at = 0.0, strip[i]
    for a, b, _ in [*sorted(lost), (strip[i + 2], strip[i + 2], "")]:
        free, at = max(free, a - at), max(at, b)
    return free, max(lost, key=lambda x: x[1] - x[0])[2] if lost else ""


def no_floor(well: Well, d: WellDoor) -> str | None:
    """Cửa mở vào chỗ không đứng được thì chỗ đó là gì. Cửa ở cạnh chân thang luôn có chiếu tới phía trong."""
    free, why = standing(well, d.canh, d.lo, d.hi)
    return why if d.canh != well.front and free < d.hi - d.lo - OVERLAP else None


def leaf_on_steps(well: Well, d: WellDoor) -> Leaf | None:
    """Cánh cửa quét trúng bậc thang hoặc lỗ sàn khi mở từ 0° tới 90°."""
    def sweeps(leaf: Leaf, r: Rect) -> bool:
        pts = (leaf.at(leaf.r * k / 10, math.pi / 36 * a) for k in range(1, 11) for a in range(19))
        return any(r[0] + 0.02 < x < r[2] - 0.02 and r[1] + 0.02 < y < r[3] - 0.02 for x, y in pts)

    return next((leaf for leaf in d.leaves if any(sweeps(leaf, b.rect) for b in well.blocks)), None)


def landing_left(well: Well, d: WellDoor) -> float:
    """Chỗ còn lại trước bậc đầu của các vế đang dùng khi cửa mở 90°; vô cùng nếu cánh không đứng chắn vế nào."""
    left = math.inf
    for leaf in d.leaves:
        ends = [leaf.hinge, leaf.at(leaf.r, math.pi / 2)]
        for lay, t0, t1 in well.lanes:
            s0, s1 = sorted(lay.s_of(p[lay.axis]) for p in ends)
            a, b = sorted(lay.t_of(p[1 - lay.axis]) for p in ends)
            if b < 0.1 or a > lay.span - 0.1:
                continue  # cánh áp sát tường bên
            if min(b, t1) - max(a, t0) >= 0 and s0 < lay.foot:
                left = min(left, lay.foot - s1)
    return left
