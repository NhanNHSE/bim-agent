"""Kiểm tính nhất quán của bản thiết kế (id, tham chiếu, hình nằm trong khu đất, phòng lát kín tầng…).

Đây chưa phải kiểm tra công năng hay quy chuẩn (xem rules/); chỉ là điều kiện để dựng được. Mỗi hàm `_check_*` kiểm một
loại mục và ghi phát hiện vào `_Check`; `_CHECKS` là thứ tự chạy, cũng là thứ tự phát hiện in ra.
"""

from __future__ import annotations

from backend.building.geometry.plan import Grid, label_cells, rect_contains, rects_overlap, union_cells
from backend.building.library.door_shapes import DOOR_TEMPLATES, WINDOW_TEMPLATES
from backend.building.library.styles import load_materials, load_style
from backend.design.findings import Finding
from backend.design.houses import TOUCH, gap
from backend.design.queries import (
    RAMP_MAX_SLOPE,
    covers,
    crane_rails,
    crane_span_lines,
    edge_line,
    face_segment,
    footprint_rects,
    hall_voids,
    on_rect_edge,
    opening_room,
    opening_segment,
    overlap,
    ramp_geometry,
    ramp_low_edge,
    rect,
)
from backend.design.schema import BanThietKe, CauTruc, Cua, DocXe, Khoi, Lam, Mai, VachKinh
from backend.number_format import rounded

COLLECTIONS = ("tang", "khoi", "phong", "cua", "cot", "ban_cong", "mai", "bac", "doc_xe", "vach_kinh", "lam",
               "cau_truc")
MIN_PLINTH = 0.05  # m: nền nhà phụ cao hơn mặt sân ít nhất chừng này
MAX_STOREY_H = 6.0  # tầng cao hơn chỉ cho nhà xưởng
MAX_CONCRETE_SPAN = 12.0  # nhịp lớn hơn cần khung thép
MAX_DOOR = (6.0, 5.0)  # cửa thường; cửa cuốn tới giới hạn của khuôn mẫu (8 × 7 m)
ROOF_SLOPE_TON = (3.0, 15.0)
ROOF_SLOPE_TILE = 15.0
CRANE_HEADROOM = 1.5  # từ mặt ray tới đỉnh cột: chỗ cho dầm cầu trục, xe con
CRANE_CLEARANCE = 1.0  # văn phòng, sàn lửng trong nhịp phải thấp hơn mặt ray chừng này thì cầu trục mới chạy qua


def consistency(bt: BanThietKe) -> list[Finding]:
    """Kiểm nhất quán trên bản đã nở tầng điển hình; phát hiện lặp ở các tầng điển hình gộp về mục gốc.

    Khai báo tầng điển hình sai thì báo lỗi đó và kiểm phần còn lại trên bản gọn (chưa nở được).
    """
    from backend.design.typical import expand, merge_copies, template_errors

    errs = template_errors(bt)
    if errs:
        return [*errs, *_consistency(bt)]
    return merge_copies(_consistency(expand(bt)), [t.id for t in bt.tang])


def _consistency(bt: BanThietKe) -> list[Finding]:
    c = _Check(bt)
    for check in _CHECKS:
        check(c)
    return c.found


class _Check:
    """Bản thiết kế đang kiểm, vài bảng tra dùng chung và danh sách phát hiện."""

    def __init__(self, bt: BanThietKe):
        self.bt = bt
        self.found: list[Finding] = []
        self.storeys = [t.id for t in bt.tang]
        self.rooms = {p.id: p for p in bt.phong}
        self.site = (0.0, 0.0, bt.khu_dat.rong_m, bt.khu_dat.dai_m)
        self.style = None  # `_check_style` nạp; None nếu gói phong cách sai

    def err(self, ma: str, msg: str, *ids: str) -> None:
        self.found.append(Finding("loi", ma, msg, ids))

    def warn(self, ma: str, msg: str, *ids: str) -> None:
        self.found.append(Finding("canh_bao", ma, msg, ids))

    def need_storey(self, ref: str, owner: str) -> bool:
        if ref not in self.storeys:
            self.err("tham_chieu", f"{owner} trỏ tới tầng '{ref}' không có", owner)
            return False
        return True


