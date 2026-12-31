"""Các tờ chi tiết thang: mỗi kiểu chồng thang một bộ gồm mặt bằng thang từng tầng, mặt cắt dọc và chi tiết bậc.

Tầng nào có cầu thang giống tầng dưới thì chung một mặt bằng; chồng thang giống nhau thì chung một bộ hình.
"""

from __future__ import annotations

from backend.building.assembly.assembler import Assembly
from backend.outputs.drawings.axes import AxisGrid
from backend.outputs.drawings.elements import Panel, fmt_level
from backend.outputs.drawings.extract import View
from backend.outputs.drawings.stair_groups import Stack, distinct_stacks, near_axes
from backend.outputs.drawings.stair_plan import stair_plan
from backend.outputs.drawings.stair_section import detail_panel, section_panel, storeys_text


def stair_sheets(views: dict[str, View], asm: Assembly, grid: AxisGrid) -> list[tuple[str, list[Panel]]]:
    """(tên thang, các hình) để dàn trang; mặt cắt và chi tiết bậc đi chung một nhóm, tách khỏi mặt bằng."""
    found = distinct_stacks(asm)
    only = sum(len(nums) for _, nums in found) == 1
    out: list[tuple[str, list[Panel]]] = []
    for stack, nums in found:
        name = "Cầu thang" if only else "Thang " + ", ".join(str(n) for n in nums)
        plans = _plans(views, asm, stack)
        if plans:
            out.append((name, plans))
        view = views.get(f"ct_{stack.so}")
        if view is not None:
            where = near_axes(grid, stack.stairs[0])
            title = f"MẶT CẮT {stack.so}-{stack.so}" + (f" ({where})" if where else "")
            out.append((name, [section_panel(view, asm, stack, grid, title), _step_detail(asm, stack)]))
    return out


def _plans(views: dict[str, View], asm: Assembly, stack: Stack) -> list[Panel]:
    """Mặt bằng tầng dưới cùng, mỗi kiểu tầng giữa một hình, và tầng trên cùng."""
    level = asm.bt.elevation
    # tầng giữa: phụ thuộc cả thang lên tới (down) lẫn thang đi tiếp (up)
    index = {id(st): n for n, g in enumerate(stack.groups) for st in g.stairs}
    pairs = [(None, stack.stairs[0]), *zip(stack.stairs, stack.stairs[1:], strict=False), (stack.stairs[-1], None)]
    kinds: list[tuple[tuple, list]] = []
    for down, up in pairs:
        key = (index.get(id(down)), index.get(id(up)))
        if kinds and kinds[-1][0] == key:
            kinds[-1][1].append((down, up))
        else:
            kinds.append((key, [(down, up)]))
    out = []
    for _, same in kinds:
        (down, up), last = same[0], same[-1]
        first_id, last_id = ((u.room if u else d.above).tang for d, u in (same[0], last))
        view = views.get(f"mb_{first_id}")
        if view is None:
            continue
        landings = [level(st.room.tang) + st.lay.height / 2 for st in (down or up, last[0] or last[1])]
        title = f"{storeys_text(asm, first_id, last_id).upper()} (CỐT {_span(level(first_id), level(last_id))})"
        out.append(stair_plan(view, asm, down, up, title, stack.so, _span(*landings)))
    return out


def _span(low: float, high: float) -> str:
    """Cao độ của một nhóm tầng: "+3.900", hoặc "+7.200 ... +19.200"."""
    return " ... ".join(dict.fromkeys((fmt_level(low), fmt_level(high))))


def _step_detail(asm: Assembly, stack: Stack) -> Panel:
    """Chi tiết bậc của tầng dưới cùng. Tầng khác cỡ bậc thì tên hình nói rõ là bậc của tầng nào; cỡ bậc của mọi tầng
    đã ghi ở mặt cắt."""
    one = stack.groups[0]
    sizes = {(round(g.first.lay.rise, 4), round(g.first.lay.tread, 4)) for g in stack.groups}
    where = f" ({storeys_text(asm, one.first.room.tang, one.last.room.tang).upper()})" if len(sizes) > 1 else ""
    return detail_panel(asm, one.first.lay, "CHI TIẾT BẬC, LAN CAN" + where)
