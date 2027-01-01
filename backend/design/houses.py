"""Tách khu đất có nhiều ngôi nhà đứng riêng thành từng nhà, để kiểm những điều khoản viết cho một nhà: người ở nhà này
không thoát ra bằng cầu thang của nhà kia."""

from __future__ import annotations

from backend.design.queries import rect
from backend.design.schema import HCN, BanThietKe, Khoi

TOUCH = 1e-3  # m: hai khối cách nhau ít hơn là xây liền


def gap(a: HCN, b: HCN) -> float:
    """Khoảng hở giữa hai hình, tính theo trục xa hơn; chồng hay chạm nhau thì ≤ 0."""
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = rect(a), rect(b)
    return max(ax0 - bx1, bx0 - ax1, ay0 - by1, by0 - ay1)


def _joined(bt: BanThietKe, a: Khoi, b: Khoi) -> bool:
    """Hai khối thuộc cùng một nhà: có tầng chung mà xây liền nhau, hoặc khối này đứng trên khối kia."""
    (a0, a1), (b0, b1) = ((bt.storey_index(k.tu_tang), bt.storey_index(k.den_tang)) for k in (a, b))
    return a0 <= b1 + 1 and b0 <= a1 + 1 and gap(a.hcn, b.hcn) < TOUCH


def house_blocks(bt: BanThietKe) -> list[list[Khoi]]:
    """Các khối chia theo từng ngôi nhà đứng riêng; nhà và khối giữ thứ tự khai trong bản thiết kế."""
    groups: list[list[Khoi]] = []
    for k in bt.khoi:
        near = [g for g in groups if any(_joined(bt, k, o) for o in g)]
        groups = [g for g in groups if g not in near] + [[o for g in near for o in g] + [k]]
    order = {k.id: n for n, k in enumerate(bt.khoi)}
    return sorted((sorted(g, key=lambda k: order[k.id]) for g in groups), key=lambda g: order[g[0].id])


def houses(bt: BanThietKe) -> list[BanThietKe]:
    """Mỗi ngôi nhà một bản thiết kế, trên cùng khu đất, giữ nguyên mã mọi mục. Nhận bản đã nở tầng điển hình."""
    groups = house_blocks(bt)
    if len(groups) < 2:
        return [bt]

    def owner(h: HCN) -> int:
        """Nhà chứa hình `h` hoặc ở gần nó nhất (sảnh, mái). Bậc, cột gắn với sảnh, ban công thì theo sảnh: nhà bảo vệ
        có khi đứng gần bậc hơn cả nhà chính."""
        h = next((b.hcn for b in bt.ban_cong if gap(b.hcn, h) < TOUCH), h)
        return min(range(len(groups)), key=lambda n: min(gap(h, k.hcn) for k in groups[n]))

    return [_one_house(bt, g, lambda h, n=n: owner(h) == n) for n, g in enumerate(groups)]


def _one_house(bt: BanThietKe, blocks: list[Khoi], mine) -> BanThietKe:
    ids = {k.id for k in blocks}
    low = min(bt.ground_index, *(bt.storey_index(k.tu_tang) for k in blocks))
    high = max(bt.ground_index, *(bt.storey_index(k.den_tang) for k in blocks))
    storeys = bt.tang[low:high + 1]
    levels = {t.id for t in storeys}
    rooms = [p for p in bt.phong if p.tang in levels and mine(p.hcn)]
    room_ids = {p.id for p in rooms}
    return bt.model_copy(update={
        "tang": storeys,
        "khoi": blocks,
        "phong": rooms,
        "cua": [c for c in bt.cua if c.phong in room_ids],
        "cot": [c for c in bt.cot if c.tang in levels and mine(HCN(x=c.x, y=c.y, rong=0.01, sau=0.01))],
        "ban_cong": [b for b in bt.ban_cong if b.tang in levels and mine(b.hcn)],
        "mai": [m for m in bt.mai if m.tren_tang in levels and mine(m.hcn)],
        "bac": [b for b in bt.bac if mine(b.hcn)],
        "doc_xe": [d for d in bt.doc_xe if d.tang in levels and mine(d.hcn)],
        "vach_kinh": [v for v in bt.vach_kinh if v.khoi in ids],
        "lam": [v for v in bt.lam if v.khoi in ids],
        "cau_truc": [v for v in bt.cau_truc if v.khoi in ids],
    })
