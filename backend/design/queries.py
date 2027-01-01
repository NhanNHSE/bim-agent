"""Câu hỏi hình học 2D trên bản thiết kế, dùng chung cho kiểm dữ liệu, bộ luật và phần dựng: ô thông tầng, ray
cầu trục, dốc xe, mặt tường của khối, hình chiếu và diện tích sàn.
"""

from __future__ import annotations

from backend.building.geometry.plan import Grid, Rect, union_cells
from backend.design.schema import HCN, BanThietKe, CauTruc, Cua, DocXe, Khoi, Phong


def rect(h: HCN) -> tuple[float, float, float, float]:
    return (h.x, h.y, h.x2, h.y2)


def hall_voids(bt: BanThietKe, storey: str) -> tuple[list[Rect], list[Rect]]:
    """Ở tầng `storey`: các khối thông tầng mà tầng này là tầng trên (lòng khối, không sàn) và các khối thường có mặt
    ở tầng này (sàn lửng chồng trong lòng khối thông tầng)."""
    order = [t.id for t in bt.tang]
    if storey not in order:
        return [], []
    i = order.index(storey)
    halls, decks = [], []
    for k in bt.khoi:
        if k.tu_tang not in order or k.den_tang not in order:
            continue
        lo, hi = order.index(k.tu_tang), order.index(k.den_tang)
        if not lo <= i <= hi:
            continue
        if k.thong_tang and i > lo:
            halls.append(rect(k.hcn))
        elif not k.thong_tang:
            decks.append(rect(k.hcn))
    return halls, decks


def hall_of(bt: BanThietKe, storey: str, a: tuple[float, float], b: tuple[float, float]) -> Khoi | None:
    """Khối thông tầng có mặt ở tầng `storey` mà đoạn ab nằm trên cạnh của nó (tường bao của khối dựng liền suốt
    chiều cao khối)."""
    order = [t.id for t in bt.tang]
    i = order.index(storey)
    for k in bt.khoi:
        if not k.thong_tang or k.tu_tang not in order or k.den_tang not in order:
            continue
        if not order.index(k.tu_tang) <= i <= order.index(k.den_tang):
            continue
        if any(overlap((a, b), face_segment(k, canh)) > 1e-6 for canh in ("truoc", "sau", "trai", "phai")):
            return k
    return None


def opening_room(bt: BanThietKe, p: Phong, c: Cua) -> float:
    """Chiều cao tường chứa cửa c, tính từ sàn tầng của phòng: tường bao khối thông tầng cao tới đỉnh khối."""
    k = hall_of(bt, p.tang, *opening_segment(p, c))
    if k is not None:
        return round(bt.top(k.den_tang) - bt.elevation(p.tang), 6)
    return round(bt.top(p.tang, p.hcn.centre) - bt.elevation(p.tang, p.hcn.centre), 6)


def crane_rails(bt: BanThietKe, ct: CauTruc) -> tuple[str, float, float, float, float] | None:
    """Hai đường ray của cầu trục: (trục dài 'x' hoặc 'y', toạ độ ray 1, toạ độ ray 2 trên trục ngắn, đầu, cuối dọc
    trục dài) theo đường lưới cột. None nếu khối không có hoặc nhịp không có."""
    k = next((k for k in bt.khoi if k.id == ct.khoi), None)
    if k is None:
        return None
    lines = crane_span_lines(k)
    if ct.nhip > len(lines) - 1:
        return None
    x0, y0, x1, y1 = rect(k.hcn)
    axis = "y" if (y1 - y0) >= (x1 - x0) - 1e-6 else "x"
    lo, hi = (y0, y1) if axis == "y" else (x0, x1)
    return axis, lines[ct.nhip - 1], lines[ct.nhip], lo, hi


def crane_span_lines(k: Khoi) -> list[float]:
    """Các đường lưới cột theo cạnh ngắn của khối (kể cả hai mép)."""
    x0, y0, x1, y1 = rect(k.hcn)
    along_x = (x1 - x0) <= (y1 - y0) + 1e-6  # cạnh ngắn theo x khi khối dài theo y
    lo, hi = (x0, x1) if along_x else (y0, y1)
    spans = k.nhip_x_m if along_x else k.nhip_y_m
    if spans:
        out = [lo]
        for s in spans[:-1]:
            out.append(round(out[-1] + s, 6))
        return out + [hi]
    if k.luoi_cot_m:
        import math

        n = max(1, math.ceil((hi - lo) / k.luoi_cot_m - 1e-6))
        return [round(lo + (hi - lo) * j / n, 6) for j in range(n + 1)]
    return [lo, hi]


def covers(outer: list[Rect], inner: list[Rect]) -> bool:
    """Hợp các hình `outer` phủ kín hợp các hình `inner`."""
    if not outer:
        return False
    g = Grid([*outer, *inner])
    return set(union_cells(g, inner)) <= set(union_cells(g, outer))


