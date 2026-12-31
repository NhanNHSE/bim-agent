"""Xuất bộ bản vẽ ra PDF khổ A3 (matplotlib) và ảnh PNG xem nhanh. Mọi thứ vẽ theo mm trên giấy."""

from __future__ import annotations

from pathlib import Path

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.collections import LineCollection
from matplotlib.figure import Figure
from matplotlib.patches import Circle, PathPatch, Polygon, Rectangle
from matplotlib.path import Path as MPath

from backend.outputs.drawings.elements import DIM_TEXT, Dim, Level, merged_fills, text_width, wrap_text
from backend.outputs.drawings.sheet import MARGIN, MARGIN_L, PAPER, STRIP, Sheet, panel_title_pos, to_paper

PT = 72 / 25.4  # point trên 1 mm
CAP = 0.73  # chiều cao chữ hoa / cỡ chữ của DejaVu Sans
FONT = "DejaVu Sans"
INK = "#111111"
# kiểu nét: (dày mm, màu, kiểu)
LINES = {
    "cut_conc": (0.50, INK, "-"),
    "cut_wall": (0.50, INK, "-"),
    "cut": (0.30, INK, "-"),
    "proj": (0.13, "#383838", "-"),
    "site": (0.25, "#555555", (0, (14, 4, 2, 4))),
    "ground": (0.70, INK, "-"),
    "marker": (0.70, INK, "-"),
    "arrow": (0.10, INK, "-"),
    "anno": (0.13, INK, "-"),
    "door_leaf": (0.30, INK, "-"),
    "door_arc": (0.13, "#383838", "-"),
    "axis": (0.10, "#8a8a8a", (0, (30, 6, 4, 6))),
    "hidden": (0.18, "#555555", (0, (9, 6))),
    "slope": (0.25, INK, "-"),
    "table": (0.18, INK, "-"),
    "rail": (0.18, INK, "-"),
}
FILLS = {"cut_conc": "#6f6f6f", "cut_wall": "#d4d4d4"}
DISCLAIMER = ("Bản vẽ sơ bộ, tạo tự động từ mô hình. Không dùng để xin phép hay thi công. "
              "Cần kiến trúc sư và kỹ sư có chứng chỉ hành nghề kiểm tra, hoàn thiện.")


def _fs(size_mm: float) -> float:
    """Cỡ chữ (pt) để chữ hoa cao size_mm trên giấy."""
    return size_mm / CAP * PT


def _text(ax, x, y, s, size, ha="center", va="center", bold=False, rotation=0.0, color=INK, style="normal",
          mask=False):
    box = {"facecolor": "white", "edgecolor": "none", "pad": 0.6} if mask else None
    ax.text(x, y, s, fontsize=_fs(size), ha=ha, va=va, rotation=rotation, rotation_mode="anchor",
            fontweight="bold" if bold else "normal", color=color, family=FONT, fontstyle=style, bbox=box,
            zorder=7 if mask else 6)


def _lines(ax, segs, style, z=2):
    lw, color, ls = LINES[style]
    ax.add_collection(LineCollection(segs, linewidths=lw * PT, colors=color, linestyles=ls, zorder=z,
                                     capstyle="round", joinstyle="round"))


def _draw_panel(ax, sh: Sheet, j: int) -> None:
    p = sh.panels[j]

    def P(pt):
        return to_paper(sh, j, pt)

    # vùng tô của nét cắt (gộp), rồi các nét
    for style, rings in merged_fills(p):
        verts, codes = [], []
        for ring in rings:
            pts = [P(q) for q in ring]
            verts += pts + [pts[0]]
            codes += [MPath.MOVETO] + [MPath.LINETO] * (len(pts) - 1) + [MPath.CLOSEPOLY]
        ax.add_patch(PathPatch(MPath(verts, codes), facecolor=FILLS[style], edgecolor=INK,
                               linewidth=LINES[style][0] * PT, zorder=3 if style == "cut_conc" else 2))
    by_style: dict[str, list] = {}
    for poly in p.polys:
        if poly.style in FILLS and poly.closed:
            continue  # đã vẽ viền theo vùng gộp
        if poly.style == "arrow":
            ax.add_patch(Polygon([P(q) for q in poly.pts], closed=True, facecolor=INK, edgecolor=INK,
                                 linewidth=LINES["arrow"][0] * PT, zorder=4))
            continue
        pts = [P(q) for q in poly.pts]
        if poly.closed:
            pts.append(pts[0])
        by_style.setdefault(poly.style, []).append(pts)
    order = {"axis": 0.5, "proj": 1, "site": 1, "hidden": 4, "door_arc": 2, "cut": 3, "cut_conc": 3, "cut_wall": 3,
             "door_leaf": 3, "ground": 4, "marker": 4, "rail": 4, "slope": 5, "anno": 5}
    for style, segs in by_style.items():
        _lines(ax, segs, style, order.get(style, 2))
    for t in p.texts:
        x, y = P(t.pos)
        _text(ax, x, y, t.text, t.size, t.ha, t.va, t.bold, mask=t.mask)
    for d in p.dims:
        _dim(ax, sh, j, d)
    for b in p.bubbles:
        x, y = P(b.pos)
        ax.add_patch(Circle((x, y), b.r, facecolor="white", edgecolor=INK, linewidth=0.25 * PT, zorder=6))
        size = 2.4 if len(b.text) < 3 else 1.9
        _text(ax, x, y - size / 2, b.text, size, va="baseline", bold=True)
    for lv in p.levels:
        _level(ax, sh, j, lv)


