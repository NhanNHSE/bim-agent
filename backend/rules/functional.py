"""Luật công năng: diện tích, chiều cao, lối đi tới các phòng, ánh sáng tự nhiên, cột lộ trong phòng."""

from __future__ import annotations

from collections import deque

from backend.building.geometry.plan import Pt, rects_overlap
from backend.design.queries import ramp_low_edge, rect
from backend.design.schema import Cua, Phong
from backend.number_format import metres, square_metres
from backend.rules.base import NHA_O, Context, error, hint, lower_first, rule, seg_distance, warning

# TCVN 13967:2024 Bảng 1 (diện tích sử dụng tối thiểu, m²). Phòng ngủ lấy mức giường đơn; dưới mức giường đôi
# thì chỉ gợi ý vì bản thiết kế không ghi loại giường.
MIN_AREA = {"ngu": 9.0, "khach": 13.0, "sinh_hoat": 13.0, "wc": 3.0, "kho": 3.0}
BED_DOUBLE = 12.0
KITCHEN_DINING = 12.0
LIVING = ("khach", "sinh_hoat")
REQUEST_TOLERANCE = 0.15  # lệch quá 15 % so với diện tích người dùng nêu thì báo

# TCVN 13967:2024 mục 5.9 (chiều cao thông thủy tối thiểu, m)
CLEAR_HEIGHT = {
    **dict.fromkeys(("ngu", "khach", "sinh_hoat", "an", "lam_viec", "tho"), 2.6),
    **dict.fromkeys(("bep", "wc", "giat", "kho"), 2.3),
}

# TCVN 13967:2024 mục 5.8: phòng ở, bếp, phòng ăn cần ánh sáng tự nhiên
NEED_DAYLIGHT = ("ngu", "khach", "sinh_hoat", "lam_viec", "an", "bep")

ROOM_TYPE_NAMES = {
    "ngu": "phòng ngủ", "khach": "phòng khách", "sinh_hoat": "phòng sinh hoạt chung", "wc": "phòng vệ sinh",
    "kho": "kho", "bep": "bếp", "an": "phòng ăn", "lam_viec": "phòng làm việc", "tho": "phòng thờ",
    "giat": "phòng giặt",
}
STEP_GAP = 0.05  # khe hở cho phép giữa bậc tam cấp và mép sàn
PROBE = 0.4  # điểm thử phía bên kia cửa: xa hơn bề dày tường
NORMAL = {"truoc": (0.0, -1.0), "sau": (0.0, 1.0), "trai": (-1.0, 0.0), "phai": (1.0, 0.0)}


@rule("dien_tich_phong", "cong_nang", "Diện tích sử dụng tối thiểu của phòng", "tcvn13967_5.10", loai=NHA_O)
def room_area(ctx: Context):
    rooms = {p.id: p for p in ctx.bt.phong}
    for p in ctx.bt.phong:
        need = MIN_AREA.get(p.loai)
        if need is None:
            continue
        area = ctx.clear_area(p)
        if p.loai in LIVING:  # không gian mở: tính cả các phòng thông với nó (trừ thang, hành lang)
            area += sum(ctx.clear_area(rooms[o]) for o in p.mo_thong
                        if o in rooms and rooms[o].loai not in ("thang", "hanh_lang"))
        if area < need - 1e-6:
            yield error(f"{p.ten} ({p.id}) có diện tích sử dụng {square_metres(area)}, nhỏ hơn mức tối thiểu "
                        f"{square_metres(need)} cho {ROOM_TYPE_NAMES[p.loai]}", p.id)
        elif p.loai == "ngu" and area < BED_DOUBLE - 1e-6:
            yield hint(f"{p.ten} ({p.id}) rộng {square_metres(area)}: đủ cho giường đơn; giường đôi cần ít nhất "
                       f"{square_metres(BED_DOUBLE)}", p.id)
    for t in ctx.bt.tang:
        group = [p for p in ctx.bt.phong if p.tang == t.id and p.loai in ("bep", "an")]
        if not any(p.loai == "bep" for p in group):
            continue
        area = sum(ctx.clear_area(p) for p in group)
        if area < KITCHEN_DINING - 1e-6:
            yield error(f"bếp và chỗ ăn ở {lower_first(t.ten)} cộng lại {square_metres(area)}, nhỏ hơn mức tối thiểu "
                        f"{square_metres(KITCHEN_DINING)}", *(p.id for p in group))


