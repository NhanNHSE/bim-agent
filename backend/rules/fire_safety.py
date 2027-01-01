"""Phần chung cho các luật an toàn cháy theo QCVN 06:2022/BXD (bản hợp nhất, Công báo số 572, 26/10/2026).

- `fire_group`: nhóm nguy hiểm cháy theo công năng (Bảng 6).
- `occupants`, `storey_occupants`: số người lớn nhất theo hệ số không gian sàn (Phụ lục G mục G.3, Bảng G.9).
- `top_storey`, `fire_height`: chiều cao PCCC (mục 1.4.9).
- `EscapeGraph`: đường thoát nạn trên một tầng và khoảng cách tới lối ra thoát nạn gần nhất (Phụ lục G).

Giả định, luật nào dùng thì nêu lại trong lời báo: mặt đường cho xe chữa cháy ngang mặt sân (`khu_dat.cot_san_m`);
đường đi trong một phòng là đoạn thẳng (phòng là hình chữ nhật nên đoạn thẳng nối hai điểm trong phòng luôn nằm trong
phòng); chỗ hai phòng thông nhau (`mo_thong`) đi qua được tại các điểm cách nhau không quá 2 m dọc đường ranh.
"""

from __future__ import annotations

import heapq
import math
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from itertools import combinations, count

from backend.building.geometry.plan import Pt, Rect
from backend.design.queries import rect
from backend.design.schema import BanThietKe, Phong
from backend.rules.base import Context
from backend.rules.functional import door_centre, door_target

# QCVN 06 Bảng 6. Chùa không có trong bảng (gần nhất là "trụ sở của các tôn giáo", F4.3, nhưng chính điện là nơi
# đông người): luật chùa chỉ áp các điều không phụ thuộc nhóm.
FIRE_GROUPS: dict[str, str | None] = {
    "nha_o": "F1.4", "chung_cu": "F1.3", "truong_hoc": "F4.1", "van_phong": "F4.3", "nha_xuong": "F5.1",
    "chua": None,
}

# QCVN 06 Bảng G.9: hệ số không gian sàn, m²/người. 0 là không tính người: chú thích mục G.3 không kể thang bộ,
# thang máy, khu vệ sinh và các phần phụ trợ. Loại phòng không có ở đây (xưởng, phòng khác): không ước được; xưởng
# tính theo số công nhân người dùng nêu (`so_cong_nhan`).
M2_PER_PERSON: dict[str, float] = {
    "tho": 1.0,  # hàng 1: hội trường, nơi đông người (chính điện chùa)
    "sanh": 3.0,  # hàng 2: sảnh, khu tiếp đón, khu khách chờ
    "hoc": 1.5, "an": 1.5,  # hàng 3: phòng học, phòng ăn
    "thuong_mai": 3.0,  # hàng 6: cửa hàng mua bán, dịch vụ
    "van_phong": 6.0, "lam_viec": 6.0,  # hàng 8: văn phòng
    "bep": 7.0,  # hàng 10: nhà bếp
    "ngu": 8.0,  # hàng 11: phòng ngủ
    "khach": 10.0, "sinh_hoat": 10.0,  # hàng 12: phòng khách, phòng giải trí
    "kho": 30.0,  # hàng 13: kho
    "can_ho": 10.0,  # bảng không có căn hộ; chú thích 2) cho chọn đối tượng tương tự: lấy như phòng khách (hàng 12)
    "de_xe": 12.5,  # hàng 14: 2 người/ô để xe; giả định một ô chiếm 25 m² sàn kể cả lối xe chạy
    **dict.fromkeys(("thang", "thang_may", "wc", "hanh_lang", "ky_thuat", "giat"), 0.0),
}

# Tầng trên cùng chỉ có những phòng này là tầng kỹ thuật trên cùng (tum thang): không tính vào chiều cao PCCC.
TECH_TOP = frozenset({"thang", "thang_may", "ky_thuat", "kho", "hanh_lang", "wc"})
# Phòng đi xuyên qua được trên đường thoát nạn. Ở tầng khác tầng 1, vào buồng thang bộ là tới lối ra thoát nạn.
CIRCULATION = frozenset({"hanh_lang", "sanh", "thang"})
JUNCTION_STEP = 2.0


def fire_group(bt: BanThietKe) -> str | None:
    """Nhóm nguy hiểm cháy theo công năng (QCVN 06 Bảng 6), None với chùa."""
    return FIRE_GROUPS[bt.loai_cong_trinh]


