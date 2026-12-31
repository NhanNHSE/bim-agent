"""Bản vẽ 2D: tách nét từ lõi vẽ, ghi chú, dàn trang, xuất PDF và DXF.

Nhà thử: một tầng 3,3 m, khối 8 × 6 m chia hai phòng bằng tường ngăn ở x = 6,5; cửa đi hai cánh 1,6 m phía trước,
cửa đi 0,9 m giữa hai phòng, một cửa sổ phía sau. Lõi vẽ chạy thật (khoảng 2 giây).
"""

from __future__ import annotations

import math
import re

import ezdxf
import pytest

from backend.building.assembly.assembler import Assembly
from backend.building.ifc_writer import write
from backend.design.schema import BanThietKe
from backend.outputs.drawings.axes import axis_grid
from backend.outputs.drawings.drawing_set import make_drawings
from backend.outputs.drawings.elements import (
    Poly,
    RoomLabel,
    chain,
    clip_above,
    clip_cut_below,
    join_segments,
    text_width,
)
from backend.outputs.drawings.extract import _polylines
from backend.outputs.drawings.plan_view import door_swings, label_texts
from backend.outputs.drawings.planes import best_position, choose_cuts


def house() -> BanThietKe:
    return BanThietKe.model_validate({
        "khuon": "ban-thiet-ke/1", "ten": "nha-ve", "tieu_de": "Nhà thử bản vẽ",
        "khu_dat": {"rong_m": 12, "dai_m": 14},
        "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 3.3}],
        "khoi": [{"id": "A", "hcn": {"x": 2, "y": 2, "rong": 8, "sau": 6}, "tu_tang": "T1", "den_tang": "T1"}],
        "phong": [
            {"id": "P1", "ten": "Phòng khách", "tang": "T1", "loai": "khach",
             "hcn": {"x": 2, "y": 2, "rong": 4.5, "sau": 6}},
            {"id": "P2", "ten": "Phòng ngủ", "tang": "T1", "loai": "ngu",
             "hcn": {"x": 6.5, "y": 2, "rong": 3.5, "sau": 6}},
        ],
        "cua": [
            {"id": "D1", "loai": "cua_di", "mau": "go", "phong": "P1", "canh": "truoc", "rong_m": 1.6, "cao_m": 2.4},
            {"id": "D2", "loai": "cua_di", "mau": "go", "phong": "P2", "canh": "trai", "cach_m": 1.0, "rong_m": 0.9,
             "cao_m": 2.2},
            {"id": "W1", "loai": "cua_so", "mau": "chu_nhat", "phong": "P2", "canh": "sau", "rong_m": 1.2,
             "cao_m": 1.4},
        ],
    })


@pytest.fixture(scope="module")
def drawn(tmp_path_factory):
    out = tmp_path_factory.mktemp("ve")
    asm = Assembly(house()).run()
    ifc = write(asm.model, out / "nha.ifc")
    return asm, make_drawings(asm, ifc, out, date="04/12/2026"), out


# ───────────────────────── phần nhỏ, không cần lõi vẽ ─────────────────────────


def test_svg_path_parsing():
    assert _polylines("M0,0 L1,0 L1,1 Z") == [([(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)], True)]
    # vòng kín viết bằng cách quay về điểm đầu, và nhiều đoạn trong một path
    loops = _polylines("M0,0 L2,0 L2,2 L0,2 L0,0 M5,5 L6,6")
    assert loops == [([(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0)], True), ([(5.0, 5.0), (6.0, 6.0)], False)]


def test_clip_above_ground_keeps_upper_part():
    square = [(0.0, -1.0), (1.0, -1.0), (1.0, 1.0), (0.0, 1.0)]
    parts = clip_above(square, True, 0.0)
    assert len(parts) == 1
    assert parts[0] == [(1.0, 0.0), (1.0, 1.0), (0.0, 1.0), (0.0, 0.0)]
    cut = clip_cut_below([Poly(square, True, "cut_conc", "IfcColumn"), Poly(square, False, "proj")], 0.0)
    assert min(q[1] for q in cut[0].pts) == pytest.approx(0.0)
    assert cut[1].pts == square  # nét nhìn thấy không xử lý ở đây


def test_join_segments_chains_shared_ends():
    lines = join_segments([[(0, 0), (1, 0)], [(2, 0), (1, 0)], [(2, 0), (3, 1)], [(9, 9), (8, 8)]])
    assert sorted(len(ln) for ln in lines) == [2, 4]
    long = next(ln for ln in lines if len(ln) == 4)
    assert {long[0], long[-1]} == {(0, 0), (3, 1)}


