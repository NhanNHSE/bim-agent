"""Phòng hở (quyết định 34): hành lang hở, hiên. Cạnh giáp ngoài trời không xây tường, hàng cột khung lộ ra và được
sơn, lan can từ tầng 2. Kèm các kiểu lan can mới, cột vuông, vật liệu mới (quyết định 35, 36).

Mẫu thử: cánh trường 2 tầng, khối 20 × 9 m (x 2–22, y 2–11), hành lang hở 2,4 m phía trước, hai phòng học và một
phòng thang phía sau, tầng 2 giống tầng 1. Cột khung dọc cạnh dài chia đều 4 m: x = 2, 6, 10, 14, 18, 22.
"""

from __future__ import annotations

import copy

import ifcopenshell
import pytest

from backend.building.assembly.assembler import Assembly
from backend.building.geometry.plan import on_segment
from backend.building.ifc_writer import write
from backend.building.library import column_shapes, railing_shapes
from backend.building.library.styles import load_materials, load_style
from backend.design.schema import BanThietKe
from backend.outputs.quantities.qto import take_off
from backend.paths import DESIGNS
from backend.rules import check

T_EXT, T_INT = 0.22, 0.11


def _hcn(x, y, rong, sau):
    return {"x": x, "y": y, "rong": rong, "sau": sau}


def school() -> dict:
    return {
        "ten": "canh-truong", "tieu_de": "Cánh trường thử", "loai_cong_trinh": "truong_hoc",
        "khu_dat": {"rong_m": 30, "dai_m": 20},
        "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 3.6},
                 {"id": "T2", "ten": "Tầng 2", "cao_m": 3.6, "giong_tang": "T1"}],
        "khoi": [{"id": "K", "hcn": _hcn(2, 2, 20, 9), "tu_tang": "T1", "den_tang": "T2"}],
        "phong": [
            {"id": "HL", "ten": "Hành lang", "tang": "T1", "loai": "hanh_lang", "hcn": _hcn(2, 2, 20, 2.4),
             "ho": "song_thep"},
            {"id": "A", "ten": "Phòng học A", "tang": "T1", "loai": "hoc", "hcn": _hcn(2, 4.4, 8, 6.6)},
            {"id": "S", "ten": "Cầu thang", "tang": "T1", "loai": "thang", "hcn": _hcn(10, 4.4, 3, 6.6)},
            {"id": "B", "ten": "Phòng học B", "tang": "T1", "loai": "hoc", "hcn": _hcn(13, 4.4, 9, 6.6)},
        ],
        "cua": [
            {"id": "DA", "loai": "cua_di", "mau": "go", "phong": "A", "canh": "truoc", "rong_m": 1.0, "cao_m": 2.2},
            {"id": "DS", "loai": "cua_di", "mau": "go", "phong": "S", "canh": "truoc", "rong_m": 1.2, "cao_m": 2.2},
            {"id": "DB", "loai": "cua_di", "mau": "go", "phong": "B", "canh": "truoc", "rong_m": 1.0, "cao_m": 2.2},
            {"id": "WA", "loai": "cua_so", "mau": "chu_nhat", "phong": "A", "canh": "sau", "cach_m": 2.0,
             "rong_m": 2.0, "cao_m": 1.6},
        ],
        "mai": [{"id": "MAI", "hcn": _hcn(2, 2, 20, 9), "tren_tang": "T2"}],
    }


def build(raw: dict) -> Assembly:
    return Assembly(BanThietKe.model_validate(raw)).run()


@pytest.fixture(scope="module")
def asm() -> Assembly:
    return build(school())


def edge_rails(a: Assembly) -> dict:
    """Lan can mép nhà theo id (không kể lan can cầu thang)."""
    return {e.id: e for e in a.model.by_class("IfcRailing") if not e.props.get("o_thang")}


def ext_walls(a: Assembly, s: str):
    return [w for w in a.walls[s] if w.kind == "ngoai"]


def covered(a: Assembly, s: str, p) -> bool:
    return any(on_segment(p, w.a, w.b) for w in ext_walls(a, s))


def bbox(mesh):
    xs, ys, zs = zip(*mesh.verts, strict=True)
    return min(xs), min(ys), min(zs), max(xs), max(ys), max(zs)


# ───────────────────────── tường quanh phòng hở ─────────────────────────


