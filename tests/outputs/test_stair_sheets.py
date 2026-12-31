"""Tờ chi tiết thang (quyết định 92): gom chồng thang, cắt lược tầng giống nhau, số đo trên hình, xếp hình lên tờ.

Nhà thử: một khối sâu 4,8 m, ô thang rộng 2,7 m sâu hết khối nhà (lọt lòng 2,425 × 4,36 m); tầng 1 cao 3,6 m (22 bậc),
các tầng trên 3,3 m (20 bậc).
"""

from __future__ import annotations

import copy
from concurrent.futures import ThreadPoolExecutor

import ezdxf
import pytest

from backend.building.assembly.assembler import Assembly
from backend.building.ifc_writer import write
from backend.design.schema import BanThietKe
from backend.outputs.drawings.axes import axis_grid
from backend.outputs.drawings.drawing_set import storey_ids
from backend.outputs.drawings.dxf import write_dxf
from backend.outputs.drawings.elements import Panel, Poly, clip_box
from backend.outputs.drawings.extract import DrawingPass, draw_pass, parse_svg
from backend.outputs.drawings.pdf import write_pdf
from backend.outputs.drawings.sheet import drawing_area, pack, to_paper
from backend.outputs.drawings.stair_groups import distinct_stacks, stacks, stair_passes
from backend.outputs.drawings.stair_plan import dim_chain, run_text
from backend.outputs.drawings.stair_section import Cutout, Squeeze, cutouts, headroom, section_panel
from backend.outputs.drawings.stair_sheets import stair_sheets


def _hcn(x, y, rong, sau):
    return {"x": x, "y": y, "rong": rong, "sau": sau}


def house(floors: int, two: bool = False, sau: float = 4.8) -> dict:
    """`two`: thêm một ô thang y hệt ở đầu kia khối nhà."""
    ids = [f"T{i + 1}" for i in range(floors)]
    phong = []
    for s in ids:
        phong.append({"id": f"P{s}", "ten": "Thang", "tang": s, "loai": "thang", "hcn": _hcn(1, 1, 2.7, sau)})
        phong.append({"id": f"K{s}", "ten": "Khách", "tang": s, "loai": "khach", "hcn": _hcn(3.7, 1, 2.6, sau)})
        if two:
            phong.append({"id": f"Q{s}", "ten": "Thang", "tang": s, "loai": "thang", "hcn": _hcn(6.3, 1, 2.7, sau)})
    w = 8 if two else 5.3
    return {
        "ten": "nha-thang", "tieu_de": "Nhà thử thang", "khu_dat": {"rong_m": 10, "dai_m": 10},
        "tang": [{"id": s, "ten": f"Tầng {i + 1}", "cao_m": 3.3 if i else 3.6} for i, s in enumerate(ids)],
        "khoi": [{"id": "K", "hcn": _hcn(1, 1, w, sau), "tu_tang": "T1", "den_tang": ids[-1]}],
        "phong": phong, "cua": [], "mai": [{"id": "MAI", "hcn": _hcn(1, 1, w, sau), "tren_tang": ids[-1]}],
    }


def build(raw: dict) -> Assembly:
    return Assembly(BanThietKe.model_validate(copy.deepcopy(raw))).run()


# ───────────────────────── gom chồng thang ─────────────────────────


def test_equal_storeys_form_one_group():
    (stack,) = stacks(build(house(6)))
    assert [[s.room.tang for s in g.stairs] for g in stack.groups] == [["T1"], ["T2", "T3", "T4", "T5"]]


def test_identical_stairwells_share_one_set_of_drawings():
    raw = house(3, two=True)
    assert [nums for _, nums in distinct_stacks(build(raw))] == [[1, 2]]
    raw["cua"].append({"id": "D", "loai": "cua_di", "mau": "go", "phong": "PT1", "canh": "truoc", "rong_m": 0.9,
                       "cao_m": 2.2})  # một bên có cửa ra ngoài: mặt bằng khác nhau, phải vẽ riêng
    assert [nums for _, nums in distinct_stacks(build(raw))] == [[1], [2]]


