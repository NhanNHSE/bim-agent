"""Phép tính trên mặt bằng dùng chung cho các bước lắp: điểm dọc cạnh, khoảng trên cạnh, đường gấp khúc."""

from __future__ import annotations

import math

from backend.building.assembly.records import OpenEdge
from backend.building.geometry.mesh import P2
from backend.building.geometry.plan import (
    Grid,
    Loop,
    Rect,
    loops_from_cells,
    offset_loop,
    on_segment,
    polyline_length,
    union_cells,
)
from backend.building.model import unit
from backend.design.queries import face_segment, rect
from backend.design.schema import Bac

EPS = 1e-6


def mm(v: float) -> int:
    return round(v * 1000)


def to_local(origin: P2, u: P2, p: P2) -> P2:
    dx, dy = p[0] - origin[0], p[1] - origin[1]
    return (round(dx * u[0] + dy * u[1], 6), round(-dx * u[1] + dy * u[0], 6))


def touches_any(edge: tuple[P2, P2], rects: list[Rect]) -> bool:
    """Cạnh ban công nằm sát khối nhà (trung điểm cạnh nằm trong hoặc trên biên một khối)."""
    (ax, ay), (bx, by) = edge
    mx, my = (ax + bx) / 2, (ay + by) / 2
    return any(r[0] - 1e-6 <= mx <= r[2] + 1e-6 and r[1] - 1e-6 <= my <= r[3] + 1e-6 for r in rects)


def open_runs_of_rect(corners: list[P2], is_open: list[bool]) -> list[list[P2]]:
    """Các đường gấp khúc nối các cạnh hở liên tiếp của hình chữ nhật (cạnh k đi từ góc k tới góc k+1)."""
    if all(is_open):
        return [[*corners, corners[0]]]
    start = next(k for k in range(4) if not is_open[k])
    runs: list[list[P2]] = []
    cur: list[P2] = []
    for j in range(1, 5):
        k = (start + j) % 4
        if is_open[k]:
            if not cur:
                cur = [corners[k]]
            cur.append(corners[(k + 1) % 4])
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return runs


def point_at(p: P2, u: P2, d: float) -> P2:
    return (round(p[0] + u[0] * d, 6), round(p[1] + u[1] * d, 6))


def spans_beside_rooms(a: P2, b: P2, rooms: list[tuple[str, Rect]]) -> list[tuple[float, float, str]]:
    """Các khoảng (theo khoảng cách từ a) của cạnh đường bao ab nằm sát một phòng hở, kèm id phòng."""
    horiz = abs(a[1] - b[1]) < EPS
    out = []
    for rid, r in rooms:
        if horiz:
            if not (abs(r[1] - a[1]) < EPS or abs(r[3] - a[1]) < EPS):
                continue
            lo, hi = max(min(a[0], b[0]), r[0]), min(max(a[0], b[0]), r[2])
            start, sign = a[0], 1.0 if b[0] > a[0] else -1.0
        else:
            if not (abs(r[0] - a[0]) < EPS or abs(r[2] - a[0]) < EPS):
                continue
            lo, hi = max(min(a[1], b[1]), r[1]), min(max(a[1], b[1]), r[3])
            start, sign = a[1], 1.0 if b[1] > a[1] else -1.0
        if hi - lo > EPS:
            d0, d1 = sorted(((lo - start) * sign, (hi - start) * sign))
            out.append((round(d0, 6), round(d1, 6), rid))
    return sorted(out)


def loop_minus(loop: Loop, cuts: list[tuple[P2, P2]]) -> list[tuple[list[P2], bool]]:
    """Đường bao trừ các đoạn `cuts` nằm trên nó: các đường gấp khúc còn lại (đường, có khép kín không)."""
    nk = len(loop)
    pieces: list[tuple[int, float, float, float]] = []
    for k in range(nk):
        a, b = loop[k], loop[(k + 1) % nk]
        length = math.dist(a, b)
        covered = [(d0, d1) for d0, d1, _ in spans_on_faces(a, b, [("", c) for c in cuts])]
        pieces += [(k, c0, c1, length) for c0, c1 in complement(length, covered)]
    if not pieces:  # mọi mặt đều bị cắt (vách kính cả bốn mặt)
        return []
    if len(pieces) == nk and all(c0 <= EPS and c1 >= ln - EPS for _, c0, c1, ln in pieces):
        return [(list(loop), True)]
    paths: list[list[P2]] = []
    prev = None
    for k, c0, c1, ln in pieces:
        a, b = loop[k], loop[(k + 1) % nk]
        u = unit(b[0] - a[0], b[1] - a[1])
        p, q = point_at(a, u, c0), point_at(a, u, c1)
        if prev is not None and prev[0] == (k - 1) % nk and prev[2] >= prev[3] - EPS and c0 <= EPS:
            paths[-1].append(q)
        else:
            paths.append([p, q])
        prev = (k, c0, c1, ln)
    first, last = pieces[0], pieces[-1]
    if len(paths) > 1 and first[1] <= EPS and first[0] == 0 and last[0] == nk - 1 and last[2] >= last[3] - EPS:
        paths[0] = [*paths.pop(), *paths[0][1:]]
    return [(pts, False) for pts in paths]


