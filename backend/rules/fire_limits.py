"""Giới hạn PCCC của cả nhà (QCVN 06:2022 phụ lục H): chiều cao, diện tích tầng, nhà trên 28 m, thang ra ngoài."""

from __future__ import annotations

from backend.building.geometry.plan import rects_overlap
from backend.design.queries import rect
from backend.design.schema import Phong
from backend.number_format import trimmed
from backend.rules.base import Context, error, hint, warning
from backend.rules.egress_base import EPS, GROUPED_TYPES, egress_rule, escape_graph, escape_graphs, storey_name
from backend.rules.fire_safety import TECH_TOP, fire_group, fire_height

# ───────────────────────── Phụ lục H: chiều cao PCCC, diện tích tầng ─────────────────────────


def height_limit(group: str | None, school: str | None, stairs: int) -> tuple[float, int | None] | None:
    """(chiều cao PCCC lớn nhất, số tầng lớn nhất) theo Phụ lục H với bậc chịu lửa I, S0; None nếu chưa kiểm."""
    if group == "F1.3":
        return 75.0, None  # Bảng H.1
    if group == "F4.3":
        return 50.0, None  # Bảng H.2
    if group == "F4.1":  # Bảng H.6 và chú thích
        return (25.0, 7) if school in ("thcs", "thpt") and stairs >= 2 else (19.0, 5)
    return None


def floor_area_limit(group: str | None, storeys: int) -> int | None:
    """Diện tích lớn nhất của một tầng trong một khoang cháy, m² (Bảng H.1, H.2, bậc chịu lửa I, S0)."""
    if group == "F1.3":
        return 2500
    if group in ("F4.1", "F4.3"):
        return 6000 if storeys <= 1 else (5000 if storeys <= 9 else 2500)
    return None


def above_storeys(ctx: Context) -> list[str]:
    above = [t.id for t in ctx.bt.tang if not t.ham]
    kinds = [p.loai for p in ctx.bt.phong if p.tang == above[-1]]
    if len(above) > 1 and all(k in TECH_TOP for k in kinds):
        above = above[:-1]
    return above


def _stair_stacks(ctx: Context) -> list[Phong]:
    """Các buồng thang ở tầng 1 có thang đi lên hoặc xuống tầng khác."""
    bt = ctx.bt
    out = []
    for p in bt.phong:
        if p.tang != bt.tang_1 or p.loai != "thang":
            continue
        if any(q.tang != p.tang and q.loai == "thang" and rects_overlap(rect(p.hcn), rect(q.hcn)) for q in bt.phong):
            out.append(p)
    return out


@egress_rule("chieu_cao_pccc", "Chiều cao PCCC và diện tích tầng cho phép", "qcvn06_h", loai=GROUPED_TYPES)
def height_and_area(ctx: Context):
    bt = ctx.bt
    group = fire_group(bt)
    h = fire_height(ctx)
    storeys = above_storeys(ctx)
    lim = height_limit(group, bt.cap_hoc, len(_stair_stacks(ctx)))
    if lim is not None:
        h_max, n_max = lim
        if h > h_max + EPS:
            yield error(f"chiều cao PCCC {trimmed(h)} m, quá {trimmed(h_max)} m cho nhà nhóm {group} (Phụ lục H, bậc "
                        "chịu lửa I, S0)")
        if n_max is not None and len(storeys) > n_max:
            yield error(f"nhà {len(storeys)} tầng trên mặt đất, quá {n_max} tầng cho trường học (Bảng H.6)")
        if group == "F1.3" and 50 < h <= h_max:
            yield hint(f"chiều cao PCCC {trimmed(h)} m, quá 50 m: nhà phải đạt bậc chịu lửa I (Bảng H.1)")
    a_max = floor_area_limit(group, len(storeys))
    if a_max is None:
        return
    for s in storeys:
        area = ctx.footprint_area(s)
        if area > a_max + EPS:
            yield warning(f"{storey_name(ctx, s)} rộng {trimmed(area, 0)} m², quá {a_max} m² cho một khoang cháy (Phụ "
                          "lục H): phải chia khoang cháy bằng tường ngăn cháy loại 1; bản thiết kế chưa thể hiện")


@egress_rule("nha_cao_tren_28m", "Buồng thang không nhiễm khói khi cao PCCC trên 28 m", "qcvn06_3.4.13")
def above_28m(ctx: Context):
    h = fire_height(ctx)
    if h > 28 + EPS:
        yield warning(f"chiều cao PCCC {trimmed(h)} m, quá 28 m: các buồng thang bộ thoát nạn phải là buồng thang "
                      "không nhiễm khói, trong đó có loại N1 (mục 3.4.13); bản thiết kế chưa ghi loại buồng thang, cần "
                      "kiến trúc sư thể hiện", *(p.id for p in _stair_stacks(ctx)))


@egress_rule("thang_ra_ngoai", "Thang bộ ở tầng 1 dẫn ra ngoài", "qcvn06_3.2.1")
def stair_to_outside(ctx: Context):
    g = escape_graph(ctx, ctx.bt.tang_1, escape_graphs(ctx))
    for p in _stair_stacks(ctx):
        out = any(n.id in g.to_exit for n in g.nodes.values() if p.id in n.rooms)
        if not out:
            yield error(f"{p.ten} ({p.id}) ở tầng 1 không dẫn ra ngoài trực tiếp, hay qua hành lang, sảnh (mục "
                        "3.2.1a): người từ các tầng trên phải đi xuyên qua phòng khác mới ra được", p.id)
