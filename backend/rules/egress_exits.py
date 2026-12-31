"""Luật thoát nạn (QCVN 06:2022): số lối ra của phòng và tầng, khoảng cách giữa các lối ra, bề rộng lối ra."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import combinations

from backend.number_format import trimmed
from backend.rules.base import Context, Hit, error, hint, lower_first, warning
from backend.rules.egress_base import (
    EPS,
    Opening,
    diagonal,
    egress_rule,
    escape_graph,
    escape_graphs,
    floor_exits,
    gap,
    groups_with_openings,
    people_in,
    room_needs_two,
    rooms_label,
    storey_name,
    storeys_checked,
)
from backend.rules.fire_safety import EscapeGraph, fire_group, fire_height, occupants, storey_occupants
from backend.rules.functional import door_target


@egress_rule("loi_ra_gian_phong", "Số lối ra thoát nạn của gian phòng", "qcvn06_3.2.5")
def room_exits(ctx: Context):
    for s, rooms, ops in groups_with_openings(ctx):
        why = room_needs_two(ctx, s, rooms, ops)
        if why and len(ops) < 2:
            yield error(f"{rooms_label(rooms)} chỉ có {len(ops)} lối ra, cần ít nhất 2 lối ra thoát nạn vì {why}",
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
        return Need(2, f"tầng hầm rộng {trimmed(f.area, 0)} m², hơn 300 m² (mục 3.2.6.1e)")
    if f.basement and f.people > 15 + EPS:
        return Need(2, f"tầng hầm có khoảng {round(f.people)} người, hơn 15 người (mục 3.2.6.1e)")
    if f.people >= 50 - EPS:
        return Need(2, f"tầng có khoảng {round(f.people)} người, từ 50 người trở lên (mục 3.2.6.1b)")
    if f.rooms_two:
        return Need(2, f"trên tầng có gian phòng phải có 2 lối ra: {', '.join(f.rooms_two)} (mục 3.2.7)")
    if f.group in ("F4.1", "F4.3"):
        cond = _single_exit_a(f)
        if cond is not None:
            return Need(1, f"nhóm {f.group}, cao PCCC {trimmed(f.fire_h)} m, tầng {trimmed(f.area, 0)} m², khoảng "
                           f"{round(f.people)} người: được một lối ra (mục 3.2.6.2a)", cond)
        if f.group == "F4.1":
            primary = f.school in (None, "tieu_hoc")
            h_max, a_max = (9, 300) if primary else (15, 500)
            if f.fire_h <= h_max + EPS and f.area <= a_max + EPS:
                return Need(1, f"trường {'tiểu học' if primary else 'trung học'} cao PCCC không quá {h_max} m, tầng "
                               f"không quá {a_max} m²: được một lối ra (mục 3.2.6.2d)")
        return Need(2, f"nhà nhóm {f.group}: mọi tầng phải có 2 lối ra (mục 3.2.6.1a); tầng {trimmed(f.area, 0)} m², "
                       f"khoảng {round(f.people)} người, cao PCCC {trimmed(f.fire_h)} m không thuộc trường hợp được "
                       "một lối ra (mục 3.2.6.2a, d)")
    if f.group == "F1.3":
        if f.flats_m2 > 550 + EPS:
            return Need(2, f"tổng diện tích căn hộ trên tầng (kể ban công) {trimmed(f.flats_m2, 0)} m², hơn 500 m² "
                           "(mục 3.2.6.1c)")
        if f.flats_m2 > 500 + EPS:
            return Need(1, f"tổng diện tích căn hộ trên tầng {trimmed(f.flats_m2, 0)} m², trong khoảng 500–550 m²",
                        "mỗi căn hộ có đầu báo cháy địa chỉ; tầng trên cùng cao hơn 28 m thì lối ra phải vào buồng "
                        "thang không nhiễm khói N1 (mục 3.2.6.2c)")
        return Need(1, f"tổng diện tích căn hộ trên tầng {trimmed(f.flats_m2, 0)} m², không quá 500 m² (mục 3.2.6.1c)")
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


def rooms_needing_two(ctx: Context) -> dict[str, tuple[str, ...]]:
    out: dict[str, list[str]] = {}
    for s, rooms, ops in groups_with_openings(ctx):
        if room_needs_two(ctx, s, rooms, ops):
            out.setdefault(s, []).append(rooms[0].id)
    return {s: tuple(v) for s, v in out.items()}


def floors(ctx: Context) -> Iterator[tuple[str, EscapeGraph, list[Opening], Need]]:
    graphs, two = escape_graphs(ctx), rooms_needing_two(ctx)
    for s in storeys_checked(ctx):
        g = escape_graph(ctx, s, graphs)
        yield s, g, floor_exits(ctx, g), floor_exit_need(floor_facts(ctx, s, two.get(s, ())))


@egress_rule("so_loi_ra_tang", "Số lối ra thoát nạn của mỗi tầng", "qcvn06_3.2.6")
def floor_exit_count(ctx: Context):
    bt = ctx.bt
    for s, g, exits, need in floors(ctx):
        name, n = storey_name(ctx, s), len(exits)
        where = "cửa ra ngoài" if g.ground else "cửa vào buồng thang bộ"
        ids = list(dict.fromkeys(e.id for e in exits))
        if n == 0:
            yield error(f"{name}: không có lối ra thoát nạn ({where}); cần ít nhất {need.n}: {need.why}")
        elif n < need.n:
            yield error(f"{name}: có {n} lối ra thoát nạn ({', '.join(e.label for e in exits)}), cần ít nhất "
                        f"{need.n}: {need.why}", *ids)
        elif n == 1 and need.condition:
            yield hint(f"{name}: chỉ có 1 lối ra thoát nạn, được phép khi {need.condition}", *ids)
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
            yield error(f"{p.ten} ({p.id}) ở cao {trimmed(z, 1)} m, tầng chỉ có một lối ra thoát nạn: căn hộ phải có "
                        "lối ra khẩn cấp ra ban công hoặc lô gia (mục 3.2.6.1c, 3.2.13)", p.id)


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


@egress_rule("loi_ra_phan_tan", "Các lối ra thoát nạn bố trí phân tán", "qcvn06_3.2.8")
def dispersion(ctx: Context):
    sprinkler = "; đạt nếu toàn nhà có chữa cháy tự động sprinkler (giảm còn 1/3 đường chéo)"
    for s, rooms, ops in groups_with_openings(ctx):
        if len(ops) < 2 or not room_needs_two(ctx, s, rooms, ops):
            continue
        d, a, b = _best_pair(ops, lambda x, y: gap(x, y, None))
        diag = diagonal([ctx.clear_rect(p) for p in rooms])
        level = _dispersion(d, diag)
        if level:
            msg = (f"{rooms_label(rooms)}: hai lối ra xa nhau nhất ({a.id}, {b.id}) cách nhau {trimmed(d)} m, nhỏ hơn "
                   f"một nửa đường chéo lớn nhất của phòng {trimmed(diag / 2)} m")
            yield (error(msg, a.id, b.id) if level == "loi" else warning(msg + sprinkler, a.id, b.id))
    for s, g, exits, need in floors(ctx):
        if need.n < 2 or len(exits) < 2:
            continue

        def along(a: Opening, b: Opening, g=g) -> float:
            if g.ground:
                return gap(a, b, None)
            paths = [g.path(x, y) for x in a.nodes for y in b.nodes]
            paths = [p for p in paths if p is not None]
            return gap(a, b, min(paths) if paths else None)

        d, a, b = _best_pair(exits, along)
        diag = diagonal(ctx.footprint(s))
        level = _dispersion(d, diag)
        if level:
            msg = (f"{storey_name(ctx, s)}: hai lối ra thoát nạn xa nhau nhất ({a.id}, {b.id}) cách nhau {trimmed(d)} "
                   f"m, nhỏ hơn một nửa đường chéo lớn nhất của mặt bằng tầng {trimmed(diag / 2)} m")
            yield (error(msg, a.id, b.id) if level == "loi" else warning(msg + sprinkler, a.id, b.id))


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


def flight_reason(w: float) -> str:
    return {1.2: "có tầng (trừ tầng 1) hơn 200 người", 0.7: "nhà cao PCCC không quá 15 m, mỗi tầng không quá 15 người",
            0.9: "nhà không thuộc hai trường hợp 1,2 m và 0,7 m"}[w]


# ───────────────────────── 3.2.9: kích thước lối ra ─────────────────────────


@egress_rule("kich_thuoc_loi_ra", "Kích thước lối ra thoát nạn", "qcvn06_3.2.9")
def exit_size(ctx: Context):
    bt = ctx.bt
    f13 = fire_group(bt) == "F1.3"
    doors = {c.id: c for c in bt.cua}
    flight = required_flight(ctx)
    need: dict[str, tuple[float, str]] = {}  # cửa → (bề rộng tối thiểu, lý do)

    def want(door: str, w: float, why: str) -> None:
        if door in doors and (door not in need or w > need[door][0]):
            need[door] = (w, why)

    for _s, rooms, ops in groups_with_openings(ctx):
        people = people_in(ctx, rooms)
        for o in ops:
            if people > 50 and not f13:
                want(o.id, 1.2, f"lối ra của {rooms_label(rooms)} có khoảng {round(people)} người, hơn 50 người")
            else:
                want(o.id, 0.8, "lối ra thoát nạn")
    for s, g, exits, _ in floors(ctx):
        people = storey_occupants(ctx, s)[0]
        for e in exits:
            for nid in e.nodes:
                n = g.nodes.get(nid)
                if n is None or n.opening not in doors:
                    continue
                if people > 50 and not f13:
                    want(n.opening, 1.2,
                         f"lối ra của {lower_first(storey_name(ctx, s))} có khoảng {round(people)} người, hơn "
                                         "50 người")
                else:
                    want(n.opening, 0.8, "lối ra thoát nạn")
        if g.ground:  # cửa đi ra khỏi buồng thang bộ ở tầng 1 (ra ngoài, ra sảnh): không hẹp hơn vế thang yêu cầu
            for n in g.nodes.values():
                stair = any(g.rooms[r].loai == "thang" for r in n.rooms)
                leaves = n.outside or any(g.rooms[r].loai != "thang" for r in n.rooms)
                if n.opening in doors and stair and leaves:
                    want(n.opening, flight, f"cửa đi ra khỏi buồng thang bộ, không hẹp hơn vế thang yêu cầu "
                                            f"{trimmed(flight)} m (mục 3.4.1)")
    for door_id, (w, why) in need.items():
        c = doors[door_id]
        if c.cao_m < 1.9 - EPS:
            yield error(f"cửa {c.id} cao {trimmed(c.cao_m)} m, thấp hơn 1,9 m của lối ra thoát nạn", c.id)
        if c.rong_m < w - EPS:
            yield error(f"cửa {c.id} rộng {trimmed(c.rong_m)} m, nhỏ hơn {trimmed(w)} m: {why}", c.id)