def test_chain_has_total_only_when_split():
    assert len(chain([0.0, 5.0], -1.0, -1.8, True)) == 1
    dims = chain([0.0, 3.2, 8.6, 11.8], -1.0, -1.8, True)
    assert [round(abs(d.b - d.a), 3) for d in dims] == [3.2, 5.4, 3.2, 11.8]
    assert dims[-1].at == -1.8


def test_room_label_fits_its_room():
    big = label_texts(RoomLabel((0, 0), "Phòng khách", "26,1 m²", 5.0, 5.0), 100)
    assert [t.text for t in big] == ["Phòng khách", "26,1 m²"] and big[0].size == 2.2
    # ban công 2,0 × 0,8 m: tên dài xuống hai dòng, bỏ dòng diện tích, vẫn nằm gọn trong ô
    small = label_texts(RoomLabel((0, 0), "Ban công phòng ngủ 1", "1,6 m²", 2.0, 0.8), 100)
    assert "1,6 m²" not in [t.text for t in small]
    assert all(text_width(t.text, t.size, t.bold) <= 20 - 2 for t in small)
    assert len(small) * small[0].size * 1.5 <= 8 - 1


def test_door_swings_open_into_the_room():
    asm = Assembly(house()).run()
    polys = door_swings(asm, "T1")
    leaves = [p for p in polys if p.style == "door_leaf"]
    arcs = [p for p in polys if p.style == "door_arc"]
    assert len(leaves) == 3 and len(arcs) == 3  # cửa 1,6 m hai cánh, cửa 0,9 m một cánh
    x0, y0, x1, y1 = asm.clear_rect(asm.rooms["P1"])
    front = [p for p in leaves if abs(p.pts[0][1] - y0) < 1e-9]
    assert len(front) == 2
    for leaf in front:  # cánh vuông góc tường, dài nửa bề rộng cửa, mở vào trong phòng (+y)
        (ax, ay), (bx, by) = leaf.pts
        assert ax == pytest.approx(bx) and by - ay == pytest.approx(0.8)
    x0, *_ = asm.clear_rect(asm.rooms["P2"])
    side = next(p for p in leaves if abs(p.pts[0][0] - x0) < 1e-9)
    assert side.pts[1][0] - side.pts[0][0] == pytest.approx(0.9)  # cửa D2 trên cạnh trái phòng ngủ, mở về +x
    for arc, leaf in zip(arcs, leaves, strict=True):
        hinge = leaf.pts[0]
        assert all(math.dist(q, hinge) == pytest.approx(math.dist(*leaf.pts)) for q in arc.pts)


def test_cut_planes_avoid_walls_and_beams():
    asm = Assembly(house()).run()
    cuts = choose_cuts(asm)
    assert [(c.label, c.axis) for c in cuts] == [("A", "y"), ("B", "x")]
    # trục dầm, cột giữa ở x = 6, tường ngăn ở x = 6,5: mặt cắt B không được trùng các dải đó
    b = cuts[1].pos
    assert abs(b - 6.0) > 0.3 and abs(b - 6.5) > 0.3
    assert 2.0 < cuts[0].pos < 8.0 and 2.0 < b < 10.0
    assert best_position(0.0, 10.0, [(4.9, 5.1)], [5.0], need=0.5) in (4.4, 5.6)


# ───────────────────────── chạy lõi vẽ thật ─────────────────────────


def test_sheet_set(drawn):
    asm, r, _ = drawn
    assert [s.number for s in r.sheets] == ["KT-01", "KT-02", "KT-03", "KT-04", "KT-05"]
    keys = [[p.key for p in s.panels] for s in r.sheets]
    assert keys == [["mb_T1"], ["md_truoc", "md_sau"], ["md_trai", "md_phai"], ["mc_a", "mc_b"], ["cua"]]
    assert [s.denom for s in r.sheets] == [100, 100, 100, 100, 50]
    assert r.sheets[4].title == "Thống kê cửa"  # ít loại cửa: hình và bảng chung một tờ


def test_plan_annotations(drawn):
    asm, r, _ = drawn
    plan = r.sheets[0].panels[0]
    texts = [t.text for t in plan.texts]
    assert "Phòng khách" in texts and "Phòng ngủ" in texts
    clear = asm.clear_rect(asm.rooms["P1"])
    assert f"{(clear[2] - clear[0]) * (clear[3] - clear[1]):.1f}".replace(".", ",") + " m²" in texts
    # tổng tới mặt ngoài tường (8 × 6 m); chuỗi giữa các trục ngắn hơn đúng hai lần nửa bề dày tường
    dims = {h: [round(d.b - d.a, 3) for d in plan.dims if d.horizontal == h] for h in (True, False)}
    truc = axis_grid(asm)
    assert 8.0 in dims[True] and 6.0 in dims[False]
    assert sum(dims[True]) - 8.0 == pytest.approx(truc.x[-1].pos - truc.x[0].pos)
    assert [b.text for b in plan.bubbles] == [t.ten for t in (*truc.x, *truc.y)]
    assert {"D1", "D2", "S1"} <= set(texts)  # tên cửa
    assert {"A", "B"} <= set(texts)  # ký hiệu mặt cắt trên mặt bằng tầng 1
    assert any(p.style == "site" for p in plan.polys)
    walls = [p for p in plan.polys if p.style == "cut_wall"]
    assert len(walls) >= 5  # 4 tường bao (bị cửa chia) và tường ngăn


