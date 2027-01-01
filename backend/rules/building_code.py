"""Luật quy chuẩn, tiêu chuẩn: cầu thang, lan can, mật độ xây dựng, ranh đất, phạm vi áp dụng."""

from __future__ import annotations

from backend.rules.base import NHA_O, Context, element_points, error, hint, rule, warning

# TCVN 13967:2024 mục 5.11
RISER_MIN, RISER_MAX, RISER_ADVISED = 0.05, 0.22, 0.19
TREAD_MIN = 0.25
STEP_RULE = (0.55, 0.70)  # 2 × cao bậc + rộng bậc
FLIGHT_MIN = 0.70
RAILING_MIN = 0.90
RAILING_GAP_MAX = 0.10

# QCVN 01:2021/BXD Bảng 2.8 (chưa xác nhận với văn bản gốc): diện tích lô (m²) → mật độ xây dựng tối đa (%)
DENSITY_TABLE = [(90.0, 100.0), (100.0, 90.0), (200.0, 70.0), (300.0, 60.0), (500.0, 50.0), (1000.0, 40.0)]

# TCVN 13967:2024 mục 1.3: phạm vi điều 9 (an toàn cháy)
MAX_STOREYS = 6
MAX_VOLUME = 5000.0


def _mm(v: float, limit: float | None = None) -> str:
    """Số mm để in; có `limit` thì thêm chữ số lẻ tới khi khác số giới hạn (tránh "250 mm nhỏ hơn 250 mm")."""
    x, d = v * 1000, 0
    while limit is not None and d < 2 and round(x, d) == round(limit * 1000, d):
        d += 1
    return f"{round(x)} mm" if d == 0 else f"{x:.{d}f} mm".replace(".", ",")


@rule("bac_thang", "quy_chuan", "Kích thước bậc thang", "tcvn13967_5.11", loai=NHA_O)
def stair_steps(ctx: Context):
    for e in ctx.model.by_class("IfcStair"):
        if "cao_bac_m" not in e.props:  # bậc tam cấp ngoài nhà không có thông số này
            continue
        r, t = float(e.props["cao_bac_m"]), float(e.props["rong_bac_m"])
        if not RISER_MIN <= r <= RISER_MAX:
            near = RISER_MAX if r > RISER_MAX else RISER_MIN
            yield error(f"{e.name} {e.id}: bậc cao {_mm(r, near)}, ngoài khoảng cho phép "
                        f"{_mm(RISER_MIN)}–{_mm(RISER_MAX)}", e.id)
        elif r > RISER_ADVISED + 1e-9:
            yield hint(f"{e.name} {e.id}: bậc cao {_mm(r, RISER_ADVISED)}, nên không quá {_mm(RISER_ADVISED)}", e.id)
        if t < TREAD_MIN - 1e-9:
            yield error(f"{e.name} {e.id}: mặt bậc rộng {_mm(t, TREAD_MIN)}, nhỏ hơn mức tối thiểu {_mm(TREAD_MIN)}; "
                        "cần phòng thang dài hơn", e.id)
        k = 2 * r + t
        if not STEP_RULE[0] - 1e-9 <= k <= STEP_RULE[1] + 1e-9:
            near = STEP_RULE[1] if k > STEP_RULE[1] else STEP_RULE[0]
            yield error(f"{e.name} {e.id}: 2 × cao bậc + rộng bậc = {_mm(k, near)}, ngoài khoảng "
                        f"{_mm(STEP_RULE[0])}–{_mm(STEP_RULE[1])}", e.id)


@rule("ve_thang", "quy_chuan", "Bề rộng vế thang và chiếu nghỉ", "tcvn13967_5.11", loai=NHA_O)
def stair_flights(ctx: Context):
    for e in ctx.model.by_class("IfcStair"):
        if "rong_ve_m" not in e.props:
            continue
        w = float(e.props["rong_ve_m"])
        if w < FLIGHT_MIN - 1e-9:
            yield error(f"{e.name} {e.id}: vế thang rộng {_mm(w, FLIGHT_MIN)}, nhỏ hơn mức tối thiểu "
                        f"{_mm(FLIGHT_MIN)}; cần phòng thang rộng hơn", e.id)
        landing = float(e.props.get("sau_chieu_nghi_m", w))
        if landing < w - 1e-9:
            yield error(f"{e.name} {e.id}: chiếu nghỉ sâu {_mm(landing)}, hẹp hơn vế thang {_mm(w)}", e.id)


