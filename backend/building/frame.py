"""Khung bê tông cốt thép sơ bộ, tự sinh từ các khối nhà (quyết định 17 trong docs/thiet-ke.md).

Quy tắc:
- **Cột** ở bốn góc mỗi khối. Cạnh dài của khối được chia đều để khoảng cột không quá `s_max`; khối lớn chia
  trước, khối nhỏ dùng lại đường chia của khối lớn nếu rơi vào cạnh của nó, để các hàng cột thẳng nhau.
- Cạnh ngắn của khối mà có phòng hở (hành lang hở, hiên) chạy dọc cũng được chia đều như vậy: cột ở đó lộ ra
  thành hàng cột hiên, không để nhịp trống dài.
- Tâm cột lùi vào khối "chủ" nửa bề dày tường bao, nên cột nằm trong tường. Khối chủ là khối cao nhất có điểm đó
  trên biên, để cột vẫn nằm trong tường ở các tầng trên, nơi chỉ còn khối cao.
- **Dầm** ở đỉnh mỗi tầng: theo cạnh các khối giữa hai cột liền nhau (cạnh chung của hai khối chỉ có một dầm),
  và dầm ngang nối hai cột đối diện ở mỗi đường chia. Dầm chỉ gồm phần dưới sàn, dài từ mép cột tới mép cột.
- Dầm ngang rơi vào lòng ô cầu thang thì dời ra mép ô (người đi thang không đụng đầu), gác lên hai dầm vuông góc.
- **Móng đơn** dưới mọi cột chạm đất, cột sát ranh đất thì móng lệch tâm vào trong; **giằng móng** theo các đường dầm
  của tầng thấp nhất. Cột đi xuống tầng hầm có móng nằm ngay dưới bản đáy hầm.
- Cột tròn khai báo trong bản thiết kế (`cot`) cũng là cột chịu lực: có móng riêng.
- Khối khai báo lưới cột (`luoi_cot_m` đều, hoặc `nhip_x_m`/`nhip_y_m` theo từng nhịp như gian chùa): cột ở mọi
  giao điểm, dầm theo mọi đường lưới.
- **Khung gỗ** (gói phong cách truyền thống, `wood_d`): mọi cột tròn đường kính `wood_d`, xà rộng `wood_beam_w`.

Chỉ là sơ bộ: kích thước theo quy tắc kinh nghiệm, không tính toán nội lực.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from backend.building.geometry.plan import Pt, Rect, r6, rects_overlap
from backend.design.houses import house_blocks
from backend.design.queries import rect
from backend.design.schema import BanThietKe, Khoi

EPS = 1e-6


@dataclass(frozen=True)
class FrameRules:
    s_max: float = 4.5  # khoảng cột tối đa dọc cạnh dài của khối
    min_bay: float = 1.5  # đường chia mượn của khối khác mà tạo nhịp ngắn hơn mức này thì bỏ
    depth_ratio: float = 12.0  # chiều cao dầm ≈ nhịp / 12
    min_depth: float = 0.30
    tie_depth: float = 0.35  # chiều cao giằng móng
    footing_depth: float = 1.5  # đáy móng nằm dưới cốt sân
    footing_t: float = 0.35  # bề dày đế móng
    basement_slab: float = 0.3  # bản đáy tầng hầm
    wood_beam_w: float = 0.22  # bề rộng xà gỗ


@dataclass(frozen=True)
class Column:
    id: str
    src: Pt  # điểm trên cạnh khối (trước khi lùi vào tường)
    x: float  # tâm cột
    y: float
    bx: float  # kích thước theo trục x
    by: float  # kích thước theo trục y
    storeys: tuple[str, ...]  # các tầng có cột này, từ dưới lên
    unsupported: tuple[str, ...] = ()  # các tầng mà bên dưới không có cột đỡ
    round: bool = False  # cột tròn khai báo trong bản thiết kế
    noi: bool = False  # đứng ngay trên một cột khai báo của tầng dưới: có chỗ đỡ, không cần móng riêng

    @property
    def grounded(self) -> bool:
        """Cột đi xuống tới móng (tầng thấp nhất của cột không bị treo)."""
        return not self.noi and (not self.unsupported or self.unsupported[0] != self.storeys[0])


@dataclass(frozen=True)
class Beam:
    id: str
    a: Pt  # hai đầu trên đường tim dầm, ở tâm cột
    b: Pt
    level: str  # id tầng mà dầm nằm ở đỉnh; "mong" cho giằng móng
    z_top: float  # cao độ mặt trên của phần dầm được dựng (đáy sàn, hoặc mặt trên giằng)
    width: float
    depth: float  # chiều cao toàn phần (giằng: bằng phần dựng; dầm: tính cả bề dày sàn)
    built_depth: float  # phần được dựng (dầm: phần dưới sàn)
    # "bien" (theo cạnh khối) | "ngang" (qua đường chia) | "giang" | "do" (đỡ mép khối tầng trên) | "thang" (dầm
    # ngang đã dời ra mép ô cầu thang)
    kind: str
    cut_a: float = 0.0  # phần bỏ ở hai đầu cho tới mép cột
    cut_b: float = 0.0

    @property
    def span(self) -> float:
        return r6(math.dist(self.a, self.b))

    @property
    def clear(self) -> float:
        return r6(self.span - self.cut_a - self.cut_b)


@dataclass(frozen=True)
class Footing:
    id: str
    column: str
    x: float
    y: float
    size: float
    z_bottom: float
    thickness: float


@dataclass(frozen=True)
class Panel:
    id: str
    level: str
    rect: Rect

    @property
    def spans(self) -> tuple[float, float]:
        w, d = self.rect[2] - self.rect[0], self.rect[3] - self.rect[1]
        return r6(min(w, d)), r6(max(w, d))


@dataclass
class Frame:
    columns: list[Column] = field(default_factory=list)
    beams: list[Beam] = field(default_factory=list)
    footings: list[Footing] = field(default_factory=list)
    panels: list[Panel] = field(default_factory=list)
    rules: FrameRules = field(default_factory=FrameRules)

    def column(self, cid: str) -> Column:
        return next(c for c in self.columns if c.id == cid)


def column_section(n_storeys: int, t: float) -> tuple[float, float]:
    """(bề ngang = bề dày tường, bề dài dọc tường) theo số tầng cột phải đỡ; nhà cao tầng thêm 5 cm mỗi tầng từ
    tầng 6, tối đa 0,8 m."""
    long = {1: t, 2: t, 3: 0.30, 4: 0.35, 5: 0.40}.get(n_storeys, min(0.80, 0.40 + 0.05 * (n_storeys - 5)))
    return t, max(t, round(long, 6))


def footing_size(n_storeys: int) -> float:
    """Cạnh móng đơn; từ 6 tầng thêm 0,2 m mỗi tầng, tối đa 3,2 m."""
    return {1: 1.0, 2: 1.2, 3: 1.4, 4: 1.6, 5: 1.8}.get(n_storeys, round(min(3.2, 1.8 + 0.2 * (n_storeys - 5)), 6))


def beam_depth(span: float, rules: FrameRules) -> float:
    return max(rules.min_depth, math.ceil(span / rules.depth_ratio / 0.05 - 1e-9) * 0.05)


def derive_frame(bt: BanThietKe, t_wall: float, t_slab: float, rules: FrameRules | None = None,
                 wood_d: float | None = None) -> Frame:
    return _Deriver(bt, t_wall, t_slab, rules or FrameRules(), wood_d).run()


class _Deriver:
    def __init__(self, bt: BanThietKe, t: float, t_slab: float, rules: FrameRules, wood_d: float | None = None):
        self.bt, self.t, self.t_slab, self.rules, self.wood_d = bt, t, t_slab, rules, wood_d
        self.order = [s.id for s in bt.tang]
        self.rects = {k.id: rect(k.hcn) for k in bt.khoi}
        self.span = {k.id: (bt.storey_index(k.tu_tang), bt.storey_index(k.den_tang)) for k in bt.khoi}
        # khối khai báo lưới cột: đường lưới theo x và theo y (chia đều không quá luoi_cot_m, hoặc theo từng nhịp)
        self.grid: dict[str, tuple[list[float], list[float]]] = {}
        for k in bt.khoi:
            x0, y0, x1, y1 = self.rects[k.id]
            if k.luoi_cot_m:
                self.grid[k.id] = (_even(x0, x1, k.luoi_cot_m), _even(y0, y1, k.luoi_cot_m))
            elif k.nhip_x_m or k.nhip_y_m:
                self.grid[k.id] = (_spans(x0, x1, k.nhip_x_m), _spans(y0, y1, k.nhip_y_m))

    # ───────── tiện ích ─────────

    def active(self, k: Khoi, i: int) -> bool:
        lo, hi = self.span[k.id]
        return lo <= i <= hi

    def owner(self, khois: list[Khoi]) -> Khoi:
        """Khối cao nhất; bằng nhau thì khối rộng hơn; rồi theo thứ tự khai báo."""
        idx = {k.id: n for n, k in enumerate(self.bt.khoi)}
        return max(khois, key=lambda k: (self.span[k.id][1], _area(self.rects[k.id]), -idx[k.id]))

    def void(self, k: Khoi, i: int) -> bool:
        """Cao độ đỉnh tầng i nằm trong lòng khối thông tầng k (khối còn tiếp lên tầng trên): không sàn, không dầm
        lưới bên trong; sàn lửng là khối thường chồng bên trong với khung riêng."""
        return k.thong_tang and self.active(k, i) and self.active(k, i + 1)

    def grid_point(self, p: Pt, k: Khoi) -> bool:
        """p là một giao điểm lưới cột của khối k (kể cả giữa sàn)."""
        if k.id not in self.grid:
            return False
        xs, ys = self.grid[k.id]
        return any(abs(p[0] - x) < EPS for x in xs) and any(abs(p[1] - y) < EPS for y in ys)

    def on_boundary(self, p: Pt, k: Khoi) -> bool:
        x0, y0, x1, y1 = self.rects[k.id]
        on_v = (abs(p[0] - x0) < EPS or abs(p[0] - x1) < EPS) and y0 - EPS <= p[1] <= y1 + EPS
        on_h = (abs(p[1] - y0) < EPS or abs(p[1] - y1) < EPS) and x0 - EPS <= p[0] <= x1 + EPS
        return on_v or on_h

    def inset(self, p: Pt, k: Khoi) -> Pt:
        """Lùi điểm trên biên khối vào trong khối nửa bề dày tường, theo mỗi cạnh chứa điểm."""
        x0, y0, x1, y1 = self.rects[k.id]
        h = self.t / 2
        x, y = p
        if abs(p[0] - x0) < EPS:
            x = x0 + h
        elif abs(p[0] - x1) < EPS:
            x = x1 - h
        if abs(p[1] - y0) < EPS:
            y = y0 + h
        elif abs(p[1] - y1) < EPS:
            y = y1 - h
        return (r6(x), r6(y))

    def under(self, p: Pt, i: int) -> bool:
        """Điểm p nằm trong (hoặc trên biên) mặt bằng tầng i: cột tầng 1 ngoài phạm vi hầm đứng trên móng riêng."""
        return any(self.active(k, i) and self.rects[k.id][0] - EPS <= p[0] <= self.rects[k.id][2] + EPS
                   and self.rects[k.id][1] - EPS <= p[1] <= self.rects[k.id][3] + EPS for k in self.bt.khoi)

    # ───────── các bước ─────────

    def run(self) -> Frame:
        self.bays = self.bay_lines()
        frame = Frame(rules=self.rules)
        frame.columns = self.columns()
        self.by_src = {c.src: c for c in frame.columns if not c.round}
        frame.beams = self.beams(frame.columns)
        frame.footings = self.footings(frame.columns)
        frame.panels = self.panels()
        return frame

    def bay_lines(self) -> dict[str, tuple[str, list[float]]]:
        """Với mỗi khối: trục dài ('x' hoặc 'y') và các toạ độ chia trên trục đó, kể cả hai đầu. Các khối xây liền mượn
        hàng cột của nhau; nhà đứng riêng (nhà bảo vệ, nhà xe) thì không, thêm hay dời nó không đổi cột nhà khác."""
        out: dict[str, tuple[str, list[float]]] = {}
        for house in house_blocks(self.bt):
            out |= self._house_bay_lines(house)
        return out

    def _house_bay_lines(self, house: list[Khoi]) -> dict[str, tuple[str, list[float]]]:
        rects = [self.rects[k.id] for k in house]
        lines = {"x": {r6(v) for r in rects for v in (r[0], r[2])}, "y": {r6(v) for r in rects for v in (r[1], r[3])}}
        for xs, ys in (self.grid[k.id] for k in house if k.id in self.grid):
            lines["x"] |= set(xs)
            lines["y"] |= set(ys)
        out: dict[str, tuple[str, list[float]]] = {}
        for k in sorted(house, key=lambda k: -_area(self.rects[k.id])):  # khối bằng nhau giữ thứ tự khai
            x0, y0, x1, y1 = self.rects[k.id]
            axis = "y" if (y1 - y0) >= (x1 - x0) - EPS else "x"  # khối vuông: sai số phép trừ không được đổi trục
            if k.id in self.grid:
                xs, ys = self.grid[k.id]
                out[k.id] = (axis, ys if axis == "y" else xs)
                continue
            a, b = (y0, y1) if axis == "y" else (x0, x1)
            kept = [a]
            for v in sorted(lines[axis]):
                if a + EPS < v < b - EPS and v - kept[-1] >= self.rules.min_bay - EPS \
                        and b - v >= self.rules.min_bay - EPS:
                    kept.append(v)
            kept.append(b)
            pts = [r6(a)]
            for lo, hi in zip(kept, kept[1:], strict=False):
                n = max(1, math.ceil((hi - lo) / self.rules.s_max - 1e-9))
                pts += [r6(lo + (hi - lo) * j / n) for j in range(1, n)] + [r6(hi)]
            lines[axis] |= set(pts)
            out[k.id] = (axis, pts)
        return out

    def sources(self) -> list[Pt]:
        pts: set[Pt] = set()
        for k in self.bt.khoi:
            x0, y0, x1, y1 = self.rects[k.id]
            pts |= {(r6(x0), r6(y0)), (r6(x1), r6(y0)), (r6(x1), r6(y1)), (r6(x0), r6(y1))}
            if k.id in self.grid:
                xs, ys = self.grid[k.id]
                pts |= {(x, y) for x in xs for y in ys}
                continue
            axis, vals = self.bays[k.id]
            for v in vals[1:-1]:
                pts |= {(r6(x0), v), (r6(x1), v)} if axis == "y" else {(v, r6(y0)), (v, r6(y1))}
            for a, b in self.open_short_edges(k, axis):
                n = max(1, math.ceil(math.dist(a, b) / self.rules.s_max - 1e-9))
                pts |= {(r6(a[0] + (b[0] - a[0]) * j / n), r6(a[1] + (b[1] - a[1]) * j / n)) for j in range(1, n)}
        return sorted(pts, key=lambda p: (p[1], p[0]))

    def open_short_edges(self, k: Khoi, axis: str) -> list[tuple[Pt, Pt]]:
        """Cạnh ngắn của khối có phòng hở (`ho`) chạy dọc theo một đoạn dài hơn khoảng cột tối đa (đầu hành lang hở
        ngắn hơn thì đã có cột góc đỡ, không cần chia)."""
        x0, y0, x1, y1 = self.rects[k.id]
        lo, hi = self.span[k.id]
        short = [((x0, y0), (x1, y0)), ((x0, y1), (x1, y1))] if axis == "y" else [((x0, y0), (x0, y1)),
                                                                               ((x1, y0), (x1, y1))]
        out = []
        for a, b in short:
            for p in self.bt.phong:
                if p.ho is None or not lo <= self.bt.storey_index(p.tang) <= hi:
                    continue
                r = rect(p.hcn)
                if not (x0 - EPS <= r[0] and r[2] <= x1 + EPS and y0 - EPS <= r[1] and r[3] <= y1 + EPS):
                    continue
                if axis == "y":  # cạnh ngắn nằm ngang: phòng có cạnh trên đường y đó
                    run = r[2] - r[0] if abs(r[1] - a[1]) < EPS or abs(r[3] - a[1]) < EPS else 0.0
                else:
                    run = r[3] - r[1] if abs(r[0] - a[0]) < EPS or abs(r[2] - a[0]) < EPS else 0.0
                if run > self.rules.s_max + EPS:
                    out.append((a, b))
                    break
        return out

    def columns(self) -> list[Column]:
        raw: list[tuple[Pt, Pt, tuple[float, float], tuple[str, ...], tuple[str, ...]]] = []
        for src in self.sources():
            on = [k for k in self.bt.khoi if self.on_boundary(src, k) or self.grid_point(src, k)]
            idxs = [i for i in range(len(self.order)) if any(self.active(k, i) for k in on)]
            if not idxs:
                continue
            own = self.owner(on)
            ox0, oy0, ox1, oy1 = self.rects[own.id]
            on_v = abs(src[0] - ox0) < EPS or abs(src[0] - ox1) < EPS
            on_h = abs(src[1] - oy0) < EPS or abs(src[1] - oy1) < EPS
            along_x = (ox1 - ox0) >= (oy1 - oy0) if on_v and on_h else on_h  # góc: theo trục dài của khối chủ
            t, long = column_section(idxs[-1] + 1, self.t)
            size = (long, t) if along_x else (t, long)
            if not on_v and not on_h:  # cột giữa sàn của lưới cột: tiết diện vuông
                size = (long, long)
            if self.wood_d:
                size = (self.wood_d, self.wood_d)
            unsup = tuple(self.order[i] for i in idxs if i > 0 and (i - 1) not in idxs
                          and not (i == self.bt.ground_index and not self.under(src, i - 1)))
            raw.append((src, self.inset(src, own), size, tuple(self.order[i] for i in idxs), unsup))
        out = [Column(f"C-{n:02d}", src, c[0], c[1], size[0], size[1], storeys, unsup)
               for n, (src, c, size, storeys, unsup) in enumerate(raw, start=1)]
        for c in self.bt.cot:
            i = self.bt.storey_index(c.tang)
            d = c.duong_kinh_m
            noi = i > 0 and any(o.tang == self.order[i - 1] and math.dist((o.x, o.y), (c.x, c.y)) <= 0.1
                                for o in self.bt.cot)
            on_soil = i == 0 or (i == self.bt.ground_index and not self.under((c.x, c.y), i - 1))
            out.append(Column(c.id, (c.x, c.y), c.x, c.y, d, d, (c.tang,), () if on_soil or noi else (c.tang,),
                              round=True, noi=noi))
        return out

    def edge_segments(self, i: int) -> list[tuple[Pt, Pt, Khoi]]:
        """Các đoạn cạnh khối giữa hai điểm cột liền nhau ở tầng i, mỗi đoạn một lần, kèm khối chủ của đoạn."""
        srcs = [s for s in self.by_src if i in [self.order.index(x) for x in self.by_src[s].storeys]]
        seen: set[tuple[Pt, Pt]] = set()
        out = []
        for k in self.bt.khoi:
            if not self.active(k, i):
                continue
            x0, y0, x1, y1 = self.rects[k.id]
            corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            for a, b in zip(corners, corners[1:] + corners[:1], strict=True):
                horiz = abs(a[1] - b[1]) < EPS
                lo, hi = (min(a[0], b[0]), max(a[0], b[0])) if horiz else (min(a[1], b[1]), max(a[1], b[1]))
                line = a[1] if horiz else a[0]
                on = sorted({(s[0] if horiz else s[1]) for s in srcs
                             if abs((s[1] if horiz else s[0]) - line) < EPS
                             and lo - EPS <= (s[0] if horiz else s[1]) <= hi + EPS})
                for u, v in zip(on, on[1:], strict=False):
                    p, q = ((r6(u), r6(line)), (r6(v), r6(line))) if horiz else ((r6(line), r6(u)), (r6(line), r6(v)))
                    if (p, q) in seen:
                        continue
                    seen.add((p, q))
                    mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                    owners = [kk for kk in self.bt.khoi if self.active(kk, i) and self.on_boundary(mid, kk)]
                    out.append((p, q, self.owner(owners)))
        return out

    def beam_between(self, p: Pt, q: Pt, line_pt: Pt, level: str, z_top: float, kind: str,
                     depth: float | None = None) -> Beam:
        """Dầm nối cột ở p và q (điểm nguồn), đường tim đi qua line_pt, song song đoạn pq."""
        cp, cq = self.by_src[p], self.by_src[q]
        horiz = abs(p[1] - q[1]) < EPS
        if horiz:
            a, b = (cp.x, line_pt[1]), (cq.x, line_pt[1])
            cut_a, cut_b = cp.bx / 2, cq.bx / 2
        else:
            a, b = (line_pt[0], cp.y), (line_pt[0], cq.y)
            cut_a, cut_b = cp.by / 2, cq.by / 2
        a, b = (r6(a[0]), r6(a[1])), (r6(b[0]), r6(b[1]))
        span = math.dist(a, b)
        width = self.rules.wood_beam_w if self.wood_d and kind != "giang" else self.t
        if kind == "giang":
            d = self.rules.tie_depth
            built = d
        else:
            d = depth if depth is not None else beam_depth(span, self.rules)
            built = r6(d - self.t_slab)
        return Beam("", a, b, level, r6(z_top), width, r6(d), built, kind, r6(cut_a), r6(cut_b))

    def beams(self, columns: list[Column]) -> list[Beam]:
        out: list[Beam] = []
        z_san = self.base_level()
        for i, level in [(0, "mong"), *enumerate(self.order)]:
            def z_at(pt: Pt, level: str = level) -> float:
                return z_san if level == "mong" else r6(self.bt.top(level, pt) - self.t_slab)

            kind_edge = "giang" if level == "mong" else "bien"
            kind_cross = "giang" if level == "mong" else "ngang"
            for p, q, own in self.edge_segments(i):
                mid = ((p[0] + q[0]) / 2, (p[1] + q[1]) / 2)
                out.append(self.beam_between(p, q, self.inset(mid, own), level, z_at(mid), kind_edge))
            for k in self.bt.khoi:
                if not self.active(k, i) or self.void(k, i):
                    continue
                x0, y0, x1, y1 = self.rects[k.id]
                z_top = z_at((x0, y0))
                if k.id in self.grid:  # lưới cột: dầm giữa hai cột liền nhau trên mọi đường lưới bên trong
                    xs, ys = self.grid[k.id]
                    for x in xs[1:-1]:
                        for ya, yb in zip(ys, ys[1:], strict=False):
                            out.append(self.beam_between((x, ya), (x, yb), (x, ya), level, z_top, kind_cross))
                    for y in ys[1:-1]:
                        for xa, xb in zip(xs, xs[1:], strict=False):
                            out.append(self.beam_between((xa, y), (xb, y), (xa, y), level, z_top, kind_cross))
                    continue
                axis, vals = self.bays[k.id]
                for v in vals[1:-1]:
                    p, q = ((r6(x0), v), (r6(x1), v)) if axis == "y" else ((v, r6(y0)), (v, r6(y1)))
                    out.append(self.beam_between(p, q, p, level, z_top, kind_cross))
        out += self.support_beams(out)  # sau cùng: mã các dầm khác không đổi
        self.clear_stairs(out)
        named: list[Beam] = []
        count: dict[str, int] = {}
        for b in out:
            count[b.level] = count.get(b.level, 0) + 1
            bid = f"GM-{count[b.level]:02d}" if b.level == "mong" else f"D-{b.level}-{count[b.level]:02d}"
            named.append(Beam(bid, b.a, b.b, b.level, b.z_top, b.width, b.depth, b.built_depth, b.kind,
                              b.cut_a, b.cut_b))
        return named

    def support_beams(self, beams: list[Beam]) -> list[Beam]:
        """Dầm đỡ ("do") ở sàn ngay dưới khối bắt đầu từ tầng trên (tầng lùi, tum): mỗi cạnh của khối đó nằm trên sàn
        tầng dưới mà chưa có dầm thì thêm dầm theo tim tường tầng trên, kéo tới dầm vuông góc gần nhất ở hai đầu và
        chia nhịp ở mỗi dầm cắt qua. Đỡ tường và cột tầng trên (cột không có cột bên dưới thành cột đứng trên dầm)."""
        out: list[Beam] = []
        tol = self.t / 2 + 0.01
        width = self.rules.wood_beam_w if self.wood_d else self.t
        for k in self.bt.khoi:
            i0 = self.span[k.id][0]
            if i0 == 0:
                continue
            level = self.order[i0 - 1]
            z_top = r6(self.bt.top(level) - self.t_slab)
            # sàn tầng dưới: khối có mặt ở tầng i0 − 1, trừ lòng khối thông tầng còn tiếp lên tầng i0
            slab = [self.rects[kk.id] for kk in self.bt.khoi
                    if self.active(kk, i0 - 1) and not (kk.thong_tang and self.active(kk, i0))]
            x0, y0, x1, y1 = self.rects[k.id]
            h = self.t / 2
            for horiz, line, lo, hi in ((True, y0 + h, x0, x1), (True, y1 - h, x0, x1),
                                        (False, x0 + h, y0, y1), (False, x1 - h, y0, y1)):
                at = [b for b in beams + out if b.level == level]
                along = [b for b in at if _parallel(b, horiz) and abs(_coord(b.a, not horiz) - line) <= tol]
                cross = [b for b in at if _parallel(b, not horiz)
                         and min(_coord(b.a, not horiz), _coord(b.b, not horiz)) - tol <= line
                         <= max(_coord(b.a, not horiz), _coord(b.b, not horiz)) + tol]
                stops = sorted({_coord(b.a, horiz): b.width for b in cross}.items())
                for s0, s1 in _uncovered(lo, hi, [sorted((_coord(b.a, horiz), _coord(b.b, horiz))) for b in along]):
                    if s1 - s0 < 0.3:
                        continue
                    m = (s0 + s1) / 2
                    mid = (m, line) if horiz else (line, m)
                    if not any(r[0] + EPS < mid[0] < r[2] - EPS and r[1] + EPS < mid[1] < r[3] - EPS for r in slab):
                        continue  # cạnh ở ngoài sàn tầng dưới (đua ra) hoặc trùng mép sàn
                    left = [v for v in stops if v[0] <= s0 + tol]
                    right = [v for v in stops if v[0] >= s1 - tol]
                    if not left or not right:
                        continue  # không có dầm vuông góc nào để gối: luật kết cấu báo cột treo
                    pts = [v for v in stops if left[-1][0] - EPS <= v[0] <= right[0][0] + EPS]
                    for (u, wu), (v, wv) in zip(pts, pts[1:], strict=False):
                        if v - u < 0.3:
                            continue
                        a, b = ((r6(u), r6(line)), (r6(v), r6(line))) if horiz else ((r6(line), r6(u)),
                                                                                   (r6(line), r6(v)))
                        d = beam_depth(v - u, self.rules)
                        out.append(Beam("", a, b, level, z_top, width, r6(d), r6(d - self.t_slab), "do",
                                        r6(wu / 2), r6(wv / 2)))
        return out

    def stair_wells(self, i: int) -> list[Rect]:
        """Các ô cầu thang đi từ tầng i lên tầng i + 1."""
        lower, upper = ([rect(p.hcn) for p in self.bt.phong if p.loai == "thang" and p.tang == s]
                        for s in self.order[i:i + 2])
        return [r for r in lower if any(rects_overlap(r, q) for q in upper)]

    def clear_stairs(self, beams: list[Beam]) -> None:
        """Dời (tại chỗ) các dầm chạy ngang qua lòng ô cầu thang ra mép ô; không có chỗ gác hai đầu thì để nguyên."""
        for i, level in enumerate(self.order[:-1]):
            for well in self.stair_wells(i):
                for n, b in enumerate(beams):
                    if b.level == level and _crosses(b, well):
                        others = [o for m, o in enumerate(beams) if m != n and o.level == level]
                        beams[n] = self.beside_well(b, well, others) or b

    def beside_well(self, b: Beam, well: Rect, others: list[Beam]) -> Beam | None:
        horiz, tol = _parallel(b, True), self.t / 2 + 0.01
        line = _coord(b.a, not horiz)
        ends = _coord(b.a, horiz), _coord(b.b, horiz)
        for edge in sorted((well[1], well[3]) if horiz else (well[0], well[2]), key=lambda v: abs(v - line)):
            if any(_parallel(o, horiz) and abs(_coord(o.a, not horiz) - edge) < b.width
                   and min(max(ends), max(_coord(o.a, horiz), _coord(o.b, horiz)))
                   - max(min(ends), min(_coord(o.a, horiz), _coord(o.b, horiz))) > EPS for o in others):
                continue  # mép này đã có dầm
            rest = [next((o for o in others if _parallel(o, not horiz) and abs(_coord(o.a, horiz) - e) <= tol
                          and min(_coord(o.a, not horiz), _coord(o.b, not horiz)) - tol <= edge
                          <= max(_coord(o.a, not horiz), _coord(o.b, not horiz)) + tol), None) for e in ends]
            if None in rest:
                continue
            u, v = (_coord(o.a, horiz) for o in rest)
            d = beam_depth(abs(v - u), self.rules)
            a, c = ((u, r6(edge)), (v, r6(edge))) if horiz else ((r6(edge), u), (r6(edge), v))
            return Beam("", a, c, b.level, b.z_top, b.width, r6(d), r6(d - self.t_slab), "thang",
                        *(r6(o.width / 2) for o in rest))
        return None

    def base_level(self) -> float:
        """Mặt trên giằng móng: cốt sân, hoặc mặt dưới bản đáy khi tầng thấp nhất là tầng hầm."""
        t0 = self.bt.tang[0]
        if t0.ham:
            return r6(self.bt.elevation(t0.id) - self.rules.basement_slab)
        return self.bt.khu_dat.cot_san_m

    def footings(self, columns: list[Column]) -> list[Footing]:
        out = []
        storeys = {t.id: t for t in self.bt.tang}
        z_bot = r6(self.bt.khu_dat.cot_san_m - self.rules.footing_depth)
        for c in columns:
            if not c.grounded:
                continue
            n = self.bt.storey_index(c.storeys[-1]) + 1
            z = z_bot
            if storeys[c.storeys[0]].ham:  # móng ngay dưới bản đáy hầm
                z = r6(self.bt.elevation(c.storeys[0]) - self.rules.basement_slab - self.rules.footing_t)
            size = footing_size(n)
            x, y = self.inside_lot(c.x, size, self.bt.khu_dat.rong_m), self.inside_lot(c.y, size, self.bt.khu_dat.dai_m)
            out.append(Footing(f"M-{c.id}", c.id, x, y, size, z, self.rules.footing_t))
        return out

    @staticmethod
    def inside_lot(at: float, size: float, lot: float) -> float:
        """Tâm móng theo một trục. Cột sát ranh đất thì móng lệch tâm: dời vào cho mép móng không sang đất bên cạnh."""
        if size > lot or not 0 <= at <= lot:
            return at
        return r6(min(max(at, size / 2), lot - size / 2))

    def panels(self) -> list[Panel]:
        out = []
        for i, level in enumerate(self.order):
            n = 0
            for k in self.bt.khoi:
                if not self.active(k, i) or self.void(k, i):
                    continue
                x0, y0, x1, y1 = self.rects[k.id]
                if k.id in self.grid:
                    xs, ys = self.grid[k.id]
                    for ya, yb in zip(ys, ys[1:], strict=False):
                        for xa, xb in zip(xs, xs[1:], strict=False):
                            n += 1
                            out.append(Panel(f"O-{level}-{n:02d}", level, (xa, ya, xb, yb)))
                    continue
                axis, vals = self.bays[k.id]
                for lo, hi in zip(vals, vals[1:], strict=False):
                    n += 1
                    r = (x0, lo, x1, hi) if axis == "y" else (lo, y0, hi, y1)
                    out.append(Panel(f"O-{level}-{n:02d}", level, tuple(r6(v) for v in r)))
        return out


def _parallel(b: Beam, horiz: bool) -> bool:
    """Dầm b nằm ngang (song song trục x) khi horiz, dọc khi không."""
    return (abs(b.a[1] - b.b[1]) < EPS) == horiz and math.dist(b.a, b.b) > EPS


def _crosses(b: Beam, well: Rect) -> bool:
    """Dầm nằm hẳn trong lòng ô cầu thang theo phương ngang dầm, và đi qua ô một đoạn đáng kể."""
    horiz = _parallel(b, True)
    lo, hi, u, v = (well[1], well[3], well[0], well[2]) if horiz else (well[0], well[2], well[1], well[3])
    line, h = _coord(b.a, not horiz), b.width / 2
    along = min(max(_coord(b.a, horiz), _coord(b.b, horiz)), v) - max(min(_coord(b.a, horiz), _coord(b.b, horiz)), u)
    return lo + h < line < hi - h and along > 0.3


def _coord(p: Pt, horiz: bool) -> float:
    """Toạ độ dọc theo đường: x với đường nằm ngang, y với đường dọc."""
    return p[0] if horiz else p[1]


def _uncovered(lo: float, hi: float, covered: list[list[float]]) -> list[tuple[float, float]]:
    """Các đoạn của [lo, hi] không nằm trong đoạn nào của `covered`."""
    parts = [(lo, hi)]
    for a, b in covered:
        nxt = []
        for s0, s1 in parts:
            if b <= s0 or a >= s1:
                nxt.append((s0, s1))
                continue
            if a > s0:
                nxt.append((s0, a))
            if b < s1:
                nxt.append((b, s1))
        parts = nxt
    return parts


def _even(lo: float, hi: float, step: float) -> list[float]:
    """Chia đoạn [lo, hi] thành các nhịp đều nhau không quá `step`, kể cả hai đầu."""
    n = max(1, math.ceil((hi - lo) / step - 1e-6))
    return [r6(lo + (hi - lo) * j / n) for j in range(n + 1)]


def _spans(lo: float, hi: float, spans: list[float] | None) -> list[float]:
    """Đường lưới từ các nhịp (tổng đã kiểm bằng cạnh khối); không khai thì chỉ có hai mép."""
    if not spans:
        return [r6(lo), r6(hi)]
    out = [r6(lo)]
    for s in spans[:-1]:
        out.append(r6(out[-1] + s))
    return out + [r6(hi)]


def _area(r: Rect) -> float:
    return (r[2] - r[0]) * (r[3] - r[1])