def test_open_room_has_no_exterior_wall_on_edges_facing_outdoors(asm):
    for s in ("T1", "T2"):
        for p in ((12, 2), (3, 2), (21, 2), (2, 3.2), (22, 3.2)):  # mặt trước và hai đầu hành lang
            assert not covered(asm, s, p), (s, p)
        for p in ((2, 8), (12, 11), (22, 8)):  # tường bao quanh phòng học vẫn còn
            assert covered(asm, s, p), (s, p)
    assert not [f for f in asm.model.findings if f.ma == "khong_co_tuong"]
    assert {c.id for c in asm.model.by_class("IfcDoor")} >= {"DA", "DS", "DB", "DA~T2", "DS~T2", "DB~T2"}


def test_exterior_wall_next_to_open_edge_covers_the_partition_end(asm):
    """Tường bao dừng ở chỗ phòng kín giáp phòng hở thì kéo dài thêm nửa bề dày tường ngăn, không để khe hở."""
    left = [w for w in ext_walls(asm, "T1") if abs(w.a[0] - 2) < 1e-6 and abs(w.b[0] - 2) < 1e-6]
    assert len(left) == 1
    assert sorted((left[0].a[1], left[0].b[1])) == pytest.approx([4.4 - T_INT / 2, 11])
    assert left[0].element.props["dai_m"] == pytest.approx(11 - (4.4 - T_INT / 2))


def test_villa_like_rooms_without_open_edges_keep_one_wall_per_loop_edge(asm):
    back = [w for w in ext_walls(asm, "T1") if abs(w.a[1] - 11) < 1e-6 and abs(w.b[1] - 11) < 1e-6]
    assert len(back) == 1 and back[0].element.props["dai_m"] == pytest.approx(20)


def test_partition_facing_an_open_room_uses_exterior_paint(asm):
    st = asm.st
    inner = [w for w in asm.walls["T1"] if w.kind == "trong"]
    front = next(w for w in inner if abs(w.a[1] - 4.4) < 1e-6 and abs(w.b[1] - 4.4) < 1e-6)
    assert front.element.material == st.mat("tuong_ngoai")
    assert {it.style for it in front.element.items} == {st.mat("tuong_ngoai")}
    side = next(w for w in inner if abs(w.a[0] - 10) < 1e-6 and abs(w.b[0] - 10) < 1e-6)  # phòng học A | thang
    assert side.element.material == st.mat("tuong_trong")


def test_partition_between_two_open_rooms_runs_to_the_outer_edge():
    raw = school()
    raw["phong"][0] = {**raw["phong"][0], "id": "HL1", "hcn": _hcn(2, 2, 10, 2.4)}
    raw["phong"].insert(1, {**raw["phong"][0], "id": "HL2", "hcn": _hcn(12, 2, 10, 2.4)})
    a = build(raw)
    w = next(w for w in a.walls["T1"] if w.kind == "trong" and abs(w.a[0] - 12) < 1e-6 and abs(w.b[0] - 12) < 1e-6)
    e = w.element
    ys = sorted([e.origin[1], e.origin[1] + e.xdir[1] * e.props["dai_m"]])
    assert ys == pytest.approx([2.0, 4.4 - T_INT / 2])  # tới tận mép ngoài; đầu kia dừng ở mặt tường ngăn dọc
    assert set(edge_rails(a)) == {"HL1~T2-LC", "HL2~T2-LC"}


def test_door_on_an_open_edge_has_no_wall():
    raw = school()
    raw["cua"].append({"id": "DX", "loai": "cua_di", "mau": "go", "phong": "HL", "canh": "truoc", "rong_m": 1.0,
                       "cao_m": 2.2})
    a = build(raw)
    assert any(f.ma == "khong_co_tuong" and "DX" in f.doi_tuong for f in a.model.findings)


# ───────────────────────── lan can ─────────────────────────


