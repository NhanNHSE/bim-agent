"""Hình cầu thang chữ U, bậc tam cấp, dốc xe xuống hầm."""

from __future__ import annotations

import math

from backend.building.geometry.mesh import P2, Frame, box, extrude
from backend.building.library.railing_shapes import dedupe
from backend.building.library.shape_base import Parts

RAMP_SLAB = 0.25  # bản dốc BTCT
RAMP_WALL = 0.2  # tường chắn hai bên dốc
RAMP_WALL_ABOVE = 0.9  # tường chắn nhô lên khỏi mặt sân


def ramp(low: tuple[P2, P2], up: P2, run: float, z_high: float, z_low: float) -> Parts:
    """Dốc xe thẳng: bản dốc BTCT giữa hai tường chắn. `low` là cạnh đầu thấp (hai đầu theo thứ tự bất kỳ), `up` là
    véc tơ đơn vị từ cạnh thấp đi lên dọc dốc, `run` là chiều dài dốc đo trên mặt bằng."""
    (ax, ay), (bx, by) = low
    width = math.dist((ax, ay), (bx, by))
    n = (up[1], -up[0])  # pháp tuyến của mặt phẳng (up, z): hướng đùn ngang qua dốc
    if n[0] * (bx - ax) + n[1] * (by - ay) < 0:  # gốc ở đầu cạnh thấp mà từ đó n chỉ vào trong dốc
        ax, ay = bx, by
    return _ramp_parts((ax, ay), up, width, run, z_high, z_low)


def _ramp_parts(origin: P2, u: P2, width: float, run: float, z_high: float, z_low: float) -> Parts:
    t, w = RAMP_SLAB, RAMP_WALL
    top = z_high + RAMP_WALL_ABOVE
    plane = Frame((origin[0], origin[1], 0.0), (u[0], u[1], 0.0), (0.0, 0.0, 1.0))
    slab = [(0.0, z_low - t), (run, z_high - t), (run, z_high), (0.0, z_low)]
    wall = [(0.0, z_low - t), (run, z_high - t), (run, top), (0.0, top)]
    return [(extrude(slab, plane, w, width - w), "doc_xe"),
            (extrude(wall, plane, 0.0, w), "tuong_ngoai"),
            (extrude(wall, plane, width - w, width), "tuong_ngoai")]


# ───────────────────────────── cầu thang, bậc ─────────────────────────────


def u_stair(x0: float, y0: float, x1: float, y1: float, height: float, riser_max: float = 0.175,
            slope_deg: float | None = None) -> tuple[Parts, dict]:
    """Cầu thang chữ U trong ô (x0, y0)–(x1, y1), đi lên từ cạnh có toạ độ nhỏ của chiều dài.

    Mặt bậc 0,28 m, hoặc theo độ dốc `slope_deg` (trường tiểu học); ô ngắn quá thì mặt bậc thu lại cho vừa.
    Trả (các phần, thông số) với thông số gồm số bậc, chiều cao và chiều rộng bậc.
    """
    along_x = (x1 - x0) >= (y1 - y0)
    length = (x1 - x0) if along_x else (y1 - y0)
    span = (y1 - y0) if along_x else (x1 - x0)
    gap = 0.1
    fw = (span - gap) / 2
    n = math.ceil(height / riser_max)
    if n % 2:
        n += 1
    rise = height / n
    n1 = n // 2
    target = 0.28 if slope_deg is None else rise / math.tan(math.radians(slope_deg))
    tread = min(target, (length - fw - 0.05) / n1)
    waist = 0.12
    parts: Parts = []

    def flight(start: float, direction: int, lane0: float, lane1: float, z_start: float) -> None:
        # mặt cắt dọc (s dọc vế thang, z) rồi đùn theo bề rộng vế
        pts: list[P2] = [(0.0, z_start)]
        for k in range(n1):
            pts.append((k * tread, z_start + (k + 1) * rise))
            pts.append(((k + 1) * tread, z_start + (k + 1) * rise))
        end = n1 * tread
        pts.append((end, z_start + n1 * rise - waist * 1.6))
        pts.append((0.0, z_start - waist * 1.4))
        pts = dedupe(pts)
        prof = [(start + direction * s, z) for s, z in pts]
        if direction < 0:
            prof = list(reversed(prof))
        if along_x:
            parts.append((extrude(prof, Frame((0.0, lane0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)), -(lane1 - lane0),
                                  0.0), "cau_thang"))
        else:
            parts.append((extrude(prof, Frame((lane0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), 0.0,
                                  lane1 - lane0), "cau_thang"))

    lo = x0 if along_x else y0
    side0 = y0 if along_x else x0
    flight(lo, 1, side0, side0 + fw, 0.0)
    flight(lo + n1 * tread, -1, side0 + fw + gap, side0 + span, height / 2)
    land0 = lo + n1 * tread
    land1 = (x1 if along_x else y1)
    zl = height / 2
    if along_x:
        parts.append((box(land0, side0, zl - waist, land1, side0 + span, zl), "cau_thang"))
    else:
        parts.append((box(side0, land0, zl - waist, side0 + span, land1, zl), "cau_thang"))
    return parts, {"so_bac": n, "cao_bac_m": round(rise, 4), "rong_bac_m": round(tread, 4), "rong_ve_m": round(fw, 3),
                   "sau_chieu_nghi_m": round(land1 - land0, 3)}


def entrance_steps(x0: float, y0: float, x1: float, y1: float, down: str, z_bottom: float,
                   riser_max: float = 0.16) -> Parts:
    """Bậc tam cấp từ cao độ z_bottom (âm) lên 0, đi xuống về phía `down`."""
    n = max(1, math.ceil(-z_bottom / riser_max))
    rise = -z_bottom / n
    parts: Parts = []
    for k in range(n):
        top = z_bottom + (k + 1) * rise
        frac = (n - k) / n  # phần chiều sâu (tính từ phía nhà) mà bậc thứ k phủ
        if down == "truoc":
            r = (x0, y1 - (y1 - y0) * frac, x1, y1)
        elif down == "sau":
            r = (x0, y0, x1, y0 + (y1 - y0) * frac)
        elif down == "trai":
            r = (x1 - (x1 - x0) * frac, y0, x1, y1)
        else:
            r = (x0, y0, x0 + (x1 - x0) * frac, y1)
        parts.append((box(r[0], r[1], z_bottom, r[2], r[3], top), "bac"))
    return parts