# ───────────────────────── id, tầng, phong cách ─────────────────────────


def _check_ids(c: _Check) -> None:
    """Id không trùng trong toàn bản thiết kế."""
    seen: dict[str, str] = {}
    for coll in COLLECTIONS:
        for item in getattr(c.bt, coll):
            if item.id in seen:
                c.err("id_trung", f"id '{item.id}' dùng hai lần ({seen[item.id]} và {coll})", item.id)
            seen[item.id] = coll


def _check_storeys(c: _Check) -> None:
    bt = c.bt
    ham = [t.ham for t in bt.tang]
    if all(ham):
        c.err("tang_ham_thu_tu", "mọi tầng đều là tầng hầm; phải có ít nhất một tầng trên mặt đất")
    elif any(ham[bt.ground_index:]):
        c.err("tang_ham_thu_tu", "tầng hầm phải đứng đầu danh sách tầng (từ dưới lên), trước tầng 1",
              *[t.id for t in bt.tang[bt.ground_index:] if t.ham])
    mats = load_materials()
    for t in bt.tang:
        if t.cao_m > MAX_STOREY_H + 1e-9 and bt.loai_cong_trinh != "nha_xuong":
            c.err("tang_cao", f"tầng {t.id} cao {rounded(t.cao_m)} m; tầng cao quá {rounded(MAX_STOREY_H)} m chỉ cho "
                  "nhà xưởng (loai_cong_trinh = nha_xuong)", t.id)
        if t.vat_lieu_tuong is not None and t.vat_lieu_tuong not in mats:
            c.err("vat_lieu", f"tầng {t.id}: vat_lieu_tuong '{t.vat_lieu_tuong}' không có; các vật liệu: "
                  f"{', '.join(mats)}", t.id)


def _check_style(c: _Check) -> None:
    try:
        c.style = load_style(c.bt.phong_cach.goi, c.bt.phong_cach.vat_lieu)
    except KeyError as e:
        c.err("phong_cach", e.args[0])


# ───────────────────────── khối, mục ngoài nhà, mái ─────────────────────────


def _check_blocks(c: _Check) -> None:
    for k in c.bt.khoi:
        ok = c.need_storey(k.tu_tang, k.id) & c.need_storey(k.den_tang, k.id)
        if ok and c.storeys.index(k.tu_tang) > c.storeys.index(k.den_tang):
            c.err("thu_tu_tang", f"khối {k.id}: tu_tang ở trên den_tang", k.id)
        if not rect_contains(c.site, rect(k.hcn)):
            c.err("ngoai_khu_dat", f"khối {k.id} vượt ra ngoài khu đất", k.id)
        _check_block_spans(c, k)
        if ok and k.outbuilding:
            _check_low_block(c, k)


def _check_low_block(c: _Check, k: Khoi) -> None:
    """Chiều cao, cốt nền riêng chỉ dùng cho khối một tầng đứng rời: xây liền thì mái và sàn của nó cắt ngang tường nhà
    bên."""
    storey = next(t for t in c.bt.tang if t.id == k.tu_tang)
    if k.tu_tang != k.den_tang or k.tu_tang != c.bt.tang_1 or k.thong_tang:
        c.err("khoi_thap", f"khối {k.id}: chiều cao, cốt nền riêng (cao_m, nen_m) chỉ dùng cho khối một tầng ở tầng 1",
              k.id)
    elif k.cao_m is not None and k.cao_m > storey.cao_m + 1e-9:
        c.err("khoi_thap", f"khối {k.id} cao {rounded(k.cao_m)} m, phải thấp hơn hoặc bằng chiều cao tầng "
              f"{rounded(storey.cao_m)} m", k.id)
    yard = c.bt.khu_dat.cot_san_m
    if k.nen_m is not None and k.nen_m < yard + MIN_PLINTH - 1e-9:
        c.err("khoi_thap", f"khối {k.id}: nền ở cốt {k.nen_m:+.2f}, phải cao hơn mặt sân ({yard:+.2f}) ít nhất "
              f"{round(MIN_PLINTH * 100)} cm để nước không vào".replace(".", ","), k.id)
    near = [o.id for o in c.bt.khoi if o.id != k.id and gap(o.hcn, k.hcn) < TOUCH]
    if near:
        c.err("khoi_thap", f"khối {k.id} có chiều cao hoặc cốt nền riêng (cao_m, nen_m) nên phải đứng rời, đang áp vào "
              f"khối {', '.join(near)}", k.id, *near)