def test_railing_runs_along_open_edges_from_the_second_storey(asm):
    rails = edge_rails(asm)
    assert set(rails) == {"HL~T2-LC"}  # tầng 1 đi thẳng ra sân, không có lan can
    r = rails["HL~T2-LC"]
    assert r.storey == "T2" and r.name == "Lan can song thép" and r.predefined == "GUARDRAIL"
    assert r.material == "thep_son_xam" and {it.style for it in r.items} == {"thep_son_xam"}
    assert r.props["kieu"] == "song_thep" and r.props["cao_m"] >= 1.1  # công trình công cộng: ≥ 1,1 m
    assert r.props["khe_ho_m"] <= 0.1
    assert 23.5 < r.props["dai_m"] < 25  # mặt trước 20 m và hai đầu hành lang, mỗi đầu ~2,3 m
    assert r.origin[2] == pytest.approx(3.6)
    boxes = [bbox(it.mesh) for it in r.items]
    assert max(b[5] for b in boxes) == pytest.approx(r.props["cao_m"])
    assert min(b[0] for b in boxes) >= 2 - 1e-6 and max(b[3] for b in boxes) <= 22 + 1e-6  # không thò ra ngoài mép
    assert min(b[1] for b in boxes) >= 2 - 1e-6 and max(b[4] for b in boxes) <= 4.4


def test_house_railing_keeps_the_style_height():
    raw = school()
    raw["loai_cong_trinh"] = "nha_o"
    a = build(raw)
    assert a.model.by_class("IfcRailing")[0].props["cao_m"] == pytest.approx(1.05)


def test_open_room_without_railing():
    raw = school()
    raw["phong"][0]["ho"] = "khong"
    a = build(raw)
    assert not edge_rails(a)
    assert not covered(a, "T2", (12, 2))


def test_balcony_railing_types():
    raw = school()
    raw["ban_cong"] = [
        {"id": "BC1", "ten": "Ban công thép", "tang": "T1", "hcn": _hcn(22, 5, 1.2, 2.5), "lan_can": "song_thep"},
        {"id": "BC2", "ten": "Ban công xây", "tang": "T1", "hcn": _hcn(22, 8, 1.2, 2.5), "lan_can": "tuong_lung"},
    ]
    a = build(raw)
    st = a.st
    rails = edge_rails(a)
    steel, wall = rails["BC1~T2-LC"], rails["BC2~T2-LC"]
    assert steel.name == "Lan can song thép" and steel.props["kieu"] == "song_thep" and steel.props["cao_m"] >= 1.1
    assert wall.name == "Lan can tường lửng" and wall.props["kieu"] == "tuong_lung"
    assert wall.material == st.mat("tuong_ngoai") and "khe_ho_m" not in wall.props
    assert {it.style for it in wall.items} == {st.mat("tuong_ngoai"), st.mat("phao")}
    assert rails["BC1-LC"].props["kieu"] == "song_thep"


# ───────────────────────── khung lộ ra ─────────────────────────


def test_frame_on_open_edges_is_painted_but_stays_concrete(asm):
    st = asm.st
    frame = [e for e in asm.model.elements if e.group == "ket_cau"]
    front = [e for e in frame if e.ifc_class == "IfcColumn" and e.origin[1] == pytest.approx(2 + T_EXT / 2)]
    assert len(front) == 12  # 6 cột mỗi tầng: x = 2, 6, 10, 14, 18, 22
    back = [e for e in frame if e.ifc_class == "IfcColumn" and e.origin[1] == pytest.approx(11 - T_EXT / 2)]
    assert len(back) == 12
    for e in front:
        assert e.material == st.mat("ket_cau") and {it.style for it in e.items} == {st.mat("cot")}, e.id
        assert e.props["lo_ra"] == 1, e.id  # render vẽ cả cột khung lộ ra (cột khuất trong tường thì bỏ qua)
    for e in back:
        assert {it.style for it in e.items} == {st.mat("ket_cau")} and "lo_ra" not in e.props, e.id
    beams = [e for e in frame if e.ifc_class == "IfcBeam" and e.props["loai"] == "bien"
             and e.origin[1] == pytest.approx(2 + T_EXT / 2)]
    assert len(beams) == 10  # 5 nhịp mỗi tầng
    for e in beams:
        assert e.material == st.mat("ket_cau") and {it.style for it in e.items} == {st.mat("cot")}, e.id
        assert e.props["lo_ra"] == 1, e.id
    ties = [e for e in frame if e.ifc_class == "IfcBeam" and e.props["loai"] == "giang"]
    assert ties and all({it.style for it in e.items} == {st.mat("ket_cau")} for e in ties)


