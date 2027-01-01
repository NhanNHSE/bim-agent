"""Các chồng cầu thang của căn nhà: thang nào nối tiếp thang nào, những tầng nào giống nhau, và lượt vẽ mặt cắt dọc
từng chồng."""

from __future__ import annotations

from dataclasses import dataclass

from backend.building.assembly.assembler import Assembly
from backend.building.assembly.stairs import Stair
from backend.outputs.drawings.axes import AxisGrid
from backend.outputs.drawings.extract import Camera, DrawingPass

BEFORE, AFTER = 0.6, 0.5  # mặt cắt thang vẽ thêm ngần này ngoài ô thang: phía chân thang, phía chiếu nghỉ (m)
BELOW, ABOVE = 0.35, 1.5  # và ngần này dưới sàn thấp nhất, trên sàn cao nhất


@dataclass(frozen=True)
class Group:
    """Các cầu thang liền nhau trong một chồng có cùng số bậc, kích thước, chiều cao tầng."""

    stairs: tuple[Stair, ...]

    @property
    def first(self) -> Stair:
        return self.stairs[0]

    @property
    def last(self) -> Stair:
        return self.stairs[-1]


@dataclass(frozen=True)
class Stack:
    so: int  # 1, 2, 3… theo thứ tự trong bản thiết kế
    stairs: tuple[Stair, ...]  # từ dưới lên

    @property
    def groups(self) -> list[Group]:
        out: list[list[Stair]] = []
        for st in self.stairs:
            if out and _shape(out[-1][-1]) == _shape(st):
                out[-1].append(st)
            else:
                out.append([st])
        return [Group(tuple(g)) for g in out]


def _shape(st: Stair) -> tuple:
    lay = st.lay
    sizes = (lay.length, lay.span, lay.height, lay.tread, lay.foot)
    return (lay.along_x, lay.flip, lay.swap, lay.n1, *(round(v, 4) for v in sizes))


def stacks(asm: Assembly) -> list[Stack]:
    arriving = {st.above.id for st in asm.stairs.values()}
    out = []
    for st in asm.stairs.values():
        if st.room.id in arriving:
            continue
        chain = [st]
        while chain[-1].above.id in asm.stairs:
            chain.append(asm.stairs[chain[-1].above.id])
        out.append(Stack(len(out) + 1, tuple(chain)))
    return out


def same_as(asm: Assembly, a: Stack, b: Stack) -> bool:
    """Hai chồng thang dùng chung được một bộ hình: cùng bậc ở mọi tầng, cửa buồng thang cùng chỗ."""
    def doors(st: Stair) -> list[tuple]:
        return sorted((c.loai, c.canh, c.cach_m or 0.0, c.rong_m) for c in asm.bt.cua if c.phong == st.room.id)

    return len(a.stairs) == len(b.stairs) and all(
        p.room.tang == q.room.tang and _shape(p) == _shape(q) and doors(p) == doors(q)
        for p, q in zip(a.stairs, b.stairs, strict=True))


def distinct_stacks(asm: Assembly) -> list[tuple[Stack, list[int]]]:
    """Mỗi kiểu chồng thang một lần, kèm số thứ tự các chồng dùng chung hình."""
    out: list[tuple[Stack, list[int]]] = []
    for s in stacks(asm):
        found = next((nums for t, nums in out if same_as(asm, t, s)), None)
        if found is None:
            out.append((s, [s.so]))
        else:
            found.append(s.so)
    return out


def near_axes(grid: AxisGrid, st: Stair) -> str:
    """Chỗ của ô thang theo trục: "TRỤC 2-3 / E-G"; chuỗi rỗng nếu không kẹp được giữa hai trục."""
    h = st.room.hcn
    names = []
    for axes, lo, hi in ((grid.x, h.x, h.x2), (grid.y, h.y, h.y2)):
        left = [a for a in axes if a.pos <= lo + 0.3]
        right = [a for a in axes if a.pos >= hi - 0.3]
        if not left or not right:
            return ""
        names.append(f"{left[-1].ten}-{right[0].ten}")
    return "TRỤC " + " / ".join(names)


# ───────────────────────── lượt vẽ mặt cắt ─────────────────────────


def section_t(st: Stair) -> float:
    """t của mặt cắt dọc: giữa vế 2, nhìn về vế 1."""
    return st.lay.span - st.lay.flight_w / 2


def section_pass(asm: Assembly, stack: Stack) -> DrawingPass:
    """Mặt cắt dọc qua vế 2 của một chồng thang, chỉ nhìn trong buồng thang."""
    from backend.rules.base import element_points

    lay, bt = stack.stairs[0].lay, asm.bt
    z0 = bt.elevation(stack.stairs[0].room.tang) - BELOW
    z1 = bt.elevation(stack.stairs[-1].above.tang) + ABOVE
    s0, s1, t = -BEFORE, lay.length + AFTER, section_t(stack.stairs[0])
    x, y = lay.xy((s0 + s1) / 2, t)
    # nhìn về phía t giảm: trục z của camera ngược hướng nhìn, trục x sang phải
    d = -1.0 if lay.swap else 1.0
    z_dir, x_dir = ((0.0, d, 0.0), (-d, 0.0, 0.0)) if lay.along_x else ((d, 0.0, 0.0), (0.0, d, 0.0))
    camera = Camera((x, y, (z0 + z1) / 2), z_dir, x_dir, s1 - s0, z1 - z0, t + 0.2)
    # chỉ giữ cấu kiện chạm hộp nhìn, cho nhanh
    ax, ay, bx, by = lay.rect(s0, s1, -0.2, t + 0.01)
    keep = []
    for e in asm.model.elements:
        pts = list(element_points(e))
        if pts and all(min(p[i] for p in pts) <= hi and max(p[i] for p in pts) >= lo
                       for i, (lo, hi) in enumerate(((ax, bx), (ay, by), (z0, z1)))):
            keep.append(e.id)
    return DrawingPass(f"ct-{stack.so}", camera, tuple(keep))


def stair_passes(asm: Assembly) -> list[DrawingPass]:
    return [section_pass(asm, s) for s, _ in distinct_stacks(asm)]
