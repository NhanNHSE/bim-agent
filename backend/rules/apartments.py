"""Luật QCVN 04:2021/BXD (bản hợp nhất gồm Sửa đổi 01:2026) cho nhà chung cư.

Căn hộ dựng thành một không gian (`can_ho`, chưa chia phòng); ban công giáp một cạnh căn hộ tính là của căn đó (căn
giáp đoạn dài nhất). Mức lỗi: quy chuẩn bắt buộc. Điều bản thiết kế không thể hiện được (loại dự án, loại thang máy)
thì nêu thành gợi ý hay cảnh báo.
"""

from __future__ import annotations

import math
from collections.abc import Iterator

from backend.building.geometry.plan import Rect
from backend.design.queries import rect
from backend.design.schema import BanCong, Phong
from backend.design.typical import origin
from backend.number_format import compact, metres, millimetres, square_metres
from backend.rules.base import Context, Hit, error, hint, rule, warning
from backend.rules.fire_safety import fire_height
from backend.rules.functional import door_target

APARTMENT_RULES: set[str] = set()
APARTMENT = frozenset({"chung_cu"})
EPS = 1e-6

FLAT_MIN = 25.0  # 2.2.4.1: diện tích sử dụng căn hộ, m²
SMALL_FLAT, SMALL_SHARE = 45.0, 0.25  # 2.2.4.2: căn dưới 45 m² không quá 25 % (dự án nhà ở thương mại)
BEDROOM_MIN = 9.0  # 2.2.4.4
LIVING = frozenset({"can_ho", "ngu", "khach"})  # phòng ở (mục 1.4): phòng ngủ và phòng sinh hoạt trong căn hộ
WET = frozenset({"bep", "wc"})
CLEAR_LIVING, CLEAR_WET, CLEAR_BASEMENT = 2.6, 2.3, 2.0  # 2.2.10
RESCUE_WINDOW = 0.6  # 2.2.11: lỗ cửa thông thủy 600 × 600 mm
RAILING_MIN = 1.4  # 2.2.12
FLATS_PER_LIFT = 70  # 2.4.2
FIRE_LIFT_HEIGHT, FIRE_LIFT_DEPTH = 50.0, 9.0  # 2.4.3


def _rule(ma: str, ten: str, nguon: str, ca_khu: bool = False):
    APARTMENT_RULES.add(ma)
    return rule(ma, "quy_chuan", ten, nguon, loai=APARTMENT, ca_khu=ca_khu)


# ───────────────────────── căn hộ và ban công ─────────────────────────


def _shared(a: Rect, b: Rect) -> float:
    """Độ dài đoạn chung của hai hình chữ nhật chạm cạnh nhau; 0 khi chỉ chạm góc hay không chạm."""
    ax0, ay0, ax1, ay1 = a
    bx0, by0, bx1, by1 = b
    if abs(ax1 - bx0) < EPS or abs(bx1 - ax0) < EPS:
        return max(0.0, min(ay1, by1) - max(ay0, by0))
    if abs(ay1 - by0) < EPS or abs(by1 - ay0) < EPS:
        return max(0.0, min(ax1, bx1) - max(ax0, bx0))
    return 0.0


def flats(ctx: Context) -> list[Phong]:
    return [p for p in ctx.bt.phong if p.loai == "can_ho"]


def balconies(ctx: Context) -> dict[str, list[BanCong]]:
    """Ban công (lô gia) của từng căn hộ: ban công cùng tầng giáp cạnh căn hộ."""
    rooms = flats(ctx)
    out: dict[str, list[BanCong]] = {p.id: [] for p in rooms}
    for b in ctx.bt.ban_cong:
        best = max(((_shared(rect(p.hcn), rect(b.hcn)), p.id) for p in rooms if p.tang == b.tang),
                   default=(0.0, ""))
        if best[0] > EPS:
            out[best[1]].append(b)
    return out


def flat_area(ctx: Context, p: Phong, own: list[BanCong]) -> tuple[float, float]:
    """(diện tích sử dụng, phần ban công) theo mục 1.4.13: sàn thông thủy cộng toàn bộ sàn ban công, lô gia."""
    extra = sum(b.hcn.area for b in own)
    return ctx.clear_area(p) + extra, extra


