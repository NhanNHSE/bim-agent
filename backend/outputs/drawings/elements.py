"""Phần tử bản vẽ dùng chung cho mặt bằng, mặt đứng, mặt cắt và cho pdf.py, dxf.py.

Mọi phần tử đặt theo mét trên mặt phẳng nhìn (u sang phải, v lên trên); cỡ chữ và nét tính bằng mm trên giấy.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from backend.outputs.drawings.extract import V2, View

# nét cắt được tô: bê tông tô đậm, tường gạch tô xám
CONCRETE = ("IfcColumn", "IfcBeam", "IfcSlab", "IfcFooting", "IfcStair", "IfcRoof")
MASONRY = ("IfcWall",)
PLAN_FILL = ("IfcWall", "IfcColumn")  # mặt bằng chỉ tô tường và cột; cầu thang, mái bị cắt vẽ nét


def text_width(text: str, size: float, bold: bool = False) -> float:
    """Bề rộng ước tính (mm giấy) của một dòng chữ DejaVu Sans có chữ hoa cao `size`."""
    w = 0.0
    for ch in text:
        if ch == " ":
            w += 0.45
        elif ch.isupper():
            w += 1.07 if bold else 0.98
        elif ch.isdigit():
            w += 0.95 if bold else 0.87
        else:
            w += 0.86 if bold else 0.78
    return w * size


def wrap_text(text: str, size: float, bold: bool, avail: float) -> list[str]:
    """Ngắt dòng theo bề rộng (mm giấy)."""
    lines: list[str] = []
    for word in text.split():
        if lines and text_width(lines[-1] + " " + word, size, bold) <= avail:
            lines[-1] += " " + word
        else:
            lines.append(word)
    return lines


@dataclass
class Poly:
    pts: list[V2]
    closed: bool
    style: str  # cut_conc | cut_wall | cut | proj | ground | site | marker | arrow | door_leaf | door_arc |
    # axis | hidden | table | slope | rail | anno
    ifc_class: str = ""


@dataclass
class Text:
    pos: V2
    text: str
    size: float  # mm trên giấy (chiều cao chữ hoa)
    ha: str = "center"
    va: str = "center"
    bold: bool = False
    mask: bool = False  # nền trắng che nét bên dưới (tên phòng nằm trên cầu thang)


@dataclass
class RoomLabel:
    """Tên và diện tích phòng; xuống dòng hoặc thu nhỏ chữ cho vừa ô khi đã biết tỉ lệ."""

    pos: V2
    name: str
    area: str
    max_w: float  # m
    max_h: float  # m
    mask: bool = False  # nền trắng che nét bên dưới (tên phòng nằm trên cầu thang)


@dataclass
class Dim:
    a: float  # hai đầu đo, theo trục u (dim ngang) hoặc v (dim đứng)
    b: float
    at: float  # vị trí đường kích thước (v với dim ngang, u với dim đứng)
    horizontal: bool
    # chỗ đặt số khi đoạn quá ngắn: 0 giữa đoạn; ±1 ra ngoài đầu b / đầu a; 2 giữa đoạn nhưng bên kia đường kích thước
    dat: int = 0
    text: str = ""  # chữ ghi thay cho độ dài, vd "11 x 280 = 3080"
    mask: bool = False  # nền trắng che nét bên dưới (kích thước nằm trong lòng hình)

    @property
    def label(self) -> str:
        return self.text or f"{round(abs(self.b - self.a) * 1000):d}"


@dataclass
class Bubble:
    """Vòng tròn tên trục."""

    pos: V2
    text: str
    r: float  # mm trên giấy


@dataclass
class Level:
    u: float  # chỗ đặt ký hiệu cốt
    v: float  # cao độ (m)
    u_from: float  # nét dẫn từ đây tới ký hiệu
    below: bool = False  # vẽ ký hiệu và số dưới vạch (cốt ngay trên quá sát)
    z: float | None = None  # cao độ ghi ra khi khác v (hình đã cắt lược bớt các tầng giống nhau)

    @property
    def label(self) -> str:
        return fmt_level(self.v if self.z is None else self.z)


@dataclass
class Panel:
    key: str
    title: str  # tên in dưới hình, chữ hoa
    view: View | None
    name: str = ""  # tên thường, làm tên tờ khi hình đứng một mình
    polys: list[Poly] = field(default_factory=list)
    texts: list[Text] = field(default_factory=list)
    dims: list[Dim] = field(default_factory=list)
    levels: list[Level] = field(default_factory=list)
    labels: list[RoomLabel] = field(default_factory=list)

    bubbles: list[Bubble] = field(default_factory=list)
    # ghi chú đo bằng mm giấy (kích thước, trục, cốt, tên cửa) thêm khi đã biết tỉ lệ: nhận (hình, mét trên 1 mm giấy)
    annotate: Callable[[Panel, float], None] | None = None
    scales: tuple[int, ...] | None = None  # chỉ dùng các tỉ lệ này (None: tỉ lệ chuẩn của sheet.py)
    shrinks: bool = False  # được lấy tỉ lệ nhỏ hơn để nằm chung tờ với hình trước (tờ thang)
    co_ti_le: bool = True  # False: bảng chữ, không ghi tỉ lệ dưới hình
    denom: int = 100  # tỉ lệ 1:denom, đặt khi dàn trang
    _base: tuple[list, ...] | None = field(default=None, repr=False)

    def set_scale(self, denom: int) -> None:
        """Vẽ lại các ghi chú theo tỉ lệ 1:denom (bỏ ghi chú của tỉ lệ thử trước)."""
        names = ("polys", "texts", "dims", "levels", "bubbles")
        if self._base is None:
            self._base = tuple(list(getattr(self, n)) for n in names)
        for n, base in zip(names, self._base, strict=True):
            setattr(self, n, list(base))
        if self.annotate is not None:
            self.annotate(self, denom / 1000)

    def bounds(self, denom: int) -> tuple[float, float, float, float]:
        """Khung bao gồm cả chữ (ước bề rộng chữ) ở tỉ lệ 1:denom, sau khi đặt ghi chú theo tỉ lệ đó."""
        self.set_scale(denom)
        k = denom / 1000  # mét trên 1 mm giấy
        us, vs = [], []
        for p in self.polys:
            us += [q[0] for q in p.pts]
            vs += [q[1] for q in p.pts]
        for t in self.texts:
            w = text_width(t.text, t.size, t.bold) * k
            h = t.size * 1.4 * k
            x0 = t.pos[0] - (w / 2 if t.ha == "center" else (w if t.ha == "right" else 0))
            us += [x0, x0 + w]
            vs += [t.pos[1] - h / 2, t.pos[1] + h / 2]
        for d in self.dims:
            if d.horizontal:
                us += [d.a, d.b]
                vs += [d.at - 3 * k, d.at + 4 * k]
            else:
                vs += [d.a, d.b]
                us += [d.at - 4 * k, d.at + 3 * k]
        for lv in self.levels:
            us += [lv.u_from, lv.u + 16 * k]
            vs += [lv.v - 5 * k, lv.v] if lv.below else [lv.v, lv.v + 5 * k]
        for b in self.bubbles:
            us += [b.pos[0] - b.r * k, b.pos[0] + b.r * k]
            vs += [b.pos[1] - b.r * k, b.pos[1] + b.r * k]
        return min(us), min(vs), max(us), max(vs)


# ───────────────────────── tiện ích hình học ─────────────────────────


def clip_above(pts: list[V2], closed: bool, v0: float) -> list[list[V2]]:
    """Các đoạn của đường gấp khúc nằm trên v ≥ v0 (bỏ phần dưới mặt đất ở mặt đứng)."""
    seq = pts + [pts[0]] if closed else pts
    out: list[list[V2]] = []
    cur: list[V2] = []
    for a, b in zip(seq, seq[1:], strict=False):
        ia, ib = a[1] >= v0 - 1e-6, b[1] >= v0 - 1e-6
        if ia and not cur:
            cur = [a]
        if ia and ib:
            cur.append(b)
        elif ia and not ib:
            t = (v0 - a[1]) / (b[1] - a[1])
            cur.append((a[0] + (b[0] - a[0]) * t, v0))
            out.append(cur)
            cur = []
        elif not ia and ib:
            t = (v0 - a[1]) / (b[1] - a[1])
            cur = [(a[0] + (b[0] - a[0]) * t, v0), b]
    if len(cur) > 1:
        out.append(cur)
    return [c for c in out if len(c) > 1]


def clip_box(polys: list[Poly], box: tuple[float, float, float, float]) -> list[Poly]:
    """Phần nằm trong khung (x0, y0, x1, y1): hình kín cắt thành hình kín, nét hở cắt thành nét hở."""
    from shapely.geometry import LineString, Polygon
    from shapely.geometry import box as rectangle

    x0, y0, x1, y1 = box
    keep = rectangle(*box)
    out = []
    for p in polys:
        xs, ys = [q[0] for q in p.pts], [q[1] for q in p.pts]
        if max(xs) < x0 or min(xs) > x1 or max(ys) < y0 or min(ys) > y1:
            continue
        if min(xs) >= x0 and max(xs) <= x1 and min(ys) >= y0 and max(ys) <= y1:
            out.append(p)
            continue
        filled = p.closed and len(p.pts) > 2 and p.style.startswith("cut")
        ring = p.pts + [p.pts[0]] if p.closed and not filled else p.pts
        geom = (Polygon(p.pts).buffer(0) if filled else LineString(ring)).intersection(keep)
        for g in getattr(geom, "geoms", [geom]):
            if g.is_empty:
                continue
            if g.geom_type == "Polygon":
                out.append(Poly(list(g.exterior.coords)[:-1], True, p.style, p.ifc_class))
            elif g.geom_type == "LineString":
                out.append(Poly(list(g.coords), False, p.style, p.ifc_class))
    return out


def join_segments(lines: list[list[V2]]) -> list[list[V2]]:
    """Nối các đoạn có chung đầu mút thành đường gấp khúc dài (lõi vẽ xuất từng cạnh một)."""

    def key(q: V2) -> tuple[int, int]:
        return (round(q[0] * 10000), round(q[1] * 10000))

    ends: dict[tuple[int, int], list[int]] = {}
    for i, ln in enumerate(lines):
        ends.setdefault(key(ln[0]), []).append(i)
        ends.setdefault(key(ln[-1]), []).append(i)
    used = [False] * len(lines)

    def take(q: V2) -> list[V2] | None:
        for j in ends.get(key(q), []):
            if not used[j]:
                used[j] = True
                ln = lines[j]
                return ln if key(ln[0]) == key(q) else ln[::-1]
        return None

    out = []
    for i, ln in enumerate(lines):
        if used[i]:
            continue
        used[i] = True
        cur = list(ln)
        while (nxt := take(cur[-1])) is not None:
            cur += nxt[1:]
        while (prv := take(cur[0])) is not None:
            cur = prv[::-1][:-1] + cur
        out.append(cur)
    return out


def clip_cut_below(polys: list[Poly], v0: float) -> list[Poly]:
    """Bỏ phần nét cắt nằm dưới mặt đất (chân cột cụt khi bản vẽ không có móng)."""
    from shapely.geometry import LineString, Polygon, box

    keep = box(-1e6, v0, 1e6, 1e6)
    out = []
    for p in polys:
        if not p.style.startswith("cut") or min(q[1] for q in p.pts) >= v0 - 1e-6:
            out.append(p)
            continue
        geom = (Polygon(p.pts).buffer(0) if p.closed and len(p.pts) > 2 else LineString(p.pts)).intersection(keep)
        for g in getattr(geom, "geoms", [geom]):
            if g.is_empty:
                continue
            if g.geom_type == "Polygon":
                out.append(Poly(list(g.exterior.coords)[:-1], True, p.style, p.ifc_class))
            elif g.geom_type == "LineString":
                out.append(Poly(list(g.coords), False, p.style, p.ifc_class))
    return out


def merged_fills(panel: Panel) -> list[tuple[str, list[list[V2]]]]:
    """Vùng tô của nét cắt: gộp các vòng kín cùng kiểu (tường liền nhau thành một khối, không lộ mạch nối).

    Trả (kiểu, [vòng ngoài, các lỗ...]) cho từng mảnh; bê tông gộp sau tường để nằm đè lên.
    """
    from shapely.geometry import Polygon
    from shapely.geometry.polygon import orient
    from shapely.ops import unary_union

    out: list[tuple[str, list[list[V2]]]] = []
    for style in ("cut_wall", "cut_conc"):
        polys = [Polygon(p.pts).buffer(0) for p in panel.polys if p.style == style and p.closed and len(p.pts) > 2]
        polys = [g for g in polys if not g.is_empty and g.area > 1e-6]
        if not polys:
            continue
        merged = unary_union(polys)
        for g in getattr(merged, "geoms", [merged]):
            if g.geom_type != "Polygon" or g.area < 1e-6:
                continue
            g = orient(g)
            out.append((style, [list(g.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in g.interiors]))
    return out


DIM_TEXT = 1.8  # chữ số kích thước (mm giấy)


def chain(marks: list[float], at: float, at_total: float | None, horizontal: bool, k: float | None = None) -> list[Dim]:
    """Chuỗi kích thước qua các mốc và kích thước tổng (bỏ tổng khi chuỗi chỉ có một đoạn, hay at_total là None).

    Có `k` (mét trên 1 mm giấy) thì đoạn quá ngắn so với chữ số: ở hai đầu chuỗi đưa số ra ngoài chuỗi, ở giữa đặt số
    sang bên kia đường kích thước, để các số không đè nhau.
    """
    out = [Dim(a, b, at, horizontal) for a, b in zip(marks, marks[1:], strict=False)]
    if k:
        for i, d in enumerate(out):
            if text_width(f"{round((d.b - d.a) * 1000):d}", DIM_TEXT) + 1.0 > (d.b - d.a) / k:
                d.dat = -1 if i == 0 else 1 if i == len(out) - 1 else 2
    if len(out) > 1 and at_total is not None:
        out.append(Dim(marks[0], marks[-1], at_total, horizontal))
    return out


def fmt_level(z: float) -> str:
    if abs(z) < 5e-4:
        return "±0.000"
    return f"{z:+.3f}"


def base_polys(view: View, ground: float | None, plan: bool = False) -> list[Poly]:
    out: list[Poly] = []
    proj: list[list[V2]] = []
    for s in view.strokes:
        if s.cut:
            if plan and s.ifc_class == "IfcDoor":
                continue  # mặt bằng vẽ cánh mở và cung (door_swings) thay cho cánh đóng
            filled = s.ifc_class in (PLAN_FILL if plan else CONCRETE + MASONRY)
            style = ("cut_wall" if s.ifc_class in MASONRY else "cut_conc") if filled else "cut"
            out.append(Poly(s.pts, s.closed, style, s.ifc_class))
        elif ground is not None:
            proj += clip_above(s.pts, s.closed, ground)
        elif s.closed:
            out.append(Poly(s.pts, True, "proj"))
        else:
            proj.append(s.pts)
    return out + [Poly(ln, False, "proj") for ln in join_segments(proj)]
