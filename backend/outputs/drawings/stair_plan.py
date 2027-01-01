"""Mặt bằng thang ở tỉ lệ lớn: bậc đánh số, hướng lên xuống, chiếu nghỉ, chiếu tới, lan can.

Tường và cửa quanh buồng thang lấy từ hình mặt bằng tầng; bậc và lan can vẽ thẳng từ cách chia bậc của mô hình
(`StairLayout`). Mặt bằng cắt ở 1,2 m trên sàn: vế 1 của thang đi lên chỉ thấy tới đường cắt lửng, sau đó là thang của
tầng dưới. Tầng thấp nhất không có gì bên dưới nên phần trên mặt cắt vẽ nét đứt.
"""

from __future__ import annotations

from backend.building.assembly.assembler import Assembly
from backend.building.assembly.stairs import Stair, edge_rail_paths
from backend.building.library.u_stair import GAP, INSET, StairLayout, start_post, top_post
from backend.number_format import trimmed
from backend.outputs.drawings.elements import (
    DIM_TEXT,
    Dim,
    Panel,
    Poly,
    Text,
    base_polys,
    clip_box,
    text_width,
)
from backend.outputs.drawings.extract import V2, View
from backend.outputs.drawings.plan_view import CUT_HEIGHT, door_swings, high_windows

FRONT, SIDE = 0.55, 0.3  # vẽ thêm ngoài mép ô thang: phía chân thang, ba phía còn lại (m)
SCALES = (50, 100)
NUMBER = 1.25  # cỡ chữ số thứ tự bậc


def step_mm(v: float) -> str:
    """Kích thước một bậc, mm, giữ một số lẻ khi có: 162,5."""
    return trimmed(v * 1000, 1)


def run_text(n: int, step: float) -> str:
    """Kích thước nhiều bậc liền nhau: "11 x 280 = 3080"."""
    return f"{n} x {step_mm(step)} = {round(n * step * 1000)}"


def dim_chain(marks: list[float], texts: list[str], at: float, horizontal: bool, k: float) -> list[Dim]:
    """Chuỗi kích thước có chữ riêng ("" là ghi độ dài mm); đoạn ngắn hơn chữ thì đưa chữ ra ngoài chuỗi."""
    out = [Dim(a, b, at, horizontal, text=t) for a, b, t in zip(marks[:-1], marks[1:], texts, strict=True)]
    for i, d in enumerate(out):
        if text_width(d.label, DIM_TEXT) + 1.0 > abs(d.b - d.a) / k:
            d.dat = -1 if i == 0 else 1 if i == len(out) - 1 else 2
    return out


class _Pen:
    """Ghi nét vào `p` theo toạ độ (s, t) của một ô thang; k: mét trên 1 mm giấy."""

    def __init__(self, p: Panel, lay: StairLayout, k: float):
        self.p, self.lay, self.k = p, lay, k

    def line(self, pts: list[V2], style: str = "proj", closed: bool = False, cls: str = "IfcStair") -> None:
        self.p.polys.append(Poly([self.lay.xy(*q) for q in pts], closed, style, cls))

    def rail(self, path: list[V2]) -> None:
        """Tay vịn nhìn từ trên xuống: hai nét song song dọc từng đoạn của đường tim."""
        for (s0, t0), (s1, t1) in zip(path, path[1:], strict=False):
            a, b, c, d = min(s0, s1) - INSET, max(s0, s1) + INSET, min(t0, t1) - INSET, max(t0, t1) + INSET
            self.line([(a, c), (b, c), (b, d), (a, d)], "rail", True, "IfcRailing")

    def text(self, s: float, t: float, text: str, size: float, bold: bool = False, mask: bool = False) -> None:
        self.p.texts.append(Text(self.lay.xy(s, t), text, size, bold=bold, mask=mask))

    def number(self, s: float, flight: int, n: int) -> None:
        """Số thứ tự bậc, đặt sát lan can giữa hai vế (mép kia có thể vướng cột, tường)."""
        away = INSET + 1.8 * self.k
        t = self.lay.lanes[0] - away if flight == 1 else self.lay.lanes[1] + away
        self.text(s, t, str(n), NUMBER)

    def arrow(self, pts: list[V2], text: str) -> None:
        """Đường hướng đi: chữ và chấm ở đầu, mũi tên ở cuối."""
        k = self.k
        (s0, t0), (s1, t1) = pts[-2:]
        ds, dt = ((1.0 if s1 > s0 else -1.0), 0.0) if abs(s1 - s0) > 1e-9 else (0.0, 1.0 if t1 > t0 else -1.0)
        tail = (s1 - ds * 3.0 * k, t1 - dt * 3.0 * k)
        self.line([*pts[:-1], tail], "slope")
        self.line([(s1, t1), (tail[0] + dt * 0.8 * k, tail[1] + ds * 0.8 * k),
                   (tail[0] - dt * 0.8 * k, tail[1] - ds * 0.8 * k)], "arrow", True)
        (s, t), r = pts[0], 0.6 * k
        self.line([(s - r, t), (s, t - r), (s + r, t), (s, t + r)], "arrow", True)
        away = text_width(text, 1.8, True) / 2 + 1.4 if self.lay.along_x else 2.4
        self.text(s - away * k, t, text, 1.8, bold=True, mask=True)


