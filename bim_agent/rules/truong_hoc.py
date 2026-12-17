"""Luật trường học: TCVN 8793:2011 Trường tiểu học (toàn văn) và TCVN 8794:2011 Trường trung học (mới đọc được mục
1–4 nên chỉ kiểm số tầng).

Mức cảnh báo: tiêu chuẩn quốc gia, không bắt buộc như quy chuẩn. Điều cần số liệu mà bản thiết kế không có (sĩ số lớp)
thì nêu giả định và báo gợi ý. Chưa rõ cấp học (`cap_hoc` trống) thì không kiểm các điều này. Số học sinh một tầng:
mỗi phòng học tính min(35, diện tích lọt lòng / 1,25 m²) (mục 3.2, 5.2.3).
"""

from __future__ import annotations

import math
from collections.abc import Iterator

from bim_agent.build.model import Element
from bim_agent.design.schema import Cua, Phong
from bim_agent.rules.base import Context, Hit, canh_bao, goi_y, rule, thuong
from bim_agent.rules.cong_nang import door_target
from bim_agent.rules.thoat_nan import above_storeys, room_height

TRUONG_HOC: set[str] = set()
LOAI = frozenset({"truong_hoc"})
EPS = 1e-6

MAX_FLOORS = {"tieu_hoc": 3, "thcs": 4, "thpt": 4}  # TCVN 8793, TCVN 8794 mục 4.2.4
CLEAR: dict[str, float] = {  # TCVN 8793 Bảng 1, mức dưới của từng hàng
    **dict.fromkeys(("hoc", "lam_viec", "van_phong", "an", "bep", "ngu"), 3.3),  # khối học, hành chính, sinh hoạt
    "wc": 2.7, "kho": 2.7,
    "hanh_lang": 2.4,
}
HALL_MIN = 2.1  # 5.1.8
HALL_RAILING = 1.0  # 5.1.8 chú thích
RISER_MAX, TREAD_MIN = 0.15, 0.30  # 5.1.9b
SLOPE_MIN, SLOPE_MAX = 22.0, 24.0  # 5.1.9a, độ
MAIN_FLIGHT, MAIN_FLIGHT_MANY, AUX_FLIGHT = 1.8, 2.1, 1.2  # 5.1.9c, d
PUPILS_MAIN = 200  # 5.1.9d: tầng có đến 200 học sinh
ONE_SIDE_WIDTH = 7.2  # 5.2.2 chú thích
M2_PER_PUPIL = 1.25  # 5.2.3
PUPILS_PER_CLASS = 35  # 3.2
DOORS_MIN, DOOR_WIDTH = 2, 1.0  # 5.2.7, 5.2.8
OPPOSITE = {"truoc": "sau", "sau": "truoc", "trai": "phai", "phai": "trai"}
TEN_CANH = {"truoc": "trước", "sau": "sau", "trai": "trái", "phai": "phải"}
TEN_CAP = {"tieu_hoc": "tiểu học", "thcs": "trung học cơ sở", "thpt": "trung học phổ thông"}


def _rule(ma: str, ten: str, nguon: str):
    TRUONG_HOC.add(ma)
    return rule(ma, "quy_chuan", ten, nguon, loai=LOAI)


def _num(v: float, nd: int = 2) -> str:
    """Số kiểu Việt Nam làm tròn nửa lên, bỏ số 0 thừa: 1.925 → '1,93', 1.8 → '1,8'."""
    s = f"{math.floor(v * 10**nd + 0.5 + EPS) / 10**nd:.{nd}f}".rstrip("0").rstrip(".")
    return s.replace(".", ",")


def _mm(v: float) -> str:
    return f"{round(v * 1000)} mm"


def _primary(ctx: Context) -> bool:
    return ctx.bt.cap_hoc == "tieu_hoc"


def _classrooms(ctx: Context) -> list[Phong]:
    return [p for p in ctx.bt.phong if p.loai == "hoc"]