def _check_block_spans(c: _Check, k: Khoi) -> None:
    if k.luoi_cot_m is not None and (k.nhip_x_m or k.nhip_y_m):
        c.err("nhip_khoi", f"khối {k.id}: chỉ khai một trong hai, luoi_cot_m (lưới đều) hoặc nhip_x_m/nhip_y_m", k.id)
    for name, spans, size in (("nhip_x_m", k.nhip_x_m, k.hcn.rong), ("nhip_y_m", k.nhip_y_m, k.hcn.sau)):
        if spans and abs(sum(spans) - size) > 0.02:
            c.err("nhip_khoi", f"khối {k.id}: tổng {name} là {sum(spans):.2f} m, phải bằng "
                  f"{'bề rộng' if name == 'nhip_x_m' else 'chiều sâu'} khối {size:.2f} m", k.id)
        if spans and max(spans) > MAX_CONCRETE_SPAN + 1e-9 and c.style is not None and c.style.frame != "thep":
            c.err("nhip_lon", f"khối {k.id}: nhịp {rounded(max(spans))} m; nhịp quá {rounded(MAX_CONCRETE_SPAN)} m chỉ "
                  "dựng được với khung thép (phong_cach.goi = cong_nghiep)", k.id)


def _check_outdoor_items(c: _Check) -> None:
    """Ban công, bậc, dốc xe, cột nằm trong khu đất và gắn với tầng có thật."""
    bt = c.bt
    for item in [*bt.ban_cong, *bt.bac, *bt.doc_xe]:
        if not rect_contains(c.site, rect(item.hcn)):
            c.err("ngoai_khu_dat", f"{item.id} vượt ra ngoài khu đất", item.id)
    for col in bt.cot:
        c.need_storey(col.tang, col.id)
        if not (0 <= col.x <= c.site[2] and 0 <= col.y <= c.site[3]):
            c.err("ngoai_khu_dat", f"cột {col.id} nằm ngoài khu đất", col.id)
    for b in bt.ban_cong:
        c.need_storey(b.tang, b.id)


def _check_roofs(c: _Check) -> None:
    for m in c.bt.mai:
        c.need_storey(m.tren_tang, m.id)
        if m.kieu != "bang" and (m.vuon or m.lan_can == "kinh"):
            c.err("mai_chop_khong_vuon", f"mái {m.id} là mái dốc: vườn trên mái và lan can kính chỉ có ở mái bằng "
                  "(kieu = bang)", m.id)
        _check_roof_slope(c, m)
        _check_roof_extras(c, m)


def _check_roof_slope(c: _Check, m: Mai) -> None:
    if m.kieu == "ton" and not ROOF_SLOPE_TON[0] <= m.doc_deg <= ROOF_SLOPE_TON[1]:
        c.err("mai_doc", f"mái {m.id}: mái tôn dốc {ROOF_SLOPE_TON[0]:g}–{ROOF_SLOPE_TON[1]:g}° (dốc 10 % ≈ 5,7°), "
              f"đang là {rounded(m.doc_deg)}°", m.id)
    elif m.kieu in ("chop", "cong") and m.doc_deg < ROOF_SLOPE_TILE - 1e-9:
        c.err("mai_doc", f"mái {m.id}: mái chóp, mái cong dốc ít nhất {ROOF_SLOPE_TILE:g}°, đang là "
              f"{rounded(m.doc_deg)}°; mái dốc thấp thì dùng mái tôn (kieu = ton)", m.id)


