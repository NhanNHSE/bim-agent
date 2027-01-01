"""Không gian (IfcSpace) của phòng và ban công."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.building.assembly.spans import in_block
from backend.building.model import Space
from backend.design.queries import rect

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

def add_spaces(asm: Assembly) -> None:
    for p in asm.bt.phong:
        r = rect(p.hcn)
        mid = ((r[0] + r[2]) / 2, (r[1] + r[3]) / 2)
        z0 = asm.bt.elevation(p.tang, mid)
        top = asm.bt.top(p.tang, mid) - asm.st.t_slab
        i = asm.bt.storey_index(p.tang)
        deck = any(not k.thong_tang and asm.active(k, i) and in_block(mid, k) for k in asm.bt.khoi)
        hall = next((k for k in asm.bt.khoi if k.thong_tang and k.tu_tang == p.tang and in_block(mid, k)), None)
        if hall is not None and not deck:  # phòng trong lòng khối thông tầng cao suốt tới đỉnh khối
            top = asm.wall_top(hall.den_tang, mid, mid)
        asm.model.spaces.append(Space(
            id=p.id, name=p.ten, storey=p.tang, loai=p.loai,
            polygon=[(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])], z0=z0, height=round(top - z0, 6),
        ))
    for b in asm.bt.ban_cong:
        r = rect(b.hcn)
        asm.model.spaces.append(Space(
            id=b.id, name=b.ten, storey=b.tang, loai="ngoai_troi",
            polygon=[(r[0], r[1]), (r[2], r[1]), (r[2], r[3]), (r[0], r[3])],
            z0=asm.bt.elevation(b.tang), height=2.4,
        ))