def _openings(ctx: Context, kind: str) -> dict[str, list[tuple[Cua, str]]]:
    """Theo phòng: các cửa loại `kind` mở vào phòng đó và cạnh của phòng chứa cửa. Cửa khai ở phòng bên cạnh mà mở
    sang phòng này cũng tính (cạnh lấy theo phía phòng này)."""
    out: dict[str, list[tuple[Cua, str]]] = {}
    rooms = {p.id for p in ctx.bt.phong}
    for c in ctx.bt.cua:
        if c.loai != kind:
            continue
        out.setdefault(c.phong, []).append((c, c.canh))
        other = door_target(ctx, c)
        if other in rooms:
            out.setdefault(other, []).append((c, OPPOSITE[c.canh]))
    return out


def pupils(ctx: Context, s: str) -> int:
    """Số học sinh của tầng s: mỗi phòng học min(35, diện tích lọt lòng / 1,25 m²)."""
    return sum(min(PUPILS_PER_CLASS, math.floor(ctx.clear_area(p) / M2_PER_PUPIL + EPS))
               for p in _classrooms(ctx) if p.tang == s)


# ───────────────────────── 4.2.4: số tầng ─────────────────────────


def _storeys(ctx: Context, levels: tuple[str, ...]) -> Iterator[Hit]:
    cap = ctx.bt.cap_hoc
    if cap not in levels:
        return
    n, lim = len(above_storeys(ctx)), MAX_FLOORS[cap]
    if n > lim:
        name = TEN_CAP[cap]
        yield canh_bao(f"Trường {name} {n} tầng, quá {lim} tầng: trường {name} không nên xây quá {lim} tầng; giữ "
                       "số tầng này thì phải bảo đảm thoát nạn an toàn và được cấp có thẩm quyền chấp thuận")


@_rule("so_tang_tieu_hoc", "Số tầng trường tiểu học", "tcvn8793_4.2.4")
def primary_storeys(ctx: Context) -> Iterator[Hit]:
    yield from _storeys(ctx, ("tieu_hoc",))


@_rule("so_tang_trung_hoc", "Số tầng trường trung học", "tcvn8794_4.2.4")
def secondary_storeys(ctx: Context) -> Iterator[Hit]:
    yield from _storeys(ctx, ("thcs", "thpt"))


# ───────────────────────── 5.1.4, 5.1.7, 5.1.8: tầng hầm, chiều cao, hành lang ─────────────────────────


@_rule("phong_hoc_tang_ham", "Phòng học không đặt ở tầng hầm", "tcvn8793_5.1.4")
def basement_classrooms(ctx: Context) -> Iterator[Hit]:
    if not _primary(ctx):
        return
    basement = {t.id for t in ctx.bt.tang if t.ham}
    for p in _classrooms(ctx):
        if p.tang in basement:
            yield canh_bao(f"{p.ten} ({p.id}) ở tầng hầm: phòng học không bố trí ở tầng hầm, tầng nửa hầm", p.id)


@_rule("cao_thong_thuy_tieu_hoc", "Chiều cao thông thủy các phòng trường tiểu học", "tcvn8793_5.1.7")
def clear_heights(ctx: Context) -> Iterator[Hit]:
    if not _primary(ctx):
        return
    for p in ctx.bt.phong:
        need = CLEAR.get(p.loai)
        if need is None:
            continue
        h = room_height(ctx, p)
        if h < need - EPS:
            yield canh_bao(f"{p.ten} ({p.id}) cao thông thủy {_num(h)} m, thấp hơn {_num(need)} m (Bảng 1)", p.id)