@_rule("can_ho_toi_thieu", "Diện tích sử dụng tối thiểu của căn hộ", "qcvn04_2.2.4.1")
def flat_minimum(ctx: Context) -> Iterator[Hit]:
    own = balconies(ctx)
    for p in flats(ctx):
        area, extra = flat_area(ctx, p, own[p.id])
        if area < FLAT_MIN - EPS:
            tail = f" (kể {square_metres(extra)} ban công)" if extra > EPS else ""
            yield error(f"{p.ten} ({p.id}) có diện tích sử dụng {square_metres(area)}{tail}, nhỏ hơn mức tối thiểu "
                        f"{compact(FLAT_MIN)} m² của căn hộ chung cư", p.id)


@_rule("ty_le_can_nho", "Tỷ lệ căn hộ nhỏ hơn 45 m²", "qcvn04_2.2.4.2", ca_khu=True)
def small_flat_share(ctx: Context) -> Iterator[Hit]:
    rooms = flats(ctx)
    if not rooms:
        return
    own = balconies(ctx)
    small = [p for p in rooms if flat_area(ctx, p, own[p.id])[0] < SMALL_FLAT - EPS]
    share = len(small) / len(rooms)
    if share > SMALL_SHARE + EPS:
        yield hint(f"{len(small)}/{len(rooms)} căn ({round(share * 100)} %) có diện tích sử dụng nhỏ hơn "
                   f"{compact(SMALL_FLAT)} m²; với dự án nhà ở thương mại, tỷ lệ này không được quá "
                   f"{round(SMALL_SHARE * 100)} % tổng số căn của dự án", *sorted({origin(p.id) for p in small}))


@_rule("phong_ngu_chung_cu", "Diện tích phòng ngủ trong căn hộ", "qcvn04_2.2.4.4")
def bedroom_minimum(ctx: Context) -> Iterator[Hit]:
    for p in ctx.bt.phong:
        if p.loai != "ngu":
            continue
        area = ctx.clear_area(p)
        if area < BEDROOM_MIN - EPS:
            yield error(f"{p.ten} ({p.id}) có diện tích sử dụng {square_metres(area)}, nhỏ hơn mức tối thiểu "
                        f"{compact(BEDROOM_MIN)} m² của phòng ngủ trong căn hộ chung cư", p.id)


# ───────────────────────── chiều cao thông thủy ─────────────────────────


def clear_need(loai: str, basement: bool) -> float | None:
    """Chiều cao thông thủy tối thiểu (mục 2.2.10) của một phòng, hoặc None khi lấy theo nhiệm vụ thiết kế."""
    needs = []
    if loai in LIVING:
        needs.append(CLEAR_LIVING)
    if loai in WET:
        needs.append(CLEAR_WET)
    if basement or loai == "ky_thuat":
        needs.append(CLEAR_BASEMENT)
    return max(needs) if needs else None


WHAT = {CLEAR_LIVING: "phòng ở", CLEAR_WET: "bếp, khu vệ sinh", CLEAR_BASEMENT: "tầng hầm, phòng kỹ thuật"}


@_rule("cao_thong_thuy_chung_cu", "Chiều cao thông thủy trong nhà chung cư", "qcvn04_2.2.10")
def clear_height(ctx: Context) -> Iterator[Hit]:
    basement = {t.id: t.ham for t in ctx.bt.tang}
    for p in ctx.bt.phong:
        need = clear_need(p.loai, basement[p.tang])
        if need is None:
            continue
        h = ctx.clear_height(p.tang)
        if h < need - EPS:
            yield error(f"{p.ten} ({p.id}) cao thông thủy {metres(h)}, thấp hơn mức tối thiểu {metres(need)} của "
                        f"{WHAT[need]}", p.id)


# ───────────────────────── cửa sổ cứu nạn, lan can ─────────────────────────


@_rule("cua_so_cuu_nan", "Cửa sổ cứu nạn của căn hộ không có ban công", "qcvn04_2.2.11")
def rescue_window(ctx: Context) -> Iterator[Hit]:
    own = balconies(ctx)
    rooms = {p.id for p in ctx.bt.phong}
    for p in flats(ctx):
        if own[p.id]:
            continue
        if not any(c.loai == "cua_so" and c.phong == p.id and c.rong_m >= RESCUE_WINDOW - EPS
                   and c.cao_m >= RESCUE_WINDOW - EPS and door_target(ctx, c) not in rooms for c in ctx.bt.cua):
            yield error(f"{p.ten} ({p.id}) không có ban công hay lô gia, nên phải có ít nhất một cửa sổ trên tường "
                        f"ngoài có lỗ cửa thông thủy từ {millimetres(RESCUE_WINDOW)} × {millimetres(RESCUE_WINDOW)} để "
                        "cứu nạn, cứu hộ",
                        p.id)