def test_only_a_stack_too_tall_for_the_sheet_is_shortened():
    low = build(house(4))  # 3,6 + 2 × 3,3 = 10,2 m: vẽ đủ
    assert cutouts(low, stacks(low)[0]) == []
    tall = build(house(6))  # 16,8 m: tầng 2–5 giống nhau, lược 3 × 3,3 m tính từ 1,2 m trên sàn tầng 2
    (cut,) = cutouts(tall, stacks(tall)[0])
    assert (cut.z0, cut.z1) == pytest.approx((4.8, 14.7))
    assert cut.storeys == "Tầng 2 đến tầng 5"


# ───────────────────────── số đo và cắt lược ─────────────────────────


def test_squeeze_keeps_real_heights_and_drops_the_cut_part():
    sq = Squeeze([Cutout(4.0, 10.0, "")])
    assert (sq(3.0), sq(4.0), sq(10.0), sq(12.0)) == (3.0, 4.0, 4.0, 6.0)
    assert sq(7.0) is None
    wall = Poly([(0, 0), (1, 0), (1, 12), (0, 12)], True, "cut_wall")
    parts = sq.polys([wall, Poly([(0, 6), (1, 6)], False, "proj")])
    assert sorted((min(q[1] for q in p.pts), max(q[1] for q in p.pts)) for p in parts) == [(0, 4), (4, 6)]


def test_headroom_is_measured_to_the_lowest_solid_above():
    slab = Poly([(0, 3), (2, 3), (2, 3.2), (0, 3.2)], True, "cut_conc")
    beam = Poly([(1, 2.6), (1.3, 2.6), (1.3, 3), (1, 3)], True, "cut_conc")
    rail = Poly([(0, 1), (2, 1), (2, 1.05), (0, 1.05)], True, "proj")  # lan can nhìn thấy, không phải trần
    assert headroom([slab, rail], [(0.5, 0.0), (1.1, 0.5)]) == ((1.1, 0.5), pytest.approx(2.5))
    assert headroom([slab, beam, rail], [(0.5, 0.0), (1.1, 0.5)]) == ((1.1, 0.5), pytest.approx(2.1))
    assert headroom([slab], [(5.0, 0.0)]) is None


def test_run_text_and_short_dimensions():
    assert run_text(11, 0.28) == "11 x 280 = 3080"
    assert run_text(12, 0.1625) == "12 x 162,5 = 1950"
    dims = dim_chain([0.0, 0.1, 3.0, 3.1], ["", "10 x 290 = 2900", ""], 0.0, True, 0.05)
    assert [d.label for d in dims] == ["100", "10 x 290 = 2900", "100"]
    assert [d.dat for d in dims] == [-1, 0, 1]  # hai đoạn 100 mm (2 mm giấy) không đủ chỗ: đưa số ra ngoài


def test_clip_box_keeps_solids_closed_and_lines_open():
    solid = Poly([(-1, 0), (3, 0), (3, 1), (-1, 1)], True, "cut_wall")
    line = Poly([(-1, 0.5), (3, 0.5)], False, "proj")
    a, b = clip_box([solid, line], (0, 0, 2, 2))
    assert a.closed and {q[0] for q in a.pts} == {0, 2}
    assert not b.closed and sorted(q[0] for q in b.pts) == [0, 2]


# ───────────────────────── xếp hình lên tờ ─────────────────────────


def _panel(w: float, h: float, name: str = "hình", **kw) -> Panel:
    return Panel(name, name, None, name=name, polys=[Poly([(0, 0), (w, 0), (w, h), (0, h)], True, "proj")], **kw)