def face_segment(k: Khoi, canh: str) -> tuple[tuple[float, float], tuple[float, float]]:
    """Đoạn thẳng của mặt `canh` của khối k trên mặt bằng (đi theo chiều x hoặc y tăng)."""
    x0, y0, x1, y1 = rect(k.hcn)
    return {"truoc": ((x0, y0), (x1, y0)), "sau": ((x0, y1), (x1, y1)),
            "trai": ((x0, y0), (x0, y1)), "phai": ((x1, y0), (x1, y1))}[canh]


def overlap(a: tuple, b: tuple) -> float:
    """Độ dài phần chung của hai đoạn thẳng cùng nằm trên một đường ngang hoặc dọc (0 nếu không cùng đường)."""
    (a0, a1), (b0, b1) = a, b
    e = 1e-6
    if abs(a0[1] - a1[1]) < e and abs(b0[1] - b1[1]) < e and abs(a0[1] - b0[1]) < e:
        return min(max(a0[0], a1[0]), max(b0[0], b1[0])) - max(min(a0[0], a1[0]), min(b0[0], b1[0]))
    if abs(a0[0] - a1[0]) < e and abs(b0[0] - b1[0]) < e and abs(a0[0] - b0[0]) < e:
        return min(max(a0[1], a1[1]), max(b0[1], b1[1])) - max(min(a0[1], a1[1]), min(b0[1], b1[1]))
    return 0.0


def opening_segment(p, c) -> tuple[tuple[float, float], tuple[float, float]]:
    """Đoạn thẳng cửa c chiếm trên cạnh của phòng p (mặt bằng)."""
    h = p.hcn
    edge_len = h.rong if c.canh in ("truoc", "sau") else h.sau
    centre = c.cach_m if c.cach_m is not None else edge_len / 2
    (line_axis, line), start = edge_line(h, c.canh)
    lo, hi = start + centre - c.rong_m / 2, start + centre + c.rong_m / 2
    return ((lo, line), (hi, line)) if line_axis == "y" else ((line, lo), (line, hi))


RAMP_MAX_SLOPE = 0.15  # dốc thẳng xuống hầm để xe


def ramp_geometry(bt: BanThietKe, d: DocXe) -> tuple[float, float, float]:
    """(chiều dài theo chiều dốc trên mặt bằng, độ chênh cao, độ dốc) của dốc xe."""
    run = d.hcn.sau if d.huong_xuong in ("truoc", "sau") else d.hcn.rong
    drop = bt.khu_dat.cot_san_m - bt.elevation(d.tang) if d.tang in [t.id for t in bt.tang] else 0.0
    return run, drop, drop / run


def ramp_low_edge(d: DocXe) -> tuple[tuple[float, float], tuple[float, float]]:
    """Cạnh đầu thấp của dốc (chạm tường hầm)."""
    x0, y0, x1, y1 = rect(d.hcn)
    return {"truoc": ((x0, y0), (x1, y0)), "sau": ((x0, y1), (x1, y1)),
            "trai": ((x0, y0), (x0, y1)), "phai": ((x1, y0), (x1, y1))}[d.huong_xuong]


def on_rect_edge(a, b, r) -> bool:
    """Đoạn ab nằm trọn trên một cạnh của hình chữ nhật r."""
    x0, y0, x1, y1 = r
    e = 1e-6
    if abs(a[1] - b[1]) < e:
        return (abs(a[1] - y0) < e or abs(a[1] - y1) < e) and x0 - e <= min(a[0], b[0]) and max(a[0], b[0]) <= x1 + e
    return (abs(a[0] - x0) < e or abs(a[0] - x1) < e) and y0 - e <= min(a[1], b[1]) and max(a[1], b[1]) <= y1 + e


def footprint_rects(bt: BanThietKe, storey: str) -> list[tuple[float, float, float, float]]:
    order = [t.id for t in bt.tang]
    i = order.index(storey)
    out = []
    for k in bt.khoi:
        if k.tu_tang in order and k.den_tang in order and order.index(k.tu_tang) <= i <= order.index(k.den_tang):
            out.append(rect(k.hcn))
    return out


def floor_area(bt: BanThietKe, storey: str) -> float:
    """Diện tích sàn của tầng: hợp các khối có mặt ở tầng đó, đo tới mặt ngoài tường (không tính ban công); lòng
    khối thông tầng ở các tầng trên (không có sàn) không tính, trừ chỗ có sàn lửng."""
    rects = footprint_rects(bt, storey)
    if not rects:
        return 0.0
    halls, decks = hall_voids(bt, storey)
    g = Grid([*rects, *halls, *decks])
    void = set(union_cells(g, halls)) - set(union_cells(g, decks)) if halls else set()
    return round(sum(g.cell_area(c) for c in union_cells(g, rects) if c not in void), 6)


def edge_line(h: HCN, canh: str) -> tuple[tuple[str, float], float]:
    """(đường thẳng chứa cạnh, toạ độ đầu cạnh)."""
    if canh == "truoc":
        return ("y", round(h.y, 6)), h.x
    if canh == "sau":
        return ("y", round(h.y2, 6)), h.x
    if canh == "trai":
        return ("x", round(h.x, 6)), h.y
    return ("x", round(h.x2, 6)), h.y