@_rule("lan_can_chung_cu", "Chiều cao lan can ban công, lô gia nhà chung cư", "qcvn04_2.2.12")
def railings(ctx: Context) -> Iterator[Hit]:
    bt = ctx.bt
    floor = f"mức tối thiểu {millimetres(RAILING_MIN)} của nhà chung cư"
    for e in ctx.model.by_class("IfcRailing"):
        h = e.props.get("cao_m")
        if e.props.get("o_thang"):
            continue  # mục này nói về ban công, lô gia; lan can cầu thang thì không
        if h is not None and float(h) < RAILING_MIN - EPS:
            yield error(f"{e.name} {e.id}: cao {millimetres(float(h))}, thấp hơn {floor}", e.id)
    above = {t.id for t in bt.tang[bt.ground_index + 1:]}
    for b in bt.ban_cong:
        if b.lan_can == "khong" and b.co_san and b.tang in above:
            yield error(f"{b.ten} ({b.id}) không có lan can; lan can ban công, lô gia phải cao từ "
                        f"{millimetres(RAILING_MIN)}",
                        b.id)
    for p in bt.phong:
        if p.ho == "khong" and p.tang in above and any(e.room == p.id for e in ctx.asm.open_edges.get(p.tang, [])):
            yield error(f"{p.ten} ({p.id}) là phòng hở nhưng không có lan can ở cạnh giáp ngoài trời; lan can phải cao "
                        f"từ {millimetres(RAILING_MIN)}", p.id)
    for r in bt.mai:
        if r.kieu != "bang" or not r.vuon or (r.lan_can == "kinh" and r.tuong_chan_m > 0):
            continue  # lan can kính mái là IfcRailing, đã kiểm ở trên
        if r.tuong_chan_m < RAILING_MIN - EPS:
            yield error(f"Mái có vườn {r.id} (mái khai thác sử dụng): tường chắn mái cao "
                        f"{millimetres(r.tuong_chan_m)}, thấp hơn {floor}", r.id)


# ───────────────────────── thang máy ─────────────────────────


def storey_count(ctx: Context) -> int:
    """Số tầng nhà (mục 1.4.14): mọi tầng trên mặt đất kể cả tầng kỹ thuật, tầng tum; không kể tầng hầm."""
    return sum(1 for t in ctx.bt.tang if not t.ham)


def lifts_needed(storeys: int, flat_count: int, has_lift: bool) -> int:
    """Số thang máy tối thiểu: từ 5 tầng 1 thang, từ 10 tầng 2 thang (2.4.1); 1 thang cho 70 căn hộ (2.4.2)."""
    need = 0 if storeys < 5 else 1 if storeys < 10 else 2
    if storeys >= 5 or has_lift:
        need = max(need, math.ceil(flat_count / FLATS_PER_LIFT))
    return need


def fire_lift_reason(height: float, depth: float) -> str | None:
    """Lý do cần thang máy chữa cháy (2.4.3), hoặc None."""
    if height > FIRE_LIFT_HEIGHT + EPS:
        return f"chiều cao PCCC {metres(height, 1)}, lớn hơn {compact(FIRE_LIFT_HEIGHT)} m"
    if depth > FIRE_LIFT_DEPTH + EPS:
        return f"sàn tầng hầm dưới cùng sâu {metres(depth, 1)}, quá {compact(FIRE_LIFT_DEPTH)} m"
    return None


@_rule("thang_may_chung_cu", "Số thang máy của nhà chung cư", "qcvn04_2.4")
def lifts(ctx: Context) -> Iterator[Hit]:
    bt = ctx.bt
    n = storey_count(ctx)
    found = [e for e in ctx.model.by_class("IfcTransportElement") if e.predefined == "ELEVATOR"]
    count = len(flats(ctx))
    need = lifts_needed(n, count, bool(found))
    if len(found) < need:
        yield error(f"Nhà {n} tầng (kể tầng tum, tầng kỹ thuật), {count} căn hộ: cần ít nhất {need} thang máy, mới có "
                    f"{len(found)}", *(e.id for e in found))
    depth = max((-bt.elevation(t.id) for t in bt.tang if t.ham), default=0.0)
    reason = fire_lift_reason(fire_height(ctx), depth)
    if reason is not None:
        yield warning(f"Nhà có {reason}: mỗi khoang cháy phải có ít nhất một thang máy chữa cháy (chở lực lượng, "
                      "phương tiện chữa cháy, cứu nạn cứu hộ); bản thiết kế chưa ghi loại thang máy nên chưa kiểm "
                      "được")
