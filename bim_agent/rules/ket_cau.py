"""Luật kết cấu sơ bộ trên khung BTCT tự sinh. Ngưỡng là kinh nghiệm chọn sơ bộ, không thay tính toán."""

from __future__ import annotations

from bim_agent.design.check import rect
from bim_agent.geometry.plan import Rect
from bim_agent.rules.base import Context, canh_bao, loi, rule, seg_distance

BEAM_SPAN_WARN, BEAM_SPAN_ERR = 6.0, 8.0
PANEL_WARN, PANEL_ERR = 5.0, 6.0
CANTILEVER_WARN, CANTILEVER_ERR = 1.2, 1.5
HEADROOM = 2.0  # TCVN 13967:2024 mục 5.14


def _m(v: float) -> str:
    return f"{v:.2f}".replace(".", ",") + " m"


@rule("nhip_dam", "ket_cau", "Nhịp dầm", "so_bo_ket_cau", chi_nha_o=True)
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


@rule("o_san", "ket_cau", "Kích thước ô sàn", "so_bo_ket_cau", chi_nha_o=True)
def slab_panels(ctx: Context):
    for p in ctx.frame.panels:
        short, long = p.spans
        if short > PANEL_ERR:
            yield loi(f"ô sàn {p.id} {_m(short)} × {_m(long)}: cạnh ngắn quá lớn, cần thêm dầm chia ô", p.id)
        elif short > PANEL_WARN:
            yield canh_bao(f"ô sàn {p.id} {_m(short)} × {_m(long)}: cạnh ngắn lớn, sàn sẽ dày hơn mức thường", p.id)


@rule("cot_khong_do", "ket_cau", "Cột đi liên tục xuống móng", "so_bo_ket_cau", chi_nha_o=True)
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


@rule("ban_cong_dua", "ket_cau", "Độ đua ban công", "so_bo_ket_cau", chi_nha_o=True)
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


@rule("cua_cat_dam", "ket_cau", "Cửa không cắt qua dầm", "so_bo_ket_cau", chi_nha_o=True)
def openings_under_beams(ctx: Context):
    t = ctx.style.t_ext
    for c in ctx.bt.cua:
        e = ctx.elements.get(c.id)
        if e is None:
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
        for beam in ctx.frame.beams:
            if beam.level != storey:
                continue
            d0, s0 = seg_distance(beam.a, a, b)
            d1, s1 = seg_distance(beam.b, a, b)
            if max(d0, d1) > t / 2 + 0.01 or min(hi, max(s0, s1)) - max(lo, min(s0, s1)) <= 1e-6:
                continue
            bottom = beam.z_top - beam.built_depth
            if top > bottom + 0.005:
                yield loi(f"cửa {c.id} lên tới cao độ {top:+.2f}, cắt qua dầm {beam.id} (đáy dầm {bottom:+.2f}); hạ "
                          f"đỉnh cửa ít nhất {round((top - bottom) * 1000)} mm hoặc đổi sang dầm bẹt".replace(".", ","),
                          c.id, beam.id)
                break


@rule("dam_thap", "ket_cau", "Khoảng trống dưới dầm", "tcvn13967_5.14", chi_nha_o=True)
def beam_headroom(ctx: Context):
    for b in ctx.frame.beams:
        if b.level == "mong":
            continue
        clear = b.z_top - b.built_depth - ctx.bt.elevation(b.level)
        if clear < HEADROOM - 1e-9:
            yield loi(f"dưới dầm {b.id} chỉ còn {_m(clear)}, thấp hơn {_m(HEADROOM)}", b.id)