def test_short_khoi_edge_along_an_open_room_gets_intermediate_columns():
    """Hành lang hở chạy dọc cạnh ngắn của khối: cạnh đó cũng được chia cột ≤ 4,5 m (không để nhịp 9 m trống)."""
    raw = school()
    raw["khu_dat"]["dai_m"] = 25
    raw["khoi"][0]["hcn"] = _hcn(2, 2, 9, 20)
    raw["mai"][0]["hcn"] = _hcn(2, 2, 9, 20)
    raw["phong"] = [
        {"id": "HL", "ten": "Hiên", "tang": "T1", "loai": "hanh_lang", "hcn": _hcn(2, 2, 9, 2.4), "ho": "con_tien"},
        {"id": "A", "ten": "Phòng học A", "tang": "T1", "loai": "hoc", "hcn": _hcn(2, 4.4, 9, 17.6)},
    ]
    raw["cua"] = [raw["cua"][0]]
    a = build(raw)
    xs = sorted(c.src[0] for c in a.frame.columns if c.src[1] == pytest.approx(2))
    assert xs == pytest.approx([2, 6.5, 11])
    assert a.model.by_class("IfcRailing")[0].name == "Lan can con tiện"


# ───────────────────────── luật ─────────────────────────


def test_open_room_on_the_ground_floor_is_an_entrance():
    assert not [f for f in check(BanThietKe.model_validate(school())) if f.ma == "loi_di"]
    closed = school()
    closed["phong"][0].pop("ho")
    found = check(BanThietKe.model_validate(closed))
    assert any(f.ma == "loi_di" and "không có cửa đi nào ra ngoài" in f.thong_diep for f in found)


def test_columns_along_open_edges_are_not_flagged_as_exposed_in_houses():
    raw = school()
    raw["loai_cong_trinh"] = "nha_o"
    assert not [f for f in check(BanThietKe.model_validate(raw)) if f.ma == "cot_trong_phong"]


# ───────────────────────── IFC, khối lượng ─────────────────────────


def test_open_room_school_writes_ifc_and_bill(tmp_path):
    raw = copy.deepcopy(school())
    raw["phong_cach"] = {"vat_lieu": {"mai": "ton_gia_ngoi_do", "tuong_ngoai": "son_xanh_nhat"}}
    raw["cot"] = [{"id": "CV", "mau": "vuong", "x": 12, "y": 3.2, "tang": "T1", "duong_kinh_m": 0.3}]
    raw["ban_cong"] = [{"id": "BC", "ten": "Ban công", "tang": "T1", "hcn": _hcn(22, 6, 1.2, 3),
                        "lan_can": "tuong_lung"}]
    a = build(raw)
    path = write(a.model, tmp_path / "truong.ifc")
    f = ifcopenshell.open(str(path))
    assert len(f.by_type("IfcRailing")) == 3 + 2  # thêm hai lan can của cầu thang
    assert {r.PredefinedType for r in f.by_type("IfcRailing")} == {"GUARDRAIL"}
    col = next(e for e in a.model.by_class("IfcColumn") if e.id == "CV")
    assert col.name == "Cột vuông" and col.props["canh_m"] == pytest.approx(0.3)
    items, _ = take_off(a, path)
    q = {i.ma: i.khoi_luong for i in items}
    assert q["LOP_TON"] > 0 and "LOP_NGOI" not in q
    rail_len = {e.props["kieu"]: 0.0 for e in a.model.by_class("IfcRailing")}
    for e in a.model.by_class("IfcRailing"):
        rail_len[e.props["kieu"]] += e.props["dai_m"]
    assert q["LAN_CAN_THEP"] == pytest.approx(rail_len["song_thep"], abs=1e-3)
    assert q["LAN_CAN_XAY"] == pytest.approx(rail_len["tuong_lung"], abs=1e-3)
    assert "LAN_CAN" not in q
    assert q["COT_VUONG"] == 2 and "COT_TRON" not in q  # cột ở tầng mẫu được chép lên tầng 2


# ───────────────────────── thư viện, vật liệu ─────────────────────────