@rule("dien_tich_yeu_cau", "cong_nang", "Diện tích phòng theo yêu cầu của người dùng", "yeu_cau_nguoi_dung")
def requested_area(ctx: Context):
    """So diện tích lọt lòng của từng phòng (riêng phòng đó) với số người dùng nêu.

    Thiếu quá mức thì cảnh báo; thừa quá mức thì gợi ý (chỗ thừa có thể nhường cho phòng đang thiếu)."""
    for p in ctx.bt.phong:
        if p.dt_yeu_cau_m2 is None:
            continue
        area, want = ctx.clear_area(p), p.dt_yeu_cau_m2
        off = (area - want) / want
        head = f"{p.ten} ({p.id}) rộng {square_metres(area)} lọt lòng, người dùng yêu cầu {square_metres(want)}"
        if off < -REQUEST_TOLERANCE - 1e-9:
            yield warning(f"{head} (thiếu {round(-off * 100)} %)", p.id)
        elif off > REQUEST_TOLERANCE + 1e-9:
            yield hint(f"{head} (thừa {round(off * 100)} %); có thể nhường chỗ cho phòng đang thiếu", p.id)


@rule("cao_thong_thuy", "cong_nang", "Chiều cao thông thủy tối thiểu", "tcvn13967_5.9", loai=NHA_O)
def clear_height(ctx: Context):
    for p in ctx.bt.phong:
        need = CLEAR_HEIGHT.get(p.loai)
        if need is None:
            continue
        h = ctx.clear_height(p.tang)
        if h < need - 1e-6:
            yield error(f"{p.ten} ({p.id}) cao thông thủy {metres(h)}, thấp hơn mức tối thiểu {metres(need)} "
                        f"cho {ROOM_TYPE_NAMES[p.loai]}", p.id)


def door_centre(p: Phong, c: Cua) -> Pt:
    """Tâm cửa trên cạnh phòng `p` (đường ranh giữa hai phòng, hay mặt ngoài tường bao)."""
    h = p.hcn
    horizontal = c.canh in ("truoc", "sau")
    edge_len = h.rong if horizontal else h.sau
    along = (h.x if horizontal else h.y) + (c.cach_m if c.cach_m is not None else edge_len / 2)
    line = {"truoc": h.y, "sau": h.y2, "trai": h.x, "phai": h.x2}[c.canh]
    return (along, line) if horizontal else (line, along)


def door_target(ctx: Context, c: Cua) -> str | None:
    """Phía bên kia cửa đi: id phòng, 'bc:<id>' nếu là ban công, 'mai:<id>' nếu ra sân thượng trên mái bằng của tầng
    dưới (có lan can đủ cao), 'ngoai' nếu ra sân, None nếu ra khoảng không."""
    p = next(r for r in ctx.bt.phong if r.id == c.phong)
    centre = door_centre(p, c)
    n = NORMAL[c.canh]
    probe: Pt = (centre[0] + n[0] * PROBE, centre[1] + n[1] * PROBE)
    other = ctx.room_at(p.tang, probe)
    if other is not None:
        return other.id
    ground = p.tang == ctx.bt.tang_1
    for b in ctx.bt.ban_cong:
        x0, y0, x1, y1 = rect(b.hcn)
        if b.tang == p.tang and x0 - 1e-6 <= probe[0] <= x1 + 1e-6 and y0 - 1e-6 <= probe[1] <= y1 + 1e-6:
            return "ngoai" if ground else f"bc:{b.id}"
    inside = any(x0 < probe[0] < x1 and y0 < probe[1] < y1 for x0, y0, x1, y1 in ctx.footprint(p.tang))
    if inside:
        return None  # trong nhà mà không thuộc phòng nào: không xảy ra khi phòng lát kín tầng
    if ground:
        return "ngoai"
    r = terrace_at(ctx, p.tang, probe)
    return f"mai:{r.id}" if r is not None else None


def terrace_at(ctx: Context, tang: str, p: Pt):
    """Mái bằng của tầng ngay dưới `tang` chứa điểm p và có tường chắn hay lan can kính đủ cao: đi ra được."""
    i = ctx.bt.storey_index(tang)
    if i == 0:
        return None
    below = ctx.bt.tang[i - 1].id
    for r in ctx.bt.mai:
        if r.kieu != "bang" or r.tren_tang != below or r.tuong_chan_m <= 0:
            continue
        x0, y0, x1, y1 = rect(r.hcn)
        high = ctx.asm.railing_h if r.lan_can == "kinh" else r.tuong_chan_m
        if x0 < p[0] < x1 and y0 < p[1] < y1 and high >= ctx.asm.railing_h - 1e-6:
            return r
    return None


