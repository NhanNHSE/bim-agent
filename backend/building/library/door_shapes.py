"""Hình cửa đi, cửa sổ, vách kính cửa hàng, cửa cuốn, thang máy và gờ quanh cửa."""

from __future__ import annotations

import math
from collections.abc import Sequence

from backend.building.geometry.mesh import P2, Frame, Mesh, arc_points, arch_outline, box, extrude, sweep
from backend.building.library.shape_base import WALL_PLANE, Parts, bar, rect_outline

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
        outline = rect_outline(x0, f, x1, leaf_top)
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
            parts.append((extrude(rect_outline(x0, z0, x1, z1), WALL_PLANE, -(yg + 0.005), -(yg - 0.005)), "kinh"))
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
