"""Luật khoảng trống trên đầu khi đi thang: đo từ từng bậc lên dầm, sàn, mái, vế thang phía trên (khối 3D đã dựng).

Nhà ở theo TCVN 13967:2024 mục 5.11, loại khác theo QCVN 06:2022 mục 3.3.6.
"""

from __future__ import annotations

import math
from collections.abc import Iterator

from backend.building.assembly.stairs import Stair
from backend.building.geometry.mesh import V3
from backend.building.library.u_stair import GAP
from backend.building.model import Element
from backend.building.overhead import HEADROOM, Overhead
from backend.number_format import metres, trimmed
from backend.rules.base import NHA_O, Context, Hit, element_points, error, rule
from backend.rules.egress_base import egress_rule
from backend.rules.egress_exits import required_flight

TOL = 0.005
GRID = 0.05  # bước đo ngang lối đi
FINE = 5  # sát ngưỡng thì chia nhỏ mỗi bước đo thành ngần này phần
FLIGHT_HOUSE = 0.7  # bề rộng vế tối thiểu của nhà ở (TCVN 13967:2024 mục 5.11)
COVERS = ("IfcBeam", "IfcColumn", "IfcSlab", "IfcRoof", "IfcStair", "IfcWall")
COVER_NAMES = {"IfcBeam": "dầm", "IfcColumn": "cột", "IfcSlab": "sàn", "IfcRoof": "mái",
               "IfcStair": "vế thang phía trên", "IfcWall": "tường"}


def _rows(st: Stair, z: float) -> Iterator[list[tuple[float, float, float]]]:
    """Các hàng điểm đặt chân, từ sàn dưới (cao độ z) lên sàn trên: mỗi hàng là một nhát cắt ngang lối đi, các điểm cách
    nhau GRID. Trên vế thang nhát cắt đi ngang vế; trên chiếu nghỉ đi dọc chiều sâu, từ giữa vế 1 sang giữa vế 2."""
    lay, w = st.lay, st.lay.flight_w
    for flight, t0 in ((1, 0.0), (2, w + GAP)):
        for a, b, h in lay.steps(flight):
            for s in (a + 0.02, (a + b) / 2, b - 0.02):
                yield [(*lay.xy(s, t0 + t), z + h) for t in _grid(w)]
    for t in _grid(lay.span - w):
        yield [(*lay.xy(lay.land + s, w / 2 + t), z + lay.height / 2) for s in _grid(lay.length - lay.land)]


def _grid(size: float) -> list[float]:
    n = max(1, round(size / GRID))
    return [size * (k + 0.5) / n for k in range(n)]


def _finer(row: list[V3]) -> list[V3]:
    """Hàng điểm đo mịn gấp FINE lần, phủ đúng bề rộng cũ."""
    (x0, y0, _), (x1, y1, _) = row[:2]
    parts = [(k + 0.5) / FINE - 0.5 for k in range(FINE)]
    return [(x + (x1 - x0) * p, y + (y1 - y0) * p, z) for x, y, z in row for p in parts]


def _free_width(over: Overhead, row: list[V3], need: float) -> tuple[float, tuple[float, str] | None]:
    """Bề rộng liền còn cao từ HEADROOM trên một hàng, và (khoảng trống, id) của khối vướng thấp nhất."""
    for points in (row, _finer(row)):
        hits = over.below(points, HEADROOM - TOL)
        free = _longest_free(hits) * math.dist(points[0], points[1])
        if abs(free - need) > 2 * GRID:
            break
    return free, min((h for h in hits if h is not None), default=None)


def _headroom(ctx: Context, need: float, why: str) -> Iterator[Hit]:
    """Lối đi cao từ HEADROOM phải rộng ít nhất `need`: dầm, cột nhô vào sát tường thì được, chắn ngang thì không."""
    covers = [(e, _bounds(e)) for e in ctx.model.elements if e.ifc_class in COVERS]
    for st in ctx.asm.stairs.values():
        lay, z0 = st.lay, ctx.bt.elevation(st.room.tang)
        x0, y0, x1, y1 = lay.rect(0.0, lay.length, 0.0, lay.span)
        over = Overhead((e for e, (lo, hi) in covers if e.id != st.id and lo[0] < x1 and hi[0] > x0 and lo[1] < y1
                         and hi[1] > y0 and lo[2] < z0 + lay.height + HEADROOM and hi[2] > z0), (x0, y0, x1, y1))
        worst = None
        for row in _rows(st, z0):
            free, low = _free_width(over, row, need)
            if low and free < need - GRID / FINE:
                worst = min(filter(None, (worst, (round(free, 2), *low))))
        if worst:
            free, clear, oid = worst
            cls = ctx.elements[oid].ifc_class
            if free > 2 * GRID:
                above = f" (cách mặt bậc {metres(clear)})" if clear > TOL else ""
                yield error(f"Cầu thang {st.id}: {COVER_NAMES[cls]} {oid} nhô vào ô thang{above}, lối đi cao từ "
                            f"{metres(HEADROOM)} chỉ còn rộng {trimmed(free)} m, nhỏ hơn {trimmed(need)} m{why}; "
                            "nới bề ngang phòng thang", st.id, oid)
                continue
            fix = ("xếp phòng thang hoặc các khối nhà sao cho dầm chạy theo mép phòng thang" if cls == "IfcBeam"
                   else "tăng chiều cao tầng hoặc dời phòng thang")
            yield error(f"Cầu thang {st.id}: từ mặt bậc lên {COVER_NAMES[cls]} {oid} chỉ còn {metres(clear)}, thấp hơn "
                        f"{metres(HEADROOM)}{why}, đi lên bị vướng đầu; {fix}", st.id, oid)


def _bounds(e: Element) -> tuple[V3, V3]:
    xs, ys, zs = zip(*element_points(e), strict=True)
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def _longest_free(hits: list) -> int:
    best = run = 0
    for h in hits:
        run = 0 if h is not None else run + 1
        best = max(best, run)
    return best


@rule("tren_dau_thang", "quy_chuan", "Khoảng trống phía trên bậc thang", "tcvn13967_5.11", loai=NHA_O)
def stair_headroom(ctx: Context):
    yield from _headroom(ctx, FLIGHT_HOUSE, "")


@egress_rule("tren_dau_thoat_nan", "Khoảng trống phía trên cầu thang thoát nạn", "qcvn06_3.3.6")
def stair_headroom_escape(ctx: Context):
    yield from _headroom(ctx, required_flight(ctx), " của đường thoát nạn (mục 3.3.6)")