def occupants(ctx: Context, p: Phong) -> float | None:
    """Số người lớn nhất trong phòng (QCVN 06 mục G.3): diện tích sàn lọt lòng chia hệ số Bảng G.9.
    None khi không ước được (căn hộ, phòng khác; xưởng mà người dùng không nêu số công nhân)."""
    if p.loai == "xuong":
        workers = ctx.bt.so_cong_nhan
        if workers is None:
            return None
        shops = sum(ctx.clear_area(q) for q in ctx.bt.phong if q.loai == "xuong")
        return workers * ctx.clear_area(p) / shops
    k = M2_PER_PERSON.get(p.loai)
    if k is None:
        return None
    if p.loai == "sanh" and p.tang != ctx.bt.tang_1:
        return 0.0  # Bảng G.9 hàng 2 là sảnh đón khách; sảnh thang ở hầm, ở tum là lối đi phụ trợ (chú thích G.3)
    return 0.0 if k == 0 else ctx.clear_area(p) / k


def storey_occupants(ctx: Context, s: str) -> tuple[float, list[str]]:
    """(số người của tầng, các phòng không ước được số người)."""
    total, unknown = 0.0, []
    for p in ctx.bt.phong:
        if p.tang != s:
            continue
        n = occupants(ctx, p)
        if n is None:
            unknown.append(p.id)
        else:
            total += n
    return total, unknown


def top_storey(ctx: Context) -> str:
    """Tầng trên cùng dùng để tính chiều cao PCCC: bỏ tầng kỹ thuật trên cùng (tum chỉ có thang, kho, kỹ thuật)."""
    above = [t.id for t in ctx.bt.tang if not t.ham]
    kinds = [p.loai for p in ctx.bt.phong if p.tang == above[-1]]
    if len(above) > 1 and all(k in TECH_TOP for k in kinds):
        return above[-2]
    return above[-1]


def fire_height(ctx: Context) -> float:
    """Chiều cao PCCC (QCVN 06 mục 1.4.9), m: từ mặt đường cho xe chữa cháy (lấy bằng mặt sân) tới mép dưới cửa sổ
    cao nhất trên tường ngoài của tầng trên cùng; không có cửa sổ thì tới nửa tầng (giữa mặt sàn và trần). Chú thích
    3: ban công, hành lang hở có lan can thì tới mép trên lan can. Chú thích 1: mái có vườn (khai thác sử dụng) thì
    tới mép trên tường chắn hay lan can mái. Lấy số lớn nhất."""
    bt = ctx.bt
    s = top_storey(ctx)
    z = bt.elevation(s)
    rooms = {p.id: p for p in bt.phong}
    rail = ctx.asm.railing_h
    marks = [z + c.sill for c in bt.cua
             if c.loai == "cua_so" and rooms[c.phong].tang == s and door_target(ctx, c) not in rooms]
    if not marks:
        marks = [z + (bt.top(s) - z - ctx.style.t_slab) / 2]
    marks += [z + rail for b in bt.ban_cong if b.tang == s and b.lan_can != "khong"]
    if s != bt.tang_1:
        marks += [z + rail for p in rooms.values() if p.tang == s and p.ho not in (None, "khong")]
    marks += [bt.top(r.tren_tang) + (rail if r.lan_can == "kinh" else r.tuong_chan_m)
              for r in bt.mai if r.kieu == "bang" and r.vuon]
    return round(max(marks) - bt.khu_dat.cot_san_m, 3)


# ───────────────────────── đường thoát nạn ─────────────────────────


@dataclass(frozen=True)
class Node:
    """Chỗ đi qua giữa hai phòng (cửa đi, điểm trên đường ranh hai phòng thông nhau) hoặc cửa ra ngoài."""

    id: str
    pt: Pt
    rooms: tuple[str, ...]
    opening: str = ""  # lỗ mở chứa nút: id cửa, hay 'mo:<phòng>|<phòng>' cho chỗ hai phòng thông nhau
    width: float = 0.0  # bề rộng lỗ mở, m
    outside: bool = False  # cửa ra sân (ở tầng 1)
    along: tuple[float, float] = (1.0, 0.0)  # hướng của đường ranh chứa lỗ mở


@dataclass(frozen=True)
class Route:
    dist: float  # m, tới lối ra thoát nạn gần nhất
    between: bool  # có lối ra ở hai phía ngược nhau: cửa nằm giữa hai lối ra, không ở hành lang cụt
    exit: str  # lối ra gần nhất: id cửa, 'mo:<phòng>|<phòng>:<k>' hay 'ho:<phòng hở tầng 1>'


def _closest(p: Pt, a: Pt, b: Pt) -> Pt:
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx * dx + dy * dy)
    t = min(1.0, max(0.0, t))
    return (a[0] + t * dx, a[1] + t * dy)