@rule("lan_can", "quy_chuan", "Chiều cao và khe hở lan can", "tcvn13967_5.11", loai=NHA_O)
def railings(ctx: Context):
    for e in ctx.model.by_class("IfcRailing"):
        h = e.props.get("cao_m")
        if h is not None and float(h) < RAILING_MIN - 1e-9:
            yield error(f"{e.name} {e.id}: cao {_mm(float(h))}, thấp hơn mức tối thiểu {_mm(RAILING_MIN)}", e.id)
        gap = e.props.get("khe_ho_m")
        if gap is not None and float(gap) > RAILING_GAP_MAX + 1e-9:
            yield error(f"{e.name} {e.id}: khe hở giữa các con tiện {_mm(float(gap))}, lớn hơn mức tối đa "
                        f"{_mm(RAILING_GAP_MAX)}", e.id)


def max_density(site_area: float) -> float:
    """Mật độ xây dựng tối đa (%) theo diện tích lô, nội suy tuyến tính giữa các mốc của Bảng 2.8."""
    pts = DENSITY_TABLE
    if site_area <= pts[0][0]:
        return pts[0][1]
    for (a0, d0), (a1, d1) in zip(pts, pts[1:], strict=False):
        if site_area <= a1:
            return d0 + (d1 - d0) * (site_area - a0) / (a1 - a0)
    return pts[-1][1]


@rule("mat_do_xay_dung", "quy_chuan", "Mật độ xây dựng tối đa của lô đất", "qcvn01_2021_2.8", loai=NHA_O, ca_khu=True)
def density(ctx: Context):
    site = ctx.bt.khu_dat.rong_m * ctx.bt.khu_dat.dai_m
    built = ctx.footprint_area(ctx.bt.tang_1)
    pct = 100 * built / site
    limit = max_density(site)
    if pct > limit + 1e-6:
        yield warning(f"mật độ xây dựng {pct:.1f} % ({built:.1f} m² trên lô {site:.0f} m²), vượt mức tối đa "
                      f"{limit:.0f} % cho lô này; kiểm lại theo quy hoạch được duyệt của khu đất".replace(".", ","))


@rule("vuot_ranh_dat", "quy_chuan", "Mọi bộ phận nằm trong ranh đất", "nguyen_tac", ca_khu=True)
def site_boundary(ctx: Context):
    w, d = ctx.bt.khu_dat.rong_m, ctx.bt.khu_dat.dai_m
    tol = 1e-3
    for e in ctx.model.elements:
        pts = list(element_points(e))
        if not pts:
            continue
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        over = {"trái": -min(xs), "phải": max(xs) - w, "trước (phía đường)": -min(ys), "sau": max(ys) - d}
        sides = [f"{k} {v:.2f} m".replace(".", ",") for k, v in over.items() if v > tol]
        if sides:
            yield error(f"{e.name} {e.id} vượt ra ngoài ranh đất: {', '.join(sides)}", e.id)


@rule("pham_vi_ap_dung", "quy_chuan", "Nhà nằm trong phạm vi bộ luật kiểm được", "tcvn13967_1.3", loai=NHA_O)
def scope(ctx: Context):
    n = len(ctx.bt.tang)
    volume = sum(ctx.footprint_area(t.id) * t.cao_m for t in ctx.bt.tang)
    if n > MAX_STOREYS:
        yield warning(f"nhà {n} tầng: từ 7 tầng phải thiết kế an toàn cháy theo QCVN 06:2022/BXD, bộ luật này "
                      "chưa kiểm phần đó")
    if volume >= MAX_VOLUME:
        yield warning(f"khối tích khoảng {volume:.0f} m³ (từ 5 000 m³ trở lên): phải thiết kế an toàn cháy theo "
                      "QCVN 06:2022/BXD, bộ luật này chưa kiểm phần đó")