def test_pack_opens_a_new_sheet_only_when_full():
    x0, y0, x1, y1 = drawing_area()  # 328 × 277 mm
    sheets = pack("Thang", [_panel(5, 5.5, "mặt bằng", scales=(50, 100)) for _ in range(4)])  # 100 × 110 mm mỗi hình
    assert [len(s.panels) for s in sheets] == [4]  # hai hàng: ba hình và một hình
    sheets = pack("Thang", [_panel(5, 10, "mặt bằng", scales=(50, 100)) for _ in range(4)])  # 100 × 200 mm
    assert [len(s.panels) for s in sheets] == [3, 1]
    for sh in sheets:
        assert sh.title == "Thang: mặt bằng"
        for j, p in enumerate(sh.panels):
            for u, v in ((sh.boxes[j][0], sh.boxes[j][1]), (sh.boxes[j][2], sh.boxes[j][3])):
                x, y = to_paper(sh, j, (u, v))
                assert x0 <= x <= x1 and y0 <= y <= y1
            assert p.denom == 50


def test_detail_shrinks_to_stay_with_the_section():
    section = _panel(11, 10, "mặt cắt", scales=(50, 100))  # 220 mm
    detail = _panel(1.5, 1.5, "chi tiết bậc", scales=(10, 20), shrinks=True)  # 150 mm ở 1:10, 75 mm ở 1:20
    (sh,) = pack("Thang", [section, detail])
    assert sh.scale_text == "1:50, 1:20"
    assert sh.title == "Thang: mặt cắt, chi tiết bậc"
    assert detail.denom == 20
    # hình không được phép thu nhỏ thì sang tờ khác, giữ tỉ lệ
    other = _panel(1.5, 1.5, "chi tiết bậc", scales=(10, 20))
    assert [s.scale_text for s in pack("Thang", [section, other])] == ["1:50", "1:10"]


# ───────────────────────── cả bộ, lõi vẽ chạy thật ─────────────────────────


@pytest.fixture(scope="module")
def drawn(tmp_path_factory):
    """Sáu tầng: chỉ chạy hai lượt vẽ mà tờ thang cần (mặt bằng và mặt cắt thang)."""
    out = tmp_path_factory.mktemp("thang")
    asm = build(house(6))
    ifc = write(asm.model, out / "nha.ifc")
    with ThreadPoolExecutor(2) as pool:
        svgs = list(pool.map(lambda run: draw_pass(ifc, run), [DrawingPass("mb"), *stair_passes(asm)]))
    views = {v.key: v for svg in svgs for v in parse_svg(svg, ifc, storey_ids(asm))}
    sheets = [s for name, ps in stair_sheets(views, asm, axis_grid(asm)) for s in pack(name, ps)]
    for n, s in enumerate(sheets, 1):
        s.number = f"KT-{n:02d}"
    return sheets, out


def _panels(sheets) -> dict[str, Panel]:
    return {p.title: p for s in sheets for p in s.panels}


def test_one_plan_for_each_kind_of_storey(drawn):
    sheets, _ = drawn
    plans = [p for s in sheets for p in s.panels if p.name == "mặt bằng"]
    assert [p.title for p in plans] == [
        "TẦNG 1 (CỐT ±0.000)", "TẦNG 2 (CỐT +3.600)", "TẦNG 3 ĐẾN TẦNG 5 (CỐT +6.900 ... +13.500)",
        "TẦNG 6 (CỐT +16.800)"]
    texts = [{t.text for t in p.texts} for p in plans]
    assert [("LÊN" in t, "XUỐNG" in t) for t in texts] == [(True, False), (True, True), (True, True), (False, True)]
    # cao độ chiếu nghỉ nhìn thấy: của cầu thang tầng dưới, riêng tầng thấp nhất là của thang đi lên
    assert "+1.800" in texts[0] and "+1.800" in texts[1]
    assert "+5.250 ... +11.850" in texts[2] and "+15.150" in texts[3]


def test_plan_shows_step_numbers_and_sizes(drawn):
    first = _panels(drawn[0])["TẦNG 1 (CỐT ±0.000)"]
    numbers = {int(t.text) for t in first.texts if t.text.isdigit()} - {1}
    # 3,6 m / 0,175 → 22 bậc; trừ bậc có đường cắt lửng chạy qua (1,2 m trên sàn) và số 1 trùng ký hiệu mặt cắt
    assert numbers == set(range(2, 23)) - {8}
    labels = [d.label for d in first.dims]
    assert labels.count("10 x 280 = 2800") == 2
    across = [d.b - d.a for d in first.dims if d.horizontal]
    assert across == pytest.approx([1.1625, 0.1, 1.1625])  # hai vế và khe giữa: (2,425 − 0,1) / 2


