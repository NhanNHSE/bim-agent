"""Hình học mặt bằng cho các hình chữ nhật theo trục: ghép thành đường bao, gán nhãn phòng, suy ra tường.

Mọi hình đều trực giao (cạnh song song trục x hoặc y). Cách làm chung: lấy mọi toạ độ x, y xuất hiện để chia
mặt bằng thành lưới ô; mỗi ô thuộc trọn một phòng (hoặc không thuộc phòng nào). Ranh giới giữa hai ô khác nhãn
là chỗ có tường. Cách này tất định và không có sai số làm tròn ở góc.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

Pt = tuple[float, float]
Rect = tuple[float, float, float, float]  # x1, y1, x2, y2
Loop = list[Pt]

EPS = 1e-6
OUTSIDE = None  # nhãn của ô nằm ngoài mặt bằng
UNASSIGNED = ""  # nhãn của ô trong mặt bằng nhưng chưa thuộc phòng nào


def r6(v: float) -> float:
    return round(v + 0.0, 6)


def polyline_length(pts: Sequence[Pt], closed: bool = False) -> float:
    """Chiều dài đường gấp khúc; closed=True cộng cả đoạn nối điểm cuối về điểm đầu."""
    n = len(pts)
    segs = range(n if closed else n - 1)
    return r6(sum(math.dist(pts[k], pts[(k + 1) % n]) for k in segs))


class Grid:
    """Lưới ô sinh từ mọi toạ độ của các hình chữ nhật."""

    def __init__(self, rects: Iterable[Rect]):
        rects = list(rects)
        self.xs = sorted({r6(v) for r in rects for v in (r[0], r[2])})
        self.ys = sorted({r6(v) for r in rects for v in (r[1], r[3])})

    @property
    def shape(self) -> tuple[int, int]:
        return len(self.xs) - 1, len(self.ys) - 1

    def cells(self, rect: Rect) -> list[tuple[int, int]]:
        """Các ô nằm trong hình chữ nhật (toạ độ hình phải có trong lưới)."""
        i0, i1 = self.xs.index(r6(rect[0])), self.xs.index(r6(rect[2]))
        j0, j1 = self.ys.index(r6(rect[1])), self.ys.index(r6(rect[3]))
        return [(i, j) for i in range(i0, i1) for j in range(j0, j1)]

    def cell_area(self, c: tuple[int, int]) -> float:
        i, j = c
        return (self.xs[i + 1] - self.xs[i]) * (self.ys[j + 1] - self.ys[j])


def union_cells(grid: Grid, rects: Iterable[Rect]) -> set[tuple[int, int]]:
    out: set[tuple[int, int]] = set()
    for r in rects:
        out.update(grid.cells(r))
    return out


def loops_from_cells(grid: Grid, cells: set[tuple[int, int]]) -> list[Loop]:
    """Đường bao của tập ô. Vòng ngoài ngược chiều kim đồng hồ, lỗ thủng thuận chiều; phía trong luôn ở bên trái."""
    xs, ys = grid.xs, grid.ys
    edges: dict[Pt, list[Pt]] = {}

    def add(a: Pt, b: Pt) -> None:
        edges.setdefault(a, []).append(b)

    for i, j in sorted(cells):
        x0, x1, y0, y1 = xs[i], xs[i + 1], ys[j], ys[j + 1]
        if (i, j - 1) not in cells:
            add((x0, y0), (x1, y0))
        if (i + 1, j) not in cells:
            add((x1, y0), (x1, y1))
        if (i, j + 1) not in cells:
            add((x1, y1), (x0, y1))
        if (i - 1, j) not in cells:
            add((x0, y1), (x0, y0))

    loops: list[Loop] = []
    while edges:
        start = min(edges)
        loop = [start]
        prev_dir: Pt | None = None
        cur = start
        while True:
            outs = edges[cur]
            if len(outs) == 1 or prev_dir is None:
                nxt = outs[0] if len(outs) == 1 else min(outs)
            else:  # điểm hai vòng chạm góc: rẽ trái nhiều nhất để tách vòng
                nxt = max(outs, key=lambda p: _turn(prev_dir, (p[0] - cur[0], p[1] - cur[1])))
            outs.remove(nxt)
            if not outs:
                del edges[cur]
            prev_dir = (nxt[0] - cur[0], nxt[1] - cur[1])
            cur = nxt
            if cur == start:
                break
            loop.append(cur)
        loops.append(simplify(loop))
    loops.sort(key=lambda lp: (-abs(area(lp)), min(lp)))
    return loops


def _turn(d1: Pt, d2: Pt) -> float:
    """Dương khi rẽ trái, âm khi rẽ phải (chỉ cần dấu: ở điểm chạm góc hai hướng ra luôn vuông góc)."""
    cross = d1[0] * d2[1] - d1[1] * d2[0]
    return 1.0 if cross > 0 else -1.0 if cross < 0 else 0.0


def simplify(loop: Loop) -> Loop:
    """Bỏ các đỉnh nằm giữa hai cạnh thẳng hàng."""
    out = []
    n = len(loop)
    for k in range(n):
        a, b, c = loop[k - 1], loop[k], loop[(k + 1) % n]
        cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
        if abs(cross) > EPS:
            out.append(b)
    start = out.index(min(out))
    return out[start:] + out[:start]


def area(loop: Sequence[Pt]) -> float:
    """Diện tích có dấu (dương khi ngược chiều kim đồng hồ)."""
    s = 0.0
    for k in range(len(loop)):
        x1, y1 = loop[k]
        x2, y2 = loop[(k + 1) % len(loop)]
        s += x1 * y2 - x2 * y1
    return s / 2


def group_loops(loops: list[Loop]) -> list[tuple[Loop, list[Loop]]]:
    """Ghép mỗi lỗ thủng (diện tích âm) vào vòng ngoài chứa nó."""
    outers = [lp for lp in loops if area(lp) > 0]
    holes = [lp for lp in loops if area(lp) < 0]
    groups: list[tuple[Loop, list[Loop]]] = [(o, []) for o in outers]
    for h in holes:
        probe = ((h[0][0] + h[1][0]) / 2, (h[0][1] + h[1][1]) / 2)
        for o, hs in sorted(groups, key=lambda g: abs(area(g[0]))):
            if point_in_loop(probe, o, include_edge=True):
                hs.append(h)
                break
    return groups


def point_in_loop(p: Pt, loop: Sequence[Pt], include_edge: bool = False) -> bool:
    for k in range(len(loop)):
        if on_segment(p, loop[k], loop[(k + 1) % len(loop)]):
            return include_edge
    inside = False
    x, y = p
    for k in range(len(loop)):
        (x1, y1), (x2, y2) = loop[k], loop[(k + 1) % len(loop)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def offset_loop(loop: Loop, d: float) -> Loop:
    """Dời đường bao vào phía trong (bên trái chiều đi) một khoảng d; d âm là dời ra ngoài."""
    n = len(loop)
    out = []
    for k in range(n):
        p0, p1, p2 = loop[k - 1], loop[k], loop[(k + 1) % n]
        n1 = _left_normal(p0, p1)
        n2 = _left_normal(p1, p2)
        dot = n1[0] * n2[0] + n1[1] * n2[1]
        s = d / (1 + dot)
        out.append((r6(p1[0] + s * (n1[0] + n2[0])), r6(p1[1] + s * (n1[1] + n2[1]))))
    return out


def _left_normal(a: Pt, b: Pt) -> Pt:
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = (dx * dx + dy * dy) ** 0.5
    return (-dy / length, dx / length)


def point_on_loops(p: Pt, loops: Iterable[Loop]) -> bool:
    for lp in loops:
        for k in range(len(lp)):
            if on_segment(p, lp[k], lp[(k + 1) % len(lp)]):
                return True
    return False


def on_segment(p: Pt, a: Pt, b: Pt, strict: bool = False) -> bool:
    """p nằm trên đoạn ab (trục giao). strict: không tính hai đầu mút."""
    if abs(a[0] - b[0]) < EPS:  # đoạn đứng
        if abs(p[0] - a[0]) > EPS:
            return False
        lo, hi = sorted((a[1], b[1]))
        v = p[1]
    else:
        if abs(p[1] - a[1]) > EPS:
            return False
        lo, hi = sorted((a[0], b[0]))
        v = p[0]
    if strict:
        return lo + EPS < v < hi - EPS
    return lo - EPS <= v <= hi + EPS


# ───────────────────────── nhãn phòng và tường ngăn ─────────────────────────


@dataclass(frozen=True)
class Labels:
    grid: Grid
    footprint: frozenset[tuple[int, int]]
    label: dict[tuple[int, int], str]  # chỉ các ô trong mặt bằng

    def at(self, c: tuple[int, int]) -> str | None:
        if c not in self.footprint:
            return OUTSIDE
        return self.label.get(c, UNASSIGNED)


def label_cells(footprint_rects: Sequence[Rect], rooms: Sequence[tuple[str, Rect]]) -> tuple[Labels, list[str]]:
    """Gán nhãn phòng cho từng ô. Trả thêm danh sách vấn đề: phòng chồng nhau, phòng ra ngoài mặt bằng."""
    grid = Grid([*footprint_rects, *(r for _, r in rooms)])
    fp = union_cells(grid, footprint_rects)
    label: dict[tuple[int, int], str] = {}
    problems: list[str] = []
    for rid, r in rooms:
        cells = grid.cells(r)
        outside = [c for c in cells if c not in fp]
        if outside:
            a = sum(grid.cell_area(c) for c in outside)
            problems.append(f"phòng {rid} có {a:.2f} m² nằm ngoài khối nhà của tầng")
        for c in cells:
            if c in label and label[c] != rid:
                problems.append(f"phòng {rid} chồng lên phòng {label[c]}")
                break
            label[c] = rid
    return Labels(grid, frozenset(fp), label), problems


@dataclass(frozen=True)
class Segment:
    a: Pt
    b: Pt

    @property
    def vertical(self) -> bool:
        return abs(self.a[0] - self.b[0]) < EPS

    @property
    def length(self) -> float:
        return abs(self.b[0] - self.a[0]) + abs(self.b[1] - self.a[1])


def interior_boundaries(lab: Labels, open_pairs: set[frozenset[str]]) -> list[Segment]:
    """Ranh giới giữa hai ô khác nhãn bên trong mặt bằng (không tính đường bao), gộp thành đoạn dài nhất."""
    xs, ys = lab.grid.xs, lab.grid.ys
    ni, nj = lab.grid.shape
    pieces: dict[tuple[str, float], list[tuple[float, float]]] = {}

    def wall_between(c1: tuple[int, int], c2: tuple[int, int]) -> bool:
        l1, l2 = lab.at(c1), lab.at(c2)
        if l1 is OUTSIDE or l2 is OUTSIDE or l1 == l2:
            return False
        return frozenset((l1, l2)) not in open_pairs

    for i in range(1, ni):  # đường đứng x = xs[i]
        for j in range(nj):
            if wall_between((i - 1, j), (i, j)):
                pieces.setdefault(("v", xs[i]), []).append((ys[j], ys[j + 1]))
    for j in range(1, nj):  # đường ngang y = ys[j]
        for i in range(ni):
            if wall_between((i, j - 1), (i, j)):
                pieces.setdefault(("h", ys[j]), []).append((xs[i], xs[i + 1]))

    out: list[Segment] = []
    for (kind, c), spans in sorted(pieces.items()):
        for lo, hi in _merge(spans):
            out.append(Segment((c, lo), (c, hi)) if kind == "v" else Segment((lo, c), (hi, c)))
    return out


def _merge(spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    spans = sorted(spans)
    out = [list(spans[0])]
    for lo, hi in spans[1:]:
        if lo <= out[-1][1] + EPS:
            out[-1][1] = max(out[-1][1], hi)
        else:
            out.append([lo, hi])
    return [(a, b) for a, b in out]


def trim_interior(segs: list[Segment], loops: list[Loop], t_ext: float, t_int: float) -> list[Segment]:
    """Cắt/nối đầu tường ngăn: chạm tường bao thì dừng ở mặt trong tường bao; chạm giữa tường ngăn khác
    (chữ T) thì dừng ở mặt tường đó; gặp đầu tường ngăn khác vuông góc (chữ L) thì kéo dài nửa bề dày."""
    out = []
    for s in segs:
        ends = []
        for p, q in ((s.a, s.b), (s.b, s.a)):
            if point_on_loops(p, loops):
                d = -t_ext
            elif any(o is not s and o.vertical != s.vertical and on_segment(p, o.a, o.b, strict=True) for o in segs):
                d = -t_int / 2
            elif any(o is not s and o.vertical != s.vertical and p in (o.a, o.b) for o in segs):
                d = t_int / 2
            else:
                d = 0.0
            ends.append(_move_away(p, q, d))
        out.append(Segment(ends[0], ends[1]))
    return out


def _move_away(p: Pt, q: Pt, d: float) -> Pt:
    """Dời p ra xa q một khoảng d (d âm: lại gần q)."""
    dx, dy = p[0] - q[0], p[1] - q[1]
    length = (dx * dx + dy * dy) ** 0.5
    return (r6(p[0] + d * dx / length), r6(p[1] + d * dy / length))


def rect_contains(outer: Rect, inner: Rect) -> bool:
    return (
        outer[0] - EPS <= inner[0]
        and outer[1] - EPS <= inner[1]
        and inner[2] <= outer[2] + EPS
        and inner[3] <= outer[3] + EPS
    )


def rects_overlap(a: Rect, b: Rect) -> bool:
    """Chồng lên nhau có diện tích (chạm cạnh không tính)."""
    return a[0] < b[2] - EPS and b[0] < a[2] - EPS and a[1] < b[3] - EPS and b[1] < a[3] - EPS