def stair_plan(view: View, asm: Assembly, down: Stair | None, up: Stair | None, title: str, so: int,
               landing: str) -> Panel:
    """Mặt bằng ô thang ở một tầng. down: cầu thang từ tầng dưới lên tới đây; up: cầu thang đi tiếp lên; so: số của
    chồng thang, in ở ký hiệu mặt cắt; landing: cao độ chiếu nghỉ thấy trên hình."""
    here = up.room if up else down.above
    lay = (up or down).lay
    storey = here.tang
    p = Panel(f"ct_mb_{here.id}", title, view, name="mặt bằng", scales=SCALES)
    crop = lay.rect(-FRONT, lay.length + SIDE, -SIDE, lay.span + SIDE)
    rails = {e.id for e in asm.model.by_class("IfcRailing") if e.props.get("o_thang")}
    own = View(view.key, view.kind, view.name, view.origin, view.u_axis, view.v_axis,
               [s for s in view.strokes if s.ifc_class != "IfcStair" and s.tag not in rails
                and (s.cut or s.ifc_class not in ("IfcSlab", "IfcBeam", "IfcCovering"))])
    p.polys = clip_box(base_polys(own, None, plan=True) + door_swings(asm, storey) + high_windows(asm, storey), crop)

    def annotate(p: Panel, k: float) -> None:
        cut = _cut_s(up.lay) if up else None
        if down:
            _stair_below(_Pen(p, down.lay, k), cut)
            _rail_below(_Pen(p, down.lay, k), asm, down, cut)
        if up:
            _stair_up(_Pen(p, up.lay, k), cut, hidden=down is None)
        _dims(p, down, up, crop, k)
        _section_marks(p, lay, crop, k, str(so))
        seen = (down or up).lay
        _Pen(p, seen, k).text(seen.land + 0.74 * (seen.length - seen.land), seen.span / 2, landing, 1.8, bold=True,
                              mask=True)

    p.annotate = annotate
    return p


def _cut_s(lay: StairLayout) -> float:
    """s ở vế 1 mà mặt cắt 1,2 m đi qua (chừa ít nhất hai bậc phía sau để thấy thang tầng dưới)."""
    return min(lay.foot + CUT_HEIGHT / lay.rise * lay.tread, lay.land - 2 * lay.tread)


def _turn(lay: StairLayout) -> float:
    """s của đường hướng đi khi vòng qua chiếu nghỉ."""
    return lay.land + 0.4 * (lay.length - lay.land)


def _stair_up(pen: _Pen, cut: float, hidden: bool) -> None:
    lay, k = pen.lay, pen.k
    fw, w, t2 = lay.flight_w, lay.tread, lay.flight_w + GAP
    for i in range(lay.n1):
        s = lay.foot + i * w
        if s < cut or hidden:
            pen.line([(s, 0.0), (s, fw)], "proj" if s < cut else "hidden")
        if s + w <= cut or (hidden and s > cut):  # bậc có đường cắt lửng chạy qua thì không ghi số
            pen.number(s + w / 2, 1, i + 1)
        if hidden:
            pen.line([(lay.land - i * w, t2), (lay.land - i * w, lay.span)], "hidden")
            pen.number(lay.land - (i + 0.5) * w, 2, lay.n1 + i + 1)
    pen.line([(lay.foot, fw), (cut, fw)])
    if hidden:
        pen.line([(cut, fw), (lay.land, fw), (lay.land, t2), (lay.foot + w, t2)], "hidden")
    pen.rail([(start_post(lay.foot), lay.lanes[0]), (cut, lay.lanes[0])])
    # đường cắt lửng chéo qua vế 1, có nét gãy ở giữa
    a, m = 0.35 * w, fw / 2
    pen.line([(cut - a, -0.04), (cut - a * 0.15, m - 0.9 * k), (cut - a * 1.2, m + 0.2 * k),
              (cut + a * 1.2, m - 0.2 * k), (cut + a * 0.15, m + 0.9 * k), (cut + a, fw + 0.04)], "slope")
    t = fw * 0.42
    pen.arrow([(lay.foot - 3.0 * k, t), (cut - 1.6 * w, t)], "LÊN")


