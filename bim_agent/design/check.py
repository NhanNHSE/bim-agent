"""Đọc bản thiết kế và kiểm tra tính nhất quán (id, tham chiếu, hình nằm trong khu đất, phòng lát kín tầng…).

Đây chưa phải kiểm tra công năng hay quy chuẩn (đợt 2); chỉ là điều kiện để dựng được.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from bim_agent.design.findings import Finding
from bim_agent.design.schema import HCN, BanThietKe, CauTruc, Cua, DocXe, Khoi, Lam, Phong, VachKinh
from bim_agent.geometry.plan import Grid, Rect, label_cells, rect_contains, rects_overlap, union_cells
from bim_agent.library.components import DOOR_TEMPLATES, WINDOW_TEMPLATES
from bim_agent.library.styles import load_materials, load_style


class DesignError(Exception):
    def __init__(self, findings: list[Finding]):
        self.findings = findings
        super().__init__("\n".join(str(f) for f in findings))


def _vn(v: float) -> str:
    """Số kiểu Việt Nam, tối đa 2 chữ số thập phân: 3.4 → '3,4'."""
    return f"{round(v, 2):g}".replace(".", ",")


def rect(h: HCN) -> tuple[float, float, float, float]:
    return (h.x, h.y, h.x2, h.y2)


def load(path: str | Path) -> BanThietKe:
    """Đọc file JSON, kiểm khuôn mẫu và tính nhất quán. Có lỗi thì ném DesignError liệt kê đủ mọi lỗi."""
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    try:
        bt = BanThietKe.model_validate(raw)
    except ValidationError as e:
        raise DesignError(
            [Finding("loi", "khuon_mau", f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}") for err in e.errors()]
        ) from None
    errs = [f for f in consistency(bt) if f.muc == "loi"]
    if errs:
        raise DesignError(errs)
    return bt


def consistency(bt: BanThietKe) -> list[Finding]:
    """Kiểm nhất quán trên bản đã nở tầng điển hình; phát hiện lặp ở các tầng điển hình gộp về mục gốc.

    Khai báo tầng điển hình sai thì báo lỗi đó và kiểm phần còn lại trên bản gọn (chưa nở được).
    """
    from bim_agent.design.typical import expand, merge_copies, template_errors

    errs = template_errors(bt)
    if errs:
        return [*errs, *_consistency(bt)]
    return merge_copies(_consistency(expand(bt)), [t.id for t in bt.tang])


def _consistency(bt: BanThietKe) -> list[Finding]:
    out: list[Finding] = []

    def err(ma: str, msg: str, *ids: str) -> None:
        out.append(Finding("loi", ma, msg, ids))

    def warn(ma: str, msg: str, *ids: str) -> None:
        out.append(Finding("canh_bao", ma, msg, ids))

    # id không trùng trong toàn bản thiết kế
    seen: dict[str, str] = {}
    for coll in ("tang", "khoi", "phong", "cua", "cot", "ban_cong", "mai", "bac", "doc_xe", "vach_kinh", "lam",
                 "cau_truc"):
        for item in getattr(bt, coll):
            if item.id in seen:
                err("id_trung", f"id '{item.id}' dùng hai lần ({seen[item.id]} và {coll})", item.id)
            seen[item.id] = coll
    storeys = [t.id for t in bt.tang]
    rooms = {p.id: p for p in bt.phong}
    ham = [t.ham for t in bt.tang]
    if all(ham):
        err("tang_ham_thu_tu", "mọi tầng đều là tầng hầm; phải có ít nhất một tầng trên mặt đất")
    elif any(ham[bt.ground_index:]):
        err("tang_ham_thu_tu", "tầng hầm phải đứng đầu danh sách tầng (từ dưới lên), trước tầng 1",
            *[t.id for t in bt.tang[bt.ground_index:] if t.ham])
    mats = load_materials()
    for t in bt.tang:
        if t.cao_m > MAX_STOREY_H + 1e-9 and bt.loai_cong_trinh != "nha_xuong":
            err("tang_cao", f"tầng {t.id} cao {_vn(t.cao_m)} m; tầng cao quá {_vn(MAX_STOREY_H)} m chỉ cho nhà xưởng "
                "(loai_cong_trinh = nha_xuong)", t.id)
        if t.vat_lieu_tuong is not None and t.vat_lieu_tuong not in mats:
            err("vat_lieu", f"tầng {t.id}: vat_lieu_tuong '{t.vat_lieu_tuong}' không có; các vật liệu: "
                f"{', '.join(mats)}", t.id)

    def need_storey(ref: str, owner: str) -> bool:
        if ref not in storeys:
            err("tham_chieu", f"{owner} trỏ tới tầng '{ref}' không có", owner)
            return False
        return True

    try:
        style = load_style(bt.phong_cach.goi, bt.phong_cach.vat_lieu)
    except KeyError as e:
        err("phong_cach", e.args[0])
        style = None

    site = (0.0, 0.0, bt.khu_dat.rong_m, bt.khu_dat.dai_m)
    for k in bt.khoi:
        ok = need_storey(k.tu_tang, k.id) & need_storey(k.den_tang, k.id)
        if ok and storeys.index(k.tu_tang) > storeys.index(k.den_tang):
            err("thu_tu_tang", f"khối {k.id}: tu_tang ở trên den_tang", k.id)
        if not rect_contains(site, rect(k.hcn)):
            err("ngoai_khu_dat", f"khối {k.id} vượt ra ngoài khu đất", k.id)
        if k.luoi_cot_m is not None and (k.nhip_x_m or k.nhip_y_m):
            err("nhip_khoi", f"khối {k.id}: chỉ khai một trong hai, luoi_cot_m (lưới đều) hoặc nhip_x_m/nhip_y_m", k.id)
        for name, spans, size in (("nhip_x_m", k.nhip_x_m, k.hcn.rong), ("nhip_y_m", k.nhip_y_m, k.hcn.sau)):
            if spans and abs(sum(spans) - size) > 0.02:
                err("nhip_khoi", f"khối {k.id}: tổng {name} là {sum(spans):.2f} m, phải bằng "
                    f"{'bề rộng' if name == 'nhip_x_m' else 'chiều sâu'} khối {size:.2f} m", k.id)
            if spans and max(spans) > MAX_CONCRETE_SPAN + 1e-9 and style is not None and style.frame != "thep":
                err("nhip_lon", f"khối {k.id}: nhịp {_vn(max(spans))} m; nhịp quá {_vn(MAX_CONCRETE_SPAN)} m chỉ dựng "
                    "được với khung thép (phong_cach.goi = cong_nghiep)", k.id)
    for coll in ("ban_cong", "bac", "doc_xe"):
        for item in getattr(bt, coll):
            if not rect_contains(site, rect(item.hcn)):
                err("ngoai_khu_dat", f"{item.id} vượt ra ngoài khu đất", item.id)
    for c in bt.cot:
        need_storey(c.tang, c.id)
        if not (0 <= c.x <= site[2] and 0 <= c.y <= site[3]):
            err("ngoai_khu_dat", f"cột {c.id} nằm ngoài khu đất", c.id)
    for b in bt.ban_cong:
        need_storey(b.tang, b.id)
    for m in bt.mai:
        need_storey(m.tren_tang, m.id)
        if m.kieu != "bang" and (m.vuon or m.lan_can == "kinh"):
            err("mai_chop_khong_vuon", f"mái {m.id} là mái dốc: vườn trên mái và lan can kính chỉ có ở mái bằng "
                "(kieu = bang)", m.id)
        if m.kieu == "ton" and not ROOF_SLOPE_TON[0] <= m.doc_deg <= ROOF_SLOPE_TON[1]:
            err("mai_doc", f"mái {m.id}: mái tôn dốc {ROOF_SLOPE_TON[0]:g}–{ROOF_SLOPE_TON[1]:g}° (dốc 10 % ≈ 5,7°), "
                f"đang là {_vn(m.doc_deg)}°", m.id)
        elif m.kieu in ("chop", "cong") and m.doc_deg < ROOF_SLOPE_TILE - 1e-9:
            err("mai_doc", f"mái {m.id}: mái chóp, mái cong dốc ít nhất {ROOF_SLOPE_TILE:g}°, đang là "
                f"{_vn(m.doc_deg)}°; mái dốc thấp thì dùng mái tôn (kieu = ton)", m.id)
        if m.cua_troi and m.kieu != "ton":
            err("cua_troi", f"mái {m.id}: cửa trời chỉ có ở mái tôn (kieu = ton)", m.id)
        elif m.cua_troi and m.cua_troi_rong_m > min(m.hcn.rong, m.hcn.sau) / 3 + 1e-9:
            err("cua_troi", f"mái {m.id}: cửa trời rộng {_vn(m.cua_troi_rong_m)} m, quá một phần ba cạnh ngắn của "
                f"mái ({_vn(min(m.hcn.rong, m.hcn.sau))} m)", m.id)
        if m.chong_diem and m.kieu != "cong":
            err("chong_diem", f"mái {m.id}: mái chồng diêm chỉ có ở mái cong (kieu = cong)", m.id)
        elif m.chong_diem and min(m.hcn.rong, m.hcn.sau) - 2 * m.lui_m < 2.0:
            err("chong_diem", f"mái {m.id}: cổ diêm lùi {m.lui_m:.1f} m mỗi phía thì tầng mái trên chỉ còn "
                f"{min(m.hcn.rong, m.hcn.sau) - 2 * m.lui_m:.1f} m; cần ít nhất 2 m (giảm lui_m)", m.id)

    # phòng: thuộc tầng có thật, nằm trong khối của tầng, không chồng nhau, lát kín mặt bằng
    for p in bt.phong:
        need_storey(p.tang, p.id)
        for o in p.mo_thong:
            if o not in rooms:
                err("tham_chieu", f"phòng {p.id}: mo_thong trỏ tới phòng '{o}' không có", p.id)
            elif rooms[o].tang != p.tang:
                err("mo_thong_khac_tang", f"phòng {p.id} và {o} khác tầng, không thể mở thông", p.id, o)
    for s in storeys:
        fp = footprint_rects(bt, s)
        rs = [(p.id, rect(p.hcn)) for p in bt.phong if p.tang == s]
        if not fp:
            if rs:
                err("phong_khong_khoi", f"tầng {s} có phòng nhưng không có khối nhà nào", s)
            continue
        halls, decks = hall_voids(bt, s)
        if not rs:
            if not _covers(halls, fp):
                warn("tang_trong", f"tầng {s} chưa có phòng nào", s)
            continue
        lab, problems = label_cells(fp, rs)
        for msg in problems:
            err("phong_sai_cho", f"tầng {s}: {msg}", s)
        grid = Grid([*fp, *(r for _, r in rs), *halls, *decks])
        void = set(union_cells(grid, halls)) - set(union_cells(grid, decks)) if halls else set()
        for pid, r in rs:
            if any(c in void for c in union_cells(grid, [r])):
                err("phong_tren_khoang_thong", f"phòng {pid} ở tầng {s} nằm trong lòng khối thông tầng, chỗ không "
                    "có sàn; phòng ở tầng trên của khối thông tầng phải nằm trong một khối thường chồng lên trong lòng "
                    "nó (sàn lửng)", pid)
        empty = sum(grid.cell_area(c) for c in union_cells(grid, fp) if c not in lab.label and c not in void)
        if empty > 0.05:
            warn("san_chua_co_phong", f"tầng {s} còn {empty:.1f} m² sàn chưa thuộc phòng nào", s)

    # cửa
    for c in bt.cua:
        if c.phong not in rooms:
            err("tham_chieu", f"cửa {c.id} trỏ tới phòng '{c.phong}' không có", c.id)
            continue
        templates = WINDOW_TEMPLATES if c.loai == "cua_so" else DOOR_TEMPLATES
        if c.mau not in templates:
            err("mau_cua", f"cửa {c.id}: không có mẫu '{c.mau}' cho {c.loai}; có: {', '.join(templates)}", c.id)
        p = rooms[c.phong]
        edge_len = p.hcn.rong if c.canh in ("truoc", "sau") else p.hcn.sau
        centre = c.cach_m if c.cach_m is not None else edge_len / 2
        if centre - c.rong_m / 2 < 0.1 or centre + c.rong_m / 2 > edge_len - 0.1:
            lo, hi = c.rong_m / 2 + 0.1, edge_len - c.rong_m / 2 - 0.1
            fix = (f"cach_m phải từ {_vn(lo)} tới {_vn(hi)} m" if lo <= hi
                   else f"cạnh quá ngắn cho cửa rộng {_vn(c.rong_m)} m, chọn cạnh khác hoặc cửa hẹp hơn")
            err("cua_ra_ngoai_canh", f"cửa {c.id} rộng {_vn(c.rong_m)} m, tâm cách đầu cạnh {_vn(centre)} m, không "
                f"nằm gọn trong cạnh {c.canh} dài {_vn(edge_len)} m của phòng {p.id}: {fix}", c.id)
        if c.mau != "cuon" and (c.rong_m > MAX_DOOR[0] + 1e-9 or c.cao_m > MAX_DOOR[1] + 1e-9):
            err("cua_qua_lon", f"cửa {c.id} {_vn(c.rong_m)} × {_vn(c.cao_m)} m vượt {_vn(MAX_DOOR[0])} × "
                f"{_vn(MAX_DOOR[1])} m; cửa lớn hơn thì dùng cửa cuốn (mau = cuon, tới 8 × 7 m)", c.id)
        if p.tang in storeys and style is not None:
            h = opening_room(bt, p, c)
            if c.sill + c.cao_m > h - style.t_slab - 0.15:
                err("cua_qua_cao", f"cửa {c.id}: bệ {c.sill} + cao {c.cao_m} vượt chiều cao tường ({_vn(h)} m) ở tầng "
                    f"{p.tang}", c.id)
    by_wall: dict[tuple, list] = {}
    for c in bt.cua:
        if c.phong not in rooms:
            continue
        p = rooms[c.phong]
        line, lo = _edge_line(p.hcn, c.canh)
        edge_len = p.hcn.rong if c.canh in ("truoc", "sau") else p.hcn.sau
        centre = lo + (c.cach_m if c.cach_m is not None else edge_len / 2)
        by_wall.setdefault((p.tang, line), []).append((centre - c.rong_m / 2, centre + c.rong_m / 2, c.id))
    for spans in by_wall.values():
        spans.sort()
        for (_a0, a1, ida), (b0, _b1, idb) in zip(spans, spans[1:], strict=False):
            if b0 < a1 + 0.1:
                err("cua_chong_nhau", f"cửa {ida} và {idb} chồng nhau hoặc sát nhau dưới 0,1 m", ida, idb)

    for d in bt.doc_xe:
        _ramp_checks(bt, d, err, warn)
    for ct in bt.cau_truc:
        _crane_checks(bt, ct, err)
    _facade_checks(bt, rooms, err, warn)

    # ban công không chồng lên khối nhà cùng tầng
    for b in bt.ban_cong:
        if b.co_san:
            for r in footprint_rects(bt, b.tang):
                if rects_overlap(r, rect(b.hcn)):
                    err("ban_cong_chong_khoi", f"{b.id} có sàn riêng nhưng chồng lên khối nhà tầng {b.tang}", b.id)
                    break
    return out


MAX_STOREY_H = 6.0  # tầng cao hơn chỉ cho nhà xưởng
MAX_CONCRETE_SPAN = 12.0  # nhịp lớn hơn cần khung thép
MAX_DOOR = (6.0, 5.0)  # cửa thường; cửa cuốn tới giới hạn của khuôn mẫu (8 × 7 m)
ROOF_SLOPE_TON = (3.0, 15.0)
ROOF_SLOPE_TILE = 15.0
CRANE_HEADROOM = 1.5  # từ mặt ray tới đỉnh cột: chỗ cho dầm cầu trục, xe con


def hall_voids(bt: BanThietKe, storey: str) -> tuple[list[Rect], list[Rect]]:
    """Ở tầng `storey`: các khối thông tầng mà tầng này là tầng trên (lòng khối, không sàn) và các khối thường có mặt
    ở tầng này (sàn lửng chồng trong lòng khối thông tầng)."""
    order = [t.id for t in bt.tang]
    if storey not in order:
        return [], []
    i = order.index(storey)
    halls, decks = [], []
    for k in bt.khoi:
        if k.tu_tang not in order or k.den_tang not in order:
            continue
        lo, hi = order.index(k.tu_tang), order.index(k.den_tang)
        if not lo <= i <= hi:
            continue
        if k.thong_tang and i > lo:
            halls.append(rect(k.hcn))
        elif not k.thong_tang:
            decks.append(rect(k.hcn))
    return halls, decks


def hall_of(bt: BanThietKe, storey: str, a: tuple[float, float], b: tuple[float, float]) -> Khoi | None:
    """Khối thông tầng có mặt ở tầng `storey` mà đoạn ab nằm trên cạnh của nó (tường bao của khối dựng liền suốt
    chiều cao khối)."""
    order = [t.id for t in bt.tang]
    i = order.index(storey)
    for k in bt.khoi:
        if not k.thong_tang or k.tu_tang not in order or k.den_tang not in order:
            continue
        if not order.index(k.tu_tang) <= i <= order.index(k.den_tang):
            continue
        if any(_overlap((a, b), face_segment(k, canh)) > 1e-6 for canh in ("truoc", "sau", "trai", "phai")):
            return k
    return None


def opening_room(bt: BanThietKe, p: Phong, c: Cua) -> float:
    """Chiều cao tường chứa cửa c, tính từ sàn tầng của phòng: tường bao khối thông tầng cao tới đỉnh khối."""
    k = hall_of(bt, p.tang, *_opening_segment(p, c))
    if k is not None:
        return round(bt.top(k.den_tang) - bt.elevation(p.tang), 6)
    return next(t.cao_m for t in bt.tang if t.id == p.tang)


def crane_rails(bt: BanThietKe, ct: CauTruc) -> tuple[str, float, float, float, float] | None:
    """Hai đường ray của cầu trục: (trục dài 'x' hoặc 'y', toạ độ ray 1, toạ độ ray 2 trên trục ngắn, đầu, cuối dọc
    trục dài) theo đường lưới cột. None nếu khối không có hoặc nhịp không có."""
    k = next((k for k in bt.khoi if k.id == ct.khoi), None)
    if k is None:
        return None
    lines = crane_span_lines(k)
    if ct.nhip > len(lines) - 1:
        return None
    x0, y0, x1, y1 = rect(k.hcn)
    axis = "y" if (y1 - y0) >= (x1 - x0) else "x"
    lo, hi = (y0, y1) if axis == "y" else (x0, x1)
    return axis, lines[ct.nhip - 1], lines[ct.nhip], lo, hi


def crane_span_lines(k: Khoi) -> list[float]:
    """Các đường lưới cột theo cạnh ngắn của khối (kể cả hai mép)."""
    x0, y0, x1, y1 = rect(k.hcn)
    along_x = (x1 - x0) <= (y1 - y0)  # cạnh ngắn theo x khi khối dài theo y
    lo, hi = (x0, x1) if along_x else (y0, y1)
    spans = k.nhip_x_m if along_x else k.nhip_y_m
    if spans:
        out = [lo]
        for s in spans[:-1]:
            out.append(round(out[-1] + s, 6))
        return out + [hi]
    if k.luoi_cot_m:
        import math

        n = max(1, math.ceil((hi - lo) / k.luoi_cot_m - 1e-6))
        return [round(lo + (hi - lo) * j / n, 6) for j in range(n + 1)]
    return [lo, hi]


def _crane_checks(bt: BanThietKe, ct: CauTruc, err) -> None:
    k = next((k for k in bt.khoi if k.id == ct.khoi), None)
    if k is None:
        err("tham_chieu", f"cầu trục {ct.id} trỏ tới khối '{ct.khoi}' không có", ct.id)
        return
    n = len(crane_span_lines(k)) - 1
    if ct.nhip > n:
        err("cau_truc", f"cầu trục {ct.id}: khối {k.id} chỉ có {n} nhịp theo cạnh ngắn, không có nhịp {ct.nhip}", ct.id)
        return
    order = [t.id for t in bt.tang]
    if k.tu_tang not in order or k.den_tang not in order:
        return
    eave, floor = bt.top(k.den_tang), bt.elevation(k.tu_tang)
    if ct.cao_ray_m > eave - CRANE_HEADROOM + 1e-9:
        err("cau_truc", f"cầu trục {ct.id}: mặt ray cao {_vn(ct.cao_ray_m)} m, phải thấp hơn đỉnh cột ({_vn(eave)} m) "
            f"ít nhất {_vn(CRANE_HEADROOM)} m cho dầm cầu trục và xe con", ct.id)
    elif ct.cao_ray_m < floor + 3.0 - 1e-9:
        err("cau_truc", f"cầu trục {ct.id}: mặt ray cao {_vn(ct.cao_ray_m)} m, quá thấp (ít nhất 3 m trên sàn)", ct.id)


def _covers(outer: list[Rect], inner: list[Rect]) -> bool:
    """Hợp các hình `outer` phủ kín hợp các hình `inner`."""
    if not outer:
        return False
    g = Grid([*outer, *inner])
    return set(union_cells(g, inner)) <= set(union_cells(g, outer))


def face_segment(k: Khoi, canh: str) -> tuple[tuple[float, float], tuple[float, float]]:
    """Đoạn thẳng của mặt `canh` của khối k trên mặt bằng (đi theo chiều x hoặc y tăng)."""
    x0, y0, x1, y1 = rect(k.hcn)
    return {"truoc": ((x0, y0), (x1, y0)), "sau": ((x0, y1), (x1, y1)),
            "trai": ((x0, y0), (x0, y1)), "phai": ((x1, y0), (x1, y1))}[canh]


def _overlap(a: tuple, b: tuple) -> float:
    """Độ dài phần chung của hai đoạn thẳng cùng nằm trên một đường ngang hoặc dọc (0 nếu không cùng đường)."""
    (a0, a1), (b0, b1) = a, b
    e = 1e-6
    if abs(a0[1] - a1[1]) < e and abs(b0[1] - b1[1]) < e and abs(a0[1] - b0[1]) < e:
        return min(max(a0[0], a1[0]), max(b0[0], b1[0])) - max(min(a0[0], a1[0]), min(b0[0], b1[0]))
    if abs(a0[0] - a1[0]) < e and abs(b0[0] - b1[0]) < e and abs(a0[0] - b0[0]) < e:
        return min(max(a0[1], a1[1]), max(b0[1], b1[1])) - max(min(a0[1], a1[1]), min(b0[1], b1[1]))
    return 0.0


def _facade_checks(bt: BanThietKe, rooms: dict, err, warn) -> None:
    """Vách kính, lam: khối và tầng có thật, không xuống tầng hầm; vách kính không chồng nhau, không có cửa sổ."""
    storeys = [t.id for t in bt.tang]
    khoi = {k.id: k for k in bt.khoi}
    items: list[VachKinh | Lam] = [*bt.vach_kinh, *bt.lam]
    for it in items:
        what = "vách kính" if isinstance(it, VachKinh) else "lam"
        k = khoi.get(it.khoi)
        if k is None:
            err("tham_chieu", f"{what} {it.id} trỏ tới khối '{it.khoi}' không có", it.id)
            continue
        bad = [x for x in (it.tu_tang, it.den_tang) if x is not None and x not in storeys]
        if bad:
            err("tham_chieu", f"{what} {it.id} trỏ tới tầng '{bad[0]}' không có", it.id)
            continue
        if k.tu_tang not in storeys or k.den_tang not in storeys:
            continue
        span = bt.face_storeys(it)
        lo, hi = storeys.index(k.tu_tang), storeys.index(k.den_tang)
        if not span:
            err("thu_tu_tang", f"{what} {it.id}: tu_tang ở trên den_tang", it.id)
            continue
        if not all(lo <= storeys.index(s) <= hi for s in span):
            err("ngoai_khoi", f"{what} {it.id} chạy qua tầng mà khối {k.id} không có (khối từ {k.tu_tang} tới "
                f"{k.den_tang})", it.id)
        if any(t.ham for t in bt.tang if t.id in span):
            err("vach_kinh_ham", f"{what} {it.id} không được chạy xuống tầng hầm", it.id)
    faces = [(vk, face_segment(khoi[vk.khoi], vk.canh), set(bt.face_storeys(vk)))
             for vk in bt.vach_kinh if vk.khoi in khoi]
    for i, (a, fa, sa) in enumerate(faces):
        for b, fb, sb in faces[i + 1:]:
            if sa & sb and _overlap(fa, fb) > 1e-6:
                err("vach_kinh_chong", f"vách kính {a.id} và {b.id} chồng lên nhau trên cùng một mặt nhà", a.id, b.id)
    fins = [(lam, face_segment(khoi[lam.khoi], lam.canh), set(bt.face_storeys(lam)))
            for lam in bt.lam if lam.khoi in khoi]
    for c in bt.cua:
        if c.phong not in rooms:
            continue
        p = rooms[c.phong]
        seg = _opening_segment(p, c)
        if c.loai == "cua_so":
            for vk, f, ss in faces:
                if p.tang in ss and _overlap(seg, f) > 1e-6:
                    err("cua_so_tren_vach_kinh", f"cửa sổ {c.id} nằm trên mặt có vách kính {vk.id}: vách kính đã là "
                        "kính, bỏ cửa sổ này", c.id)
                    break
        elif c.loai == "cua_di":
            for lam, f, ss in fins:
                if p.tang in ss and _overlap(seg, f) > 1e-6:
                    err("lam_che_cua", f"lam {lam.id} chắn trước cửa đi {c.id}: cho lam bắt đầu từ tầng trên cửa "
                        "(tu_tang) hoặc dời cửa sang mặt khác", lam.id, c.id)


def _opening_segment(p, c) -> tuple[tuple[float, float], tuple[float, float]]:
    """Đoạn thẳng cửa c chiếm trên cạnh của phòng p (mặt bằng)."""
    h = p.hcn
    edge_len = h.rong if c.canh in ("truoc", "sau") else h.sau
    centre = c.cach_m if c.cach_m is not None else edge_len / 2
    (line_axis, line), start = _edge_line(h, c.canh)
    lo, hi = start + centre - c.rong_m / 2, start + centre + c.rong_m / 2
    return ((lo, line), (hi, line)) if line_axis == "y" else ((line, lo), (line, hi))


RAMP_MAX_SLOPE = 0.15  # dốc thẳng xuống hầm để xe


def ramp_geometry(bt: BanThietKe, d: DocXe) -> tuple[float, float, float]:
    """(chiều dài theo chiều dốc trên mặt bằng, độ chênh cao, độ dốc) của dốc xe."""
    run = d.hcn.sau if d.huong_xuong in ("truoc", "sau") else d.hcn.rong
    drop = bt.khu_dat.cot_san_m - bt.elevation(d.tang) if d.tang in [t.id for t in bt.tang] else 0.0
    return run, drop, drop / run


def ramp_low_edge(d: DocXe) -> tuple[tuple[float, float], tuple[float, float]]:
    """Cạnh đầu thấp của dốc (chạm tường hầm)."""
    x0, y0, x1, y1 = rect(d.hcn)
    return {"truoc": ((x0, y0), (x1, y0)), "sau": ((x0, y1), (x1, y1)),
            "trai": ((x0, y0), (x0, y1)), "phai": ((x1, y0), (x1, y1))}[d.huong_xuong]


def _ramp_checks(bt: BanThietKe, d: DocXe, err, warn) -> None:
    storeys = {t.id: t for t in bt.tang}
    t = storeys.get(d.tang)
    if t is None or not t.ham:
        err("doc_xe_khong_cham_ham", f"dốc xe {d.id}: tang '{d.tang}' không phải tầng hầm", d.id)
        return
    r = rect(d.hcn)
    for s in {d.tang, bt.tang_1}:
        if any(rects_overlap(k, r) for k in footprint_rects(bt, s)):
            err("doc_xe_trong_nha", f"dốc xe {d.id} chồng lên khối nhà tầng {s}; dốc xe phải nằm ngoài nhà, đầu "
                "thấp chạm tường hầm", d.id)
            return
    a, b = ramp_low_edge(d)
    if not any(_on_rect_edge(a, b, k) for k in footprint_rects(bt, d.tang)):
        err("doc_xe_khong_cham_ham", f"dốc xe {d.id}: cạnh đầu thấp (phía {d.huong_xuong}) không nằm sát tường bao "
            f"của tầng hầm {d.tang}", d.id)
        return
    run, drop, slope = ramp_geometry(bt, d)
    if slope > RAMP_MAX_SLOPE + 1e-9:
        need = drop / RAMP_MAX_SLOPE
        warn("doc_xe_qua_doc", f"dốc xe {d.id} dốc {slope * 100:.1f} % (xuống {_vn(drop)} m trên {_vn(run)} m), quá "
             f"{RAMP_MAX_SLOPE * 100:.0f} %; cần dài ít nhất {_vn(need)} m", d.id)


def _on_rect_edge(a, b, r) -> bool:
    """Đoạn ab nằm trọn trên một cạnh của hình chữ nhật r."""
    x0, y0, x1, y1 = r
    e = 1e-6
    if abs(a[1] - b[1]) < e:
        return (abs(a[1] - y0) < e or abs(a[1] - y1) < e) and x0 - e <= min(a[0], b[0]) and max(a[0], b[0]) <= x1 + e
    return (abs(a[0] - x0) < e or abs(a[0] - x1) < e) and y0 - e <= min(a[1], b[1]) and max(a[1], b[1]) <= y1 + e


def footprint_rects(bt: BanThietKe, storey: str) -> list[tuple[float, float, float, float]]:
    order = [t.id for t in bt.tang]
    i = order.index(storey)
    out = []
    for k in bt.khoi:
        if k.tu_tang in order and k.den_tang in order and order.index(k.tu_tang) <= i <= order.index(k.den_tang):
            out.append(rect(k.hcn))
    return out


def floor_area(bt: BanThietKe, storey: str) -> float:
    """Diện tích sàn của tầng: hợp các khối có mặt ở tầng đó, đo tới mặt ngoài tường (không tính ban công); lòng
    khối thông tầng ở các tầng trên (không có sàn) không tính, trừ chỗ có sàn lửng."""
    rects = footprint_rects(bt, storey)
    if not rects:
        return 0.0
    halls, decks = hall_voids(bt, storey)
    g = Grid([*rects, *halls, *decks])
    void = set(union_cells(g, halls)) - set(union_cells(g, decks)) if halls else set()
    return round(sum(g.cell_area(c) for c in union_cells(g, rects) if c not in void), 6)


def _edge_line(h: HCN, canh: str) -> tuple[tuple[str, float], float]:
    """(đường thẳng chứa cạnh, toạ độ đầu cạnh)."""
    if canh == "truoc":
        return ("y", round(h.y, 6)), h.x
    if canh == "sau":
        return ("y", round(h.y2, 6)), h.x
    if canh == "trai":
        return ("x", round(h.x, 6)), h.y
    return ("x", round(h.x2, 6)), h.y