def _check_roof_extras(c: _Check, m: Mai) -> None:
    """Cửa trời chỉ ở mái tôn, chồng diêm chỉ ở mái cong, và đủ chỗ cho chúng."""
    short = min(m.hcn.rong, m.hcn.sau)
    if m.cua_troi and m.kieu != "ton":
        c.err("cua_troi", f"mái {m.id}: cửa trời chỉ có ở mái tôn (kieu = ton)", m.id)
    elif m.cua_troi and m.cua_troi_rong_m > short / 3 + 1e-9:
        c.err("cua_troi", f"mái {m.id}: cửa trời rộng {rounded(m.cua_troi_rong_m)} m, quá một phần ba cạnh ngắn của "
              f"mái ({rounded(short)} m)", m.id)
    if m.chong_diem and m.kieu != "cong":
        c.err("chong_diem", f"mái {m.id}: mái chồng diêm chỉ có ở mái cong (kieu = cong)", m.id)
    elif m.chong_diem and short - 2 * m.lui_m < 2.0:
        c.err("chong_diem", f"mái {m.id}: cổ diêm lùi {m.lui_m:.1f} m mỗi phía thì tầng mái trên chỉ còn "
              f"{short - 2 * m.lui_m:.1f} m; cần ít nhất 2 m (giảm lui_m)", m.id)


# ───────────────────────── phòng ─────────────────────────


def _check_rooms(c: _Check) -> None:
    """Phòng thuộc tầng có thật, nằm trong khối của tầng, không chồng nhau, lát kín mặt bằng."""
    for p in c.bt.phong:
        c.need_storey(p.tang, p.id)
        for o in p.mo_thong:
            if o not in c.rooms:
                c.err("tham_chieu", f"phòng {p.id}: mo_thong trỏ tới phòng '{o}' không có", p.id)
            elif c.rooms[o].tang != p.tang:
                c.err("mo_thong_khac_tang", f"phòng {p.id} và {o} khác tầng, không thể mở thông", p.id, o)
    for s in c.storeys:
        _check_storey_tiling(c, s)


def _check_storey_tiling(c: _Check, s: str) -> None:
    footprint = footprint_rects(c.bt, s)
    rooms = [(p.id, rect(p.hcn)) for p in c.bt.phong if p.tang == s]
    if not footprint:
        if rooms:
            c.err("phong_khong_khoi", f"tầng {s} có phòng nhưng không có khối nhà nào", s)
        return
    halls, decks = hall_voids(c.bt, s)
    if not rooms:
        if not covers(halls, footprint):
            c.warn("tang_trong", f"tầng {s} chưa có phòng nào", s)
        return
    lab, problems = label_cells(footprint, rooms)
    for msg in problems:
        c.err("phong_sai_cho", f"tầng {s}: {msg}", s)
    grid = Grid([*footprint, *(r for _, r in rooms), *halls, *decks])
    void = set(union_cells(grid, halls)) - set(union_cells(grid, decks)) if halls else set()
    for pid, r in rooms:
        if any(cell in void for cell in union_cells(grid, [r])):
            c.err("phong_tren_khoang_thong", f"phòng {pid} ở tầng {s} nằm trong lòng khối thông tầng, chỗ không "
                  "có sàn; phòng ở tầng trên của khối thông tầng phải nằm trong một khối thường chồng lên trong lòng "
                  "nó (sàn lửng)", pid)
    empty = sum(grid.cell_area(i) for i in union_cells(grid, footprint) if i not in lab.label and i not in void)
    if empty > 0.05:
        c.warn("san_chua_co_phong", f"tầng {s} còn {empty:.1f} m² sàn chưa thuộc phòng nào", s)


# ───────────────────────── cửa ─────────────────────────


def _edge_position(c: _Check, d: Cua) -> tuple[float, float]:
    """(chiều dài cạnh phòng có cửa, tâm cửa tính từ đầu cạnh)."""
    hcn = c.rooms[d.phong].hcn
    length = hcn.rong if d.canh in ("truoc", "sau") else hcn.sau
    return length, d.cach_m if d.cach_m is not None else length / 2


