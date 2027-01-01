"""Luật kết cấu sơ bộ trên khung tự sinh. Ngưỡng là kinh nghiệm chọn sơ bộ, không thay tính toán.

Nhà ở riêng lẻ: các luật gốc (khung BTCT nhà thấp tầng, xét mọi dầm và ô của khung). Công trình khác: luật
`*_cong_trinh` (làm thay luật nhà ở cùng việc) với ngưỡng theo loại khung, chỉ xét dầm và sàn thật sự được dựng, gom
phát hiện theo cả công trình; dầm thấp kiểm theo QCVN 06 mục 3.3.6 (đường thoát nạn).
"""

from __future__ import annotations

import math
from typing import get_args

from backend.building.assembly.records import WallRef
from backend.building.frame import Beam, Panel
from backend.building.geometry.plan import Pt, Rect, point_in_loop
from backend.building.library.stair_shapes import RAMP_WALL
from backend.building.model import Extrusion
from backend.building.overhead import HEADROOM
from backend.design.queries import ramp_low_edge, rect
from backend.design.schema import LoaiCongTrinh
from backend.number_format import metres, trimmed
from backend.rules.base import NHA_O, Context, element_points, error, hint, rule, seg_distance, warning

BEAM_SPAN_WARN, BEAM_SPAN_ERR = 6.0, 8.0
PANEL_WARN, PANEL_ERR = 5.0, 6.0
CANTILEVER_WARN, CANTILEVER_ERR = 1.2, 1.5

FRAMED_BUILDINGS = frozenset(get_args(LoaiCongTrinh)) - NHA_O
# loại khung → (tên, nhịp dầm cảnh báo, nhịp dầm lỗi), m
BEAM_LIMITS = {"btct": ("BTCT", 9.0, 12.0), "thep": ("thép", 12.0, 18.0), "go": ("gỗ", 6.0, 8.0)}
PANEL_WARN_CT, PANEL_ERR_CT = 6.0, 9.0
SLAB_RATIO = 40  # sàn hai phương có dầm bốn cạnh: dày sơ bộ ≈ cạnh ngắn / 40
GRID_HINT = "thêm đường lưới cột (nhip_x_m/nhip_y_m hoặc luoi_cot_m)"
COLUMN_REACH = 0.1  # cột đứng cách mặt tường trong khoảng này vẫn chắn cửa (khung thép đặt cột sát mặt trong tường)
OVERLAP = 0.01  # chồng dưới 1 cm (mép cửa chạm mặt cột) không tính
OFFSET_STEP = 0.05  # cach_m gợi ý làm tròn ra ngoài theo bước 5 cm
EPS = 1e-9


def built_beams(ctx: Context) -> list[Beam]:
    """Dầm khung có dựng trong mô hình (lòng khối thông tầng, dầm đỉnh tầng dưới mái tôn thì không), trừ giằng móng."""
    return [b for b in ctx.frame.beams if b.level != "mong" and b.id in ctx.elements]


def beam_bottom(ctx: Context, b: Beam) -> float:
    """Cao độ đáy dầm lấy từ cấu kiện thật (khung thép: tiết diện chữ I đã chọn, không phải chiều cao BTCT tương
    đương của khung)."""
    return min(p[2] for p in element_points(ctx.elements[b.id]))


def panel_slab(ctx: Context, p: Panel) -> str | None:
    """Id tấm sàn phủ tâm ô khung p (sàn ở đỉnh tầng p.level), hoặc None khi chỗ đó không có sàn (mái tôn, lòng thông
    tầng, lỗ thang)."""
    c = ((p.rect[0] + p.rect[2]) / 2, (p.rect[1] + p.rect[3]) / 2)
    z = ctx.bt.top(p.level, c) - ctx.style.t_slab
    for s in ctx.model.by_class("IfcSlab"):
        if s.predefined == "BASESLAB" or abs(s.origin[2] - z) > 1e-3:
            continue
        for it in s.items:
            if isinstance(it, Extrusion) and point_in_loop(c, it.profile) and \
                    not any(point_in_loop(c, h) for h in it.holes):
                return s.id
    return None