def access_graph(ctx: Context) -> tuple[dict[str, set[str]], list[Cua]]:
    """Đồ thị đi lại giữa phòng, ban công và 'ngoai'; kèm danh sách cửa đi dẫn ra khoảng không."""
    g: dict[str, set[str]] = {p.id: set() for p in ctx.bt.phong}
    g["ngoai"] = set()
    for b in ctx.bt.ban_cong:
        g[f"bc:{b.id}"] = set()
    for r in ctx.bt.mai:
        g[f"mai:{r.id}"] = set()

    def link(a: str, b: str) -> None:
        g[a].add(b)
        g[b].add(a)

    void: list[Cua] = []
    for c in ctx.bt.cua:
        if c.loai != "cua_di" or c.id not in ctx.elements:
            continue
        target = door_target(ctx, c)
        if target is None:
            void.append(c)
        else:
            link(c.phong, target)
    for p in ctx.bt.phong:
        for o in p.mo_thong:
            if o in g:
                link(p.id, o)
    for e in ctx.asm.open_edges.get(ctx.bt.tang_1, []):  # phòng hở ở tầng 1 (hiên, hành lang hở) thông ra sân
        link(e.room, "ngoai")
    for d in ctx.bt.doc_xe:  # dốc xe: phòng hầm ở chân dốc thông ra sân
        (ax, ay), (bx, by) = ramp_low_edge(d)
        n = NORMAL[d.huong_xuong]
        room = ctx.room_at(d.tang, ((ax + bx) / 2 + n[0] * PROBE, (ay + by) / 2 + n[1] * PROBE))
        if room is not None:
            link(room.id, "ngoai")
    tang = [t.id for t in ctx.bt.tang]
    for i in range(len(tang) - 1):  # thang bộ, thang máy chồng nhau nối hai tầng liền kề
        for p in ctx.bt.phong:
            if p.tang != tang[i] or p.loai not in ("thang", "thang_may"):
                continue
            for q in ctx.bt.phong:
                if q.tang == tang[i + 1] and q.loai == p.loai and rects_overlap(rect(p.hcn), rect(q.hcn)):
                    link(p.id, q.id)
    return g, void


@rule("loi_di", "cong_nang", "Nhà có lối vào và đi tới được mọi phòng", "nguyen_tac")
def reachability(ctx: Context):
    g, void = access_graph(ctx)
    for c in void:
        yield error(f"cửa đi {c.id} của {_room_name(ctx, c.phong)} mở ra khoảng không (không có phòng, ban công hay "
                    "mái bằng có lan can phía bên kia)", c.id)
    if not g["ngoai"]:
        yield error("nhà không có cửa đi nào ra ngoài ở tầng 1")
        return
    seen = {"ngoai"}
    todo = deque(["ngoai"])
    while todo:
        for nxt in g[todo.popleft()]:
            if nxt not in seen:
                seen.add(nxt)
                todo.append(nxt)
    for p in ctx.bt.phong:
        if p.id not in seen:
            yield error(f"{p.ten} ({p.id}) không đi tới được từ cửa chính: thiếu cửa đi, mở thông hoặc cầu thang nối",
                        p.id)
    for b in ctx.bt.ban_cong:
        if ctx.bt.storey_index(b.tang) > ctx.bt.ground_index and f"bc:{b.id}" not in seen:
            yield warning(f"{b.ten} ({b.id}) không có cửa đi nào ra", b.id)


@rule("bac_len_san", "cong_nang", "Bậc tam cấp dẫn lên sàn nhà, sảnh hoặc hiên", "nguyen_tac")
def steps_reach_floor(ctx: Context):
    """Cạnh cao của bậc phải áp sát sàn tầng 1 (khối nhà hoặc sảnh, hiên có sàn); hở ra thì bậc đứng giữa sân."""
    s = ctx.bt.tang_1
    floors = [*ctx.footprint(s), *(rect(b.hcn) for b in ctx.bt.ban_cong if b.tang == s and b.co_san)]
    for b in ctx.bt.bac:
        x0, y0, x1, y1 = rect(b.hcn)
        nx, ny = NORMAL[b.huong_xuong]
        edge = [((x0 + x1) / 2 + t * (x1 - x0) * abs(ny), (y0 + y1) / 2 + t * (y1 - y0) * abs(nx))
                for t in (-0.4, 0.0, 0.4)]
        half = (y1 - y0) / 2 if ny else (x1 - x0) / 2
        up = [(px - nx * (half + STEP_GAP), py - ny * (half + STEP_GAP)) for px, py in edge]
        if all(any(a - 1e-6 <= px <= c + 1e-6 and b0 - 1e-6 <= py <= d + 1e-6 for a, b0, c, d in floors)
               for px, py in up):
            continue
        yield error(f"bậc tam cấp {b.id} không dẫn lên sàn nào: phía trên bậc là sân trống. Dời bậc sát mép nhà, "
                    f"hoặc thêm sảnh (ban_cong tầng {s}, co_san = true, lan_can = khong) lấp khoảng giữa bậc và nhà",
                    b.id)