def _dim(ax, sh: Sheet, j: int, d: Dim) -> None:
    """Đường kích thước kiểu kiến trúc: gạch chéo ở hai đầu, chữ số mm phía trên đường."""
    if d.horizontal:
        a, b = to_paper(sh, j, (d.a, d.at)), to_paper(sh, j, (d.b, d.at))
        along, normal = (1.0, 0.0), (0.0, 1.0)
    else:
        a, b = to_paper(sh, j, (d.at, d.a)), to_paper(sh, j, (d.at, d.b))
        along, normal = (0.0, 1.0), (1.0, 0.0)
    ext, over = 1.6, 1.4
    segs = [[(a[0] - along[0] * over, a[1] - along[1] * over), (b[0] + along[0] * over, b[1] + along[1] * over)]]
    for q in (a, b):
        segs.append([(q[0] - normal[0] * 1.2, q[1] - normal[1] * 1.2),
                     (q[0] + normal[0] * ext * 2, q[1] + normal[1] * ext * 2)])
    _lines(ax, segs, "anno", 5)
    h = 0.9
    ticks = [[(q[0] - (along[0] + normal[0]) * h, q[1] - (along[1] + normal[1]) * h),
              (q[0] + (along[0] + normal[0]) * h, q[1] + (along[1] + normal[1]) * h)] for q in (a, b)]
    ax.add_collection(LineCollection(ticks, linewidths=0.35 * PT, colors=INK, zorder=5))
    label = d.label
    size = DIM_TEXT
    length = abs(b[0] - a[0]) + abs(b[1] - a[1])
    mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
    if abs(d.dat) == 1:  # không đủ chỗ giữa hai gạch: đặt ra ngoài, cạnh đầu b (1) hoặc đầu a (-1)
        shift = d.dat * (length / 2 + text_width(label, size) / 2 + 1.8)
        mid = (mid[0] + along[0] * shift, mid[1] + along[1] * shift)
    ben, va = (-0.8, "top") if d.dat == 2 else (0.8, "bottom")
    if d.horizontal:
        _text(ax, mid[0], mid[1] + ben, label, size, "center", va, mask=d.mask)
    else:
        _text(ax, mid[0] - ben, mid[1], label, size, "center", va, rotation=90, mask=d.mask)


def _level(ax, sh: Sheet, j: int, lv: Level) -> None:
    """Ký hiệu cao độ: tam giác chỉ xuống trên vạch cốt, số cao độ (m) phía trên."""
    x, y = to_paper(sh, j, (lv.u, lv.v))
    x0, _ = to_paper(sh, j, (lv.u_from, lv.v))
    _lines(ax, [[(x0, y), (x + 13, y)]], "anno", 5)
    h = -2.0 if lv.below else 2.0
    ax.add_patch(Polygon([(x, y), (x - 1.3, y + h), (x + 1.3, y + h)], closed=True, facecolor="white",
                         edgecolor=INK, linewidth=0.25 * PT, zorder=6))
    ax.add_patch(Polygon([(x, y), (x - 1.3, y + h), (x, y + h)], closed=True, facecolor=INK,
                         edgecolor=INK, linewidth=0.1 * PT, zorder=6))
    _text(ax, x + 2.0, y - 0.7 if lv.below else y + 0.7, lv.label, 1.8, "left", "top" if lv.below else "bottom")