def test_steel_railing_bars_leave_gaps_under_10cm_and_posts_within_2m():
    parts = railing_shapes.steel_railing([(0.0, 0.0), (3.0, 0.0)], 1.1)
    assert {r for _, r in parts} == {"lan_can_thep"}
    boxes = [bbox(m) for m, _ in parts]
    assert max(b[5] for b in boxes) == pytest.approx(1.1)
    upright = sorted((b for b in boxes if b[5] - b[2] > 0.5), key=lambda b: b[0])
    posts = [b for b in upright if b[3] - b[0] >= 0.04]
    centres = [(b[0] + b[3]) / 2 for b in posts]
    assert centres[0] == pytest.approx(0) and centres[-1] == pytest.approx(3)
    assert all(q - p <= 2.0 + 1e-9 for p, q in zip(centres, centres[1:], strict=False))
    gaps = [q[0] - p[3] for p, q in zip(upright, upright[1:], strict=False)]
    assert len(upright) > 20 and all(0 < g <= railing_shapes.steel_railing_gap() + 1e-9 for g in gaps)
    assert railing_shapes.steel_railing_gap() <= 0.1
    rails = [b for b in boxes if b[3] - b[0] > 0.5]  # thanh ngang: tay vịn và thanh dưới
    assert len(rails) >= 2 and min(b[2] for b in rails) <= 0.1


def test_steel_railing_turns_corners():
    parts = railing_shapes.steel_railing([(0.0, 0.0), (2.0, 0.0), (2.0, 1.5)], 1.1)
    boxes = [bbox(m) for m, _ in parts]
    assert any(b[4] - b[1] > 1.0 for b in boxes)  # có thanh ngang chạy theo trục y
    assert max(b[4] for b in boxes) <= 1.5 + 0.05


def test_parapet_is_a_low_wall_with_a_coping():
    parts = railing_shapes.parapet([(0.0, 0.0), (4.0, 0.0)], 1.1, 0.11)
    assert {r for _, r in parts} == {"tuong_ngoai", "phao"}
    wall = [bbox(m) for m, r in parts if r == "tuong_ngoai"]
    cap = [bbox(m) for m, r in parts if r == "phao"]
    assert max(b[5] for b in cap) == pytest.approx(1.1) and max(b[5] for b in wall) < 1.1
    assert min(b[1] for b in wall) == pytest.approx(-0.055) and max(b[4] for b in wall) == pytest.approx(0.055)
    assert max(b[4] for b in cap) - min(b[1] for b in cap) > 0.11  # gờ đỉnh rộng hơn tường


def test_square_column_has_base_shaft_and_cap():
    parts = column_shapes.square_column(0.3, 3.0)
    assert {r for _, r in parts} == {"cot"}
    boxes = [bbox(m) for m, _ in parts]
    assert min(b[2] for b in boxes) == pytest.approx(0) and max(b[5] for b in boxes) == pytest.approx(3.0)
    shaft = max(boxes, key=lambda b: b[5] - b[2])
    assert shaft[3] - shaft[0] == pytest.approx(0.3) and shaft[4] - shaft[1] == pytest.approx(0.3)
    assert max(b[3] - b[0] for b in boxes) > 0.3  # đế và mũ rộng hơn thân


def test_new_materials_and_roles():
    mats = load_materials()
    for k in ("son_vang_nhat", "son_xam", "son_xanh_nhat", "ton_gia_ngoi_do", "thep_son_xam"):
        assert k in mats, k
    assert "tôn" in mats["ton_gia_ngoi_do"].ten.lower() and mats["ton_gia_ngoi_do"].anh_xa == "mai"
    st = load_style("tan_co_dien")
    assert st.mat("lan_can_thep") == "thep_son_xam"


# ───────────────────────── căn trường mẫu ─────────────────────────


def test_school_sample_builds_clean():
    """designs/truong-hoc-mau.json: chữ L 3 tầng, 12 phòng học, hành lang hở lan can song thép, tầng 3 giống tầng 2."""

    from backend.design.loader import load

    bt = load(DESIGNS / "truong-hoc-mau.json")
    assert bt.loai_cong_trinh == "truong_hoc" and bt.tang[2].giong_tang == "T2"
    assert not [f for f in check(bt) if f.muc in ("loi", "canh_bao")]
    a = Assembly(bt).run()
    assert sum(p.loai == "hoc" for p in a.bt.phong) == 12
    rails = edge_rails(a).values()
    assert rails and {r.props["kieu"] for r in rails} == {"song_thep"} and {r.storey for r in rails} == {"T2", "T3"}
    st = a.st
    painted = [e for e in a.model.by_class("IfcColumn") if e.group == "ket_cau"
               and {it.style for it in e.items} == {st.mat("cot")}]
    assert len(painted) >= 3 * 13  # hàng cột hành lang hai dãy, mỗi tầng
    assert {"son_xanh_nhat", "ton_gia_ngoi_do", "thep_son_xam"} <= set(a.model.materials)
    assert not [f for f in a.model.findings if f.muc == "loi"]
