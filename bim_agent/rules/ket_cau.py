"""Luật kết cấu sơ bộ trên khung tự sinh. Ngưỡng là kinh nghiệm chọn sơ bộ, không thay tính toán.

Nhà ở riêng lẻ: các luật gốc (khung BTCT nhà thấp tầng, xét mọi dầm và ô của khung). Công trình khác: luật
`*_cong_trinh` (làm thay luật nhà ở cùng việc) với ngưỡng theo loại khung, chỉ xét dầm và sàn thật sự được dựng, gom
phát hiện theo cả công trình; dầm thấp kiểm theo QCVN 06 mục 3.3.6 (đường thoát nạn).
"""

from __future__ import annotations

import math
from typing import get_args

from bim_agent.build.model import Extrusion
from bim_agent.design.check import rect
from bim_agent.design.schema import LoaiCongTrinh
from bim_agent.geometry.plan import Rect, point_in_loop
from bim_agent.rules.base import NHA_O, Context, canh_bao, element_points, goi_y, loi, rule, seg_distance
from bim_agent.structure.frame import Beam, Panel

BEAM_SPAN_WARN, BEAM_SPAN_ERR = 6.0, 8.0
PANEL_WARN, PANEL_ERR = 5.0, 6.0
CANTILEVER_WARN, CANTILEVER_ERR = 1.2, 1.5
HEADROOM = 2.0  # TCVN 13967:2024 mục 5.14; QCVN 06:2022 mục 3.3.6

CONG_TRINH = frozenset(get_args(LoaiCongTrinh)) - NHA_O
# loại khung → (tên, nhịp dầm cảnh báo, nhịp dầm lỗi), m
BEAM_LIMITS = {"btct": ("BTCT", 9.0, 12.0), "thep": ("thép", 12.0, 18.0), "go": ("gỗ", 6.0, 8.0)}
PANEL_WARN_CT, PANEL_ERR_CT = 6.0, 9.0
SLAB_RATIO = 40  # sàn hai phương có dầm bốn cạnh: dày sơ bộ ≈ cạnh ngắn / 40
GRID_HINT = "thêm đường lưới cột (nhip_x_m/nhip_y_m hoặc luoi_cot_m)"
EPS = 1e-9


def _m(v: float) -> str:
    return f"{v:.2f}".replace(".", ",") + " m"


def _n(v: float) -> str:
    """Số in kiểu Việt Nam, bỏ số 0 thừa: 7.5 → '7,5', 12.0 → '12', 11.78 → '11,78'."""
    return f"{v:.2f}".rstrip("0").rstrip(".").replace(".", ",")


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
    z = ctx.bt.top(p.level) - ctx.style.t_slab
    c = ((p.rect[0] + p.rect[2]) / 2, (p.rect[1] + p.rect[3]) / 2)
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
            yield loi(f"dầm {b.id} nhịp {_m(b.span)}, quá {_m(BEAM_SPAN_ERR)} cho khung BTCT nhà ở. Cột chỉ tự sinh ở "
                      "4 góc mỗi khối và dọc cạnh dài của khối (cách nhau ≤ 4,5 m), cạnh ngắn không có cột giữa; thêm "
                      "tường không thêm cột. Cách sửa: cạnh ngắn mỗi khối không quá 8 m; nhà sâu hoặc rộng hơn thì "
                      "ghép từ nhiều khối kề nhau và đặt tường ngăn dọc chỗ hai khối giáp nhau", b.id)
        elif b.span > BEAM_SPAN_WARN:
            yield canh_bao(f"dầm {b.id} nhịp {_m(b.span)} (cao sơ bộ {round(b.depth * 1000)} mm): nhịp lớn, cần kỹ sư "
                           "tính kỹ", b.id)


@rule("o_san", "ket_cau", "Kích thước ô sàn", "so_bo_ket_cau", loai=NHA_O)
def slab_panels(ctx: Context):
    for p in ctx.frame.panels:
        short, long = p.spans
        if short > PANEL_ERR:
            yield loi(f"ô sàn {p.id} {_m(short)} × {_m(long)}: cạnh ngắn quá lớn, cần thêm dầm chia ô", p.id)
        elif short > PANEL_WARN:
            yield canh_bao(f"ô sàn {p.id} {_m(short)} × {_m(long)}: cạnh ngắn lớn, sàn sẽ dày hơn mức thường", p.id)