@rule("nhip_dam", "ket_cau", "Nhịp dầm", "so_bo_ket_cau", loai=NHA_O)
def beam_spans(ctx: Context):
    for b in ctx.frame.beams:
        if b.level == "mong":
            continue
        if b.span > BEAM_SPAN_ERR:
            yield error(f"dầm {b.id} nhịp {metres(b.span)}, quá {metres(BEAM_SPAN_ERR)} cho khung BTCT nhà ở. Cột chỉ "
                        "tự sinh ở 4 góc mỗi khối và dọc cạnh dài của khối (cách nhau ≤ 4,5 m), cạnh ngắn không có cột "
                        "giữa; thêm tường không thêm cột. Cách sửa: cạnh ngắn mỗi khối không quá 8 m; nhà sâu hoặc "
                        "rộng hơn thì ghép từ nhiều khối kề nhau và đặt tường ngăn dọc chỗ hai khối giáp nhau", b.id)
        elif b.span > BEAM_SPAN_WARN:
            yield warning(f"dầm {b.id} nhịp {metres(b.span)} (cao sơ bộ {round(b.depth * 1000)} mm): nhịp lớn, cần kỹ "
                          "sư tính kỹ", b.id)


@rule("o_san", "ket_cau", "Kích thước ô sàn", "so_bo_ket_cau", loai=NHA_O)
def slab_panels(ctx: Context):
    for p in ctx.frame.panels:
        short, long = p.spans
        if short > PANEL_ERR:
            yield error(f"ô sàn {p.id} {metres(short)} × {metres(long)}: cạnh ngắn quá lớn, cần thêm dầm chia ô", p.id)
        elif short > PANEL_WARN:
            yield warning(f"ô sàn {p.id} {metres(short)} × {metres(long)}: cạnh ngắn lớn, sàn sẽ dày hơn mức thường",
                          p.id)


@rule("cot_khong_do", "ket_cau", "Cột đi liên tục xuống móng", "so_bo_ket_cau", loai=NHA_O)
def unsupported_columns(ctx: Context):
    for c in ctx.frame.columns:
        if c.unsupported:
            floors = ", ".join(c.unsupported)
            yield error(f"cột {c.id} ở tầng {floors} không có cột đỡ bên dưới (khối nhà bắt đầu từ tầng trên); cần dầm "
                        "chuyển hoặc kéo khối xuống tới đất", c.id)


def _cantilever(b_rect: Rect, rects: list[Rect]) -> float | None:
    """Độ đua của ban công: kích thước vuông góc với cạnh tựa vào nhà; None nếu không cạnh nào tựa vào nhà."""
    x0, y0, x1, y1 = b_rect
    depths = []
    for r in rects:
        ov_x = min(x1, r[2]) - max(x0, r[0])
        ov_y = min(y1, r[3]) - max(y0, r[1])
        if ov_x > 1e-6 and (abs(y1 - r[1]) < 1e-6 or abs(y0 - r[3]) < 1e-6):
            depths.append(y1 - y0)
        if ov_y > 1e-6 and (abs(x1 - r[0]) < 1e-6 or abs(x0 - r[2]) < 1e-6):
            depths.append(x1 - x0)
    return min(depths) if depths else None


@rule("ban_cong_dua", "ket_cau", "Độ đua ban công", "so_bo_ket_cau", loai=NHA_O)
def balconies(ctx: Context):
    for b in ctx.bt.ban_cong:
        i = ctx.bt.storey_index(b.tang)
        if i <= ctx.bt.ground_index or not b.co_san:  # sảnh, hiên tầng 1 nằm trên nền đất
            continue
        r = rect(b.hcn)
        below = ctx.bt.tang[i - 1].id
        posts = [c for c in ctx.bt.cot if c.tang == below and r[0] <= c.x <= r[2] and r[1] <= c.y <= r[3]]
        if posts:
            continue  # có cột đỡ ở tầng dưới, không phải ban công đua
        d = _cantilever(r, ctx.footprint(b.tang))
        if d is None:
            yield error(f"{b.ten} ({b.id}) không tựa vào cạnh nào của nhà và không có cột đỡ", b.id)
        elif d > CANTILEVER_ERR + 1e-9:
            yield error(f"{b.ten} ({b.id}) đua {metres(d)} không có cột đỡ; quá {metres(CANTILEVER_ERR)} cần thêm cột "
                        "hoặc dầm công xôn do kỹ sư tính", b.id)
        elif d > CANTILEVER_WARN + 1e-9:
            yield warning(f"{b.ten} ({b.id}) đua {metres(d)} không có cột đỡ; quá {metres(CANTILEVER_WARN)} cần dầm "
                          "công xôn",
                          b.id)