@rule("anh_sang_tu_nhien", "cong_nang", "Phòng ở, bếp, phòng ăn có cửa trên tường ngoài", "tcvn13967_5.8",
      loai=NHA_O)
def daylight(ctx: Context):
    rooms = {p.id: p for p in ctx.bt.phong}
    lit = {c.phong for c in ctx.bt.cua
           if c.id in ctx.elements and ctx.elements[c.id].props.get("tuong_bao") == 1}
    # phòng mở thông với phòng có cửa ngoài cũng được tính là có ánh sáng
    changed = True
    while changed:
        changed = False
        for p in ctx.bt.phong:
            if p.id not in lit and any(o in lit for o in p.mo_thong if o in rooms):
                lit.add(p.id)
                changed = True
    for p in ctx.bt.phong:
        if p.loai in NEED_DAYLIGHT and p.id not in lit:
            yield warning(f"{p.ten} ({p.id}) không có cửa sổ hay cửa đi nào trên tường ngoài, thiếu ánh sáng và "
                          "thông gió tự nhiên", p.id)


@rule("cot_trong_phong", "cong_nang", "Cột khung nằm trong tường, không lộ giữa phòng", "so_bo_ket_cau", loai=NHA_O)
def column_in_room(ctx: Context):
    st = ctx.style
    for c in ctx.frame.columns:
        if c.round:
            continue
        for s in c.storeys:
            if ctx.asm.on_open_edge(s, c.src, st.t_int / 2):
                continue  # cột ở mép phòng hở (hiên, hành lang hở) lộ ra là có chủ ý
            if not _in_wall(ctx, (c.x, c.y), s, st.t_ext):
                room = ctx.room_at(s, (c.x, c.y))
                if room is not None and room.loai == "de_xe":
                    continue  # chỗ để xe có cột giữa là bình thường
                where = f"giữa {lower_first(room.ten)} ({room.id})" if room else "ngoài tường"
                yield warning(f"cột {c.id} ở tầng {s} lộ ra {where}, không nằm trong tường nào", c.id)


@rule("cot_trong_loi", "cong_nang", "Cột khung không đứng giữa cầu thang, giếng thang máy", "so_bo_ket_cau")
def column_in_core(ctx: Context):
    """Mọi loại công trình: lưới cột có cột giữa sàn; cột rơi vào cầu thang hay giếng thang máy là đụng nhau."""
    st = ctx.style
    for c in ctx.frame.columns:
        if c.round:
            continue
        for s in c.storeys:
            room = ctx.room_at(s, (c.x, c.y))
            if room is None or room.loai not in ("thang", "thang_may") or _in_wall(ctx, (c.x, c.y), s, st.t_ext):
                continue
            yield error(f"cột {c.id} ở tầng {s} đứng giữa {lower_first(room.ten)} ({room.id}): dời lõi thang cho tường "
                        "lõi trùng đường lưới cột, hoặc đổi luoi_cot_m", c.id, room.id)
            break


def _in_wall(ctx: Context, p: Pt, s: str, t_ext: float) -> bool:
    for w in ctx.asm.walls.get(s, []):
        dist, along = seg_distance(p, w.a, w.b)
        length = ((w.b[0] - w.a[0]) ** 2 + (w.b[1] - w.a[1]) ** 2) ** 0.5
        limit = t_ext + 0.01 if w.kind == "ngoai" else t_ext / 2 + 0.01
        if dist <= limit and -0.3 <= along <= length + 0.3:
            return True
    return False


def _room_name(ctx: Context, pid: str) -> str:
    p: Phong | None = next((r for r in ctx.bt.phong if r.id == pid), None)
    return f"{lower_first(p.ten)} ({p.id})" if p else pid
