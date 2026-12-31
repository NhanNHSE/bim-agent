"""Phần dùng chung của các luật thoát nạn theo QCVN 06:2022/BXD (bản hợp nhất 2026), cho loại công trình khác nhà ở:
nhóm phòng, lối ra tầng, đồ thị thoát nạn. Các luật nằm ở egress_exits.py, egress_routes.py, fire_limits.py.

Mức lỗi: QCVN là quy chuẩn bắt buộc. Điều kiện dự án mà bản thiết kế không thể hiện được (sprinkler, báo cháy, loại
buồng thang, khoang cháy) thì nêu thành cảnh báo hay gợi ý kèm giả định. Giả định chung (ghi trong lời báo khi dùng
tới): bậc chịu lửa I, cấp nguy hiểm cháy kết cấu S0; nhà xưởng hạng C; bề rộng cửa ghi trong bản thiết kế là bề rộng
thông thủy. Chùa không có nhóm F (Bảng 6): chỉ áp các điều không phụ thuộc nhóm.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import combinations

from backend.building.geometry.plan import Pt
from backend.design.schema import Phong
from backend.number_format import trimmed
from backend.rules.base import Context, lower_first, rule
from backend.rules.fire_safety import CIRCULATION, TECH_TOP, EscapeGraph, Node, occupants

QCVN06 = frozenset({"chung_cu", "truong_hoc", "van_phong", "nha_xuong", "chua"})
GROUPED_TYPES = QCVN06 - {"chua"}  # có nhóm nguy hiểm cháy trong Bảng 6
SERVICE = frozenset({"kho", "wc", "ky_thuat", "thang_may", "giat"})  # phòng phụ trợ: không phải chỗ đi thoát nạn
EGRESS_RULES: set[str] = set()
EPS = 1e-6


def egress_rule(ma: str, ten: str, nguon: str, loai: frozenset[str] = QCVN06):
    EGRESS_RULES.add(ma)
    return rule(ma, "quy_chuan", ten, nguon, loai=loai)


def storey_name(ctx: Context, s: str) -> str:
    return next(t.ten for t in ctx.bt.tang if t.id == s)


# ───────────────────────── phần dùng chung ─────────────────────────


def storeys_checked(ctx: Context) -> list[str]:
    """Các tầng có phòng, trừ tầng kỹ thuật trên cùng không quá 300 m² (3.2.6.2b cho phép một lối ra)."""
    above = [t.id for t in ctx.bt.tang if not t.ham]
    out = []
    for t in ctx.bt.tang:
        kinds = [p.loai for p in ctx.bt.phong if p.tang == t.id]
        if not kinds:
            continue
        if (t.id == above[-1] and len(above) > 1 and all(k in TECH_TOP for k in kinds)
                and ctx.footprint_area(t.id) <= 300 + EPS):
            continue
        out.append(t.id)
    return out


def room_groups(ctx: Context, s: str) -> list[list[Phong]]:
    """Các gian phòng của tầng: phòng không phải hành lang, sảnh, thang; phòng thông nhau gộp làm một gian."""
    rooms = {p.id: p for p in ctx.bt.phong if p.tang == s and p.loai not in CIRCULATION | {"thang_may"}}
    parent = {i: i for i in rooms}

    def root(i: str) -> str:
        while parent[i] != i:
            i = parent[i]
        return i

    for p in rooms.values():
        for o in p.mo_thong:
            if o in rooms:
                parent[root(o)] = root(p.id)
    groups: dict[str, list[Phong]] = {}
    for p in rooms.values():
        groups.setdefault(root(p.id), []).append(p)
    return list(groups.values())


@dataclass
class Opening:
    """Một lỗ mở (cửa, chỗ thông) dẫn ra khỏi gian phòng hay ra khỏi tầng."""

    id: str
    label: str
    a: Pt
    b: Pt
    width: float
    nodes: list[str] = field(default_factory=list)


def opening_of(nodes: list[Node], ident: str, label: str) -> Opening:
    n0 = nodes[0]
    cx = sum(n.pt[0] for n in nodes) / len(nodes)
    cy = sum(n.pt[1] for n in nodes) / len(nodes)
    ux, uy = n0.along
    h = n0.width / 2
    a, b = (cx - ux * h, cy - uy * h), (cx + ux * h, cy + uy * h)
    return Opening(ident, label, a, b, n0.width, [n.id for n in nodes])


def group_openings(g: EscapeGraph, ids: set[str]) -> list[Opening]:
    """Các lỗ mở dẫn ra khỏi gian phòng: cửa ra sân, cửa hay chỗ thông sang phòng khác (không kể ra ban công)."""
    by: dict[str, list[Node]] = {}
    for n in g.nodes.values():
        if any(r in ids for r in n.rooms) and (n.outside or any(r not in ids for r in n.rooms)):
            by.setdefault(n.opening, []).append(n)
    return [opening_of(ns, k, k) for k, ns in by.items()]


def floor_exits(ctx: Context, g: EscapeGraph) -> list[Opening]:
    """Lối ra thoát nạn của tầng (3.2.1): tầng 1 là cửa ra sân và cạnh hở của phòng hở; tầng khác là buồng thang bộ.
    Không kể lối ra chỉ đi tới được qua phòng phụ trợ (kho, WC, kỹ thuật)."""
    rooms, order = g.rooms, {p.id: i for i, p in enumerate(ctx.bt.phong)}
    out: list[Opening] = []
    if g.ground:
        for n in g.nodes.values():
            if n.outside and rooms[n.rooms[0]].loai not in SERVICE:
                out.append(opening_of([n], n.id, f"cửa {n.id}"))
        for r, edges in g.open_edges.items():
            if rooms[r].loai in SERVICE:
                continue
            for k, (a, b) in enumerate(edges):
                out.append(Opening(r, f"cạnh hở {k + 1} của {lower_first(rooms[r].ten)}", a, b, math.dist(a, b)))
        return out
    stairs: dict[str, list[Node]] = {}
    for n in g.nodes.values():
        stair = [r for r in n.rooms if rooms[r].loai == "thang"]
        other = [r for r in n.rooms if rooms[r].loai != "thang"]
        if stair and other and all(rooms[r].loai not in SERVICE for r in other):
            stairs.setdefault(stair[0], []).append(n)
    for sid in sorted(stairs, key=order.__getitem__):
        ns = stairs[sid]
        first = [n for n in ns if n.opening == ns[0].opening]
        op = opening_of(first, sid, f"buồng thang {sid}")
        op.nodes = [n.id for n in ns]
        out.append(op)
    return out


def endpoints(o: Opening) -> list[Pt]:
    return [o.a, o.b]


def gap(a: Opening, b: Opening, along: float | None) -> float:
    """Khoảng cách giữa hai lối ra theo 3.2.8: đo giữa hai cạnh xa nhất; nhỏ hơn 7 m thì đo giữa hai cạnh gần nhất.
    `along`: quãng đi theo hành lang giữa tâm hai lối ra (hai buồng thang nối bằng hành lang), None là đường thẳng."""
    if along is not None:
        far, near = along + (a.width + b.width) / 2, along - (a.width + b.width) / 2
    else:
        pairs = [math.dist(p, q) for p in endpoints(a) for q in endpoints(b)]
        far, near = max(pairs), min(pairs)
    return far if far >= 7 - EPS else max(near, 0.0)


def diagonal(rects: list[tuple[float, float, float, float]]) -> float:
    pts = [(x, y) for x0, y0, x1, y1 in rects for x in (x0, x1) for y in (y0, y1)]
    return max((math.dist(p, q) for p, q in combinations(pts, 2)), default=0.0)


def escape_graph(ctx: Context, s: str, cache: dict) -> EscapeGraph:
    if s not in cache:
        cache[s] = EscapeGraph(ctx, s)
    return cache[s]


def escape_graphs(ctx: Context) -> dict[str, EscapeGraph]:
    cached = getattr(ctx, "_thoat_nan_graphs", None)
    if cached is None:
        cached = {}
        ctx._thoat_nan_graphs = cached  # type: ignore[attr-defined]
    return cached


def people_in(ctx: Context, rooms: list[Phong]) -> float:
    return sum(occupants(ctx, p) or 0.0 for p in rooms)


# ───────────────────────── 3.2.5: số lối ra của gian phòng ─────────────────────────


def farthest_to_openings(ctx: Context, rooms: list[Phong], ops: list[Opening], step: float = 0.5) -> float:
    centres = [((o.a[0] + o.b[0]) / 2, (o.a[1] + o.b[1]) / 2) for o in ops]
    if not centres:
        return math.inf
    worst = 0.0
    for p in rooms:
        x0, y0, x1, y1 = ctx.clear_rect(p)
        nx, ny = max(1, math.ceil((x1 - x0) / step)), max(1, math.ceil((y1 - y0) / step))
        for i in range(nx + 1):
            for j in range(ny + 1):
                q = (x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny)
                worst = max(worst, min(math.dist(q, c) for c in centres))
    return worst


def room_needs_two(ctx: Context, s: str, rooms: list[Phong], ops: list[Opening]) -> str | None:
    """Lý do gian phòng phải có ít nhất 2 lối ra (QCVN 06 mục 3.2.5), None nếu không phải."""
    people = people_in(ctx, rooms)
    basement = next(t.ham for t in ctx.bt.tang if t.id == s)
    if people >= 50 - EPS:
        return f"có khoảng {round(people)} người, từ 50 người trở lên (mục 3.2.5c)"
    if basement and people > 15:
        return f"ở tầng hầm, có khoảng {round(people)} người, hơn 15 người (mục 3.2.5b)"
    shops = [p for p in rooms if p.loai == "xuong"]
    if shops:
        workers = sum(occupants(ctx, p) or 0.0 for p in shops) if ctx.bt.so_cong_nhan is not None else None
        area = sum(ctx.clear_area(p) for p in rooms)
        if workers is not None and workers > 25:
            return f"có khoảng {round(workers)} công nhân trong ca đông nhất, hơn 25 người (mục 3.2.5f, hạng C)"
        if area > 1000:
            return f"rộng {trimmed(area, 0)} m², hơn 1 000 m² (mục 3.2.5f, nhà sản xuất hạng C)"
        return None
    if people > 0:
        far = farthest_to_openings(ctx, rooms, ops)
        if far > 25 + EPS and far != math.inf:
            return f"chỗ xa nhất cách lối ra {trimmed(far, 1)} m, quá 25 m (mục 3.2.5d)"
    return None


def groups_with_openings(ctx: Context) -> Iterator[tuple[str, list[Phong], list[Opening]]]:
    graphs = escape_graphs(ctx)
    for s in storeys_checked(ctx):
        g = escape_graph(ctx, s, graphs)
        for rooms in room_groups(ctx, s):
            yield s, rooms, group_openings(g, {p.id for p in rooms})


def rooms_label(rooms: list[Phong]) -> str:
    head = rooms[0]
    more = f" (thông với {', '.join(p.id for p in rooms[1:])})" if len(rooms) > 1 else ""
    return f"{head.ten} ({head.id}){more}"