def _on_wall(ctx: Context, c) -> tuple[WallRef, str, Pt, Pt, float, float] | None:
    """(tường chủ, tầng của cửa, hai đầu đường tim tường, đoạn lo–hi của cửa c đo dọc đường tim từ đầu thứ nhất),
    hoặc None khi cửa không được dựng hay không có tường chủ (cửa trên vách kính treo). Tầng lấy theo cửa, không theo
    tường: tường nhà xưởng cao suốt hai tầng thuộc tầng 1 nhưng có cửa sổ của tầng lửng."""
    e = ctx.elements.get(c.id)
    if e is None or "tuong" not in e.props:
        return None
    w = ctx.wall_refs.get(str(e.props["tuong"]))
    if w is None:
        return None
    u = w.u
    left = (-u[1], u[0])
    # đường tim tường: tường bao lấy từ mặt ngoài lùi vào nửa bề dày
    off = w.t / 2 if w.kind == "ngoai" else 0.0
    a = (w.a[0] + left[0] * off, w.a[1] + left[1] * off)
    b = (w.b[0] + left[0] * off, w.b[1] + left[1] * off)
    _, s_mid = seg_distance((e.origin[0], e.origin[1]), a, b)
    return w, e.storey, a, b, s_mid - c.rong_m / 2, s_mid + c.rong_m / 2


@rule("cua_cat_dam", "ket_cau", "Cửa không cắt qua dầm", "so_bo_ket_cau")
def openings_under_beams(ctx: Context):
    t = ctx.style.t_ext
    beams = built_beams(ctx)
    for c in ctx.bt.cua:
        hole = _on_wall(ctx, c)
        if hole is None:
            continue
        _, storey, a, b, lo, hi = hole
        top = ctx.bt.elevation(storey, a) + c.sill + c.cao_m
        for beam in beams:
            if beam.level != storey:
                continue
            d0, s0 = seg_distance(beam.a, a, b)
            d1, s1 = seg_distance(beam.b, a, b)
            if max(d0, d1) > t / 2 + 0.01 or min(hi, max(s0, s1)) - max(lo, min(s0, s1)) <= 1e-6:
                continue
            bottom = beam_bottom(ctx, beam)
            if top > bottom + 0.005:
                yield error(f"cửa {c.id} lên tới cao độ {top:+.2f}, cắt qua dầm {beam.id} (đáy dầm {bottom:+.2f}); hạ "
                            f"đỉnh cửa ít nhất {round((top - bottom) * 1000)} mm hoặc đổi sang dầm bẹt".replace(".",
                                                                                                                ","),
                            c.id, beam.id)
                break


@rule("dam_thap", "ket_cau", "Khoảng trống dưới dầm", "tcvn13967_5.14", loai=NHA_O)
def beam_headroom(ctx: Context):
    for b in ctx.frame.beams:
        if b.level == "mong":
            continue
        clear = b.z_top - b.built_depth - ctx.bt.elevation(b.level, b.a)
        if clear < HEADROOM - 1e-9:
            yield error(f"dưới dầm {b.id} chỉ còn {metres(clear)}, thấp hơn {metres(HEADROOM)}", b.id)