def _stair_below(pen: _Pen, cut: float | None) -> None:
    """Cầu thang của tầng dưới nhìn từ trên: cả vế 2, chiếu nghỉ, và vế 1 phần không bị vế đi lên che."""
    lay, k = pen.lay, pen.k
    fw, w, t2 = lay.flight_w, lay.tread, lay.flight_w + GAP
    start = lay.foot if cut is None else cut + 0.35 * w
    for i in range(lay.n1):
        s1, s2 = lay.foot + i * w, lay.land - i * w
        if s1 >= start - 1e-6:
            pen.line([(s1, 0.0), (s1, fw)])
            pen.number(s1 + w / 2, 1, i + 1)
        pen.line([(s2, t2), (s2, lay.span)])
        pen.number(s2 - w / 2, 2, lay.n1 + i + 1)
    pen.line([(start, fw), (lay.land, fw), (lay.land, t2), (lay.foot + w, t2)])
    turn, a, b = _turn(lay), fw * 0.42, lay.span - fw * 0.42
    end = lay.foot + 0.5 * w if cut is None else cut + 1.2 * w
    pen.arrow([(lay.foot - 3.0 * k, b), (turn, b), (turn, a), (end, a)], "XUỐNG")


def _rail_below(pen: _Pen, asm: Assembly, down: Stair, cut: float | None) -> None:
    """Lan can của thang tầng dưới và lan can mép lỗ sàn ở tầng này."""
    lay = pen.lay
    t0, t1 = lay.lanes
    turn = lay.land + INSET
    start = lay.foot if cut is None else cut + 0.35 * lay.tread
    pen.rail([(start, t0), (turn, t0), (turn, t1), (top_post(lay), t1)])
    main, others = edge_rail_paths(asm, down)
    for path in [main, *others]:
        pen.rail(path)


def _dims(p: Panel, down: Stair | None, up: Stair | None, crop, k: float) -> None:
    """Hai chuỗi dọc ô thang (bên vế 1 và bên vế 2) và một chuỗi ngang ô."""
    x0, y0, x1, y1 = crop
    one, two = (up or down).lay, (down or up).lay
    low, high = ((y0, y1) if one.along_x else (x0, x1))
    below, above = low - 5 * k, high + 6 * k

    def along(lay: StairLayout, marks: list[float], at: float) -> None:
        texts = ["", run_text(lay.n1 - 1, lay.tread), ""]
        pts = [lay.run(s) for s in marks]
        if marks[1] - marks[0] < 1e-6:
            pts, texts = pts[1:], texts[1:]
        if lay.flip:
            pts, texts = pts[::-1], texts[::-1]
        p.dims.extend(dim_chain(pts, texts, at, one.along_x, k))

    along(one, [0.0, one.foot, one.land - one.tread, one.length], above if one.swap else below)
    along(two, [0.0, two.foot + two.tread, two.land, two.length], below if one.swap else above)
    ngang = sorted(one.across(t) for t in (0.0, one.flight_w, one.flight_w + GAP, one.span))
    p.dims += dim_chain(ngang, ["", "", ""], (x0 if one.along_x else y0) - 5 * k, not one.along_x, k)


def _section_marks(p: Panel, lay: StairLayout, crop, k: float, text: str) -> None:
    """Ký hiệu mặt cắt dọc ở hai đầu ô thang, mũi tên chỉ hướng nhìn (về vế 1)."""
    pen = _Pen(p, lay, k)
    t = lay.span - lay.flight_w / 2
    # phía đầu có chuỗi kích thước ngang ô; thang nằm ngang thì chữ của chuỗi đó cũng ở phía ngoài, phải đứng xa hơn
    near = 13 if lay.along_x else 10
    for at in (crop[lay.axis] - near * k, crop[lay.axis + 2] + 5 * k):
        s = lay.s_of(at)
        out = -1.0 if s < 0 else 1.0
        pen.line([(s - out * 3 * k, t), (s, t), (s, t - 2.5 * k)], "marker")
        pen.line([(s, t - 5.5 * k), (s - 1.1 * k, t - 2.5 * k), (s + 1.1 * k, t - 2.5 * k)], "arrow", True)
        pen.text(s, t - 7.6 * k, text, 2.4, bold=True)