@_rule("hanh_lang_tieu_hoc", "Bề rộng và lan can hành lang trường tiểu học", "tcvn8793_5.1.8")
def corridors(ctx: Context) -> Iterator[Hit]:
    if not _primary(ctx):
        return
    bt = ctx.bt
    above = {t.id for t in bt.tang[bt.ground_index + 1:]}
    halls = [p for p in bt.phong if p.loai == "hanh_lang"]
    for p in halls:
        x0, y0, x1, y1 = ctx.clear_rect(p)
        w = min(x1 - x0, y1 - y0)
        if w < HALL_MIN - EPS:
            yield canh_bao(f"{p.ten} ({p.id}) rộng {_num(w)} m lọt lòng, nhỏ hơn {_num(HALL_MIN)} m của hành lang "
                           "trường tiểu học", p.id)
        if p.ho == "khong" and p.tang in above and any(e.room == p.id for e in ctx.asm.open_edges.get(p.tang, [])):
            yield canh_bao(f"{p.ten} ({p.id}) là hành lang hở nhưng không có lan can ở cạnh giáp ngoài trời; lan can "
                           f"hành lang trường tiểu học cao từ {_mm(HALL_RAILING)}, cấu tạo khó trèo", p.id)
    rails = {f"{p.id}-LC" for p in halls}
    for e in ctx.model.by_class("IfcRailing"):
        h = e.props.get("cao_m")
        if e.id in rails and h is not None and float(h) < HALL_RAILING - EPS:
            yield canh_bao(f"{e.name} {e.id}: cao {_mm(float(h))}, thấp hơn {_mm(HALL_RAILING)} của lan can hành lang "
                           "trường tiểu học", e.id)


# ───────────────────────── 5.1.9: cầu thang ─────────────────────────


def stair_problems(rise: float, tread: float) -> list[str]:
    """Các chỗ bậc thang chưa đạt mục 5.1.9a, b (rỗng nếu đạt)."""
    out = []
    if rise > RISER_MAX + EPS:
        out.append(f"bậc cao {_mm(rise)}, quá {_mm(RISER_MAX)}")
    if tread < TREAD_MIN - EPS:
        out.append(f"mặt bậc {_mm(tread)}, nhỏ hơn {_mm(TREAD_MIN)}")
    slope = math.degrees(math.atan2(rise, tread))
    if not SLOPE_MIN - EPS <= slope <= SLOPE_MAX + EPS:
        out.append(f"dốc {_num(slope, 1)}°, ngoài khoảng {_num(SLOPE_MIN)}–{_num(SLOPE_MAX)}°")
    return out


@_rule("cau_thang_tieu_hoc", "Bậc và vế cầu thang trường tiểu học", "tcvn8793_5.1.9")
def stairs(ctx: Context) -> Iterator[Hit]:
    if not _primary(ctx):
        return
    order = [t.id for t in ctx.bt.tang]
    by_storey: dict[str, list[Element]] = {}
    for e in ctx.model.by_class("IfcStair"):
        if "cao_bac_m" not in e.props:  # bậc tam cấp ngoài nhà
            continue
        by_storey.setdefault(e.storey, []).append(e)
        rise, tread = float(e.props["cao_bac_m"]), float(e.props["rong_bac_m"])
        problems = stair_problems(rise, tread)
        if not problems:
            continue
        need = max(TREAD_MIN, rise / math.tan(math.radians(SLOPE_MAX)))
        extra = int(e.props["so_bac"]) // 2 * (need - tread)
        tail = f"; buồng thang cần dài thêm {_num(extra)} m (lọt lòng) cho đủ mặt bậc" if extra > 0.005 else ""
        yield canh_bao(f"{e.name} {e.id}: " + ", ".join(problems)
                       + f" (trường tiểu học: bậc ≤ 150 mm, mặt bậc ≥ 300 mm, dốc 22–24°){tail}", e.id)
    for s, group in by_storey.items():
        i = order.index(s)
        n = max(pupils(ctx, t) for t in order[i:i + 2])
        need = MAIN_FLIGHT_MANY if n > PUPILS_MAIN else MAIN_FLIGHT
        main = max(group, key=lambda e: float(e.props["rong_ve_m"]))
        for e in group:
            w = float(e.props["rong_ve_m"])
            if e is main and w < need - EPS:
                when = "trên" if n > PUPILS_MAIN else "đến"
                yield canh_bao(f"{e.name} {e.id} là cầu thang chính (rộng nhất tầng): vế {_num(w, 3)} m, nhỏ hơn "
                               f"{_num(need)} m của cầu thang chính khi tầng có {when} {PUPILS_MAIN} học sinh (tầng "
                               f"đông nhất thang phục vụ có {n} học sinh)", e.id)
            elif e is not main and w < AUX_FLIGHT - EPS:
                yield canh_bao(f"{e.name} {e.id} (cầu thang phụ): vế {_num(w, 3)} m, nhỏ hơn {_num(AUX_FLIGHT)} m",
                               e.id)