def spans_on_faces(a: P2, b: P2, faces: list[tuple[str, tuple[P2, P2]]]) -> list[tuple[float, float, str]]:
    """Các khoảng (theo khoảng cách từ a) của cạnh đường bao ab trùng với một mặt có vách kính, kèm id vách."""
    horiz = abs(a[1] - b[1]) < EPS
    out = []
    for vid, (p, q) in faces:
        if horiz != (abs(p[1] - q[1]) < EPS):
            continue
        axis, cross = (0, 1) if horiz else (1, 0)
        if abs(p[cross] - a[cross]) > EPS:
            continue
        lo = max(min(a[axis], b[axis]), min(p[axis], q[axis]))
        hi = min(max(a[axis], b[axis]), max(p[axis], q[axis]))
        if hi - lo > EPS:
            sign = 1.0 if b[axis] > a[axis] else -1.0
            d0, d1 = sorted(((lo - a[axis]) * sign, (hi - a[axis]) * sign))
            out.append((round(d0, 6), round(d1, 6), vid))
    return sorted(out)


def in_block(p: P2, k) -> bool:
    """Điểm p nằm trong hoặc trên cạnh khối k."""
    return k.hcn.x - EPS <= p[0] <= k.hcn.x2 + EPS and k.hcn.y - EPS <= p[1] <= k.hcn.y2 + EPS


def block_edges(k) -> list[tuple[P2, P2]]:
    """Bốn cạnh của khối k."""
    return [face_segment(k, c) for c in ("truoc", "phai", "sau", "trai")]


def split_spans(c0: float, c1: float, tagged: list[tuple[float, float, str]]) -> list[tuple[float, float, str | None]]:
    """Chia khoảng [c0, c1] theo các khoảng có nhãn (khoảng đầu tiên phủ thì thắng); phần không phủ mang nhãn None."""
    cuts = sorted({c0, c1, *(v for lo, hi, _ in tagged for v in (lo, hi) if c0 + EPS < v < c1 - EPS)})
    out: list[tuple[float, float, str | None]] = []
    for lo, hi in zip(cuts, cuts[1:], strict=False):
        if hi - lo <= EPS:
            continue
        mid = (lo + hi) / 2
        tag = next((t for a, b, t in tagged if a - EPS <= mid <= b + EPS), None)
        if out and out[-1][2] == tag and abs(out[-1][1] - lo) < EPS:
            out[-1] = (out[-1][0], hi, tag)
        else:
            out.append((lo, hi, tag))
    return out


def complement(length: float, spans: list[tuple[float, float]]) -> list[tuple[float, float]]:
    out, cur = [], 0.0
    for lo, hi in sorted(spans):
        if lo - cur > EPS:
            out.append((cur, lo))
        cur = max(cur, hi)
    if length - cur > EPS:
        out.append((cur, length))
    return out


def closed_spans(length: float, opens: list[tuple[float, float, str]], extend: float) -> list[tuple[float, float]]:
    """Các khoảng xây tường bao của một cạnh: phần còn lại ngoài các khoảng hở. Đầu tường giáp khoảng hở (không phải
    góc) kéo dài thêm `extend` (nửa bề dày tường ngăn) để che kín đầu tường ngăn ở đó."""
    closed = complement(length, [(lo, hi) for lo, hi, _ in opens])
    return [(c0 if c0 <= EPS else max(0.0, c0 - extend), c1 if c1 >= length - EPS else min(length, c1 + extend))
            for c0, c1 in closed]


def inside_runs(p: P2, runs: list[tuple[P2, P2]]) -> bool:
    """p nằm hẳn bên trong (không ở hai đầu) một đoạn không tường."""
    return any(on_segment(p, a, b, strict=True) for a, b in runs)