def _title_block(ax, sh: Sheet, project: str, date: str, total: int, note: str | None = None) -> None:
    W, H = PAPER
    x1, y1 = W - MARGIN, H - MARGIN
    ax.add_patch(Rectangle((MARGIN_L, MARGIN), x1 - MARGIN_L, y1 - MARGIN, fill=False, linewidth=0.7 * PT,
                           edgecolor=INK, zorder=8))
    xs = x1 - STRIP
    _lines(ax, [[(xs, MARGIN), (xs, y1)]], "marker", 8)
    pad = 3.0
    tx = xs + pad
    avail = STRIP - 2 * pad

    def wrap(text: str, size: float, bold: bool) -> list[str]:
        return wrap_text(text, size, bold, avail)

    y = y1 - 6

    def block(label: str, value: str, size: float, bold: bool = True, color: str = INK) -> None:
        nonlocal y
        _text(ax, tx, y, label, 1.6, "left", "top", color="#555555")
        y -= 4.2
        for line in wrap(value, size, bold):
            _text(ax, tx, y, line, size, "left", "top", bold, color=color)
            y -= size * 1.65
        y -= 2.5
        _lines(ax, [[(xs, y + 1.2), (x1, y + 1.2)]], "anno", 8)
        y -= 2.5

    block("CÔNG TRÌNH", project, 2.6)
    block("NỘI DUNG BẢN VẼ", sh.title.upper(), 2.4)
    block("TỈ LỆ", sh.scale_text, 2.4)
    block("ĐƠN VỊ", "Kích thước: mm. Cao độ: m, so với ±0.000 là mặt sàn tầng 1.", 1.8, bold=False)
    block("NGÀY", date, 2.0, bold=False)
    block("NGƯỜI LẬP", "bim_agent (tự động)", 2.0, bold=False)
    if note:
        block("KIỂM TRA", note, 2.0, color="#9c2a1a")
    # ô cảnh báo và số hiệu ở chân khung tên
    yb = MARGIN + 24
    _lines(ax, [[(xs, yb), (x1, yb)]], "marker", 8)
    _text(ax, tx, yb - 4, "KÝ HIỆU", 1.6, "left", "top", color="#555555")
    _text(ax, x1 - pad, MARGIN + 6, f"{sh.number}", 6.0, "right", "bottom", bold=True)
    _text(ax, tx, MARGIN + 6, f"tờ {int(sh.number.split('-')[1])}/{total}", 1.8, "left", "bottom", color="#555555")
    yw = yb + 3 + 2.0 * 1.65 * 5
    _lines(ax, [[(xs, yw + 3), (x1, yw + 3)]], "anno", 8)
    yy = yw
    for line in wrap(DISCLAIMER, 1.9, False):
        _text(ax, tx, yy, line, 1.9, "left", "top", color="#9c2a1a", style="italic")
        yy -= 1.9 * 1.65


def sheet_figure(sh: Sheet, project: str, date: str, total: int, note: str | None = None) -> Figure:
    fig = Figure(figsize=(PAPER[0] / 25.4, PAPER[1] / 25.4))
    FigureCanvasAgg(fig)
    ax = fig.add_axes((0, 0, 1, 1))
    ax.set_xlim(0, PAPER[0])
    ax.set_ylim(0, PAPER[1])
    ax.set_aspect("equal")
    ax.axis("off")
    for j, p in enumerate(sh.panels):
        _draw_panel(ax, sh, j)
        x, y = panel_title_pos(sh, j)
        _text(ax, x, y + 1.0, p.title, 3.0, "center", "bottom", bold=True)
        if p.co_ti_le:
            _text(ax, x, y - 1.2, f"TỈ LỆ 1:{p.denom}", 1.9, "center", "top")
    _title_block(ax, sh, project, date, total, note)
    return fig


def write_pdf(sheets: list[Sheet], path: str | Path, project: str, date: str,
              png_dir: str | Path | None = None, dpi: int = 150, note: str | None = None) -> Path:
    """Một trang A3 cho mỗi tờ; kèm ảnh PNG và PDF một trang của từng tờ nếu có `png_dir` (giao diện tải riêng tờ).

    `note`: dòng ghi thêm ở khung tên, vd "Chưa kiểm quy chuẩn và kết cấu" với công trình không phải nhà ở.
    """
    import matplotlib

    matplotlib.rcParams["pdf.fonttype"] = 42  # nhúng TrueType để chữ tiếng Việt chọn/chép được
    path = Path(path)
    png = Path(png_dir) if png_dir else None
    if png is not None:
        png.mkdir(parents=True, exist_ok=True)
    with PdfPages(path, metadata={"Title": project, "Creator": "bim_agent"}) as pdf:
        for sh in sheets:
            fig = sheet_figure(sh, project, date, len(sheets), note)
            pdf.savefig(fig)
            if png is not None:
                fig.savefig(png / f"{sh.number}.png", dpi=dpi)
                fig.savefig(png / f"{sh.number}.pdf", metadata={"Title": f"{sh.number} {sh.title} ({project})",
                                                                "Creator": "bim_agent"})
    return path
