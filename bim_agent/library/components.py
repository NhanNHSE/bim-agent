"""Thư viện cấu kiện: sinh hình học chi tiết từ vài thông số.

Mỗi hàm trả danh sách (lưới, vai trò). Vai trò ('khung_cua', 'kinh', 'canh_cua', 'phao', 'cot', 'lan_can', …)
được gói phong cách đổi thành vật liệu cụ thể.

Hệ toạ độ cục bộ của cửa: x dọc tường, y vào trong tường (y = 0 là mặt ngoài), z lên (z = 0 là chân lỗ cửa),
gốc ở giữa chân lỗ cửa. Cột và con tiện: gốc ở tâm chân cột.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from bim_agent.geometry.mesh import P2, Frame, Mesh, arc_points, arch_outline, box, extrude, revolve, sweep

Parts = list[tuple[Mesh, str]]

WALL_PLANE = Frame((0.0, 0.0, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0))  # pháp tuyến (0, −1, 0): hướng ra ngoài
GROUND_PLANE = Frame()

# Mẫu cửa: độ cao vòm theo bề rộng (None = bán nguyệt, 0 = chữ nhật)
WINDOW_TEMPLATES: dict[str, float | None] = {
    "vom": None, "vom_thap": 0.22, "chu_nhat": 0.0,
    "mat_kinh": 0.0,  # vách kính khổ lớn chia ô (mặt tiền cửa hàng, sảnh), bệ mặc định 0
}
DOOR_TEMPLATES: dict[str, tuple[str, float | None]] = {
    "vom_go": ("go", None),  # cửa chính gỗ 2 cánh, ô kính vòm phía trên
    "go": ("go", 0.0),  # cửa gỗ pano trong nhà
    "kinh": ("kinh", 0.0),  # cửa kính khung, ra ban công
    "vom_kinh": ("kinh", None),
    "thang_may": ("thep", 0.0),  # cửa thang máy: hai cánh lùa thép không gỉ
    "buc_ban": ("go", 0.0),  # cửa bức bàn: nhiều cánh gỗ hẹp ghép kín cả gian (chùa, đình)
    "cuon": ("cuon", 0.0),  # cửa cuốn thép khổ lớn (nhà xưởng, gara): lá cuốn, ray dẫn hai bên, hộp cuốn trên đầu
}


def rise_of(width: float, ratio: float | None) -> float:
    if ratio is None:
        return width / 2
    return width * ratio


def opening_outline(width: float, height: float, rise: float) -> list[P2]:
    return arch_outline(width, height, rise)


def bar(p0: P2, p1: P2, width: float, y0: float, y1: float) -> Mesh:
    """Thanh thẳng trong mặt phẳng tường (x, z) từ p0 tới p1, bề rộng width, dày từ y0 tới y1."""
    dx, dz = p1[0] - p0[0], p1[1] - p0[1]
    length = math.hypot(dx, dz)
    nx, nz = -dz / length * width / 2, dx / length * width / 2
    quad = [(p0[0] - nx, p0[1] - nz), (p1[0] - nx, p1[1] - nz), (p1[0] + nx, p1[1] + nz), (p0[0] + nx, p0[1] + nz)]
    return extrude(quad, WALL_PLANE, -y1, -y0)


def _rect(x0: float, z0: float, x1: float, z1: float) -> list[P2]:
    return [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]


def _frame_profile(width: float, y0: float, y1: float) -> list[P2]:
    """Mặt cắt thanh khung: nằm phía trong đường bao (o âm), sâu từ y0 tới y1 vào tường."""
    return [(-width, -y1), (0.0, -y1), (0.0, -y0), (-width, -y0)]


def glazed_unit(width: float, height: float, rise: float, setback: float = 0.05, frame_w: float = 0.07,
                depth: float = 0.07) -> Parts:
    """Cửa sổ (hoặc cửa đi kính): khung bao, hai cánh có khung riêng và đố ngang, ô kính vòm có nan quạt."""
    s, d, f = setback, depth, frame_w
    half = width / 2
    spring = height - rise
    parts: Parts = [(sweep(_frame_profile(f, s, s + d), arch_outline(width, height, rise), True, WALL_PLANE),
                     "khung_cua")]
    leaf_top = spring - 0.03 if rise > 0 else height - f
    if rise > 0:
        parts.append((box(-half + f, s, spring - 0.03, half - f, s + d, spring + 0.03).rounded(), "khung_cua"))
        r_in = math.hypot(half - f, 0) if rise >= half - 1e-9 else None
        for ang in (45.0, 90.0, 135.0):
            a = math.radians(ang)
            reach = r_in if r_in is not None else _segment_reach(half - f, rise - f, a)
            p1 = (reach * math.cos(a), spring + reach * math.sin(a))
            parts.append((bar((0.0, spring), p1, 0.025, s + 0.015, s + d - 0.015), "khung_cua"))
    # hai cánh
    sash = 0.045
    for x0, x1 in ((-half + f, 0.0), (0.0, half - f)):
        outline = _rect(x0, f, x1, leaf_top)
        parts.append((sweep(_frame_profile(sash, s + 0.01, s + d - 0.01), outline, True, WALL_PLANE), "khung_cua"))
        zm = (f + leaf_top) / 2
        parts.append((box(x0 + sash, s + 0.02, zm - 0.012, x1 - sash, s + d - 0.02, zm + 0.012).rounded(), "khung_cua"))
    inner = [(u, v + f) for u, v in arch_outline(width - 2 * f, height - 2 * f, max(rise - f, 0.0) if rise else 0.0)]
    parts.append((extrude(inner, WALL_PLANE, -(s + d / 2 + 0.004), -(s + d / 2 - 0.004)), "kinh"))
    return parts


STOREFRONT_PANE = 1.5  # bề rộng ô kính tối đa của mặt kính
STOREFRONT_TRANSOM = 3.0  # mặt kính cao hơn mức này thì có đố ngang
STOREFRONT_TRANSOM_Z = 2.4  # cao độ đố ngang (ngang đầu cửa đi)


def storefront(width: float, height: float, setback: float = 0.05, frame_w: float = 0.06,
               depth: float = 0.1) -> Parts:
    """Vách kính khổ lớn: khung bao, đố đứng chia đều để ô kính rộng không quá 1,5 m, đố ngang ở 2,4 m khi cao trên
    3 m; mỗi ô một tấm kính."""
    s, d, f = setback, depth, frame_w
    half = width / 2
    parts: Parts = [(sweep(_frame_profile(f, s, s + d), arch_outline(width, height, 0.0), True, WALL_PLANE),
                     "khung_cua")]
    n = max(1, math.ceil((width - 2 * f) / STOREFRONT_PANE - 1e-9))
    xs = [-half + f + (width - 2 * f) * k / n for k in range(n + 1)]
    m = 0.05  # bề rộng đố
    for x in xs[1:-1]:
        parts.append((box(x - m / 2, s, f, x + m / 2, s + d, height - f).rounded(), "khung_cua"))
    rows = [(f, height - f)]
    if height > STOREFRONT_TRANSOM:
        zt = STOREFRONT_TRANSOM_Z
        parts.append((box(-half + f, s, zt - m / 2, half - f, s + d, zt + m / 2).rounded(), "khung_cua"))
        rows = [(f, zt - m / 2), (zt + m / 2, height - f)]
    yg = s + d / 2
    for a, b in zip(xs, xs[1:], strict=False):
        x0 = a + (0 if a == xs[0] else m / 2)
        x1 = b - (0 if b == xs[-1] else m / 2)
        for z0, z1 in rows:
            parts.append((extrude(_rect(x0, z0, x1, z1), WALL_PLANE, -(yg + 0.005), -(yg - 0.005)), "kinh"))
    return parts


def lift_door(width: float, height: float, wall_t: float) -> Parts:
    """Cửa thang máy: khung bao thép không gỉ ốp kín bề dày tường, hai cánh lùa phẳng."""
    f = 0.06
    half = width / 2
    path = [(half, 0.0), (half, height), (-half, height), (-half, 0.0)]
    parts: Parts = [(sweep(_frame_profile(f, -0.01, wall_t + 0.01), path, False, WALL_PLANE), "thang_may")]
    ym, lt = wall_t / 2, 0.04
    for x0, x1 in ((-half + f, -0.003), (0.003, half - f)):
        parts.append((box(x0, ym - lt / 2, 0.01, x1, ym + lt / 2, height - f).rounded(), "thang_may"))
    return parts


ROLLER_SLAT = 0.1  # bước lá cuốn


def roller_door(width: float, height: float, wall_t: float) -> Parts:
    """Cửa cuốn thép: các lá cuốn nằm ngang ghép kín lỗ (lùi 0,1 m sau mặt ngoài), thanh đáy, hai ray dẫn ở hai mép
    lỗ phía trong, hộp cuốn tròn phía trên lỗ ở mặt trong tường."""
    half = width / 2
    y0, y1 = 0.08, 0.11
    parts: Parts = []
    n = max(1, round((height - 0.12) / ROLLER_SLAT))
    step = (height - 0.12) / n
    slats = Mesh()
    for k in range(n):  # lá cuốn: mỗi lá hơi nhô ở giữa để thấy nếp
        z = 0.12 + k * step
        slats.add(box(-half, y0, z + 0.004, half, y1, z + step - 0.004))
        slats.add(box(-half, y0 - 0.012, z + step * 0.35, half, y0, z + step * 0.65))
    parts.append((slats, "cua_cuon"))
    parts.append((box(-half, y0 - 0.02, 0.0, half, y1 + 0.02, 0.12).rounded(), "lan_can_thep"))  # thanh đáy
    for x0, x1 in ((-half - 0.1, -half + 0.02), (half - 0.02, half + 0.1)):  # ray dẫn
        parts.append((box(x0, wall_t, 0.0, x1, wall_t + 0.12, height + 0.15).rounded(), "lan_can_thep"))
    r = 0.3  # hộp cuốn: lăng trụ 8 cạnh nằm ngang phía trên lỗ, mặt trong tường
    yc, zc = wall_t + r, height + r + 0.05
    ring = [(round(r * math.cos(math.pi / 8 + k * math.pi / 4), 6),
             round(r * math.sin(math.pi / 8 + k * math.pi / 4), 6)) for k in range(8)]
    plane = Frame((-half - 0.1, yc, zc), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))  # pháp tuyến +x: dọc bề rộng lỗ
    parts.append((extrude(ring, plane, 0.0, width + 0.2), "cua_cuon"))
    return parts


def lift_cabin(x0: float, y0: float, x1: float, y1: float, z0: float, height: float = 2.4) -> Parts:
    """Cabin thang máy (khối hộp) trong giếng thang, chừa khe 0,1 m mỗi bên."""
    g = 0.1
    return [(box(x0 + g, y0 + g, z0, x1 - g, y1 - g, z0 + height), "thang_may")]


def _segment_reach(half: float, rise: float, angle: float) -> float:
    """Khoảng từ tâm chân vòm (0, spring) tới cung vòm thấp theo góc `angle`."""
    radius = (half * half + rise * rise) / (2 * rise)
    cy = rise - radius  # tâm cung, so với chân vòm
    # giải |(t cos a, t sin a) − (0, cy)| = radius, lấy nghiệm dương
    b = -2 * cy * math.sin(angle)
    c = cy * cy - radius * radius
    return (-b + math.sqrt(b * b - 4 * c)) / 2


def wood_door(width: float, height: float, rise: float, wall_t: float, exterior: bool) -> Parts:
    """Cửa gỗ: khung không có thanh dưới, cánh pano nổi; có vòm thì thêm ô kính vòm nan quạt."""
    f = 0.08 if exterior else 0.05
    if exterior:
        y0, y1 = 0.05, 0.15
    else:
        y0, y1 = -0.01, wall_t + 0.01
    half = width / 2
    spring = height - rise
    path = [(half, 0.0), *(arc_points(half, spring, rise)[:-1] if rise > 0 else [(half, height)]),
            *([(-half, spring)] if rise > 0 else [(-half, height)]), (-half, 0.0)]
    parts: Parts = [(sweep(_frame_profile(f, y0, y1), path, False, WALL_PLANE), "canh_cua")]
    leaf_top = (spring - 0.04) if rise > 0 else height - f
    if rise > 0:
        parts.append((box(-half + f, y0, spring - 0.04, half - f, y1, spring + 0.04).rounded(), "canh_cua"))
        for ang in (45.0, 90.0, 135.0):
            a = math.radians(ang)
            p1 = ((half - f) * math.cos(a), spring + (half - f) * math.sin(a))
            parts.append((bar((0.0, spring), p1, 0.03, y0 + 0.02, y1 - 0.02), "canh_cua"))
        inner = [(u, v) for u, v in arc_points(half - f, spring + 0.04, rise - f - 0.04)]
        fan = [(half - f, spring + 0.04), *inner[1:-1], (-(half - f), spring + 0.04)]
        ym = (y0 + y1) / 2
        parts.append((extrude(fan, WALL_PLANE, -(ym + 0.004), -(ym - 0.004)), "kinh"))
    lt = 0.045
    ym = (y0 + y1) / 2
    leaves = [(-half + f, -0.004), (0.004, half - f)] if width >= 1.2 else [(-half + f, half - f)]
    for x0, x1 in leaves:
        parts.append((box(x0, ym - lt / 2, 0.01, x1, ym + lt / 2, leaf_top).rounded(), "canh_cua"))
        lw = x1 - x0
        for z0, z1 in ((0.15, leaf_top * 0.42), (leaf_top * 0.48, leaf_top - 0.15)):
            for face in (-1, 1) if not exterior else (-1,):
                yy = ym + face * lt / 2
                parts.append((box(x0 + lw * 0.16, min(yy, yy + face * 0.015), z0, x1 - lw * 0.16,
                                  max(yy, yy + face * 0.015), z1).rounded(), "canh_cua"))
    return parts


BUC_BAN_LEAF = 0.8  # bề rộng một cánh cửa bức bàn


def panel_door(width: float, height: float, wall_t: float, exterior: bool) -> Parts:
    """Cửa bức bàn: khung gỗ, các cánh hẹp ghép kín cả lỗ cửa; mỗi cánh có khung, phần trên là song gỗ đứng trên nền
    ván lùi vào, phần dưới là ván pano nổi."""
    f = 0.08
    y0, y1 = (0.05, 0.17) if exterior else (-0.01, wall_t + 0.01)
    half = width / 2
    path = [(half, 0.0), (half, height), (-half, height), (-half, 0.0)]
    parts: Parts = [(sweep(_frame_profile(f, y0, y1), path, False, WALL_PLANE), "canh_cua")]
    ym, lt = (y0 + y1) / 2, 0.05
    n = max(2, round((width - 2 * f) / BUC_BAN_LEAF))
    lw = (width - 2 * f) / n
    top = height - f
    for k in range(n):
        x0, x1 = -half + f + k * lw, -half + f + (k + 1) * lw
        st = 0.05  # khung cánh
        parts.append((box(x0, ym - 0.012, 0.01, x1, ym + 0.012, top).rounded(), "canh_cua"))  # ván nền
        for xa, xb in ((x0, x0 + st), (x1 - st, x1)):
            parts.append((box(xa, ym - lt / 2, 0.01, xb, ym + lt / 2, top).rounded(), "canh_cua"))
        split = top * 0.42
        for za, zb in ((0.01, 0.12), (split - 0.03, split + 0.03), (top - 0.08, top)):
            parts.append((box(x0, ym - lt / 2, za, x1, ym + lt / 2, zb).rounded(), "canh_cua"))
        # song đứng phần trên (mặt ngoài), ván pano nổi phần dưới
        bars = max(3, int((lw - 2 * st) / 0.07))
        for j in range(bars):
            xc = x0 + st + (j + 0.5) * (lw - 2 * st) / bars
            parts.append((box(xc - 0.012, ym - lt / 2 - 0.005, split + 0.03, xc + 0.012, ym - 0.012,
                              top - 0.08).rounded(), "canh_cua"))
        parts.append((box(x0 + st + 0.04, ym - lt / 2 - 0.012, 0.2, x1 - st - 0.04, ym - lt / 2, split - 0.1).rounded(),
                      "canh_cua"))
    return parts


def surround(width: float, height: float, rise: float, profile: Sequence[P2], sill: bool) -> Parts:
    """Chỉ cửa: phào chạy quanh lỗ cửa ở mặt ngoài tường, bậu cửa sổ và đá khoá đỉnh vòm."""
    half = width / 2
    spring = height - rise
    path = [(half, 0.0)]
    path += arc_points(half, spring, rise)[:-1] if rise > 0 else [(half, height)]
    path += [(-half, spring) if rise > 0 else (-half, height), (-half, 0.0)]
    parts: Parts = [(sweep(profile, path, False, WALL_PLANE), "phao")]
    if sill:
        parts.append((box(-half - 0.1, -0.06, -0.06, half + 0.1, 0.06, 0.0).rounded(), "phao"))
    if rise > 0:
        parts.append((extrude([(-0.07, height - 0.03), (0.07, height - 0.03), (0.09, height + 0.17),
                               (-0.09, height + 0.17)], WALL_PLANE, 0.0, 0.075), "phao"))
    return parts


# ───────────────────────────── cột, con tiện, lan can ─────────────────────────────


def classical_column(diameter: float, height: float, segments: int = 24) -> Parts:
    """Cột tròn tân cổ điển: đế vuông, chân tròn, thân thu nhỏ dần, cổ cột, mũ loe, tấm đỉnh vuông."""
    d, h = diameter, height
    base, top = 0.12, 0.1
    prof = [
        (0.0, base), (0.6 * d, base), (0.6 * d, base + 0.04), (0.56 * d, base + 0.08), (0.52 * d, base + 0.11),
        (0.5 * d, base + 0.13), (0.49 * d, h * 0.35), (0.43 * d, h - top - 0.22), (0.47 * d, h - top - 0.21),
        (0.47 * d, h - top - 0.18), (0.43 * d, h - top - 0.17), (0.44 * d, h - top - 0.12), (0.52 * d, h - top - 0.07),
        (0.6 * d, h - top - 0.02), (0.6 * d, h - top), (0.0, h - top),
    ]
    s = 0.65 * d
    return [
        (box(-s, -s, 0.0, s, s, base), "cot"),
        (revolve(prof, segments).rounded(), "cot"),
        (box(-s, -s, h - top, s, s, h), "cot"),
    ]


CHAN_TANG = 1.7  # cạnh chân tảng / đường kính cột
CHAN_TANG_H = 0.16


def wood_column(diameter: float, height: float, segments: int = 20) -> Parts:
    """Cột gỗ tròn kê chân tảng đá: chân tảng vuông có mặt tròn nổi, thân cột phình nhẹ ở 1/3 dưới, thu nhỏ lên
    đỉnh."""
    d, h = diameter, height
    s = CHAN_TANG * d / 2
    z0 = CHAN_TANG_H + 0.05
    prof = [(0.0, CHAN_TANG_H), (0.62 * d, CHAN_TANG_H), (0.6 * d, z0 - 0.02), (0.52 * d, z0), (0.0, z0)]
    shaft = [(0.0, z0), (0.47 * d, z0), (0.5 * d, z0 + 0.3 * (h - z0)), (0.46 * d, z0 + 0.75 * (h - z0)),
             (0.42 * d, h), (0.0, h)]
    return [
        (box(-s, -s, 0.0, s, s, CHAN_TANG_H), "chan_tang"),
        (revolve(prof, segments).rounded(), "chan_tang"),
        (revolve(shaft, segments).rounded(), "khung_go"),
    ]


def square_column(width: float, height: float) -> Parts:
    """Cột vuông: đế hai cấp, thân vuông, mũ hai cấp (trang trí giản dị cho trường học, nhà công cộng)."""
    w, h = width, height
    base, step = 0.1, 0.06
    a, b = 0.65 * w, 0.58 * w
    return [
        (box(-a, -a, 0.0, a, a, base), "cot"),
        (box(-b, -b, base, b, b, base + step), "cot"),
        (box(-w / 2, -w / 2, base + step, w / 2, w / 2, h - base - step), "cot"),
        (box(-b, -b, h - base - step, b, b, h - base), "cot"),
        (box(-a, -a, h - base, a, a, h), "cot"),
    ]


def baluster(height: float, segments: int = 12) -> Mesh:
    """Con tiện: khối vuông ở hai đầu, thân tiện hình bình."""
    blk_b, blk_t = 0.06, 0.05
    L = height - blk_b - blk_t
    fr = [(0.045, 0.0), (0.036, 0.04), (0.042, 0.08), (0.056, 0.25), (0.062, 0.4), (0.052, 0.55), (0.032, 0.74),
          (BALUSTER_NECK_R, 0.82), (0.036, 0.88), (0.03, 0.94), (0.042, 1.0)]
    prof = [(0.0, blk_b)] + [(r, blk_b + z * L) for r, z in fr] + [(0.0, blk_b + L)]
    m = box(-0.055, -0.055, 0.0, 0.055, 0.055, blk_b)
    m.add(revolve(prof, segments))
    m.add(box(-0.05, -0.05, height - blk_t, 0.05, 0.05, height))
    return m.rounded()


BALUSTER_NECK_R = 0.026  # bán kính chỗ thắt nhỏ nhất của thân con tiện
BALUSTER_STEP = 0.12  # khoảng cách tâm tối đa giữa hai con tiện


def baluster_clear_gap(step: float = BALUSTER_STEP) -> float:
    """Khe hở lớn nhất của lan can con tiện: giữa mặt trụ và chỗ thắt của con tiện đầu tiên (lớn hơn khe giữa
    hai con tiện liền nhau)."""
    return round(step - BALUSTER_NECK_R, 4)


def balustrade(path: Sequence[P2], height: float, z0: float = 0.0, max_gap: float = BALUSTER_STEP) -> Parts:
    """Lan can con tiện dọc đường gấp khúc trên mặt bằng: trụ ở hai đầu và mỗi góc, gờ dưới, tay vịn trên.

    Toạ độ đầu vào/đầu ra là toạ độ của cấu kiện (gốc tuỳ người gọi), z0 là cao độ chân lan can.
    """
    post, cap = 0.22, 0.28
    rail_b, rail_t = 0.12, 0.1
    parts: Parts = []
    for p in _posts(path, 2.4):
        parts.append((box(p[0] - post / 2, p[1] - post / 2, z0, p[0] + post / 2, p[1] + post / 2, z0 + height - 0.06),
                      "lan_can"))
        parts.append((box(p[0] - cap / 2, p[1] - cap / 2, z0 + height - 0.06, p[0] + cap / 2, p[1] + cap / 2,
                          z0 + height), "lan_can"))
    plane = Frame((0.0, 0.0, z0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    bal_h = height - rail_b - rail_t
    bal = baluster(bal_h)
    for a, b in _runs(_posts(path, 2.4)):
        length = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        a2 = (a[0] + ux * post / 2, a[1] + uy * post / 2)
        b2 = (b[0] - ux * post / 2, b[1] - uy * post / 2)
        parts.append((sweep([(-0.08, 0.0), (0.08, 0.0), (0.08, rail_b), (-0.08, rail_b)], [a2, b2], False, plane),
                      "lan_can"))
        top_prof = [(-0.09, height - rail_t), (0.09, height - rail_t), (0.09, height - 0.04), (0.06, height),
                    (-0.06, height), (-0.09, height - 0.04)]
        parts.append((sweep(top_prof, [a2, b2], False, plane), "lan_can"))
        clear = length - post
        n = max(1, math.ceil(clear / max_gap) - 1)
        step = clear / (n + 1)
        ang = math.atan2(uy, ux)
        for k in range(1, n + 1):
            cx, cy = a2[0] + ux * step * k, a2[1] + uy * step * k
            parts.append((_rotate_z(bal, ang).moved(cx, cy, z0 + rail_b), "lan_can"))
    return parts


STEEL_POST = 0.05  # trụ thép hộp 50 × 50
STEEL_BAR = 0.02  # song đứng thép vuông 20 × 20
STEEL_STEP = 0.11  # khoảng tâm tối đa giữa hai song (kể cả từ mặt trụ tới tâm song đầu tiên)
STEEL_POST_SPAN = 2.0  # khoảng trụ tối đa


def steel_railing_gap() -> float:
    """Khe hở lớn nhất của lan can song thép: giữa mặt trụ và song đầu tiên (lớn hơn khe giữa hai song)."""
    return round(STEEL_STEP - STEEL_BAR / 2, 4)


def steel_railing(path: Sequence[P2], height: float, z0: float = 0.0) -> Parts:
    """Lan can song thép dọc đường gấp khúc: trụ hộp ở hai đầu, mỗi góc và cách nhau ≤ 2 m, tay vịn liền, thanh dưới
    cách sàn 6 cm, song đứng giữa các trụ."""
    post, bar = STEEL_POST, STEEL_BAR
    rail_h, rail_w = 0.05, 0.06
    bottom = (0.06, 0.1)  # thanh dưới: từ 6 tới 10 cm
    top = height - rail_h
    plane = Frame((0.0, 0.0, z0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    parts: Parts = [(sweep([(-rail_w / 2, top), (rail_w / 2, top), (rail_w / 2, height), (-rail_w / 2, height)],
                           list(path), False, plane), "lan_can_thep")]
    posts = _posts(path, STEEL_POST_SPAN)
    for p in posts:
        parts.append((box(p[0] - post / 2, p[1] - post / 2, z0, p[0] + post / 2, p[1] + post / 2, z0 + top),
                      "lan_can_thep"))
    for a, b in _runs(posts):
        length = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        a2 = (a[0] + ux * post / 2, a[1] + uy * post / 2)
        b2 = (b[0] - ux * post / 2, b[1] - uy * post / 2)
        parts.append((sweep([(-bar, bottom[0]), (bar, bottom[0]), (bar, bottom[1]), (-bar, bottom[1])], [a2, b2],
                            False, plane), "lan_can_thep"))
        clear = length - post
        n = max(1, math.ceil(clear / STEEL_STEP - 1e-9) - 1)
        step = clear / (n + 1)
        for k in range(1, n + 1):
            cx, cy = a2[0] + ux * step * k, a2[1] + uy * step * k
            parts.append((box(cx - bar / 2, cy - bar / 2, z0 + bottom[1], cx + bar / 2, cy + bar / 2, z0 + top),
                          "lan_can_thep"))
    return parts


def parapet(path: Sequence[P2], height: float, thickness: float, z0: float = 0.0, closed: bool = False) -> Parts:
    """Tường lửng dọc đường gấp khúc (đường tim tường): lan can tường lửng, tường chắn mái. Gờ đỉnh nhô 3 cm mỗi
    bên."""
    t, cap, over = thickness / 2, 0.06, 0.03
    plane = Frame((0.0, 0.0, z0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    wall = [(-t, 0.0), (t, 0.0), (t, height - cap), (-t, height - cap)]
    coping = [(-t - over, height - cap), (t + over, height - cap), (t + over, height), (-t - over, height)]
    return [(sweep(wall, list(path), closed, plane), "tuong_ngoai"),
            (sweep(coping, list(path), closed, plane), "phao")]


GLASS_POST_SPAN = 1.5  # khoảng trụ tối đa của lan can kính


def glass_railing(path: Sequence[P2], height: float, z0: float = 0.0) -> Parts:
    """Lan can kính: trụ thép hộp ở hai đầu, mỗi góc và cách nhau ≤ 1,5 m, tay vịn thép liền, mỗi nhịp một tấm kính
    dày 12 mm từ 10 cm trên sàn tới sát tay vịn."""
    post, rail_h, rail_w = STEEL_POST, 0.05, 0.06
    top = height - rail_h
    plane = Frame((0.0, 0.0, z0), (1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
    parts: Parts = [(sweep([(-rail_w / 2, top), (rail_w / 2, top), (rail_w / 2, height), (-rail_w / 2, height)],
                           list(path), False, plane), "lan_can_thep")]
    posts = _posts(path, GLASS_POST_SPAN)
    for p in posts:
        parts.append((box(p[0] - post / 2, p[1] - post / 2, z0, p[0] + post / 2, p[1] + post / 2, z0 + top),
                      "lan_can_thep"))
    g = 0.006
    for a, b in _runs(posts):
        length = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        gap = post / 2 + 0.01
        a2, b2 = (a[0] + ux * gap, a[1] + uy * gap), (b[0] - ux * gap, b[1] - uy * gap)
        parts.append((sweep([(-g, 0.1), (g, 0.1), (g, top - 0.02), (-g, top - 0.02)], [a2, b2], False, plane),
                      "kinh"))
    return parts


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


def _posts(path: Sequence[P2], max_span: float) -> list[P2]:
    """Vị trí trụ: hai đầu, mỗi góc, và chia đều để nhịp không quá max_span."""
    out = [path[0]]
    for a, b in zip(path, path[1:], strict=False):
        length = math.dist(a, b)
        n = max(1, math.ceil(length / max_span))
        for k in range(1, n + 1):
            out.append((round(a[0] + (b[0] - a[0]) * k / n, 6), round(a[1] + (b[1] - a[1]) * k / n, 6)))
    return out


def _runs(points: Sequence[P2]) -> list[tuple[P2, P2]]:
    return list(zip(points, points[1:], strict=False))


def _rotate_z(m: Mesh, ang: float) -> Mesh:
    c, s = math.cos(ang), math.sin(ang)
    return Mesh([(x * c - y * s, x * s + y * c, z) for x, y, z in m.verts], list(m.faces))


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
        pts = _dedupe(pts)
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


def _dedupe(pts: list[P2]) -> list[P2]:
    out: list[P2] = []
    for p in pts:
        if not out or math.dist(out[-1], p) > 1e-9:
            out.append((round(p[0], 6), round(p[1], 6)))
    return out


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