# ───────────────────────── 5.2: phòng học ─────────────────────────


@_rule("rong_phong_hoc", "Chiều rộng phòng học lấy sáng một phía", "tcvn8793_5.2.2")
def one_side_light(ctx: Context) -> Iterator[Hit]:
    if not _primary(ctx):
        return
    windows = _openings(ctx, "cua_so")
    for p in _classrooms(ctx):
        sides = {side for _, side in windows.get(p.id, [])}
        if len(sides) != 1:
            continue
        (side,) = sides
        x0, y0, x1, y1 = ctx.clear_rect(p)
        depth = (y1 - y0) if side in ("truoc", "sau") else (x1 - x0)
        if depth > ONE_SIDE_WIDTH + EPS:
            yield canh_bao(f"{p.ten} ({p.id}) chỉ có cửa sổ ở cạnh {TEN_CANH[side]} (lấy sáng một phía) mà rộng "
                           f"{_num(depth)} m lọt lòng đo vuông góc với tường có cửa sổ, quá {_num(ONE_SIDE_WIDTH)} m: "
                           "thêm cửa sổ ở phía đối diện hoặc thu hẹp phòng", p.id)


@_rule("dien_tich_phong_hoc", "Diện tích phòng học theo số học sinh", "tcvn8793_5.2.3")
def classroom_area(ctx: Context) -> Iterator[Hit]:
    if not _primary(ctx):
        return
    need = PUPILS_PER_CLASS * M2_PER_PUPIL
    for p in _classrooms(ctx):
        a = ctx.clear_area(p)
        if a < need - EPS:
            n = math.floor(a / M2_PER_PUPIL + EPS)
            yield goi_y(f"{p.ten} ({p.id}) rộng {_num(a, 1)} m² lọt lòng, đủ cho {n} học sinh theo 1,25 m²/học sinh; "
                        f"lớp {PUPILS_PER_CLASS} học sinh (sĩ số tối đa, mục 3.2) cần {_num(need)} m². Bản thiết kế "
                        f"không ghi sĩ số: xem lại nếu lớp đông hơn {n} học sinh", p.id)


@_rule("cua_phong_hoc", "Số cửa và bề rộng cửa phòng học", "tcvn8793_5.2.7")
def classroom_doors(ctx: Context) -> Iterator[Hit]:
    if not _primary(ctx):
        return
    doors = _openings(ctx, "cua_di")
    seen: set[str] = set()
    for p in _classrooms(ctx):
        mine = [c for c, _ in doors.get(p.id, [])]
        if len(mine) < DOORS_MIN:
            have = f"chỉ có {len(mine)} cửa đi" if mine else "không có cửa đi"
            yield canh_bao(f"{p.ten} ({p.id}) {have}; phòng học phải có hai cửa ra vào, một ở đầu lớp, một ở cuối "
                           "lớp", p.id)
        for c in mine:
            if c.rong_m < DOOR_WIDTH - EPS and c.id not in seen:
                seen.add(c.id)
                yield canh_bao(f"Cửa {c.id} của {thuong(p.ten)} ({p.id}) rộng {_num(c.rong_m)} m, nhỏ hơn "
                               f"{_num(DOOR_WIDTH)} m (cửa phòng học hai cánh, mở ra phía hành lang)", c.id)