@rule("cot_khong_do", "ket_cau", "Cột đi liên tục xuống móng", "so_bo_ket_cau", loai=NHA_O)
def unsupported_columns(ctx: Context):
    for c in ctx.frame.columns:
        if c.unsupported:
            floors = ", ".join(c.unsupported)
            yield loi(f"cột {c.id} ở tầng {floors} không có cột đỡ bên dưới (khối nhà bắt đầu từ tầng trên); cần dầm "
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
        if i == 0 or not b.co_san:
            continue
        r = rect(b.hcn)
        below = ctx.bt.tang[i - 1].id
        posts = [c for c in ctx.bt.cot if c.tang == below and r[0] <= c.x <= r[2] and r[1] <= c.y <= r[3]]
        if posts:
            continue  # có cột đỡ ở tầng dưới, không phải ban công đua
        d = _cantilever(r, ctx.footprint(b.tang))
        if d is None:
            yield loi(f"{b.ten} ({b.id}) không tựa vào cạnh nào của nhà và không có cột đỡ", b.id)
        elif d > CANTILEVER_ERR + 1e-9:
            yield loi(f"{b.ten} ({b.id}) đua {_m(d)} không có cột đỡ; quá {_m(CANTILEVER_ERR)} cần thêm cột hoặc "
                      "dầm công xôn do kỹ sư tính", b.id)
        elif d > CANTILEVER_WARN + 1e-9:
            yield canh_bao(f"{b.ten} ({b.id}) đua {_m(d)} không có cột đỡ; quá {_m(CANTILEVER_WARN)} cần dầm công xôn",
                           b.id)


@rule("cua_cat_dam", "ket_cau", "Cửa không cắt qua dầm", "so_bo_ket_cau")
def openings_under_beams(ctx: Context):
    t = ctx.style.t_ext
    beams = built_beams(ctx)
    for c in ctx.bt.cua:
        e = ctx.elements.get(c.id)
        if e is None or "tuong" not in e.props:  # cửa trên vách kính treo không có tường chủ
            continue
        w = ctx.wall_refs.get(str(e.props["tuong"]))
        if w is None:
            continue
        storey = w.storey
        top = ctx.bt.elevation(storey) + c.sill + c.cao_m
        u = w.u
        left = (-u[1], u[0])
        # đường tim tường: tường bao lấy từ mặt ngoài lùi vào nửa bề dày
        off = w.t / 2 if w.kind == "ngoai" else 0.0
        a = (w.a[0] + left[0] * off, w.a[1] + left[1] * off)
        b = (w.b[0] + left[0] * off, w.b[1] + left[1] * off)
        _, s_mid = seg_distance((e.origin[0], e.origin[1]), a, b)
        lo, hi = s_mid - c.rong_m / 2, s_mid + c.rong_m / 2
        for beam in beams:
            if beam.level != storey:
                continue
            d0, s0 = seg_distance(beam.a, a, b)
            d1, s1 = seg_distance(beam.b, a, b)
            if max(d0, d1) > t / 2 + 0.01 or min(hi, max(s0, s1)) - max(lo, min(s0, s1)) <= 1e-6:
                continue
            bottom = beam_bottom(ctx, beam)
            if top > bottom + 0.005:
                yield loi(f"cửa {c.id} lên tới cao độ {top:+.2f}, cắt qua dầm {beam.id} (đáy dầm {bottom:+.2f}); hạ "
                          f"đỉnh cửa ít nhất {round((top - bottom) * 1000)} mm hoặc đổi sang dầm bẹt".replace(".", ","),
                          c.id, beam.id)
                break


@rule("dam_thap", "ket_cau", "Khoảng trống dưới dầm", "tcvn13967_5.14", loai=NHA_O)
def beam_headroom(ctx: Context):
    for b in ctx.frame.beams:
        if b.level == "mong":
            continue
        clear = b.z_top - b.built_depth - ctx.bt.elevation(b.level)
        if clear < HEADROOM - 1e-9:
            yield loi(f"dưới dầm {b.id} chỉ còn {_m(clear)}, thấp hơn {_m(HEADROOM)}", b.id)


# ───────────────────────── công trình không phải nhà ở ─────────────────────────


def _levels(beams: list[Beam]) -> str:
    return ", ".join(dict.fromkeys(b.level for b in beams))


@rule("nhip_dam_cong_trinh", "ket_cau", "Nhịp dầm theo loại khung", "so_bo_ket_cau_cong_trinh", loai=CONG_TRINH,
      thay="nhip_dam")
def beam_spans_by_frame(ctx: Context):
    name, warn, err = BEAM_LIMITS[ctx.style.frame]
    beams = built_beams(ctx)
    over = [b for b in beams if b.span > err + EPS]
    if over:
        top = max(over, key=lambda b: b.span)
        fix = f"{GRID_HINT} để chia nhịp" + (", hoặc dùng khung thép (phong_cach.goi = cong_nghiep)"
                                             if ctx.style.frame == "btct" else "")
        yield loi(f"{len(over)} dầm {name} nhịp trên {_n(err)} m (lớn nhất {_n(top.span)} m, ở đỉnh tầng "
                  f"{_levels(over)}): quá nhịp hợp lý của dầm {name}; {fix}", *(b.id for b in over))
    big = [b for b in beams if warn + EPS < b.span <= err + EPS]
    if big:
        top = max(big, key=lambda b: b.span)
        if ctx.style.frame == "thep":
            size = f"tiết diện sơ bộ {ctx.elements[top.id].props.get('tiet_dien', '?')}"
        else:
            size = f"cao sơ bộ {round(top.depth * 1000)} mm"
        yield canh_bao(f"{len(big)} dầm {name} nhịp trên {_n(warn)} m (lớn nhất {_n(top.span)} m, {size}, ở đỉnh tầng "
                       f"{_levels(big)}): nhịp lớn, cần kỹ sư tính; muốn giảm nhịp thì {GRID_HINT}",
                       *(b.id for b in big))


@rule("o_san_cong_trinh", "ket_cau", "Kích thước ô sàn theo loại khung", "so_bo_ket_cau_cong_trinh",
      loai=CONG_TRINH, thay="o_san")
def slab_panels_by_frame(ctx: Context):
    panels = [(p, s) for p in ctx.frame.panels if (s := panel_slab(ctx, p)) is not None]
    t = round(ctx.style.t_slab * 1000)
    for muc, lo, hi in (("loi", PANEL_ERR_CT, math.inf), ("canh_bao", PANEL_WARN_CT, PANEL_ERR_CT)):
        group = [(p, s) for p, s in panels if lo + EPS < p.spans[0] <= hi + EPS]
        if not group:
            continue
        short, long = max(p.spans for p, _ in group)
        slabs = list(dict.fromkeys(s for _, s in group))
        head = (f"{len(group)} ô sàn cạnh ngắn trên {_n(lo)} m (lớn nhất {_n(short)} × {_n(long)} m, ở "
                f"{', '.join(slabs)})")
        if muc == "loi":
            yield loi(f"{head}: ô quá lớn cho sàn có dầm bốn cạnh; {GRID_HINT} để chia ô", *slabs)
        else:
            need = math.ceil(short / SLAB_RATIO / 0.005 - 1e-9) * 5
            yield canh_bao(f"{head}: sàn dày {t} mm của mô hình mỏng so với nhịp; sơ bộ cần dày khoảng cạnh ngắn / "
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
      loai=CONG_TRINH, thay="cot_khong_do")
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
            yield loi(f"tầng {s}: cột {', '.join(cols)} không có cột đỡ bên dưới và không đứng trên dầm nào của sàn "
                      "dưới (đứng giữa ô sàn); dời cạnh khối về đường lưới cột tầng dưới, hoặc khai thêm nhịp ở khối "
                      "dưới (nhip_x_m/nhip_y_m) để có cột đi qua chỗ này", *cols)
        if s in on:
            cols = [c for c, _ in on[s]]
            under = list(dict.fromkeys(b for _, b in on[s]))
            if s == ctx.bt.tang[-1].id:  # tum thang, phòng kỹ thuật trên mái: tải nhỏ, cách làm thường gặp
                yield goi_y(f"tầng {s} (tầng trên cùng): cột {', '.join(cols)} đặt lên dầm {', '.join(under)} của "
                            "sàn dưới, không có cột đỡ bên dưới; kỹ sư cần kiểm các dầm đỡ này", *cols, *under)
            else:
                yield canh_bao(f"tầng {s}: cột {', '.join(cols)} không có cột đỡ bên dưới, đứng trên dầm "
                               f"{', '.join(under)} của sàn dưới; các dầm này thành dầm chuyển, cần kỹ sư tính",
                               *cols, *under)


@rule("dam_thap_thoat_nan", "ket_cau", "Khoảng trống dưới dầm trên đường thoát nạn", "qcvn06_3.3.6",
      loai=CONG_TRINH, thay="dam_thap")
def beam_headroom_escape(ctx: Context):
    low = [(b, beam_bottom(ctx, b) - ctx.bt.elevation(b.level)) for b in built_beams(ctx)]
    low = [(b, h) for b, h in low if h < HEADROOM - EPS]
    if low:
        b, h = min(low, key=lambda x: x[1])
        yield loi(f"{len(low)} dầm thấp: dưới dầm chỉ còn {_m(h)} (thấp nhất {b.id}), thấp hơn {_m(HEADROOM)} chiều "
                  "cao thông thủy của đường thoát nạn (QCVN 06 mục 3.3.6)", *(x.id for x, _ in low))