def test_section_is_shortened_but_keeps_true_levels(drawn):
    sec = next(p for t, p in _panels(drawn[0]).items() if t.startswith("MẶT CẮT 1-1"))
    assert [lv.label for lv in sorted(sec.levels, key=lambda lv: lv.v)] == [
        "±0.000", "+1.800", "+3.600", "+15.150", "+16.800"]
    heights = [d.label for d in sec.dims if not d.horizontal]
    assert heights.count("11 x 163,6 = 1800") == 2 and heights.count("10 x 165 = 1650") == 2
    assert " ".join(t.text for t in sec.texts) == "Tầng 2 đến tầng 5 giống nhau"
    # lược 9,9 m: hình cao 16,8 − 9,9 + 1,5 (trên sàn trên cùng) + 0,35 (dưới sàn tầng 1) = 8,75 m
    vs = [q[1] for p in sec.polys if p.style.startswith("cut") for q in p.pts]
    assert max(vs) - min(vs) == pytest.approx(8.75, abs=0.01)


def test_section_measures_the_clear_height(drawn):
    sec = next(p for t, p in _panels(drawn[0]).items() if t.startswith("MẶT CẮT 1-1"))
    clear = [d for d in sec.dims if d.label.startswith("thông thủy")]
    assert len(clear) == 1
    # bậc đầu vế 2 của tầng 1 ở 1,8 + 0,1636 = 1,9636, đo cách mép bậc 2 cm; ngay trên là mặt dưới bản thang tầng 2:
    # mũi dưới ở 3,6 + 1,65 − 0,12 / cos(30,5°) = 5,1107, dốc lên 0,02 × 0,165 / 0,28 → 5,1225
    assert clear[0].label == "thông thủy 3159"
    assert abs(clear[0].b - clear[0].a) == pytest.approx(3.159, abs=0.001)


def test_section_shows_a_beam_crossing_the_stairwell(tmp_path):
    """Khối sâu 6 m có thêm hàng cột giữa; hai mép ô thang đều đã có dầm nên dầm giữa không dời đi được. Hình phải nói
    đúng là vướng đầu, không lấy trần phía trên làm số đo."""
    asm = build(house(2, sau=6))
    ifc = write(asm.model, tmp_path / "nha.ifc")
    (run,), stack = stair_passes(asm), stacks(asm)[0]
    (view,) = parse_svg(draw_pass(ifc, run), ifc, storey_ids(asm))
    panel = section_panel(view, asm, stack, axis_grid(asm), "MẶT CẮT")
    panel.set_scale(50)
    (clear,) = [d for d in panel.dims if d.label.startswith("thông thủy")]
    assert abs(clear.b - clear.a) < 1.0


def test_detail_dimensions_come_from_the_model(drawn):
    detail = _panels(drawn[0])["CHI TIẾT BẬC, LAN CAN (TẦNG 1)"]
    assert sorted(d.label for d in detail.dims) == ["163,6", "280", "73", "900"]
    assert any("60 x 50" in t.text for t in detail.texts)


def test_stair_sheets_export_to_pdf_and_dxf(drawn):
    sheets, out = drawn
    pdf = write_pdf(sheets, out / "thang.pdf", "Nhà thử thang", "31/12/2026")
    assert pdf.stat().st_size > 10_000
    doc = ezdxf.readfile(write_dxf(sheets, out / "thang.dxf", "Nhà thử thang"))
    assert len(doc.audit().errors) == 0
    dims = [e for e in doc.modelspace() if e.dxftype() == "DIMENSION"]
    assert "10 x 280 = 2800" in {d.dxf.text for d in dims}
    texts = {e.dxf.text for e in doc.modelspace() if e.dxftype() == "TEXT"}
    assert any(t.startswith("CHI TIẾT BẬC") and t.endswith(("1:10", "1:20")) for t in texts)
