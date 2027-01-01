"""Khoảng cách chống cháy lan giữa các nhà đứng riêng trên cùng khu đất (QCVN 06:2022 mục 4.34 và phụ lục E).

Hai nhà đạt khi có một trong ba điều:
1. cách nhau đủ theo Bảng E.1, E.2 (bậc chịu lửa I–III, cấp S0; nhà sản xuất, nhà kho hạng C; gara tính như nhà kho);
2. được miễn vì cụm nhà nhỏ hơn một khoang cháy (Bảng E.1 chú thích 5, 6; Bảng E.2 chú thích 2a);
3. hai mặt tường quay về nhau đủ kín so với khoảng cách (E.3): chia khoảng hở cho hai nhà ở một đường quy ước, mỗi nhà
   phải cách đường đó một quãng tuỳ tỷ lệ cửa, kính, cạnh hở. Mục 4.34 nối hai cách 1 và 3 bằng chữ "hoặc".
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from functools import cached_property
from itertools import combinations, product

from shapely.geometry import MultiPoint, box
from shapely.ops import unary_union

from backend.design.queries import floor_area, rect
from backend.design.schema import HCN, Khoi
from backend.number_format import trimmed
from backend.rules.base import Context, Hit, error, hint, lower_first, rule, short_list, warning
from backend.rules.egress_base import EPS, QCVN06
from backend.rules.fire_facades import FREE_FROM, Facade, distance_needed, facade_of, facades
from backend.rules.fire_limits import above_storeys, floor_area_limit

HOME, PUBLIC, INDUSTRY = "nha_o", "cong_cong", "san_xuat"
STORAGE_ROOMS = frozenset({"de_xe", "kho"})
# Bảng H.9, H.11 hạng C bậc IV, S0: diện tích tầng lớn nhất của một khoang cháy (1 tầng, nhiều tầng), ô khắt khe nhất
# của bậc III, IV mà chú thích 2a nói tới. Nhà kho và gara nhỏ hơn nhà sản xuất.
INDUSTRY_AREA = (7800, 1600)


@dataclass(eq=False)
class House:
    ctx: Context

    @cached_property
    def blocks(self) -> list[Khoi]:
        bt = self.ctx.bt
        return [k for k in bt.khoi if bt.storey_index(k.den_tang) >= bt.ground_index]

    @cached_property
    def kind(self) -> str:
        """Nhà để xe, kho tính như nhà kho; nhà hành chính, bảo vệ trong nhà máy tính như nhà công cộng (E.1)."""
        uses = {p.loai for p in self.ctx.bt.phong}
        if "xuong" in uses or (uses and uses <= STORAGE_ROOMS):
            return INDUSTRY
        return HOME if self.ctx.bt.loai_cong_trinh == "chung_cu" else PUBLIC

    @cached_property
    def walls(self) -> list[Facade]:
        return facades(self.ctx)

    @cached_property
    def outline(self):
        return unary_union([box(*rect(k.hcn)) for k in self.blocks])

    @property
    def storeys(self) -> int:
        """Xưởng cao suốt là nhà một tầng, dù có văn phòng hai tầng bên trong."""
        return 1 if any(k.thong_tang for k in self.blocks) else len(above_storeys(self.ctx))

    @property
    def name(self) -> str:
        bt = self.ctx.bt
        if len(bt.phong) == 1:
            return f"{lower_first(bt.phong[0].ten)} ({self.blocks[0].id})"
        return f"nhà gồm khối {short_list([k.id for k in self.blocks])}"


def _offsets(a: HCN, b: HCN) -> tuple[float, float]:
    """Khoảng hở theo bề ngang, theo bề sâu; âm là hai hình chờm nhau theo phương đó."""
    (ax0, ay0, ax1, ay1), (bx0, by0, bx1, by1) = rect(a), rect(b)
    return max(ax0 - bx1, bx0 - ax1), max(ay0 - by1, by0 - ay1)


@dataclass(eq=False)
class Pair:
    a: House
    b: House

    @cached_property
    def gap(self) -> float:
        """Khoảng cách thông thuỷ nhỏ nhất giữa hai tường ngoài."""
        return min(math.hypot(*(max(d, 0.0) for d in _offsets(p.hcn, q.hcn)))
                   for p, q in product(self.a.blocks, self.b.blocks))

    @cached_property
    def table(self) -> tuple[float, str]:
        """(khoảng cách tối thiểu, bảng) khi cả hai nhà bậc I–III, S0."""
        kinds = [self.a.kind, self.b.kind]
        if kinds == [INDUSTRY, INDUSTRY]:
            return 9.0, "Bảng E.2"
        return (10.0 if INDUSTRY in kinds else 6.0), "Bảng E.1"

    @property
    def exemption(self) -> str | None:
        """Diện được miễn khoảng cách khi cụm nhà đủ nhỏ: nhà chung cư cùng công trình phục vụ sinh hoạt của nó (kể cả
        nhà xe), các nhà công cộng, các nhà sản xuất và kho. Nhà xe cạnh nhà công cộng thì không được miễn."""
        if self.a.ctx.bt.loai_cong_trinh == "chung_cu":
            return HOME
        return self.a.kind if self.a.kind == self.b.kind else None

    @cached_property
    def by_openings(self) -> float:
        """Khoảng cách cần có khi tính theo tỷ lệ cửa trên hai mặt tường (E.3), lấy cặp khối thiếu nhiều nhất. Trả 0 khi
        không cặp nào thiếu."""
        worst = 0.0
        for p, q in product(self.a.blocks, self.b.blocks):
            dx, dy = _offsets(p.hcn, q.hcn)
            needs = []
            for d, low, high in ((dx, "trai", "phai"), (dy, "truoc", "sau")):
                if d > EPS:
                    first = (p.hcn.x if low == "trai" else p.hcn.y) < (q.hcn.x if low == "trai" else q.hcn.y)
                    need = self._need(self.a, p, high if first else low) + self._need(self.b, q, low if first else high)
                    needs.append((need - d, need))
            if needs and min(needs)[0] > EPS:
                worst = max(worst, min(needs)[1])
        return worst

    @staticmethod
    def _need(house: House, k: Khoi, side: str) -> float:
        wall = facade_of(house.walls, k, side)
        return distance_needed(wall.share, wall.area, house.kind == INDUSTRY) if wall else 0.0

    @property
    def ids(self) -> tuple[str, str]:
        return self.a.blocks[0].id, self.b.blocks[0].id

    @property
    def between(self) -> float:
        """Diện tích đất trống giữa hai nhà, giới hạn bởi các đường nối góc (Bảng E.1 chú thích 6)."""
        corners = [MultiPoint([c for k in h.blocks for c in box(*rect(k.hcn)).exterior.coords]).convex_hull
                   for h in (self.a, self.b)]
        whole = corners[0].union(corners[1]).convex_hull
        return max(whole.area - corners[0].area - corners[1].area, 0.0)


def _clusters(pairs: list[Pair]) -> list[list[Pair]]:
    """Các nhà đứng gần nhau nối thành cụm: miễn khoảng cách thì cả cụm coi như một khoang cháy."""
    groups: list[list[Pair]] = []
    for p in pairs:
        linked = [g for g in groups if any(h in (q.a, q.b) for q in g for h in (p.a, p.b))]
        groups = [g for g in groups if g not in linked] + [[q for g in linked for q in g] + [p]]
    return groups


def _not_exempt(pairs: list[Pair]) -> list[Pair]:
    """Bỏ các cặp được miễn khoảng cách vì cả cụm nhỏ hơn một khoang cháy. Chỉ gộp cụm những nhà cùng một diện miễn: nhà
    xe đứng gần không làm hai nhà công cộng mất quyền miễn."""
    left = [p for p in pairs if p.exemption is None]
    for kind in (HOME, PUBLIC, INDUSTRY):
        for group in _clusters([p for p in pairs if p.exemption == kind]):
            left += [] if _small_enough(group, kind) else group
    return left


def _small_enough(pairs: list[Pair], kind: str) -> bool:
    members = {id(h): h for p in pairs for h in (p.a, p.b)}.values()
    if kind == INDUSTRY:  # tính tổng diện tích mặt sàn
        floors = sum(floor_area(h.ctx.bt, t.id) for h in members for t in h.ctx.bt.tang if not t.ham)
        return floors <= min(INDUSTRY_AREA[h.storeys > 1] for h in members) + EPS
    land = sum(h.outline.area for h in members) + sum(p.between for p in pairs)
    limit = min(floor_area_limit("F1.3" if kind == HOME else "F4.3", h.storeys) for h in members)
    return land <= limit + EPS and not any(_risky_rooms(p) for p in pairs)


def _risky_rooms(pair: Pair) -> list[str]:
    """Trường học: kho, bếp ăn nằm ở chỗ tiếp giáp giữa hai nhà thì không được miễn (Bảng E.1 chú thích 6)."""
    if pair.a.ctx.bt.loai_cong_trinh != "truong_hoc":
        return []
    near = pair.table[0]
    return [p.id for h, o in ((pair.a, pair.b), (pair.b, pair.a)) for p in h.ctx.bt.phong if p.loai in ("kho", "bep")
            and box(*rect(p.hcn)).distance(o.outline) < near - EPS]


@rule("khoang_cach_nha", "quy_chuan", "Khoảng cách chống cháy lan giữa các nhà trên khu đất", "qcvn06_e", loai=QCVN06,
      ca_khu=True)
def house_spacing(ctx: Context):
    each = [h for h in (House(part) for _, part in ctx.houses) if h.blocks]
    close = [p for p in (Pair(a, b) for a, b in combinations(each, 2)) if p.gap < p.table[0] - EPS]
    pending = _not_exempt(close)
    tight = [p for p in pending if p.by_openings]
    for p in _not_exempt(tight):  # cụm còn lại có thể đã nhỏ đi
        yield _too_close(p)
    for p in pending:
        if p not in tight and p.gap <= 2 * FREE_FROM + EPS:  # xa hơn nữa thì mở cửa bao nhiêu cũng được
            yield hint(f"{p.a.name} và {p.b.name} cách nhau {trimmed(p.gap, 1)} m, gần hơn {trimmed(p.table[0], 0)} m "
                       f"của {p.table[1]} mà vẫn đạt vì hai mặt tường quay vào nhau ít cửa (mục E.3): đừng mở thêm cửa "
                       "ở hai mặt tường đó", *p.ids)


def _too_close(p: Pair) -> Hit:
    need, where = p.table
    wanted = f"cần {trimmed(need, 0)} m ({where})"
    apart = math.ceil(p.by_openings * 10 - EPS) / 10
    if apart < need:
        wanted += (f", hoặc {trimmed(apart, 1)} m khi tính theo cửa và phần hở trên hai mặt tường quay vào nhau (mục "
                   "E.3)")
    risky = _risky_rooms(p)
    why = f". Phòng {', '.join(risky)} (kho, bếp) nằm ngay chỗ tiếp giáp nên không được miễn" if risky else ""
    msg = (f"{p.a.name} và {p.b.name} cách nhau {trimmed(p.gap, 1)} m, gần quá nên lửa dễ lan sang: {wanted}{why}. Dời "
           "hai nhà xa nhau, hoặc bớt cửa, xây kín mặt tường quay vào nhau")
    if p.a.ctx.bt.loai_cong_trinh == "chua":
        return warning(f"{msg}. Nhà thờ cúng nằm ngoài phạm vi bắt buộc của quy chuẩn (mục 1.1.2b), chỉ nên theo",
                       *p.ids)
    return error(msg, *p.ids)