@rule("cua_trung_cot", "ket_cau", "Cửa không đè lên cột", "nguyen_tac")
def openings_over_columns(ctx: Context):
    """Mọi loại: lỗ cửa (dọc tường, theo cao độ) chồng lên cột nằm trong tường hoặc đứng sát mặt tường (khung thép:
    cột chữ I ở mặt trong tường vẫn chắn lối qua cửa). Cột bê tông khuất trong tường không hiện trên ảnh phối cảnh
    nhưng vẫn xuyên qua cửa trong mô hình."""
    cols = []
    for e in ctx.model.by_class("IfcColumn"):
        pts = list(element_points(e))
        if pts:
            cols.append((e.id, pts, min(p[2] for p in pts), max(p[2] for p in pts)))
    holes = {}
    for c in ctx.bt.cua:
        hole = _on_wall(ctx, c)
        if hole is not None:
            z0 = ctx.bt.elevation(hole[1], hole[2]) + c.sill
            holes[c.id] = c, hole, z0, z0 + c.cao_m
    for c, (w, _, a, b, lo, hi), z0, z1 in holes.values():
        length = math.dist(a, b)
        u = ((b[0] - a[0]) / length, (b[1] - a[1]) / length)
        reach = w.t / 2 + COLUMN_REACH
        hit, blocking = None, []
        for cid, pts, zmin, zmax in cols:
            if min(z1, zmax) - max(z0, zmin) <= OVERLAP:
                continue
            across = [(p[1] - a[1]) * u[0] - (p[0] - a[0]) * u[1] for p in pts]
            if max(across) <= -reach + OVERLAP or min(across) >= reach - OVERLAP:
                continue
            blocking.append(pts)
            along = [(p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1] for p in pts]
            ov = min(hi, max(along)) - max(lo, min(along))
            if hit is None and ov > OVERLAP:
                hit = cid, ov
        if hit:
            # cửa khác trên cùng tường, cùng khoảng cao độ: gợi ý không được đẩy cửa chồng lên chúng
            for d, (w2, _, a2, _, lo2, hi2), dz0, dz1 in holes.values():
                if d is not c and w2 is w and min(z1, dz1) - max(z0, dz0) > OVERLAP:
                    blocking.append([(a2[0] + u[0] * s, a2[1] + u[1] * s) for s in (lo2, hi2)])
            cid, ov = hit
            yield error(f"cửa {c.id} đè lên cột {cid} {metres(ov)} theo chiều dài tường; {_clear_of(ctx, c, blocking)}",
                        c.id, cid)


@rule("cot_chan_doc_xe", "ket_cau", "Cột không đứng giữa lối xe xuống hầm", "nguyen_tac")
def columns_in_ramp_mouth(ctx: Context):
    """Chân dốc là chỗ xe chui qua tường hầm: cột nằm trong tường ở đó chắn lối xe. Cột nằm gọn trong bề dày tường chắn
    hai bên dốc thì được."""
    for d in ctx.bt.doc_xe:
        (ax, ay), (bx, by) = ramp_low_edge(d)
        across_x = abs(ay - by) < EPS  # chân dốc chạy theo trục x
        (lo, hi), line = (sorted((ax, bx)), ay) if across_x else (sorted((ay, by)), ax)
        lo, hi = lo + RAMP_WALL, hi - RAMP_WALL  # lối xe thật, giữa hai tường chắn
        for c in ctx.frame.columns:
            (along, size), cross = ((c.x, c.bx), c.y) if across_x else ((c.y, c.by), c.x)
            if d.tang not in c.storeys or abs(cross - line) > ctx.style.t_ext + COLUMN_REACH:
                continue
            if min(hi, along + size / 2) - max(lo, along - size / 2) > OVERLAP:
                axis = "x" if across_x else "y"
                yield error(f"cột {c.id} đứng giữa chân dốc xe {d.id}, xe không vào hầm được; dời dốc cho nằm giữa hai "
                            f"cột (cột này ở {axis} = {trimmed(along)} m)", d.id, c.id)