def _check_doors(c: _Check) -> None:
    for d in c.bt.cua:
        if d.phong not in c.rooms:
            c.err("tham_chieu", f"cửa {d.id} trỏ tới phòng '{d.phong}' không có", d.id)
            continue
        templates = WINDOW_TEMPLATES if d.loai == "cua_so" else DOOR_TEMPLATES
        if d.mau not in templates:
            c.err("mau_cua", f"cửa {d.id}: không có mẫu '{d.mau}' cho {d.loai}; có: {', '.join(templates)}", d.id)
        _check_door_fits(c, d)
    _check_doors_apart(c)


def _check_door_fits(c: _Check, d: Cua) -> None:
    p = c.rooms[d.phong]
    length, centre = _edge_position(c, d)
    if centre - d.rong_m / 2 < 0.1 or centre + d.rong_m / 2 > length - 0.1:
        lo, hi = d.rong_m / 2 + 0.1, length - d.rong_m / 2 - 0.1
        fix = (f"cach_m phải từ {rounded(lo)} tới {rounded(hi)} m" if lo <= hi
               else f"cạnh quá ngắn cho cửa rộng {rounded(d.rong_m)} m, chọn cạnh khác hoặc cửa hẹp hơn")
        c.err("cua_ra_ngoai_canh", f"cửa {d.id} rộng {rounded(d.rong_m)} m, tâm cách đầu cạnh {rounded(centre)} m, "
              f"không nằm gọn trong cạnh {d.canh} dài {rounded(length)} m của phòng {p.id}: {fix}", d.id)
    if d.mau != "cuon" and (d.rong_m > MAX_DOOR[0] + 1e-9 or d.cao_m > MAX_DOOR[1] + 1e-9):
        c.err("cua_qua_lon", f"cửa {d.id} {rounded(d.rong_m)} × {rounded(d.cao_m)} m vượt {rounded(MAX_DOOR[0])} × "
              f"{rounded(MAX_DOOR[1])} m; cửa lớn hơn thì dùng cửa cuốn (mau = cuon, tới 8 × 7 m)", d.id)
    if p.tang in c.storeys and c.style is not None:
        h = opening_room(c.bt, p, d)
        if d.sill + d.cao_m > h - c.style.t_slab - 0.15:
            c.err("cua_qua_cao", f"cửa {d.id}: bệ {d.sill} + cao {d.cao_m} vượt chiều cao tường ({rounded(h)} m) ở "
                  f"tầng {p.tang}", d.id)


def _check_doors_apart(c: _Check) -> None:
    """Cửa trên cùng một đường tường (kể cả của hai phòng hai bên) không chồng hay sát nhau."""
    by_wall: dict[tuple, list] = {}
    for d in c.bt.cua:
        if d.phong not in c.rooms:
            continue
        p = c.rooms[d.phong]
        line, start = edge_line(p.hcn, d.canh)
        centre = start + _edge_position(c, d)[1]
        by_wall.setdefault((p.tang, line), []).append((centre - d.rong_m / 2, centre + d.rong_m / 2, d.id))
    for spans in by_wall.values():
        spans.sort()
        for (_a0, a1, ida), (b0, _b1, idb) in zip(spans, spans[1:], strict=False):
            if b0 < a1 + 0.1:
                c.err("cua_chong_nhau", f"cửa {ida} và {idb} chồng nhau hoặc sát nhau dưới 0,1 m", ida, idb)


# ───────────────────────── dốc xe, cầu trục ─────────────────────────


def _check_ramps(c: _Check) -> None:
    for d in c.bt.doc_xe:
        _check_ramp(c, d)


