"""Dàn trang: gom hình chiếu thành tờ A3, chọn tỉ lệ chuẩn, đặt vị trí từng hình trên giấy.

Không biết định dạng file: pdf.py và dxf.py vẽ lại các tờ ở đây.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.building.assembly.assembler import Assembly
from backend.outputs.drawings.axes import axis_grid
from backend.outputs.drawings.door_schedule import door_sheets, door_types
from backend.outputs.drawings.elements import Panel, text_width
from backend.outputs.drawings.elevation_view import ELEVATION_TITLES, elevation_panel, section_panel
from backend.outputs.drawings.extract import V2, View
from backend.outputs.drawings.plan_view import label_texts, plan_panel
from backend.outputs.drawings.stair_sheets import stair_sheets

PAPER = (420.0, 297.0)  # A3 ngang
MARGIN_L, MARGIN = 20.0, 10.0
STRIP = 62.0  # khung tên dọc bên phải
TITLE_H = 14.0  # chỗ cho tên hình dưới mỗi hình chiếu
SCALES = (100, 200, 500, 1000)  # tỉ lệ chuẩn (TCVN 7286 / ISO 5455); 1:100 là chính


@dataclass
class Sheet:
    number: str  # KT-01
    title: str
    panels: list[Panel]
    denom: int = 100  # tỉ lệ của hình đầu tiên (các hình trên tờ thang có thể khác tỉ lệ nhau)
    # vị trí gốc (mm giấy) của góc dưới trái khung bao từng hình chiếu, và khung bao đó (mét)
    origins: list[tuple[float, float]] = field(default_factory=list)
    boxes: list[tuple[float, float, float, float]] = field(default_factory=list)
    titles: list[V2] = field(default_factory=list)  # chỗ đặt tên hình (mm giấy)

    @property
    def scale_text(self) -> str:
        """Chữ tỉ lệ ở khung tên; tờ chỉ có bảng thì không có tỉ lệ."""
        denoms = dict.fromkeys(p.denom for p in self.panels if p.co_ti_le)
        return ", ".join(f"1:{d}" for d in denoms) or "không theo tỉ lệ"


def build_sheets(views: list[View], asm: Assembly) -> list[Sheet]:
    """Mặt bằng mỗi tầng một tờ, mặt bằng mái, mặt đứng hai hình một tờ, hai mặt cắt một tờ, chi tiết thang, thống kê
    cửa; đánh số KT-01.. và dàn trang."""
    by_key = {v.key: v for v in views}
    sections = sorted((v for v in views if v.kind == "section"), key=lambda v: v.label or v.key)
    labels = {}
    for k, sec in enumerate(sections):
        along_x = abs(sec.u_axis[0]) > 0.5  # mặt phẳng y = const
        labels[sec.label or "AB"[k % 2]] = (sec.origin[1] if along_x else sec.origin[0], sec)
    sheets: list[Sheet] = []
    truc = axis_grid(asm)
    ds_cua, ten_cua = door_types(asm)
    tang_1 = asm.bt.ground_index

    def add(title: str, panels: list[Panel]) -> None:
        if len(panels) > 1 and choose_scale(panels) > SCALES[0]:
            for p in panels:  # hai hình một tờ phải thu nhỏ: tách mỗi hình một tờ, giữ 1:100
                add(p.name or p.title, [p])
            return
        sheets.append(Sheet("", title, panels))

    for t in asm.bt.tang:
        v = by_key.get(f"mb_{t.id}")
        if v is not None:
            pl = plan_panel(v, asm, labels if asm.bt.storey_index(t.id) == tang_1 else {}, truc, ten_cua)
            add(f"Mặt bằng {t.ten.lower()}", [pl])
    if "mai" in by_key:
        from backend.outputs.drawings.roof_view import roof_panel

        add("Mặt bằng mái", [roof_panel(by_key["mai"], asm, truc)])
    for pair in (("md_truoc", "md_sau"), ("md_trai", "md_phai")):
        panels = [elevation_panel(by_key[k], asm, ELEVATION_TITLES[k], truc) for k in pair if k in by_key]
        if panels:
            ten = " và ".join(ELEVATION_TITLES[k].split(" (")[0].lower() for k in pair if k in by_key)
            add(ten[:1].upper() + ten[1:], panels)  # "Mặt đứng chính và mặt đứng sau"
    secs = [section_panel(sec, asm, f"MẶT CẮT {lab}-{lab}", truc) for lab, (_, sec) in labels.items()]
    if secs:
        add("Mặt cắt A-A và B-B", secs)
    for ten, panels in stair_sheets(by_key, asm, truc):
        sheets += pack(ten, panels)
    for ten, p in door_sheets(ds_cua, asm):
        sheets.append(Sheet("", ten, [p]))
    for n, sh in enumerate(sheets, start=1):
        sh.number = f"KT-{n:02d}"
        if not sh.origins:
            layout(sh)
    return sheets


# ───────────────────────── vị trí trên giấy ─────────────────────────


def drawing_area() -> tuple[float, float, float, float]:
    return MARGIN_L, MARGIN, PAPER[0] - MARGIN - STRIP, PAPER[1] - MARGIN


def _cell(n: int) -> tuple[float, float]:
    x0, y0, x1, y1 = drawing_area()
    return (x1 - x0) / n, (y1 - y0) - TITLE_H


PAD = 6.0


def choose_scale(panels: list[Panel]) -> int:
    """Tỉ lệ lớn nhất (trong SCALES) để mọi hình chiếu vừa ô của mình khi chia đều bề ngang tờ giấy."""
    cell_w, cell_h = _cell(len(panels))
    scales = panels[0].scales or SCALES
    for denom in scales:
        k = 1000 / denom
        boxes = [p.bounds(denom) for p in panels]
        if all((b[2] - b[0]) * k <= cell_w - 2 * PAD and (b[3] - b[1]) * k <= cell_h - 2 * PAD for b in boxes):
            return denom
    return scales[-1]


def layout(sh: Sheet) -> None:
    """Đặt tỉ lệ và vị trí từng hình chiếu trên tờ; sinh chữ tên phòng theo tỉ lệ đã chọn."""
    x0, y0, _, _ = drawing_area()
    cell_w, cell_h = _cell(len(sh.panels))
    denom = choose_scale(sh.panels)
    k = 1000 / denom
    boxes = [p.bounds(denom) for p in sh.panels]
    sizes = [((b[2] - b[0]) * k, (b[3] - b[1]) * k) for b in boxes]
    sh.denom = denom
    sh.boxes = boxes
    sh.titles = [(x0 + cell_w * (j + 0.5), y0 + TITLE_H / 2) for j in range(len(sh.panels))]
    for p in sh.panels:
        p.denom = denom
        p.texts += [t for lb in p.labels for t in label_texts(lb, denom)]
    sh.origins = []
    for j, (w, h) in enumerate(sizes):
        cx = x0 + cell_w * (j + 0.5)
        cy = y0 + TITLE_H + cell_h / 2
        sh.origins.append((cx - w / 2, cy - h / 2))


@dataclass
class _Cell:
    """Một hình ở một tỉ lệ, đã đo cỡ trên giấy (mm)."""

    panel: Panel
    denom: int
    box: tuple[float, float, float, float]
    w: float  # hình
    cell_w: float  # hình hoặc tên hình, cái nào rộng hơn
    h: float  # hình và tên hình

    @staticmethod
    def measure(p: Panel, denom: int) -> _Cell:
        b, k = p.bounds(denom), 1000 / denom
        w = (b[2] - b[0]) * k
        return _Cell(p, denom, b, w, max(w, text_width(p.title, 3.0, True)) + PAD, (b[3] - b[1]) * k + TITLE_H + PAD)


def pack(name: str, panels: list[Panel]) -> list[Sheet]:
    """Xếp các hình cỡ khác nhau thành hàng, từ trái sang phải rồi xuống hàng, hết chỗ thì sang tờ mới; chỗ thừa chia
    đều. Mỗi hình lấy tỉ lệ lớn nhất của nó mà vẫn vừa một tờ; hình `shrinks` được nhỏ hơn nữa để khỏi sang tờ mới.
    Tên tờ ghép từ `name` và tên các hình có trên tờ."""
    x0, y0, x1, y1 = drawing_area()
    width, height = x1 - x0, y1 - y0

    def tall(rows: list[list[_Cell]]) -> float:
        return sum(max(c.h for c in r) for r in rows)

    def placed(rows: list[list[_Cell]], c: _Cell) -> list[list[_Cell]] | None:
        """Các hàng của tờ sau khi thêm hình c vào hàng cuối hoặc hàng mới; None nếu hết chỗ."""
        beside, under = [*rows[:-1], [*rows[-1], c]], [*rows, [c]]
        if sum(q.cell_w for q in beside[-1]) <= width and tall(beside) <= height:
            return beside
        return under if tall(under) <= height else None

    pages: list[list[list[_Cell]]] = []
    for p in panels:
        cells = [_Cell.measure(p, denom) for denom in p.scales or SCALES]
        fits = [c for c in cells if c.cell_w <= width and c.h <= height] or cells[-1:]
        for c in fits if p.shrinks else fits[:1]:
            rows = placed(pages[-1], c) if pages else None
            if rows is not None:
                pages[-1] = rows
                break
        else:
            pages.append([[fits[0]]])
    out = []
    for rows in pages:
        flat = [c for r in rows for c in r]
        for c in flat:
            c.panel.denom = c.denom
            c.panel.set_scale(c.denom)
        kinds = ", ".join(dict.fromkeys(c.panel.name for c in flat))
        sh = Sheet("", f"{name}: {kinds}", [c.panel for c in flat], flat[0].denom, boxes=[c.box for c in flat])
        spare_y = (height - tall(rows)) / len(rows)
        top = y1
        for r in rows:
            row_h = max(c.h for c in r)
            spare_x, x = (width - sum(c.cell_w for c in r)) / len(r), x0
            base = top - row_h - spare_y / 2 + TITLE_H + PAD / 2
            for c in r:
                cx = x + (c.cell_w + spare_x) / 2
                sh.origins.append((cx - c.w / 2, base))
                sh.titles.append((cx, base - TITLE_H / 2))
                x += c.cell_w + spare_x
            top -= row_h + spare_y
        out.append(sh)
    return out


def to_paper(sh: Sheet, j: int, pt: V2) -> V2:
    b = sh.boxes[j]
    k = 1000 / sh.panels[j].denom
    ox, oy = sh.origins[j]
    return (ox + (pt[0] - b[0]) * k, oy + (pt[1] - b[1]) * k)


def panel_title_pos(sh: Sheet, j: int) -> V2:
    return sh.titles[j]