def _clear_of(ctx: Context, c, blocking: list[list]) -> str:
    """Cách sửa cửa c: vị trí cach_m (từ đầu cạnh phòng tới tâm cửa) gần nhất ở hai phía mà cửa tránh được mọi cột
    và cửa khác `blocking` trên tường; không có thì nói khoảng trống quanh cửa."""
    h = next(p for p in ctx.bt.phong if p.id == c.phong).hcn
    horizontal = c.canh in ("truoc", "sau")
    start, edge = (h.x, h.rong) if horizontal else (h.y, h.sau)
    spans = [(min(v) - start, max(v) - start) for v in ([q[0] if horizontal else q[1] for q in pts]
                                                        for pts in blocking)]
    half = c.rong_m / 2
    cur = c.cach_m if c.cach_m is not None else edge / 2

    def free(x: float) -> bool:
        return half - 1e-6 <= x <= edge - half + 1e-6 and all(
            min(x + half, s1) - max(x - half, s0) <= OVERLAP for s0, s1 in spans)

    cands = {math.floor((s0 - half) / OFFSET_STEP + 1e-6) * OFFSET_STEP for s0, _ in spans}
    cands |= {math.ceil((s1 + half) / OFFSET_STEP - 1e-6) * OFFSET_STEP for _, s1 in spans}
    below = [x for x in sorted(cands) if x < cur and free(x)]
    above = [x for x in sorted(cands) if x > cur and free(x)]
    spots = [f"cach_m = {trimmed(x)}" for x in below[-1:] + above[:1]]
    if spots:
        return "dời cửa tới " + " hoặc ".join(spots)
    left = max([s1 for s0, s1 in spans if (s0 + s1) / 2 < cur], default=0.0)
    right = min([s0 for s0, s1 in spans if (s0 + s1) / 2 >= cur], default=edge)
    gap = math.floor((right - left) / OFFSET_STEP + 1e-6) * OFFSET_STEP
    return (f"chỗ trống quanh cửa chỉ còn {metres(right - left)}: thu hẹp cửa xuống {trimmed(gap)} m, đặt tâm ở cach_m "
            f"= {trimmed((left + right) / 2)}, hoặc đặt cửa sang cạnh khác")


# ───────────────────────── công trình không phải nhà ở ─────────────────────────


def _levels(beams: list[Beam]) -> str:
    return ", ".join(dict.fromkeys(b.level for b in beams))


@rule("nhip_dam_cong_trinh", "ket_cau", "Nhịp dầm theo loại khung", "so_bo_ket_cau_cong_trinh", loai=FRAMED_BUILDINGS)
def beam_spans_by_frame(ctx: Context):
    name, warn, err = BEAM_LIMITS[ctx.style.frame]
    beams = built_beams(ctx)
    over = [b for b in beams if b.span > err + EPS]
    if over:
        top = max(over, key=lambda b: b.span)
        fix = f"{GRID_HINT} để chia nhịp" + (", hoặc dùng khung thép (phong_cach.goi = cong_nghiep)"
                                             if ctx.style.frame == "btct" else "")
        yield error(f"{len(over)} dầm {name} nhịp trên {trimmed(err)} m (lớn nhất {trimmed(top.span)} m, ở đỉnh tầng "
                    f"{_levels(over)}): quá nhịp hợp lý của dầm {name}; {fix}", *(b.id for b in over))
    big = [b for b in beams if warn + EPS < b.span <= err + EPS]
    if big:
        top = max(big, key=lambda b: b.span)
        if ctx.style.frame == "thep":
            size = f"tiết diện sơ bộ {ctx.elements[top.id].props.get('tiet_dien', '?')}"
        else:
            size = f"cao sơ bộ {round(top.depth * 1000)} mm"
        yield warning(f"{len(big)} dầm {name} nhịp trên {trimmed(warn)} m (lớn nhất {trimmed(top.span)} m, {size}, ở "
                      f"đỉnh tầng {_levels(big)}): nhịp lớn, cần kỹ sư tính; muốn giảm nhịp thì {GRID_HINT}",
                      *(b.id for b in big))


@rule("o_san_cong_trinh", "ket_cau", "Kích thước ô sàn theo loại khung", "so_bo_ket_cau_cong_trinh",
      loai=FRAMED_BUILDINGS)