def runs_along_rect(a: P2, b: P2, r: Rect) -> bool:
    """Đoạn tường ngăn ab chạy dọc một cạnh của hình chữ nhật r (có phần chung dài hơn 0)."""
    if abs(a[1] - b[1]) < EPS:
        on = abs(r[1] - a[1]) < EPS or abs(r[3] - a[1]) < EPS
        return on and min(max(a[0], b[0]), r[2]) - max(min(a[0], b[0]), r[0]) > EPS
    on = abs(r[0] - a[0]) < EPS or abs(r[2] - a[0]) < EPS
    return on and min(max(a[1], b[1]), r[3]) - max(min(a[1], b[1]), r[1]) > EPS


def _joins(prev: OpenEdge, nxt: OpenEdge, nk: int) -> bool:
    """Đoạn nxt nối tiếp đoạn prev qua một góc của đường bao."""
    return prev.to_corner and nxt.from_corner and nxt.edge == (prev.edge + 1) % nk


def difference_loops(a: list[Rect], b: list[Rect]) -> list[Loop]:
    """Đường bao của phần thuộc các hình chữ nhật a mà không thuộc b."""
    g = Grid([*a, *b])
    cells = union_cells(g, a) - union_cells(g, b)
    return loops_from_cells(g, cells) if cells else []


def steps_top_edge(s: Bac) -> tuple[P2, P2]:
    """Cạnh cao của bậc tam cấp (chỗ bước lên sàn)."""
    x0, y0, x1, y1 = rect(s.hcn)
    return {"truoc": ((x0, y1), (x1, y1)), "sau": ((x0, y0), (x1, y0)),
            "trai": ((x1, y0), (x1, y1)), "phai": ((x0, y0), (x0, y1))}[s.huong_xuong]


def cut_runs(paths: list[list[P2]], a: P2, b: P2, near: float) -> list[list[P2]]:
    """Bỏ khỏi các đường gấp khúc phần chạy song song và cách đoạn ab không quá `near`; mẩu ngắn hơn 0,3 m bỏ luôn."""
    axis = 0 if abs(a[1] - b[1]) < EPS else 1
    cross = 1 - axis
    lo, hi = sorted((a[axis], b[axis]))
    out: list[list[P2]] = []
    for path in paths:
        cur = [path[0]]
        for p, q in zip(path, path[1:], strict=False):
            u0, u1 = sorted((p[axis], q[axis]))
            c0, c1 = max(u0, lo), min(u1, hi)
            if abs(p[cross] - q[cross]) > EPS or abs(p[cross] - a[cross]) > near or c1 - c0 < EPS:
                cur.append(q)
                continue
            first, last = (c0, c1) if p[axis] < q[axis] else (c1, c0)

            def at(v: float, c: float = p[cross]) -> P2:
                return (v, c) if axis == 0 else (c, v)

            cur.append(at(first))
            out.append(cur)
            cur = [at(last), q]
        out.append(cur)
    out = [[p for i, p in enumerate(r) if i == 0 or math.dist(p, r[i - 1]) > EPS] for r in out]
    return [r for r in out if polyline_length(r) >= 0.3]


def chain_paths(loop: Loop, li: int, edges: list[OpenEdge], d: float) -> list[list[P2]]:
    """Nối các đoạn liền nhau qua góc của đường bao `loop` (chỉ số li) thành đường gấp khúc, lùi vào trong khoảng d."""
    nk = len(loop)
    off = offset_loop(loop, d)
    chains: list[tuple[list[P2], OpenEdge, OpenEdge]] = []  # (đường, đoạn đầu, đoạn cuối)
    for e in sorted((e for e in edges if e.loop == li), key=lambda e: (e.edge, math.dist(loop[e.edge], e.a))):
        u = unit(e.b[0] - e.a[0], e.b[1] - e.a[1])
        nrm = (-u[1], u[0])
        start = off[e.edge] if e.from_corner else point_at(e.a, nrm, d)
        end = off[(e.edge + 1) % nk] if e.to_corner else point_at(e.b, nrm, d)
        if chains and _joins(chains[-1][2], e, nk):
            path, first, _ = chains[-1]
            chains[-1] = ([*path, end], first, e)
        else:
            chains.append(([start, end], e, e))
    if len(chains) > 1 and _joins(chains[-1][2], chains[0][1], nk):
        path, first, _ = chains.pop()
        chains[0] = ([*path, *chains[0][0][1:]], first, chains[0][2])
    return [c[0] for c in chains]