def _check_ramp(c: _Check, d: DocXe) -> None:
    bt = c.bt
    t = next((t for t in bt.tang if t.id == d.tang), None)
    if t is None or not t.ham:
        c.err("doc_xe_khong_cham_ham", f"dốc xe {d.id}: tang '{d.tang}' không phải tầng hầm", d.id)
        return
    r = rect(d.hcn)
    for s in {d.tang, bt.tang_1}:
        if any(rects_overlap(k, r) for k in footprint_rects(bt, s)):
            c.err("doc_xe_trong_nha", f"dốc xe {d.id} chồng lên khối nhà tầng {s}; dốc xe phải nằm ngoài nhà, đầu "
                  "thấp chạm tường hầm", d.id)
            return
    a, b = ramp_low_edge(d)
    if not any(on_rect_edge(a, b, k) for k in footprint_rects(bt, d.tang)):
        c.err("doc_xe_khong_cham_ham", f"dốc xe {d.id}: cạnh đầu thấp (phía {d.huong_xuong}) không nằm sát tường bao "
              f"của tầng hầm {d.tang}", d.id)
        return
    run, drop, slope = ramp_geometry(bt, d)
    if slope > RAMP_MAX_SLOPE + 1e-9:
        need = drop / RAMP_MAX_SLOPE
        c.warn("doc_xe_qua_doc", f"dốc xe {d.id} dốc {slope * 100:.1f} % (xuống {rounded(drop)} m trên {rounded(run)} "
               f"m), quá {RAMP_MAX_SLOPE * 100:.0f} %; cần dài ít nhất {rounded(need)} m", d.id)


def _check_cranes(c: _Check) -> None:
    for ct in c.bt.cau_truc:
        _check_crane(c, ct)


def _check_crane(c: _Check, ct: CauTruc) -> None:
    k = next((k for k in c.bt.khoi if k.id == ct.khoi), None)
    if k is None:
        c.err("tham_chieu", f"cầu trục {ct.id} trỏ tới khối '{ct.khoi}' không có", ct.id)
        return
    n = len(crane_span_lines(k)) - 1
    if ct.nhip > n:
        c.err("cau_truc", f"cầu trục {ct.id}: khối {k.id} chỉ có {n} nhịp theo cạnh ngắn, không có nhịp {ct.nhip}",
              ct.id)
        return
    if k.tu_tang not in c.storeys or k.den_tang not in c.storeys:
        return
    eave, floor = c.bt.top(k.den_tang), c.bt.elevation(k.tu_tang)
    if ct.cao_ray_m > eave - CRANE_HEADROOM + 1e-9:
        c.err("cau_truc", f"cầu trục {ct.id}: mặt ray cao {rounded(ct.cao_ray_m)} m, phải thấp hơn đỉnh cột "
              f"({rounded(eave)} m) ít nhất {rounded(CRANE_HEADROOM)} m cho dầm cầu trục và xe con", ct.id)
    elif ct.cao_ray_m < floor + 3.0 - 1e-9:
        c.err("cau_truc", f"cầu trục {ct.id}: mặt ray cao {rounded(ct.cao_ray_m)} m, quá thấp (ít nhất 3 m trên sàn)",
              ct.id)
    _check_crane_path(c, ct)


def _check_crane_path(c: _Check, ct: CauTruc) -> None:
    """Khối thường (văn phòng, sàn lửng) đứng trong nhịp mà cao tới gần ray thì cầu trục không chạy qua được."""
    axis, u0, u1, lo, hi = crane_rails(c.bt, ct)
    bay = (u0, lo, u1, hi) if axis == "y" else (lo, u0, hi, u1)
    for o in c.bt.khoi:
        if o.id == ct.khoi or o.thong_tang or o.den_tang not in c.storeys or not rects_overlap(rect(o.hcn), bay):
            continue
        top = c.bt.top(o.den_tang)
        if top > ct.cao_ray_m - CRANE_CLEARANCE + 1e-9:
            c.err("cau_truc", f"cầu trục {ct.id} chạy dọc nhịp {ct.nhip} thì vướng khối {o.id} cao {rounded(top)} m "
                  f"đứng trong nhịp đó (mặt ray cao {rounded(ct.cao_ray_m)} m): chọn nhịp khác hoặc dời khối {o.id}",
                  ct.id, o.id)


# ───────────────────────── vách kính, lam, ban công ─────────────────────────