def shared_edge(a: Rect, b: Rect) -> tuple[Pt, Pt] | None:
    """Đoạn ranh chung của hai hình chữ nhật kề nhau, None nếu không kề."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    for xa, xb in ((ax1, bx0), (bx1, ax0)):
        lo, hi = max(ay0, by0), min(ay1, by1)
        if abs(xa - xb) < 1e-6 and hi - lo > 1e-6:
            return (xa, lo), (xa, hi)
    for ya, yb in ((ay1, by0), (by1, ay0)):
        lo, hi = max(ax0, bx0), min(ax1, bx1)
        if abs(ya - yb) < 1e-6 and hi - lo > 1e-6:
            return (lo, ya), (hi, ya)
    return None


class EscapeGraph:
    """Đồ thị đường thoát nạn của một tầng.

    Nút là cửa đi và các điểm trên đường ranh của hai phòng thông nhau. Trong mỗi phòng đi qua được (hành lang, sảnh,
    thang bộ ở tầng 1, và các phòng ghi trong `through`), mọi cặp nút của phòng nối bằng đoạn thẳng. Lối ra thoát nạn
    (QCVN 06 mục 3.2.1): ở tầng 1 là cửa ra ngoài và cạnh hở của phòng hở (hiên, hành lang hở); ở tầng khác là cửa
    (hay chỗ thông) vào buồng thang bộ.
    """

    def __init__(self, ctx: Context, storey: str, through: Iterable[str] = ()):
        self.ctx, self.storey = ctx, storey
        self.ground = storey == ctx.bt.tang_1
        self.rooms = {p.id: p for p in ctx.bt.phong if p.tang == storey}
        walk = CIRCULATION if self.ground else CIRCULATION - {"thang"}
        self.walkable = {i for i, p in self.rooms.items() if p.loai in walk} | set(through)
        self.nodes: dict[str, Node] = {}
        self.exits: dict[str, tuple[float, str, Pt]] = {}  # nút → (quãng còn lại tới lối ra, id lối ra, điểm lối ra)
        self.open_edges: dict[str, list[tuple[Pt, Pt]]] = defaultdict(list)
        if self.ground:
            for e in ctx.asm.open_edges.get(storey, []):
                self.open_edges[e.room].append((e.a, e.b))
        self._add_doors()
        self._add_junctions()
        self._add_open_exits()
        self.adj = self._edges()
        self.to_exit, _ = self._dijkstra({n: cost for n, (cost, _, _) in self.exits.items()})

    def _stair(self, rooms: tuple[str, ...]) -> bool:
        return not self.ground and any(self.rooms[r].loai == "thang" for r in rooms)

    def _add_doors(self) -> None:
        for c in self.ctx.bt.cua:
            if c.loai != "cua_di" or c.phong not in self.rooms or c.id not in self.ctx.elements:
                continue
            p = self.rooms[c.phong]
            other = door_target(self.ctx, c)
            node = Node(c.id, door_centre(p, c), (p.id, other) if other in self.rooms else (p.id,), c.id, c.rong_m,
                        self.ground and other == "ngoai", (1.0, 0.0) if c.canh in ("truoc", "sau") else (0.0, 1.0))
            self.nodes[c.id] = node
            if (self.ground and other == "ngoai") or self._stair(node.rooms):
                self.exits[c.id] = (0.0, c.id, node.pt)

    def _add_junctions(self) -> None:
        seen: set[tuple[str, str]] = set()
        for p in self.rooms.values():
            for o in p.mo_thong:
                pair = (min(p.id, o), max(p.id, o))
                if o not in self.rooms or pair in seen:
                    continue
                seen.add(pair)
                seg = shared_edge(rect(self.rooms[pair[0]].hcn), rect(self.rooms[pair[1]].hcn))
                if seg is None:
                    continue
                (ax, ay), (bx, by) = seg
                length = math.dist(*seg)
                n = max(1, round(length / JUNCTION_STEP))
                opening = f"mo:{pair[0]}|{pair[1]}"
                for k in range(n):
                    t = (k + 0.5) / n
                    node = Node(f"{opening}:{k}", (ax + t * (bx - ax), ay + t * (by - ay)), pair, opening, length,
                                along=((bx - ax) / length, (by - ay) / length))
                    self.nodes[node.id] = node
                    if self._stair(pair):
                        self.exits[node.id] = (0.0, node.id, node.pt)

    def _add_open_exits(self) -> None:
        for node in self.nodes.values():
            for r in node.rooms:
                for a, b in self.open_edges.get(r, []):
                    q = _closest(node.pt, a, b)
                    d = math.dist(node.pt, q)
                    if node.id not in self.exits or d < self.exits[node.id][0]:
                        self.exits[node.id] = (d, f"ho:{r}", q)

    def _edges(self) -> dict[str, list[tuple[str, float]]]:
        by_room: dict[str, list[str]] = defaultdict(list)
        for n in self.nodes.values():
            for r in n.rooms:
                by_room[r].append(n.id)
        adj: dict[str, list[tuple[str, float]]] = {n: [] for n in self.nodes}
        for r in self.walkable:
            ids = by_room.get(r, [])
            for a, b in combinations(ids, 2):
                d = math.dist(self.nodes[a].pt, self.nodes[b].pt)
                adj[a].append((b, d))
                adj[b].append((a, d))
        return adj

    def _dijkstra(self, seed: dict[str, float]) -> tuple[dict[str, float], dict[str, str | None]]:
        dist: dict[str, float] = {}
        prev: dict[str, str | None] = {}
        order = count()
        heap: list[tuple[float, int, str, str | None]] = [(d, next(order), n, None) for n, d in seed.items()]
        heapq.heapify(heap)
        while heap:
            d, _, n, before = heapq.heappop(heap)
            if n in dist:
                continue
            dist[n], prev[n] = d, before
            for m, w in self.adj[n]:
                if m not in dist:
                    heapq.heappush(heap, (d + w, next(order), m, n))
        return dist, prev

    def path(self, a: str, b: str) -> float | None:
        """Quãng đường ngắn nhất giữa hai nút, đi trong các phòng đi qua được; None nếu không nối với nhau."""
        dist, _ = self._dijkstra({a: 0.0})
        return dist.get(b)

    def from_door(self, door: str) -> Route | None:
        """Đường từ cửa `door` (cửa ra vào của phòng, căn hộ) tới lối ra thoát nạn gần nhất; None nếu không tới được.
        Cửa nằm giữa hai lối ra khi có hai lối ra mà bước đầu tiên của đường tới chúng đi theo hai hướng ngược nhau
        (hoặc lối ra gần nhất là cạnh hở ra sân, chạy suốt dọc phòng hở)."""
        if door not in self.nodes:
            return None
        dist, prev = self._dijkstra({door: 0.0})
        here = self.nodes[door].pt
        best: tuple[float, str] | None = None
        dirs: list[tuple[float, float]] = []
        for n, (rest, exit_id, exit_pt) in self.exits.items():
            if n not in dist:
                continue
            step = n
            while step != door and prev[step] != door:
                step = prev[step]  # type: ignore[assignment]
            target = exit_pt if step == door else self.nodes[step].pt
            v = (target[0] - here[0], target[1] - here[1])
            length = math.hypot(*v)
            if length > 1e-9:
                dirs.append((v[0] / length, v[1] / length))
            total = dist[n] + rest
            if best is None or total < best[0] - 1e-9:
                best = (total, exit_id)
        if best is None:
            return None
        between = best[1].startswith("ho:") or any(u[0] * w[0] + u[1] * w[1] < -1e-9 for u, w in combinations(dirs, 2))
        return Route(round(best[0], 4), between, best[1])

    def from_point(self, room: str, p: Pt) -> float:
        """Quãng đường từ điểm p trong phòng `room` tới lối ra thoát nạn gần nhất; vô cùng nếu không tới được."""
        best = math.inf
        for n in self.nodes.values():
            if room in n.rooms and n.id in self.to_exit:
                best = min(best, math.dist(p, n.pt) + self.to_exit[n.id])
        for a, b in self.open_edges.get(room, []):
            best = min(best, math.dist(p, _closest(p, a, b)))
        return best

    def farthest(self, rooms: Iterable[str], step: float = 0.5) -> tuple[float, Pt | None, str | None]:
        """Điểm trong các phòng (phần lọt lòng) xa lối ra thoát nạn nhất: (quãng đường, điểm, phòng)."""
        best: tuple[float, Pt | None, str | None] = (-1.0, None, None)
        for rid in rooms:
            if rid not in self.rooms:
                continue
            x0, y0, x1, y1 = self.ctx.clear_rect(self.rooms[rid])
            nx, ny = max(1, math.ceil((x1 - x0) / step)), max(1, math.ceil((y1 - y0) / step))
            for i in range(nx + 1):
                for j in range(ny + 1):
                    p = (x0 + (x1 - x0) * i / nx, y0 + (y1 - y0) * j / ny)
                    d = self.from_point(rid, p)
                    if d > best[0]:
                        best = (d, p, rid)
        return best
