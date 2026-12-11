"""Đọc bản thiết kế và kiểm tra tính nhất quán (id, tham chiếu, hình nằm trong khu đất, phòng lát kín tầng…).

Đây chưa phải kiểm tra công năng hay quy chuẩn (đợt 2); chỉ là điều kiện để dựng được.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from bim_agent.design.findings import Finding
from bim_agent.design.schema import HCN, BanThietKe, DocXe
from bim_agent.geometry.plan import Grid, label_cells, rect_contains, rects_overlap, union_cells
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
    for coll in ("tang", "khoi", "phong", "cua", "cot", "ban_cong", "mai", "bac", "doc_xe"):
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
        if t.vat_lieu_tuong is not None and t.vat_lieu_tuong not in mats:
            err("vat_lieu", f"tầng {t.id}: vat_lieu_tuong '{t.vat_lieu_tuong}' không có; các vật liệu: "
                f"{', '.join(mats)}", t.id)

    def need_storey(ref: str, owner: str) -> bool:
        if ref not in storeys:
            err("tham_chieu", f"{owner} trỏ tới tầng '{ref}' không có", owner)
            return False
        return True

    site = (0.0, 0.0, bt.khu_dat.rong_m, bt.khu_dat.dai_m)
    for k in bt.khoi:
        ok = need_storey(k.tu_tang, k.id) & need_storey(k.den_tang, k.id)
        if ok and storeys.index(k.tu_tang) > storeys.index(k.den_tang):
            err("thu_tu_tang", f"khối {k.id}: tu_tang ở trên den_tang", k.id)
        if not rect_contains(site, rect(k.hcn)):
            err("ngoai_khu_dat", f"khối {k.id} vượt ra ngoài khu đất", k.id)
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

    try:
        style = load_style(bt.phong_cach.goi, bt.phong_cach.vat_lieu)
    except KeyError as e:
        err("phong_cach", e.args[0])
        style = None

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
        if not rs:
            warn("tang_trong", f"tầng {s} chưa có phòng nào", s)
            continue
        lab, problems = label_cells(fp, rs)
        for msg in problems:
            err("phong_sai_cho", f"tầng {s}: {msg}", s)
        grid = Grid([*fp, *(r for _, r in rs)])
        empty = sum(grid.cell_area(c) for c in union_cells(grid, fp) if c not in lab.label)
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
        if p.tang in storeys and style is not None:
            h = next(t.cao_m for t in bt.tang if t.id == p.tang)
            if c.sill + c.cao_m > h - style.t_slab - 0.15:
                err("cua_qua_cao", f"cửa {c.id}: bệ {c.sill} + cao {c.cao_m} vượt chiều cao tầng {p.tang}", c.id)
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

    # ban công không chồng lên khối nhà cùng tầng
    for b in bt.ban_cong:
        if b.co_san:
            for r in footprint_rects(bt, b.tang):
                if rects_overlap(r, rect(b.hcn)):
                    err("ban_cong_chong_khoi", f"{b.id} có sàn riêng nhưng chồng lên khối nhà tầng {b.tang}", b.id)
                    break
    return out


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
    """Diện tích sàn của tầng: hợp các khối có mặt ở tầng đó, đo tới mặt ngoài tường (không tính ban công)."""
    rects = footprint_rects(bt, storey)
    if not rects:
        return 0.0
    g = Grid(rects)
    return round(sum(g.cell_area(c) for c in union_cells(g, rects)), 6)


def _edge_line(h: HCN, canh: str) -> tuple[tuple[str, float], float]:
    """(đường thẳng chứa cạnh, toạ độ đầu cạnh)."""
    if canh == "truoc":
        return ("y", round(h.y, 6)), h.x
    if canh == "sau":
        return ("y", round(h.y2, 6)), h.x
    if canh == "trai":
        return ("x", round(h.x, 6)), h.y
    return ("x", round(h.x2, 6)), h.y
