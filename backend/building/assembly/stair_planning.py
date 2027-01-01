"""Chia bậc cho từng buồng thang: chân thang ở đầu nào, vế đi lên nằm bên nào.

Thang chữ U lên tới tầng nào cũng bước ra ở đúng đầu đã bước vào, đầu kia là chiếu nghỉ lưng chừng. Vì vậy cả chồng
thang chung một kiểu: chân thang ở đầu có lối vào, hai vế xếp sao cho cửa không mở vào bậc thang, lỗ sàn. Nhờ vậy nhà
soi gương thì thang cũng soi gương.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import TYPE_CHECKING

from backend.building.assembly.stairs import Stair, step_limits
from backend.building.geometry.plan import rects_overlap
from backend.building.library import u_stair
from backend.building.stairwell import doors_into, landing_left, leaf_on_steps, no_floor, wells
from backend.design.queries import opening_segment, rect
from backend.design.schema import BanThietKe, Phong

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

MIN_SHARED = 0.3  # đoạn chung ngắn hơn mức này (m) không phải lối đi


def plan_stairs(asm: Assembly) -> dict[str, Stair]:
    """Id phòng thang tầng dưới → cầu thang đi lên từ phòng đó, xếp theo tầng."""
    out = {}
    for chain in _chains(asm.bt):
        far = _foot_at_far_end(asm, chain)
        usual, other = (_lay_out(asm, chain, far, swap) for swap in (False, True))
        out |= other if _trouble(asm, other) < _trouble(asm, usual) else usual
    order = [p.id for t in asm.bt.tang for p in asm.bt.phong if p.tang == t.id]
    return {pid: out[pid] for pid in order if pid in out}


def _chains(bt: BanThietKe) -> list[list[Phong]]:
    """Các chồng phòng thang, mỗi chồng từ dưới lên; phòng thang không có thang nào nối tới thì bỏ."""
    shafts = {t.id: [p for p in bt.phong if p.tang == t.id and p.loai == "thang"] for t in bt.tang}
    chains: list[list[Phong]] = []
    for lower, upper in zip(bt.tang, bt.tang[1:], strict=False):
        for p in shafts[lower.id]:
            q = next((q for q in shafts[upper.id] if rects_overlap(rect(p.hcn), rect(q.hcn))), None)
            if q is None:
                continue
            chain = next((c for c in chains if c[-1].id == p.id), None)
            if chain is None:
                chains.append(chain := [p])
            chain.append(q)
    return chains


def _lay_out(asm: Assembly, chain: list[Phong], flip: bool, swap: bool) -> dict[str, Stair]:
    heights, limits = {t.id: t.cao_m for t in asm.bt.tang}, step_limits(asm.bt)
    return {p.id: Stair(p, q, u_stair.layout(*asm.clear_rect(p), heights[p.tang], flip=flip, swap=swap, **limits))
            for p, q in zip(chain, chain[1:], strict=False)}


def _trouble(asm: Assembly, stairs: dict[str, Stair]) -> tuple[int, float]:
    """(số cửa mở vào chỗ không có sàn hay quét trúng bậc, tổng số mét mà cánh cửa mở ra làm chỗ đứng trước bậc hẹp hơn
    một vế)."""
    rooms = {p.id: p for p in asm.bt.phong}
    bad, short = 0, 0.0
    for well in wells(stairs, {pid: asm.clear_rect(p) for pid, p in rooms.items() if p.loai == "thang"}):
        for d in doors_into(well, rooms, asm.bt.cua):
            if no_floor(well, d) or leaf_on_steps(well, d):
                bad += 1
            else:
                short += max(0.0, well.lay.flight_w - landing_left(well, d))
    return bad, round(short, 2)


# ───────────────────────── chân thang ─────────────────────────


def _foot_at_far_end(asm: Assembly, chain: list[Phong]) -> bool:
    """True: chân thang ở cạnh phải (thang chạy theo x) hoặc cạnh sau. Chọn đầu có lối vào ở nhiều tầng hơn; ngang nhau
    thì cạnh trái, cạnh trước."""
    near = far = 0
    for p in chain:
        ways = list(_ways_in(asm.bt, p, 0 if u_stair.runs_along_x(asm.clear_rect(p)) else 1))
        near += any(lo < 0.5 for lo, _ in ways)
        far += any(hi > 0.5 for _, hi in ways)
    return far > near


def _ways_in(bt: BanThietKe, p: Phong, axis: int) -> Iterator[tuple[float, float]]:
    """Các lối vào phòng `p`: chiếm từ đâu tới đâu dọc buồng thang (0 là đầu gần, 1 là đầu xa)."""
    room = rect(p.hcn)
    beside = {q.id: q for q in bt.phong if q.tang == p.tang and q.id != p.id}
    found = [rect(q.hcn) for q in beside.values() if q.id in p.mo_thong or p.id in q.mo_thong]
    for c in bt.cua:
        owner = p if c.phong == p.id else beside.get(c.phong)
        if c.loai == "cua_di" and owner is not None:
            (x0, y0), (x1, y1) = opening_segment(owner, c)
            found.append((x0, y0, x1, y1))
    start, length = room[axis], room[axis + 2] - room[axis]
    for r in found:
        lo, hi = [max(room[i], r[i]) for i in (0, 1)], [min(room[i], r[i]) for i in (2, 3)]
        size = [hi[i] - lo[i] for i in (0, 1)]
        if min(size) > -1e-6 and max(size) > MIN_SHARED:
            yield (lo[axis] - start) / length, (hi[axis] - start) / length