def test_sections_cut_where_chosen(drawn):
    asm, r, _ = drawn
    cuts = {c.label: c.pos for c in choose_cuts(asm)}
    secs = {p.key: p for p in r.sheets[3].panels}
    a, b = secs["mc_a"].view, secs["mc_b"].view
    assert a.origin[1] == pytest.approx(cuts["A"]) and b.origin[0] == pytest.approx(cuts["B"])
    for v in (a, b):  # mỗi mặt cắt cắt qua hai tường bao đối diện (lỗi lõi vẽ cũ làm mất một bên)
        tags = {s.tag for s in v.strokes if s.cut and s.ifc_class == "IfcWall"}
        assert sum(t.startswith("T1-TN") for t in tags) == 2
    g = asm.bt.khu_dat.cot_san_m
    for p in r.sheets[3].panels + r.sheets[1].panels:  # không nét nào của hình nằm dưới mặt sân
        assert min(q[1] for poly in p.polys if poly.style != "axis" for q in poly.pts) >= g - 1e-6
    levels = sorted(lv.v for lv in secs["mc_a"].levels)
    assert levels == [g, 0.0, 3.3]


def test_pdf_and_png(drawn):
    _, r, out = drawn
    data = r.pdf.read_bytes()
    assert data.startswith(b"%PDF")
    assert len(re.findall(rb"/Type\s*/Page\b(?!s)", data)) == 5
    assert [p.name for p in r.png] == [f"KT-0{i}.png" for i in range(1, 6)]


def test_each_sheet_also_has_its_own_pdf_and_dxf(drawn):
    """Giao diện cho tải riêng từng tờ: ban-ve/KT-xx.pdf (một trang) và ban-ve/KT-xx.dxf (chỉ tờ đó)."""
    _, r, out = drawn
    names = [f"KT-0{i}" for i in range(1, 6)]
    for n in names:
        pdf = (out / "ban-ve" / f"{n}.pdf").read_bytes()
        assert pdf.startswith(b"%PDF") and len(re.findall(rb"/Type\s*/Page\b(?!s)", pdf)) == 1, n
        dxf = ezdxf.readfile(out / "ban-ve" / f"{n}.dxf")
        titles = [t.dxf.text for t in dxf.modelspace().query("TEXT") if t.dxf.text.startswith("KT-")]
        assert len(titles) == 1 and titles[0].startswith(n), n


def test_dxf_layers_units_and_dimensions(drawn):
    _, r, _ = drawn
    doc = ezdxf.readfile(r.dxf)
    assert len(doc.audit().errors) == 0
    assert doc.header["$INSUNITS"] == 4
    msp = doc.modelspace()
    layers = {e.dxf.layer for e in msp}
    assert {"CAT-TUONG", "CAT-COT", "CAT-DAM", "NHIN", "KICH-THUOC", "CHU", "CUA-DI-MO", "TO-TUONG", "TRUC",
            "BANG"} <= layers
    dims = [e for e in msp if e.dxftype() == "DIMENSION"]
    assert len(dims) == sum(len(p.dims) for s in r.sheets for p in s.panels)
    measured = sorted(round(d.get_measurement()) for d in dims if d.dxf.layer == "KICH-THUOC")
    assert 8000 in measured and 6000 in measured  # mm, tỉ lệ 1:1
    texts = {e.dxf.text for e in msp if e.dxftype() == "TEXT"}
    assert "Phòng khách" in texts


def test_title_block_note_for_unchecked_building_types(drawn):
    from backend.outputs.drawings.pdf import sheet_figure

    _, r, _ = drawn

    def texts(fig) -> str:
        return " ".join(t.get_text() for t in fig.axes[0].texts)

    assert "KIỂM TRA" not in texts(sheet_figure(r.sheets[0], "Nhà", "04/12/2026", 4))
    t = texts(sheet_figure(r.sheets[0], "Trường", "04/12/2026", 4, note="Chưa kiểm đủ quy chuẩn"))
    assert "KIỂM TRA" in t and "Chưa kiểm" in t