def _check_facades(c: _Check) -> None:
    """Vách kính, lam: khối và tầng có thật, không xuống tầng hầm; vách kính không chồng nhau, không có cửa sổ."""
    bt = c.bt
    blocks = {k.id: k for k in bt.khoi}
    for it in [*bt.vach_kinh, *bt.lam]:
        _check_facade_item(c, it, blocks.get(it.khoi))

    def placed(items) -> list:
        """[(mục, đoạn mặt nhà nó chiếm, các tầng nó phủ)]"""
        return [(it, face_segment(blocks[it.khoi], it.canh), set(bt.face_storeys(it)))
                for it in items if it.khoi in blocks]

    glass, fins = placed(bt.vach_kinh), placed(bt.lam)
    for i, (a, fa, sa) in enumerate(glass):
        for b, fb, sb in glass[i + 1:]:
            if sa & sb and overlap(fa, fb) > 1e-6:
                c.err("vach_kinh_chong", f"vách kính {a.id} và {b.id} chồng lên nhau trên cùng một mặt nhà", a.id, b.id)
    for d in bt.cua:
        if d.phong not in c.rooms:
            continue
        p = c.rooms[d.phong]
        seg = opening_segment(p, d)

        def over(items, storey=p.tang, seg=seg):
            """Mục đầu tiên phủ lên cửa này."""
            return next((it for it, face, ss in items if storey in ss and overlap(seg, face) > 1e-6), None)

        if d.loai == "cua_so" and (vk := over(glass)):
            c.err("cua_so_tren_vach_kinh", f"cửa sổ {d.id} nằm trên mặt có vách kính {vk.id}: vách kính đã là "
                  "kính, bỏ cửa sổ này", d.id)
        elif d.loai == "cua_di" and (lam := over(fins)):
            c.err("lam_che_cua", f"lam {lam.id} chắn trước cửa đi {d.id}: cho lam bắt đầu từ tầng trên cửa "
                  "(tu_tang) hoặc dời cửa sang mặt khác", lam.id, d.id)


def _check_facade_item(c: _Check, it: VachKinh | Lam, k: Khoi | None) -> None:
    what = "vách kính" if isinstance(it, VachKinh) else "lam"
    if k is None:
        c.err("tham_chieu", f"{what} {it.id} trỏ tới khối '{it.khoi}' không có", it.id)
        return
    bad = [x for x in (it.tu_tang, it.den_tang) if x is not None and x not in c.storeys]
    if bad:
        c.err("tham_chieu", f"{what} {it.id} trỏ tới tầng '{bad[0]}' không có", it.id)
        return
    if k.tu_tang not in c.storeys or k.den_tang not in c.storeys:
        return
    span = c.bt.face_storeys(it)
    if not span:
        c.err("thu_tu_tang", f"{what} {it.id}: tu_tang ở trên den_tang", it.id)
        return
    lo, hi = c.storeys.index(k.tu_tang), c.storeys.index(k.den_tang)
    if not all(lo <= c.storeys.index(s) <= hi for s in span):
        c.err("ngoai_khoi", f"{what} {it.id} chạy qua tầng mà khối {k.id} không có (khối từ {k.tu_tang} tới "
              f"{k.den_tang})", it.id)
    if any(t.ham for t in c.bt.tang if t.id in span):
        c.err("vach_kinh_ham", f"{what} {it.id} không được chạy xuống tầng hầm", it.id)


def _check_balconies(c: _Check) -> None:
    """Ban công có sàn riêng không chồng lên khối nhà cùng tầng."""
    for b in c.bt.ban_cong:
        if b.co_san and any(rects_overlap(r, rect(b.hcn)) for r in footprint_rects(c.bt, b.tang)):
            c.err("ban_cong_chong_khoi", f"{b.id} có sàn riêng nhưng chồng lên khối nhà tầng {b.tang}", b.id)


_CHECKS = (
    _check_ids,
    _check_storeys,
    _check_style,
    _check_blocks,
    _check_outdoor_items,
    _check_roofs,
    _check_rooms,
    _check_doors,
    _check_ramps,
    _check_cranes,
    _check_facades,
    _check_balconies,
)
