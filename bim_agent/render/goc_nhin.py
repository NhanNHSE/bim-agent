"""Chọn góc máy và chỗ trồng cây quanh lô đất. Python thuần: scene.py (chạy trong Blender) và test cùng dùng."""

from __future__ import annotations

import math
import random

AZIMUTH, ELEVATION = -38.0, 26.0  # phối cảnh 3/4 từ trên cao, phía trước bên trái
NARROW_W = 8.0  # nhà mặt tiền hẹp (nhà phố)
NARROW_RATIO = 2.0  # sâu hơn ngần này lần bề ngang thì góc 38° thấy chủ yếu tường hông
SIDE_SHARE = 1.4  # bề ngang tường hông trên ảnh tối đa ngần này lần mặt tiền
NARROW_ELEVATION = 20.0


def view_angles(width: float, depth: float) -> tuple[float, float]:
    """(phương vị, độ cao) của góc phối cảnh, độ. Nhà phố hẹp và sâu thì xoay về phía mặt tiền, hạ máy thấp hơn."""
    if width > NARROW_W or depth <= NARROW_RATIO * width:
        return AZIMUTH, ELEVATION
    az = math.degrees(math.atan(SIDE_SHARE * width / depth))
    return -min(-AZIMUTH, max(18.0, az)), NARROW_ELEVATION


def tree_spots(site_w: float, site_d: float, seed: int = 7) -> list[tuple[float, float, float, float]]:
    """Chỗ trồng cây (x, y, cỡ, góc xoay), luôn NGOÀI ranh đất: cây chỉ là phông nền, không thuộc thiết kế.

    Chỉ trồng phía sau và bên phải: máy ảnh đứng phía trước bên trái, nên cây không che nhà."""
    rnd = random.Random(seed)
    out: list[tuple[float, float, float, float]] = []

    def scatter(x0: float, y0: float, x1: float, y1: float, step: float) -> None:
        y = y0
        while y <= y1:
            x = x0
            while x <= x1:
                if rnd.random() < 0.72:
                    out.append((x + rnd.uniform(-0.3, 0.3) * step, y + rnd.uniform(-0.3, 0.3) * step,
                                rnd.uniform(0.75, 1.25), rnd.uniform(0, 2 * math.pi)))
                x += step
            y += step

    scatter(-30, site_d + 9, site_w + 45, site_d + 45, 8.0)
    scatter(site_w + 12, 10, site_w + 45, site_d + 2, 8.0)
    return out
