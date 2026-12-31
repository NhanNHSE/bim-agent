"""Dàn trang: gom hình chiếu thành tờ A3, chọn tỉ lệ chuẩn, đặt vị trí từng hình trên giấy.

Không biết định dạng file: pdf.py và dxf.py vẽ lại các tờ ở đây.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from backend.building.assembly.assembler import Assembly
from backend.outputs.drawings.axes import axis_grid
from backend.outputs.drawings.door_schedule import door_sheets, door_types
from backend.outputs.drawings.elements import Dim, Panel
from backend.outputs.drawings.elevation_view import ELEVATION_TITLES, elevation_panel, section_panel
from backend.outputs.drawings.extract import V2, View
from backend.outputs.drawings.plan_view import label_texts, plan_panel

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
    denom: int = 100
    # vị trí gốc (mm giấy) của góc dưới trái khung bao từng hình chiếu, và khung bao đó (mét)
    origins: list[tuple[float, float]] = field(default_factory=list)
    boxes: list[tuple[float, float, float, float]] = field(default_factory=list)

    @property
    def scale_text(self) -> str:
        """Chữ tỉ lệ ở khung tên; tờ chỉ có bảng thì không có tỉ lệ."""
        return f"1:{self.denom}" if any(p.co_ti_le for p in self.panels) else "không theo tỉ lệ"


def build_sheets(views: list[View], asm: Assembly) -> list[Sheet]:
    """Mặt bằng mỗi tầng một tờ, mặt bằng mái, mặt đứng hai hình một tờ, hai mặt cắt một tờ, thống kê cửa; đánh số
    KT-01.. và dàn trang."""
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
    for ten, p in door_sheets(ds_cua, asm):
        sheets.append(Sheet("", ten, [p]))
    for n, sh in enumerate(sheets, start=1):
        sh.number = f"KT-{n:02d}"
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
    for p in sh.panels:
        p.texts += [t for lb in p.labels for t in label_texts(lb, denom)]
    sh.origins = []
    for j, (w, h) in enumerate(sizes):
        cx = x0 + cell_w * (j + 0.5)
        cy = y0 + TITLE_H + cell_h / 2
        sh.origins.append((cx - w / 2, cy - h / 2))


def to_paper(sh: Sheet, j: int, pt: V2) -> V2:
    b = sh.boxes[j]
    k = 1000 / sh.denom
    ox, oy = sh.origins[j]
    return (ox + (pt[0] - b[0]) * k, oy + (pt[1] - b[1]) * k)


def panel_title_pos(sh: Sheet, j: int) -> V2:
    x0, y0, x1, _ = drawing_area()
    cell_w = (x1 - x0) / len(sh.panels)
    return (x0 + cell_w * (j + 0.5), y0 + TITLE_H / 2)


def dim_label(d: Dim) -> str:
    return f"{round(abs(d.b - d.a) * 1000):d}"