def slab_panels_by_frame(ctx: Context):
    panels = [(p, s) for p in ctx.frame.panels if (s := panel_slab(ctx, p)) is not None]
    t = round(ctx.style.t_slab * 1000)
    for muc, lo, hi in (("loi", PANEL_ERR_CT, math.inf), ("canh_bao", PANEL_WARN_CT, PANEL_ERR_CT)):
        group = [(p, s) for p, s in panels if lo + EPS < p.spans[0] <= hi + EPS]
        if not group:
            continue
        short, long = max(p.spans for p, _ in group)
        slabs = list(dict.fromkeys(s for _, s in group))
        head = (f"{len(group)} ô sàn cạnh ngắn trên {trimmed(lo)} m (lớn nhất {trimmed(short)} × {trimmed(long)} m, ở "
                f"{', '.join(slabs)})")
        if muc == "loi":
            yield error(f"{head}: ô quá lớn cho sàn có dầm bốn cạnh; {GRID_HINT} để chia ô", *slabs)
        else:
            need = math.ceil(short / SLAB_RATIO / 0.005 - 1e-9) * 5
            yield warning(f"{head}: sàn dày {t} mm của mô hình mỏng so với nhịp; sơ bộ cần dày khoảng cạnh ngắn / "
                          f"{SLAB_RATIO} = {need} mm hoặc thêm dầm phụ chia ô, cần kỹ sư tính", *slabs)


def _beam_under(ctx: Context, x: float, y: float, level: str, beams: list[Beam]) -> Beam | None:
    """Dầm có dựng ở cao độ `level` mà cột tâm (x, y) đứng lên."""
    for b in beams:
        if b.level != level:
            continue
        d, s = seg_distance((x, y), b.a, b.b)
        if d <= b.width / 2 + 0.05 and -0.05 <= s <= math.dist(b.a, b.b) + 0.05:
            return b
    return None


@rule("cot_khong_do_cong_trinh", "ket_cau", "Cột không có cột đỡ (dầm chuyển)", "so_bo_ket_cau_cong_trinh",
      loai=FRAMED_BUILDINGS)
def transfer_columns(ctx: Context):
    beams = built_beams(ctx)
    on: dict[str, list[tuple[str, str]]] = {}
    off: dict[str, list[str]] = {}
    for c in ctx.frame.columns:
        for s in c.unsupported:
            below = ctx.bt.tang[ctx.bt.storey_index(s) - 1].id
            b = _beam_under(ctx, c.x, c.y, below, beams)
            if b is None:
                off.setdefault(s, []).append(c.id)
            else:
                on.setdefault(s, []).append((c.id, b.id))
    for s in [t.id for t in ctx.bt.tang]:
        if s in off:
            cols = off[s]
            yield error(f"tầng {s}: cột {', '.join(cols)} không có cột đỡ bên dưới và không đứng trên dầm nào của sàn "
                        "dưới (đứng giữa ô sàn); dời cạnh khối về đường lưới cột tầng dưới, hoặc khai thêm nhịp ở khối "
                        "dưới (nhip_x_m/nhip_y_m) để có cột đi qua chỗ này", *cols)
        if s in on:
            cols = [c for c, _ in on[s]]
            under = list(dict.fromkeys(b for _, b in on[s]))
            if s == ctx.bt.tang[-1].id:  # tum thang, phòng kỹ thuật trên mái: tải nhỏ, cách làm thường gặp
                yield hint(f"tầng {s} (tầng trên cùng): cột {', '.join(cols)} đặt lên dầm {', '.join(under)} của "
                           "sàn dưới, không có cột đỡ bên dưới; kỹ sư cần kiểm các dầm đỡ này", *cols, *under)
            else:
                yield warning(f"tầng {s}: cột {', '.join(cols)} không có cột đỡ bên dưới, đứng trên dầm "
                              f"{', '.join(under)} của sàn dưới; các dầm này thành dầm chuyển, cần kỹ sư tính",
                              *cols, *under)


@rule("dam_thap_thoat_nan", "ket_cau", "Khoảng trống dưới dầm trên đường thoát nạn", "qcvn06_3.3.6",
      loai=FRAMED_BUILDINGS)
def beam_headroom_escape(ctx: Context):
    low = [(b, beam_bottom(ctx, b) - ctx.bt.elevation(b.level, b.a)) for b in built_beams(ctx)]
    low = [(b, h) for b, h in low if h < HEADROOM - EPS]
    if low:
        b, h = min(low, key=lambda x: x[1])
        yield error(f"{len(low)} dầm thấp: dưới dầm chỉ còn {metres(h)} (thấp nhất {b.id}), thấp hơn "
                    f"{metres(HEADROOM)} chiều cao thông thủy của đường thoát nạn (QCVN 06 mục 3.3.6)",
                    *(x.id for x, _ in low))
