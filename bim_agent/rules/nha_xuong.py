"""Luật TCVN 4604:2012 Xí nghiệp công nghiệp - Nhà sản xuất - Tiêu chuẩn thiết kế, cho nhà xưởng.

Mức cảnh báo: tiêu chuẩn quốc gia, không bắt buộc như quy chuẩn. Bộ dựng đặt cửa trời lùi vào một bước cột từ mỗi đầu
hồi (mục 4.2.7) nên luật chỉ còn kiểm chiều dài cửa trời.
"""

from __future__ import annotations

import math
from collections.abc import Iterator

from bim_agent.design.check import rect
from bim_agent.design.schema import Phong
from bim_agent.rules.base import Context, Hit, canh_bao, element_points, rule

NHA_XUONG: set[str] = set()
LOAI = frozenset({"nha_xuong"})
EPS = 1e-6

HALL_MIN = 3.6  # 3.1.8
MONITOR_MAX = 84.0  # 4.2.7


def _rule(ma: str, ten: str, nguon: str):
    NHA_XUONG.add(ma)
    return rule(ma, "quy_chuan", ten, nguon, loai=LOAI)


def _num(v: float, nd: int = 2) -> str:
    """Số kiểu Việt Nam làm tròn nửa lên, bỏ số 0 thừa: 3.045 → '3,05', 88.0 → '88'."""
    s = f"{math.floor(v * 10**nd + 0.5 + EPS) / 10**nd:.{nd}f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def _inside(p: Phong, r) -> bool:
    cx, cy = p.hcn.x + p.hcn.rong / 2, p.hcn.y + p.hcn.sau / 2
    x0, y0, x1, y1 = rect(r)
    return x0 < cx < x1 and y0 < cy < y1


def hall_height(ctx: Context, p: Phong) -> float:
    """Chiều cao từ mặt nền tới mặt dưới kết cấu đỡ mái (mục 3.1.8): dưới mái tôn là đáy kèo thép thấp nhất; phòng
    trong khối thông tầng tính suốt tới đỉnh khối; còn lại là chiều cao tầng."""
    bt = ctx.bt
    top = p.tang
    for k in bt.khoi:
        if k.thong_tang and k.tu_tang == p.tang and _inside(p, k.hcn):
            top = k.den_tang
    floor = bt.elevation(p.tang)
    for r in bt.mai:
        if r.kieu == "ton" and r.tren_tang == top and _inside(p, r.hcn):
            zs = [v[2] for e in ctx.model.elements if e.id.startswith(f"{r.id}-KEO") for v in element_points(e)]
            if zs:
                return min(zs) - floor
    return bt.top(top) - floor


@_rule("cao_nha_xuong", "Chiều cao nhà xưởng tới mặt dưới kết cấu đỡ mái", "tcvn4604_3.1.8")
def hall_heights(ctx: Context) -> Iterator[Hit]:
    for p in ctx.bt.phong:
        if p.loai != "xuong":
            continue
        h = hall_height(ctx, p)
        if h < HALL_MIN - EPS:
            yield canh_bao(f"{p.ten} ({p.id}): từ mặt nền tới mặt dưới kết cấu đỡ mái (kèo) chỉ {_num(h)} m, thấp hơn "
                           f"{_num(HALL_MIN)} m của nhà sản xuất không có cầu trục: nâng chiều cao tầng", p.id)


@_rule("cua_troi_nha_xuong", "Chiều dài cửa trời mái xưởng", "tcvn4604_4.2.7")
def roof_monitors(ctx: Context) -> Iterator[Hit]:
    for e in ctx.model.by_class("IfcRoof"):
        length = e.props.get("cua_troi_dai_m")
        if length is not None and float(length) > MONITOR_MAX + EPS:
            yield canh_bao(f"Cửa trời mái {e.id} dài {_num(float(length))} m, quá {_num(MONITOR_MAX)} m: chia thành "
                           "hai mái tôn nối nhau, mỗi mái một cửa trời (chỗ ngắt quãng nên có thang chữa cháy lên mái)",
                           e.id)
