"""Luật thoát nạn theo QCVN 06:2022/BXD (bản hợp nhất 2026) cho loại công trình khác nhà ở.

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

from bim_agent.design.check import rect
from bim_agent.design.schema import Phong
from bim_agent.geometry.plan import Pt, rects_overlap
from bim_agent.rules.base import Context, Hit, canh_bao, goi_y, loi, rule, thuong
from bim_agent.rules.cong_nang import door_target
from bim_agent.rules.pccc import (
    CIRCULATION,
    TECH_TOP,
    EscapeGraph,
    Node,
    fire_group,
    fire_height,
    occupants,
    storey_occupants,
)

QCVN06 = frozenset({"chung_cu", "truong_hoc", "van_phong", "nha_xuong", "chua"})
CO_NHOM = QCVN06 - {"chua"}  # có nhóm nguy hiểm cháy trong Bảng 6
SERVICE = frozenset({"kho", "wc", "ky_thuat", "thang_may", "giat"})  # phòng phụ trợ: không phải chỗ đi thoát nạn
THOAT_NAN: set[str] = set()
EPS = 1e-6


def _rule(ma: str, ten: str, nguon: str, loai: frozenset[str] = QCVN06):
    THOAT_NAN.add(ma)
    return rule(ma, "quy_chuan", ten, nguon, loai=loai)


def num(v: float, nd: int = 2) -> str:
    """Số in kiểu Việt Nam, bỏ số 0 thừa: 1.2 → '1,2', 16.155 → '16,16', 30.0 → '30'."""
    s = f"{v:.{nd}f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def _name(ctx: Context, s: str) -> str:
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


def _opening(nodes: list[Node], ident: str, label: str) -> Opening:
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
    return [_opening(ns, k, k) for k, ns in by.items()]


def floor_exits(ctx: Context, g: EscapeGraph) -> list[Opening]:
    """Lối ra thoát nạn của tầng (3.2.1): tầng 1 là cửa ra sân và cạnh hở của phòng hở; tầng khác là buồng thang bộ.
    Không kể lối ra chỉ đi tới được qua phòng phụ trợ (kho, WC, kỹ thuật)."""
    rooms, order = g.rooms, {p.id: i for i, p in enumerate(ctx.bt.phong)}
    out: list[Opening] = []
    if g.ground:
        for n in g.nodes.values():
            if n.outside and rooms[n.rooms[0]].loai not in SERVICE:
                out.append(_opening([n], n.id, f"cửa {n.id}"))
        for r, edges in g.open_edges.items():
            if rooms[r].loai in SERVICE:
                continue
            for k, (a, b) in enumerate(edges):
                out.append(Opening(r, f"cạnh hở {k + 1} của {thuong(rooms[r].ten)}", a, b, math.dist(a, b)))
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
        op = _opening(first, sid, f"buồng thang {sid}")
        op.nodes = [n.id for n in ns]
        out.append(op)
    return out


def _endpoints(o: Opening) -> list[Pt]:
    return [o.a, o.b]


def _gap(a: Opening, b: Opening, along: float | None) -> float:
    """Khoảng cách giữa hai lối ra theo 3.2.8: đo giữa hai cạnh xa nhất; nhỏ hơn 7 m thì đo giữa hai cạnh gần nhất.
    `along`: quãng đi theo hành lang giữa tâm hai lối ra (hai buồng thang nối bằng hành lang), None là đường thẳng."""
    if along is not None:
        far, near = along + (a.width + b.width) / 2, along - (a.width + b.width) / 2
    else:
        pairs = [math.dist(p, q) for p in _endpoints(a) for q in _endpoints(b)]
        far, near = max(pairs), min(pairs)
    return far if far >= 7 - EPS else max(near, 0.0)


def _diagonal(rects: list[tuple[float, float, float, float]]) -> float:
    pts = [(x, y) for x0, y0, x1, y1 in rects for x in (x0, x1) for y in (y0, y1)]
    return max((math.dist(p, q) for p, q in combinations(pts, 2)), default=0.0)


def _graph(ctx: Context, s: str, cache: dict) -> EscapeGraph:
    if s not in cache:
        cache[s] = EscapeGraph(ctx, s)
    return cache[s]


def _graphs(ctx: Context) -> dict[str, EscapeGraph]:
    cached = getattr(ctx, "_thoat_nan_graphs", None)
    if cached is None:
        cached = {}
        ctx._thoat_nan_graphs = cached  # type: ignore[attr-defined]
    return cached


def _people(ctx: Context, rooms: list[Phong]) -> float:
    return sum(occupants(ctx, p) or 0.0 for p in rooms)


# ───────────────────────── 3.2.5: số lối ra của gian phòng ─────────────────────────


def _farthest_to_openings(ctx: Context, rooms: list[Phong], ops: list[Opening], step: float = 0.5) -> float:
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
    people = _people(ctx, rooms)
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
            return f"rộng {num(area, 0)} m², hơn 1 000 m² (mục 3.2.5f, nhà sản xuất hạng C)"
        return None
    if people > 0:
        far = _farthest_to_openings(ctx, rooms, ops)
        if far > 25 + EPS and far != math.inf:
            return f"chỗ xa nhất cách lối ra {num(far, 1)} m, quá 25 m (mục 3.2.5d)"
    return None


def _groups_with_openings(ctx: Context) -> Iterator[tuple[str, list[Phong], list[Opening]]]:
    graphs = _graphs(ctx)
    for s in storeys_checked(ctx):
        g = _graph(ctx, s, graphs)
        for rooms in room_groups(ctx, s):
            yield s, rooms, group_openings(g, {p.id for p in rooms})


def _label(rooms: list[Phong]) -> str:
    head = rooms[0]
    more = f" (thông với {', '.join(p.id for p in rooms[1:])})" if len(rooms) > 1 else ""
    return f"{head.ten} ({head.id}){more}"


@_rule("loi_ra_gian_phong", "Số lối ra thoát nạn của gian phòng", "qcvn06_3.2.5")
def room_exits(ctx: Context):
    for s, rooms, ops in _groups_with_openings(ctx):
        why = room_needs_two(ctx, s, rooms, ops)
        if why and len(ops) < 2:
            yield loi(f"{_label(rooms)} chỉ có {len(ops)} lối ra, cần ít nhất 2 lối ra thoát nạn vì {why}",
                      *(p.id for p in rooms))


# ───────────────────────── 3.2.6, 3.2.7: số lối ra của tầng ─────────────────────────


@dataclass(frozen=True)
class FloorFacts:
    group: str | None  # nhóm F
    school: str | None  # cấp học
    fire_h: float  # chiều cao PCCC của nhà, m
    area: float  # diện tích tầng, m²
    people: float
    flats_m2: float = 0.0  # tổng diện tích căn hộ trên tầng, kể ban công (F1.3)
    workers: float | None = None  # số công nhân của tầng (F5), None khi chưa biết
    basement: bool = False
    rooms_two: tuple[str, ...] = ()  # gian phòng trên tầng phải có 2 lối ra


@dataclass(frozen=True)
class Need:
    n: int
    why: str
    condition: str = ""  # điều kiện kèm theo khi được phép 1 lối ra (bản thiết kế không thể hiện được)


def _single_exit_a(f: FloorFacts) -> str | None:
    """3.2.6.2a: điều kiện kèm theo (chuỗi rỗng nếu không có) khi đủ điều kiện một lối ra theo chiều cao PCCC."""
    escape = ("người trong nhà thoát được ra ban công, lô gia thoáng, cửa sổ hoặc sân thượng thoáng với thiết bị hỗ "
              "trợ thoát nạn")
    if f.fire_h <= 15 + EPS and f.area <= 300 + EPS and f.people <= 20 + EPS:
        return ""
    if f.fire_h <= 21 + EPS and f.area <= 200 + EPS and f.people <= 20 + EPS:
        return f"khu vực được chữa cháy tự động (hoặc báo cháy tự động toàn nhà) và {escape} (mục 3.2.6.2a)"
    if f.fire_h <= 25 + EPS and f.area <= 150 + EPS and f.people <= 15 + EPS:
        return f"nhà có báo cháy và chữa cháy tự động và {escape} (mục 3.2.6.2a)"
    return None


def floor_exit_need(f: FloorFacts) -> Need:
    """Số lối ra thoát nạn tầng phải có (QCVN 06 mục 3.2.6, 3.2.7) và lý do."""
    if f.basement and f.area > 300 + EPS:
        return Need(2, f"tầng hầm rộng {num(f.area, 0)} m², hơn 300 m² (mục 3.2.6.1e)")
    if f.basement and f.people > 15 + EPS:
        return Need(2, f"tầng hầm có khoảng {round(f.people)} người, hơn 15 người (mục 3.2.6.1e)")
    if f.people >= 50 - EPS:
        return Need(2, f"tầng có khoảng {round(f.people)} người, từ 50 người trở lên (mục 3.2.6.1b)")
    if f.rooms_two:
        return Need(2, f"trên tầng có gian phòng phải có 2 lối ra: {', '.join(f.rooms_two)} (mục 3.2.7)")
    if f.group in ("F4.1", "F4.3"):
        cond = _single_exit_a(f)
        if cond is not None:
            return Need(1, f"nhóm {f.group}, cao PCCC {num(f.fire_h)} m, tầng {num(f.area, 0)} m², khoảng "
                           f"{round(f.people)} người: được một lối ra (mục 3.2.6.2a)", cond)
        if f.group == "F4.1":
            primary = f.school in (None, "tieu_hoc")
            h_max, a_max = (9, 300) if primary else (15, 500)
            if f.fire_h <= h_max + EPS and f.area <= a_max + EPS:
                return Need(1, f"trường {'tiểu học' if primary else 'trung học'} cao PCCC không quá {h_max} m, tầng "
                               f"không quá {a_max} m²: được một lối ra (mục 3.2.6.2d)")
        return Need(2, f"nhà nhóm {f.group}: mọi tầng phải có 2 lối ra (mục 3.2.6.1a); tầng {num(f.area, 0)} m², "
                       f"khoảng {round(f.people)} người, cao PCCC {num(f.fire_h)} m không thuộc trường hợp được một "
                       "lối ra (mục 3.2.6.2a, d)")
    if f.group == "F1.3":
        if f.flats_m2 > 550 + EPS:
            return Need(2, f"tổng diện tích căn hộ trên tầng (kể ban công) {num(f.flats_m2, 0)} m², hơn 500 m² "
                           "(mục 3.2.6.1c)")
        if f.flats_m2 > 500 + EPS:
            return Need(1, f"tổng diện tích căn hộ trên tầng {num(f.flats_m2, 0)} m², trong khoảng 500–550 m²",
                        "mỗi căn hộ có đầu báo cháy địa chỉ; tầng trên cùng cao hơn 28 m thì lối ra phải vào buồng "
                        "thang không nhiễm khói N1 (mục 3.2.6.2c)")
        return Need(1, f"tổng diện tích căn hộ trên tầng {num(f.flats_m2, 0)} m², không quá 500 m² (mục 3.2.6.1c)")
    if f.group == "F5.1":
        if f.workers is not None and f.workers > 25 + EPS:
            return Need(2, f"khoảng {round(f.workers)} công nhân trong ca đông nhất, hơn 25 người (mục 3.2.6.1d, "
                           "hạng C)")
        if f.workers is None:
            return Need(1, "chưa biết số công nhân: chỉ xét theo diện tích phòng và số người ước theo Bảng G.9")
        return Need(1, f"khoảng {round(f.workers)} công nhân, không quá 25 người (mục 3.2.6.1d)")
    return Need(1, f"khoảng {round(f.people)} người, dưới 50 người (mục 3.2.6.1b)")


def floor_facts(ctx: Context, s: str, rooms_two: tuple[str, ...]) -> FloorFacts:
    bt = ctx.bt
    rooms = [p for p in bt.phong if p.tang == s]
    group = fire_group(bt)
    flats = 0.0
    if group == "F1.3":
        flats = (sum(p.hcn.area for p in rooms if p.loai == "can_ho")
                 + sum(b.hcn.area for b in bt.ban_cong if b.tang == s and b.co_san))
    workers = None
    if bt.so_cong_nhan is not None:
        workers = sum(occupants(ctx, p) or 0.0 for p in rooms if p.loai == "xuong")
    return FloorFacts(group, bt.cap_hoc, fire_height(ctx), ctx.footprint_area(s), storey_occupants(ctx, s)[0], flats,
                      workers, next(t.ham for t in bt.tang if t.id == s), rooms_two)


def _rooms_two(ctx: Context) -> dict[str, tuple[str, ...]]:
    out: dict[str, list[str]] = {}
    for s, rooms, ops in _groups_with_openings(ctx):
        if room_needs_two(ctx, s, rooms, ops):
            out.setdefault(s, []).append(rooms[0].id)
    return {s: tuple(v) for s, v in out.items()}


def _floors(ctx: Context) -> Iterator[tuple[str, EscapeGraph, list[Opening], Need]]:
    graphs, two = _graphs(ctx), _rooms_two(ctx)
    for s in storeys_checked(ctx):
        g = _graph(ctx, s, graphs)
        yield s, g, floor_exits(ctx, g), floor_exit_need(floor_facts(ctx, s, two.get(s, ())))


@_rule("so_loi_ra_tang", "Số lối ra thoát nạn của mỗi tầng", "qcvn06_3.2.6")
def floor_exit_count(ctx: Context):
    bt = ctx.bt
    for s, g, exits, need in _floors(ctx):
        name, n = _name(ctx, s), len(exits)
        where = "cửa ra ngoài" if g.ground else "cửa vào buồng thang bộ"
        ids = list(dict.fromkeys(e.id for e in exits))
        if n == 0:
            yield loi(f"{name}: không có lối ra thoát nạn ({where}); cần ít nhất {need.n}: {need.why}")
        elif n < need.n:
            yield loi(f"{name}: có {n} lối ra thoát nạn ({', '.join(e.label for e in exits)}), cần ít nhất "
                      f"{need.n}: {need.why}", *ids)
        elif n == 1 and need.condition:
            yield goi_y(f"{name}: chỉ có 1 lối ra thoát nạn, được phép khi {need.condition}", *ids)
        if fire_group(bt) == "F1.3" and n == 1 and not g.ground:
            yield from _emergency_exits(ctx, s, g)


def _emergency_exits(ctx: Context, s: str, g: EscapeGraph) -> Iterator[Hit]:
    """3.2.6.1c: tầng chung cư chỉ có một lối ra thì căn hộ cao hơn 15 m phải có lối ra khẩn cấp (ban công, lô gia)."""
    z = ctx.bt.elevation(s) - ctx.bt.khu_dat.cot_san_m
    if z <= 15 + EPS:
        return
    for p in g.rooms.values():
        if p.loai != "can_ho":
            continue
        balcony = any(c.loai == "cua_di" and c.phong == p.id and str(door_target(ctx, c)).startswith("bc:")
                      for c in ctx.bt.cua)
        if not balcony:
            yield loi(f"{p.ten} ({p.id}) ở cao {num(z, 1)} m, tầng chỉ có một lối ra thoát nạn: căn hộ phải có lối ra "
                      "khẩn cấp ra ban công hoặc lô gia (mục 3.2.6.1c, 3.2.13)", p.id)


# ───────────────────────── 3.2.8: bố trí phân tán ─────────────────────────


def _best_pair(ops: list[Opening], dist) -> tuple[float, Opening, Opening]:
    best = None
    for a, b in combinations(ops, 2):
        d = dist(a, b)
        if best is None or d > best[0]:
            best = (d, a, b)
    return best  # type: ignore[return-value]


def _dispersion(d: float, diag: float) -> str | None:
    """Mức vi phạm 3.2.8: None khi đạt ½ đường chéo; cảnh báo khi chỉ đạt 1/3 (được nếu có sprinkler); còn lại lỗi."""
    if d >= diag / 2 - EPS:
        return None
    return "canh_bao" if d >= diag / 3 - EPS else "loi"


@_rule("loi_ra_phan_tan", "Các lối ra thoát nạn bố trí phân tán", "qcvn06_3.2.8")
def dispersion(ctx: Context):
    sprinkler = "; đạt nếu toàn nhà có chữa cháy tự động sprinkler (giảm còn 1/3 đường chéo)"
    for s, rooms, ops in _groups_with_openings(ctx):
        if len(ops) < 2 or not room_needs_two(ctx, s, rooms, ops):
            continue
        d, a, b = _best_pair(ops, lambda x, y: _gap(x, y, None))
        diag = _diagonal([ctx.clear_rect(p) for p in rooms])
        level = _dispersion(d, diag)
        if level:
            msg = (f"{_label(rooms)}: hai lối ra xa nhau nhất ({a.id}, {b.id}) cách nhau {num(d)} m, nhỏ hơn một nửa "
                   f"đường chéo lớn nhất của phòng {num(diag / 2)} m")
            yield (loi(msg, a.id, b.id) if level == "loi" else canh_bao(msg + sprinkler, a.id, b.id))
    for s, g, exits, need in _floors(ctx):
        if need.n < 2 or len(exits) < 2:
            continue

        def along(a: Opening, b: Opening, g=g) -> float:
            if g.ground:
                return _gap(a, b, None)
            paths = [g.path(x, y) for x in a.nodes for y in b.nodes]
            paths = [p for p in paths if p is not None]
            return _gap(a, b, min(paths) if paths else None)

        d, a, b = _best_pair(exits, along)
        diag = _diagonal(ctx.footprint(s))
        level = _dispersion(d, diag)
        if level:
            msg = (f"{_name(ctx, s)}: hai lối ra thoát nạn xa nhau nhất ({a.id}, {b.id}) cách nhau {num(d)} m, nhỏ hơn "
                   f"một nửa đường chéo lớn nhất của mặt bằng tầng {num(diag / 2)} m")
            yield (loi(msg, a.id, b.id) if level == "loi" else canh_bao(msg + sprinkler, a.id, b.id))


# ───────────────────────── 3.4.1: bề rộng vế thang yêu cầu ─────────────────────────


def required_flight(ctx: Context) -> float:
    """Bề rộng vế thang thoát nạn tối thiểu (QCVN 06 mục 3.4.1), m."""
    bt = ctx.bt
    upper = [t.id for t in bt.tang if not t.ham and t.id != bt.tang_1]
    if max((storey_occupants(ctx, s)[0] for s in upper), default=0.0) > 200 + EPS:
        return 1.2
    every = max((storey_occupants(ctx, t.id)[0] for t in bt.tang), default=0.0)
    if fire_height(ctx) <= 15 + EPS and every <= 15 + EPS:
        return 0.7
    return 0.9


def _flight_reason(w: float) -> str:
    return {1.2: "có tầng (trừ tầng 1) hơn 200 người", 0.7: "nhà cao PCCC không quá 15 m, mỗi tầng không quá 15 người",
            0.9: "nhà không thuộc hai trường hợp 1,2 m và 0,7 m"}[w]


# ───────────────────────── 3.2.9: kích thước lối ra ─────────────────────────


@_rule("kich_thuoc_loi_ra", "Kích thước lối ra thoát nạn", "qcvn06_3.2.9")
def exit_size(ctx: Context):
    bt = ctx.bt
    f13 = fire_group(bt) == "F1.3"
    doors = {c.id: c for c in bt.cua}
    flight = required_flight(ctx)
    need: dict[str, tuple[float, str]] = {}  # cửa → (bề rộng tối thiểu, lý do)

    def want(door: str, w: float, why: str) -> None:
        if door in doors and (door not in need or w > need[door][0]):
            need[door] = (w, why)

    for _s, rooms, ops in _groups_with_openings(ctx):
        people = _people(ctx, rooms)
        for o in ops:
            if people > 50 and not f13:
                want(o.id, 1.2, f"lối ra của {_label(rooms)} có khoảng {round(people)} người, hơn 50 người")
            else:
                want(o.id, 0.8, "lối ra thoát nạn")
    for s, g, exits, _ in _floors(ctx):
        people = storey_occupants(ctx, s)[0]
        for e in exits:
            for nid in e.nodes:
                n = g.nodes.get(nid)
                if n is None or n.opening not in doors:
                    continue
                if people > 50 and not f13:
                    want(n.opening, 1.2, f"lối ra của {thuong(_name(ctx, s))} có khoảng {round(people)} người, hơn "
                                         "50 người")
                else:
                    want(n.opening, 0.8, "lối ra thoát nạn")
        if g.ground:  # cửa đi ra khỏi buồng thang bộ ở tầng 1 (ra ngoài, ra sảnh): không hẹp hơn vế thang yêu cầu
            for n in g.nodes.values():
                stair = any(g.rooms[r].loai == "thang" for r in n.rooms)
                leaves = n.outside or any(g.rooms[r].loai != "thang" for r in n.rooms)
                if n.opening in doors and stair and leaves:
                    want(n.opening, flight, f"cửa đi ra khỏi buồng thang bộ, không hẹp hơn vế thang yêu cầu "
                                            f"{num(flight)} m (mục 3.4.1)")
    for door_id, (w, why) in need.items():
        c = doors[door_id]
        if c.cao_m < 1.9 - EPS:
            yield loi(f"cửa {c.id} cao {num(c.cao_m)} m, thấp hơn 1,9 m của lối ra thoát nạn", c.id)
        if c.rong_m < w - EPS:
            yield loi(f"cửa {c.id} rộng {num(c.rong_m)} m, nhỏ hơn {num(w)} m: {why}", c.id)


# ───────────────────────── 3.3.5, 3.3.6: hành lang ─────────────────────────


@_rule("hanh_lang_thoat_nan", "Bề rộng và chiều dài hành lang thoát nạn", "qcvn06_3.3.6")
def corridors(ctx: Context):
    bt = ctx.bt
    f1 = (fire_group(bt) or "").startswith("F1")
    graphs = _graphs(ctx)
    for s in storeys_checked(ctx):
        g = _graph(ctx, s, graphs)
        halls = {p.id: p for p in g.rooms.values() if p.loai == "hanh_lang"}
        if not halls:
            continue
        parent = {i: i for i in halls}

        def root(i: str, parent=parent) -> str:
            while parent[i] != i:
                i = parent[i]
            return i

        for p in halls.values():
            for o in p.mo_thong:
                if o in halls:
                    parent[root(o)] = root(p.id)
        served: dict[str, float] = {}
        for rooms in room_groups(ctx, s):
            ids = {p.id for p in rooms}
            touched = {root(r) for o in group_openings(g, ids) for nid in o.nodes for r in g.nodes[nid].rooms
                       if r in halls}
            for t in touched:
                served[t] = served.get(t, 0.0) + _people(ctx, rooms)
        for p in halls.values():
            people = served.get(root(p.id), 0.0)
            w = 1.2 if (people > 15 if f1 else people > 50) else 1.0
            x0, y0, x1, y1 = ctx.clear_rect(p)
            width = min(x1 - x0, y1 - y0)
            if width < w - EPS:
                who = "nhà nhóm F1, hơn 15 người" if w == 1.2 and f1 else ("hơn 50 người" if w == 1.2 else
                                                                         "không quá 50 người")
                yield loi(f"{p.ten} ({p.id}) rộng {num(width)} m lọt lòng, nhỏ hơn {num(w)} m của hành lang thoát nạn "
                          f"cho khoảng {round(people)} người ({who}, mục 3.3.6)", p.id)
            length = max(p.hcn.rong, p.hcn.sau)
            if p.ho is None and length > 60 + EPS:
                yield canh_bao(f"{p.ten} ({p.id}) dài {num(length)} m, quá 60 m: phải chia bằng vách ngăn cháy loại 2 "
                               "hoặc màn ngăn khói thành các đoạn không quá 60 m (mục 3.3.5); bản thiết kế chưa thể "
                               "hiện vách này", p.id)


# ───────────────────────── 3.4.1–3.4.3: vế thang ─────────────────────────


@_rule("ve_thang_thoat_nan", "Vế thang, bậc thang và chiếu thang thoát nạn", "qcvn06_3.4.1")
def flights(ctx: Context):
    req = required_flight(ctx)
    for e in ctx.model.by_class("IfcStair"):
        if "rong_ve_m" not in e.props:
            continue
        w, r, t = float(e.props["rong_ve_m"]), float(e.props["cao_bac_m"]), float(e.props["rong_bac_m"])
        room = e.id.removeprefix("CT-")
        widest = max((c for c in ctx.bt.cua if c.phong == room and c.loai == "cua_di"), key=lambda c: c.rong_m,
                     default=None)
        if w < req - EPS:
            yield loi(f"{e.name} {e.id}: vế thang rộng {num(w)} m, nhỏ hơn {num(req)} m ({_flight_reason(req)}, "
                      "mục 3.4.1); cần phòng thang rộng hơn", e.id)
        elif widest is not None and w < widest.rong_m - EPS:
            yield loi(f"{e.name} {e.id}: vế thang rộng {num(w)} m, hẹp hơn cửa {widest.id} rộng {num(widest.rong_m)} m "
                      "mở vào nó (mục 3.4.1)", e.id)
        if t < 0.25 - EPS:
            yield loi(f"{e.name} {e.id}: mặt bậc rộng {num(t * 1000, 0)} mm, nhỏ hơn 250 mm (mục 3.4.2)", e.id)
        if not 0.05 - EPS <= r <= 0.22 + EPS:
            yield loi(f"{e.name} {e.id}: bậc cao {num(r * 1000, 0)} mm, ngoài khoảng 50–220 mm (mục 3.4.2)", e.id)
        landing = float(e.props.get("sau_chieu_nghi_m", w))
        if landing < w - EPS:
            yield loi(f"{e.name} {e.id}: chiếu thang sâu {num(landing)} m, hẹp hơn vế thang {num(w)} m (mục 3.4.3)",
                      e.id)


# ───────────────────────── Phụ lục G: khoảng cách thoát nạn ─────────────────────────

G2A = [(2, 60, 30), (3, 50, 25), (4, 40, 20), (5, 35, 15), (math.inf, 20, 10)]  # bậc I–III
G3_C = [(15, (100, 60, 40)), (30, (145, 85, 60)), (40, (160, 95, 65)), (50, (180, 105, 75)), (60, (200, 110, 85)),
        (80, (240, 140, 100))]  # hạng C1–C3, bậc I–IV, S0; khối tích nghìn m³
G4_C = {True: [(2, 120), (3, 95), (4, 80), (5, 65)], False: [(2, 30), (3, 25), (4, 20), (5, 15)]}


def g2a_limit(density: float) -> tuple[int, int]:
    """Bảng G.2a, bậc chịu lửa I–III: (cửa ở giữa hai lối ra, cửa ở hành lang cụt), m."""
    return next((a, b) for top, a, b in G2A if density <= top + EPS)


def g3_limit(volume_m3: float, height: float, density: float) -> float:
    """Bảng G.3 hạng C, S0: từ chỗ làm việc xa nhất tới lối ra gần nhất, m. Nội suy theo khối tích (G.1.3.2); phòng
    cao hơn 6 m tăng 20 / 30 / 40 % (G.1.3.3), không quá 240 m."""
    col = 0 if density <= 1 + EPS else (1 if density <= 3 + EPS else 2)
    v = volume_m3 / 1000
    pts = [(k, row[col]) for k, row in G3_C]
    if v <= pts[0][0]:
        base = float(pts[0][1])
    elif v >= pts[-1][0]:
        base = float(pts[-1][1])
    else:
        (v0, d0), (v1, d1) = next((a, b) for a, b in zip(pts, pts[1:], strict=False) if a[0] <= v <= b[0])
        base = d0 + (d1 - d0) * (v - v0) / (v1 - v0)
    if height > 6 + EPS:
        base *= 1.2 if height <= 12 + EPS else (1.3 if height <= 18 + EPS else 1.4)
    return min(base, 240.0)


def g4_limit(between: bool, density: float) -> int:
    """Bảng G.4 hạng C, S0: từ cửa gian phòng sản xuất (≤ 1 000 m²) tới lối ra gần nhất, m."""
    return next(d for top, d in G4_C[between] if density <= top + EPS) if density <= 5 + EPS else G4_C[between][-1][1]


def room_height(ctx: Context, p: Phong) -> float:
    """Chiều cao lòng phòng: phòng trong khối thông tầng cao suốt tới đỉnh khối."""
    cx, cy = p.hcn.x + p.hcn.rong / 2, p.hcn.y + p.hcn.sau / 2
    for k in ctx.bt.khoi:
        x0, y0, x1, y1 = rect(k.hcn)
        if k.thong_tang and k.tu_tang == p.tang and x0 < cx < x1 and y0 < cy < y1:
            return ctx.bt.top(k.den_tang) - ctx.bt.elevation(p.tang) - ctx.style.t_slab
    return ctx.clear_height(p.tang)


MEASURED_SKIP = SERVICE | CIRCULATION | {"thang_may"}


@_rule("khoang_cach_thoat_nan", "Khoảng cách tới lối ra thoát nạn gần nhất", "qcvn06_g", loai=CO_NHOM)
def escape_distance(ctx: Context):
    bt = ctx.bt
    group = fire_group(bt)
    graphs = _graphs(ctx)
    for s in storeys_checked(ctx):
        g = _graph(ctx, s, graphs)
        people = storey_occupants(ctx, s)[0]
        route_area = sum(ctx.clear_area(p) for p in g.rooms.values() if p.loai in ("hanh_lang", "sanh"))
        density = people / route_area if route_area > 0 else 0.0
        wide: EscapeGraph | None = None
        for rooms in room_groups(ctx, s):
            if all(p.loai in MEASURED_SKIP for p in rooms):
                continue
            if group == "F1.3" and not any(p.loai == "can_ho" for p in rooms):
                continue
            ids = {p.id for p in rooms}
            if group == "F5.1" and any(p.loai == "xuong" for p in rooms) and \
                    sum(ctx.clear_area(p) for p in rooms) > 1000:
                yield from _workshop(ctx, s, rooms)
                continue
            ops = group_openings(g, ids)
            routes = [(o, g.from_door(o.nodes[0])) for o in ops]
            if not any(r for _, r in routes):  # chỉ ra được qua gian phòng liền kề (3.2.1c)
                if wide is None:
                    wide = EscapeGraph(ctx, s, through=[p.id for p in g.rooms.values() if p.loai not in SERVICE])
                routes = [(o, wide.from_door(o.nodes[0])) for o in ops]
            routes = [(o, r) for o, r in routes if r is not None]
            if not routes:
                continue
            checks = []
            for o, r in routes:
                lim, table = _limit(group, bt.cap_hoc, r.between, density)
                checks.append((r.dist - lim, o, r, lim, table))
            excess, o, r, lim, table = min(checks, key=lambda c: c[0])
            if excess > EPS:
                where = "nằm giữa hai lối ra" if r.between else "ở hành lang cụt"
                yield loi(f"từ cửa {o.id} của {_label(rooms)} tới lối ra thoát nạn gần nhất ({r.exit}) "
                          f"dài {num(r.dist, 1)} m, quá {lim} m cho cửa {where} ({table})", o.id)


def _limit(group: str | None, school: str | None, between: bool, density: float) -> tuple[float, str]:
    if group == "F1.3":
        return (40 if between else 25), "Bảng G.1, bậc chịu lửa I–II, S0"
    if group == "F4.1":
        return (50 if between else 25), "Bảng G.2a cột (3) cho trường phổ thông, bậc chịu lửa I–III"
    if group == "F5.1":
        return g4_limit(between, density), f"Bảng G.4, hạng C, S0, mật độ {num(density, 1)} người/m²"
    a, b = g2a_limit(density)
    why = f"Bảng G.2a, bậc chịu lửa I–III, mật độ trên đường thoát nạn {num(density, 1)} người/m²"
    return (a if between else b), why


def _workshop(ctx: Context, s: str, rooms: list[Phong]) -> Iterator[Hit]:
    ids = [p.id for p in rooms]
    g = EscapeGraph(ctx, s, through=ids)
    dist, pt, rid = g.farthest(ids, step=1.0)
    if pt is None:
        return
    area = sum(ctx.clear_area(p) for p in rooms)
    volume = sum(ctx.clear_area(p) * room_height(ctx, p) for p in rooms)
    height = max(room_height(ctx, p) for p in rooms)
    workers = sum(occupants(ctx, p) or 0.0 for p in rooms) if ctx.bt.so_cong_nhan is not None else None
    density = workers / area if workers else 0.0
    lim = g3_limit(volume, height, density)
    if dist > lim + EPS:
        yield loi(f"{_label(rooms)}: chỗ xa nhất ({num(pt[0], 1)}; {num(pt[1], 1)}) cách lối ra thoát nạn gần nhất "
                  f"{num(dist, 1)} m, quá {num(lim, 0)} m (Bảng G.3, hạng C, khối tích {num(volume / 1000, 1)} nghìn "
                  f"m³, cao {num(height, 1)} m)", *ids)


# ───────────────────────── Phụ lục H: chiều cao PCCC, diện tích tầng ─────────────────────────


def height_limit(group: str | None, school: str | None, stairs: int) -> tuple[float, int | None] | None:
    """(chiều cao PCCC lớn nhất, số tầng lớn nhất) theo Phụ lục H với bậc chịu lửa I, S0; None nếu chưa kiểm."""
    if group == "F1.3":
        return 75.0, None  # Bảng H.1
    if group == "F4.3":
        return 50.0, None  # Bảng H.2
    if group == "F4.1":  # Bảng H.6 và chú thích
        return (25.0, 7) if school in ("thcs", "thpt") and stairs >= 2 else (19.0, 5)
    return None


def floor_area_limit(group: str | None, storeys: int) -> int | None:
    """Diện tích lớn nhất của một tầng trong một khoang cháy, m² (Bảng H.1, H.2, bậc chịu lửa I, S0)."""
    if group == "F1.3":
        return 2500
    if group in ("F4.1", "F4.3"):
        return 6000 if storeys <= 1 else (5000 if storeys <= 9 else 2500)
    return None


def above_storeys(ctx: Context) -> list[str]:
    above = [t.id for t in ctx.bt.tang if not t.ham]
    kinds = [p.loai for p in ctx.bt.phong if p.tang == above[-1]]
    if len(above) > 1 and all(k in TECH_TOP for k in kinds):
        above = above[:-1]
    return above


def _stair_stacks(ctx: Context) -> list[Phong]:
    """Các buồng thang ở tầng 1 có thang đi lên hoặc xuống tầng khác."""
    bt = ctx.bt
    out = []
    for p in bt.phong:
        if p.tang != bt.tang_1 or p.loai != "thang":
            continue
        if any(q.tang != p.tang and q.loai == "thang" and rects_overlap(rect(p.hcn), rect(q.hcn)) for q in bt.phong):
            out.append(p)
    return out


@_rule("chieu_cao_pccc", "Chiều cao PCCC và diện tích tầng cho phép", "qcvn06_h", loai=CO_NHOM)
def height_and_area(ctx: Context):
    bt = ctx.bt
    group = fire_group(bt)
    h = fire_height(ctx)
    storeys = above_storeys(ctx)
    lim = height_limit(group, bt.cap_hoc, len(_stair_stacks(ctx)))
    if lim is not None:
        h_max, n_max = lim
        if h > h_max + EPS:
            yield loi(f"chiều cao PCCC {num(h)} m, quá {num(h_max)} m cho nhà nhóm {group} (Phụ lục H, bậc chịu lửa I, "
                      "S0)")
        if n_max is not None and len(storeys) > n_max:
            yield loi(f"nhà {len(storeys)} tầng trên mặt đất, quá {n_max} tầng cho trường học (Bảng H.6)")
        if group == "F1.3" and 50 < h <= h_max:
            yield goi_y(f"chiều cao PCCC {num(h)} m, quá 50 m: nhà phải đạt bậc chịu lửa I (Bảng H.1)")
    a_max = floor_area_limit(group, len(storeys))
    if a_max is None:
        return
    for s in storeys:
        area = ctx.footprint_area(s)
        if area > a_max + EPS:
            yield canh_bao(f"{_name(ctx, s)} rộng {num(area, 0)} m², quá {a_max} m² cho một khoang cháy (Phụ lục H): "
                           "phải chia khoang cháy bằng tường ngăn cháy loại 1; bản thiết kế chưa thể hiện")


@_rule("nha_cao_tren_28m", "Buồng thang không nhiễm khói khi cao PCCC trên 28 m", "qcvn06_3.4.13")
def above_28m(ctx: Context):
    h = fire_height(ctx)
    if h > 28 + EPS:
        yield canh_bao(f"chiều cao PCCC {num(h)} m, quá 28 m: các buồng thang bộ thoát nạn phải là buồng thang không "
                       "nhiễm khói, trong đó có loại N1 (mục 3.4.13); bản thiết kế chưa ghi loại buồng thang, cần kiến "
                       "trúc sư thể hiện", *(p.id for p in _stair_stacks(ctx)))


@_rule("thang_ra_ngoai", "Thang bộ ở tầng 1 dẫn ra ngoài", "qcvn06_3.2.1")
def stair_to_outside(ctx: Context):
    g = _graph(ctx, ctx.bt.tang_1, _graphs(ctx))
    for p in _stair_stacks(ctx):
        out = any(n.id in g.to_exit for n in g.nodes.values() if p.id in n.rooms)
        if not out:
            yield loi(f"{p.ten} ({p.id}) ở tầng 1 không dẫn ra ngoài trực tiếp, hay qua hành lang, sảnh (mục 3.2.1a): "
                      "người từ các tầng trên phải đi xuyên qua phòng khác mới ra được", p.id)
