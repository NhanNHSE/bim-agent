"""Cầu thang chữ U: hình học hai vế và chiếu nghỉ, lan can song thép.

Hình học tính trong hệ (s, t) của ô thang: s đi từ chân thang vào cuối ô, t đi ngang ô. Vế 1 (đi lên theo +s) nằm ở
t nhỏ, vế 2 (quay lại) ở t lớn, giữa hai vế có khe `GAP`. Mỗi vế `n1` cổ bậc; mặt bậc cuối của mỗi vế nằm ngang với
chiếu nghỉ hoặc sàn trên. Phần dài thừa của ô nằm ở chân thang, thành chiếu tới trước bậc đầu.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from backend.building.geometry.mesh import P2, Frame, Mesh, box, extrude
from backend.building.geometry.plan import Rect, area
from backend.building.library.railing_shapes import STEEL_BAR, STEEL_POST, STEEL_STEP, dedupe
from backend.building.library.shape_base import Parts

GAP = 0.1  # khe giữa hai vế, để thông suốt cho vòi chữa cháy (QCVN 06 mục 6.12)
WAIST = 0.12  # bề dày bản thang (đo vuông góc mặt dốc) và bản chiếu nghỉ
TREAD = 0.28
RAIL_H = 0.9  # tay vịn cao hơn mũi bậc, mặt chiếu nghỉ
RAIL_T, RAIL_W = 0.05, 0.06  # tay vịn thép hộp: cao, rộng
INSET = RAIL_W / 2  # tim lan can lùi vào mép vế thang, để khe giữa hai vế vẫn trống
MIN_FOOT = 0.1  # phần dài thừa ít hơn mức này thì để ở chiếu nghỉ


@dataclass(frozen=True)
class StairLayout:
    origin: P2  # góc ô thang có s = 0, t = 0
    along_x: bool  # s theo trục x (không thì theo trục y)
    length: float  # lọt lòng ô theo s
    span: float  # lọt lòng ô theo t
    height: float  # từ mặt sàn dưới tới mặt sàn trên
    n1: int  # số bậc mỗi vế
    tread: float
    foot: float  # chiếu tới: s của cổ bậc đầu tiên
    flip: bool = False  # chân thang ở cạnh phải (cạnh sau): s đi ngược chiều trục toạ độ
    swap: bool = False  # vế 1 ở phía toạ độ lớn: t đi ngược chiều trục toạ độ

    @property
    def rise(self) -> float:
        return self.height / (2 * self.n1)

    @property
    def flight_w(self) -> float:
        return (self.span - GAP) / 2

    @property
    def land(self) -> float:
        """s của cổ bậc đầu vế 2; từ đây tới cuối ô là chiếu nghỉ."""
        return self.foot + self.n1 * self.tread

    @property
    def lanes(self) -> tuple[float, float]:
        """t của tim lan can hai bên khe giữa: trên vế 1, trên vế 2."""
        return self.flight_w - INSET, self.flight_w + GAP + INSET

    def props(self) -> dict[str, float | int | str]:
        return {"so_bac": 2 * self.n1, "cao_bac_m": round(self.rise, 4), "rong_bac_m": round(self.tread, 4),
                "rong_ve_m": round(self.flight_w, 3), "sau_chieu_nghi_m": round(self.length - self.land, 3),
                "sau_chieu_toi_m": round(self.foot, 3)}

    # ───────── (s, t) → toạ độ mô hình ─────────

    @property
    def axis(self) -> int:
        """Trục toạ độ chạy dọc theo s: 0 là x, 1 là y."""
        return 0 if self.along_x else 1

    def run(self, s: float) -> float:
        """Toạ độ trên trục dọc của điểm có `s`."""
        return self.origin[self.axis] + (-s if self.flip else s)

    def s_of(self, v: float) -> float:
        """Ngược lại của `run`: toạ độ trên trục dọc → s."""
        d = v - self.origin[self.axis]
        return -d if self.flip else d

    def across(self, t: float) -> float:
        """Toạ độ trên trục ngang của điểm có `t`."""
        return self.origin[1 - self.axis] + (-t if self.swap else t)

    def t_of(self, v: float) -> float:
        d = v - self.origin[1 - self.axis]
        return -d if self.swap else d

    def xy(self, s: float, t: float) -> P2:
        u, v = round(self.run(s), 6), round(self.across(t), 6)
        return (u, v) if self.along_x else (v, u)

    def rect(self, s0: float, s1: float, t0: float, t1: float) -> Rect:
        (x0, y0), (x1, y1) = self.xy(s0, t0), self.xy(s1, t1)
        return min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)

    def box(self, s0: float, s1: float, t0: float, t1: float, z0: float, z1: float) -> Mesh:
        x0, y0, x1, y1 = self.rect(s0, s1, t0, t1)
        return box(x0, y0, z0, x1, y1, z1)

    def prism(self, outline: list[P2], t0: float, t1: float) -> Mesh:
        """Đùn hình vẽ trên mặt phẳng (s, z) theo bề ngang ô từ t0 tới t1."""
        pts = [(self.run(s), z) for s, z in dedupe(outline)]
        if area(pts) < 0:
            pts.reverse()
        v = self.across(t1 if self.swap else t0)  # mép phía toạ độ nhỏ
        if self.along_x:
            return extrude(pts, Frame((0.0, v, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)), -(t1 - t0), 0.0)
        return extrude(pts, Frame((v, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)), 0.0, t1 - t0)

    # ───────── mặt bậc và tay vịn ─────────

    def steps(self, flight: int) -> list[tuple[float, float, float]]:
        """Các mặt bậc (s đầu, s cuối, cao độ) của vế 1 hoặc 2, từ dưới lên."""
        r, w = self.rise, self.tread
        if flight == 1:
            return [(self.foot + k * w, self.foot + (k + 1) * w, (k + 1) * r) for k in range(self.n1)]
        half = self.height / 2
        return [(self.land - (k + 1) * w, self.land - k * w, half + (k + 1) * r) for k in range(self.n1)]

    def rail_z(self, flight: int, s: float, h: float = RAIL_H) -> float:
        """Cao độ mặt trên tay vịn: cao hơn đường mũi bậc đúng h, nằm ngang khi đã lên hết vế."""
        half = self.height / 2
        z0, run = (0.0, s - self.foot) if flight == 1 else (half, self.land - s)
        return z0 + min(half, self.rise * (1 + run / self.tread)) + h


def runs_along_x(r: Rect) -> bool:
    """Thang chạy theo cạnh dài của ô."""
    return (r[2] - r[0]) >= (r[3] - r[1]) - 1e-6


def layout(x0: float, y0: float, x1: float, y1: float, height: float, riser_max: float = 0.175,
           slope_deg: float | None = None, flip: bool = False, swap: bool = False) -> StairLayout:
    """Chia bậc cho cầu thang trong ô (x0, y0)–(x1, y1), đi lên từ cạnh có toạ độ nhỏ của chiều dài, vế 1 ở phía có toạ
    độ nhỏ của bề ngang. `flip`, `swap`: đổi đầu, đổi bên.

    Mặt bậc 0,28 m, hoặc theo độ dốc `slope_deg` (trường tiểu học); ô ngắn quá thì mặt bậc thu lại cho vừa. Chiếu nghỉ
    sâu bằng bề rộng vế (làm tròn lên cm), còn thừa thì để ở chân thang.
    """
    along_x = runs_along_x((x0, y0, x1, y1))
    length, span = ((x1 - x0), (y1 - y0)) if along_x else ((y1 - y0), (x1 - x0))
    fw = (span - GAP) / 2
    n1 = math.ceil(math.ceil(height / riser_max - 1e-9) / 2)
    rise = height / (2 * n1)
    target = TREAD if slope_deg is None else rise / math.tan(math.radians(slope_deg))
    tread = min(target, (length - fw - 0.05) / n1)
    landing = math.ceil(fw * 100 - 1e-6) / 100
    foot = math.floor((length - n1 * tread - landing) * 100 + 1e-6) / 100
    from_right, from_back = (flip, swap) if along_x else (swap, flip)
    origin = (x1 if from_right else x0, y1 if from_back else y0)
    return StairLayout(origin, along_x, length, span, height, n1, tread, foot if foot >= MIN_FOOT else 0.0, flip, swap)


def flights(lay: StairLayout) -> Parts:
    """Hai vế và chiếu nghỉ, cao độ tính từ mặt sàn dưới."""
    drop = WAIST * math.hypot(lay.tread, lay.rise) / lay.tread  # bề dày bản thang đo theo phương đứng
    fw, half, end = lay.flight_w, lay.height / 2, lay.n1 * lay.tread
    out: Parts = []
    for flight, start, sgn, z0, t0 in ((1, lay.foot, 1, 0.0, 0.0), (2, lay.land, -1, half, fw + GAP)):
        pts: list[P2] = [(start, z0)]
        for lo, hi, z in lay.steps(flight):
            a, b = (lo, hi) if sgn > 0 else (hi, lo)
            pts += [(a, z), (b, z)]
        pts += [(start + sgn * end, z0 + half - drop), (start, z0 - drop)]
        out.append((lay.prism(pts, t0, t0 + fw), "cau_thang"))
    out.append((lay.box(lay.land, lay.length, 0.0, lay.span, half - WAIST, half), "cau_thang"))
    return out


# ───────────────────────── lan can ─────────────────────────


def bar_step(lay: StairLayout) -> float:
    """Khoảng cách tâm giữa hai song đứng: chia đều mỗi mặt bậc."""
    return lay.tread / math.ceil(lay.tread / STEEL_STEP - 1e-9)


def _bars(lo: float, hi: float) -> list[float]:
    """Tâm các song đứng chia đều đoạn lo–hi."""
    n = max(1, math.ceil((hi - lo) / STEEL_STEP - 1e-9))
    return [lo + (hi - lo) * (j + 0.5) / n for j in range(n)]


def _post(lay: StairLayout, s: float, t: float, z0: float, z1: float) -> tuple[Mesh, str]:
    h = STEEL_POST / 2
    return lay.box(s - h, s + h, t - h, t + h, z0, z1), "lan_can_thep"


def flight_rail(lay: StairLayout, flight: int, t: float, s0: float, s1: float, *,
                posts: tuple[bool, bool] = (True, True), post_top: float = 0.0) -> tuple[Parts, float]:
    """Lan can dọc một vế (và phần chiếu nghỉ, sàn nằm trong đoạn s0–s1) ở đường t: tay vịn liền, trụ ở hai đầu, song
    đứng chôn vào từng mặt bậc. `post_top`: trụ cao ít nhất tới đây. Trả (các phần, chiều dài tay vịn)."""
    half = lay.height / 2
    below, above = (0.0, half) if flight == 1 else (half, lay.height)
    steps = lay.steps(flight)
    lo, hi = min(q[0] for q in steps), max(q[1] for q in steps)
    # mặt đứng: các mặt bậc, thêm sàn hoặc chiếu nghỉ ở hai phía ngoài vế
    floor = sorted([*steps, (-1e3, lo, below if flight == 1 else above), (hi, 1e3, above if flight == 1 else below)])
    parts: Parts = []
    for s, on in ((s0, posts[0]), (s1, posts[1])):
        if on:
            z0 = next(z for a, b, z in floor if a - 1e-9 <= s <= b + 1e-9)
            parts.append(_post(lay, s, t, z0, max(lay.rail_z(flight, s) - RAIL_T / 2, post_top)))
    # tay vịn gãy ở chỗ hết dốc
    bend = lay.foot + (lay.n1 - 1) * lay.tread if flight == 1 else lay.foot + lay.tread
    marks = [s0, *([bend] if s0 + 1e-6 < bend < s1 - 1e-6 else []), s1]
    top = [(s, lay.rail_z(flight, s)) for s in marks]
    parts.append((lay.prism([(s, z - RAIL_T) for s, z in top] + top[::-1], t - INSET, t + INSET), "lan_can_thep"))
    b, face = STEEL_BAR / 2, STEEL_POST / 2
    for a, c, z in floor:
        a, c = max(a, s0 + face), min(c, s1 - face)
        if c - a > STEEL_BAR:
            parts += [(lay.box(s - b, s + b, t - b, t + b, z, min(lay.rail_z(flight, s - b), lay.rail_z(flight, s + b))
                               - RAIL_T), "lan_can_thep") for s in _bars(a, c)]
    return parts, sum(math.dist(p, q) for p, q in zip(top, top[1:], strict=False))


def cross_rail(lay: StairLayout, s: float, t0: float, t1: float, z: float, posts: bool = False) -> tuple[Parts, float]:
    """Lan can nằm ngang bề ngang ô, từ t0 tới t1, chân ở cao độ z. `posts`: dựng trụ hai đầu (nối hai vế ở chiếu nghỉ
    thì trụ đã có)."""
    face, b, top = STEEL_POST / 2, STEEL_BAR / 2, z + RAIL_H
    out: Parts = [(lay.box(s - INSET, s + INSET, t0 - INSET, t1 + INSET, top - RAIL_T, top), "lan_can_thep")]
    out += [(lay.box(s - b, s + b, t - b, t + b, z, top - RAIL_T), "lan_can_thep") for t in _bars(t0 + face, t1 - face)]
    if posts:
        out += [_post(lay, s, t, z, top - RAIL_T) for t in (t0, t1)]
    return out, t1 - t0


def well_rail(lay: StairLayout, foot_top: float) -> tuple[Parts, float]:
    """Lan can hai bên khe giữa: lên vế 1, vòng qua chiếu nghỉ, lên vế 2. Đầu trên vế 2 để trống trụ: lan can mép sàn
    trên đặt trụ ở đó. `foot_top`: trụ chân thang cao ít nhất tới đây (đón lan can mép sàn)."""
    t0, t1 = lay.lanes
    turn = lay.land + INSET
    one, n1 = flight_rail(lay, 1, t0, start_post(lay.foot), turn, post_top=foot_top)
    two, n2 = flight_rail(lay, 2, t1, top_post(lay), turn, posts=(False, True))
    link, n3 = cross_rail(lay, turn, t0, t1, lay.height / 2)
    return one + two + link, n1 + n2 + n3


def start_post(foot: float) -> float:
    """s của trụ đầu ở chân thang: đứng trên sàn ngay trước cổ bậc đầu; không có chiếu tới thì đứng trên bậc đầu."""
    return foot - INSET if foot >= MIN_FOOT else foot + INSET


def top_post(lay: StairLayout) -> float:
    """s của trụ ở đầu trên vế 2, ngay sau cổ bậc cuối."""
    return lay.foot + lay.tread - INSET
