"""Đợt 5 bước 4: chùa — mái cong đầu đao, chồng diêm, khung gỗ cột tròn kê chân tảng, cửa bức bàn (quyết định 53–58)."""

from __future__ import annotations

import math
from collections import Counter

import pytest

from bim_agent.build.assemble import Assembly
from bim_agent.build.ifc_writer import write
from bim_agent.design.check import consistency
from bim_agent.design.schema import BanThietKe
from bim_agent.geometry.mesh import Mesh
from bim_agent.geometry.roof import (
    FLARE,
    LIFT_H,
    LIFT_R_MAX,
    curved_roof,
    eave_for,
    lift_radius,
    ornaments,
    profile,
    tube,
)

# ───────────────────────── tiện ích kiểm lưới ─────────────────────────


def merged(*meshes: Mesh) -> Mesh:
    out = Mesh()
    ids: dict = {}
    for m in meshes:
        remap = []
        for p in m.verts:
            key = tuple(round(c, 5) for c in p)
            if key not in ids:
                ids[key] = len(out.verts)
                out.verts.append(key)
            remap.append(ids[key])
        out.faces += [tuple(dict.fromkeys(remap[i] for i in f)) for f in m.faces]
    out.faces = [f for f in out.faces if len(f) >= 3]
    return out


def open_edges(m: Mesh) -> int:
    """Số cạnh không được đúng hai mặt dùng chung (0 = lưới kín), và chiều hai mặt phải ngược nhau."""
    seen = Counter()
    for f in m.faces:
        for a, b in zip(f, f[1:] + f[:1], strict=True):
            seen[(a, b)] += 1
    bad = 0
    for (a, b), n in seen.items():
        if n != 1 or seen.get((b, a), 0) != 1:
            bad += 1
    return bad


def volume(m: Mesh) -> float:
    v = 0.0
    for f in m.faces:
        p0 = m.verts[f[0]]
        for i in range(1, len(f) - 1):
            p1, p2 = m.verts[f[i]], m.verts[f[i + 1]]
            v += (p0[0] * (p1[1] * p2[2] - p1[2] * p2[1]) - p0[1] * (p1[0] * p2[2] - p1[2] * p2[0])
                  + p0[2] * (p1[0] * p2[1] - p1[1] * p2[0])) / 6
    return v


def z_at(m: Mesh, x: float, y: float, tol: float = 0.2) -> float:
    pts = [p for p in m.verts if abs(p[0] - x) < tol and abs(p[1] - y) < tol]
    return max(p[2] for p in pts)


# ───────────────────────── hình học mái cong ─────────────────────────

OUTER = (0.0, 0.0, 20.0, 12.0)
TAN35 = math.tan(math.radians(35))


@pytest.fixture(scope="module")
def roof():
    return curved_roof(OUTER, 4.0, 35.0, 0.15)


def test_roof_layers_close_into_a_solid(roof):
    whole = merged(roof.mat, roof.bung, roof.diem)
    assert open_edges(whole) == 0
    # dày 0,15 m trên ~ diện tích mặt bằng 240 m² (mặt dốc dài hơn mặt bằng)
    assert 0.15 * 240 < volume(whole) < 0.15 * 240 * 1.6


def test_eave_is_straight_in_the_middle_and_sweeps_up_at_the_corners(roof):
    r = lift_radius(OUTER)
    assert r == LIFT_R_MAX  # bán kính vểnh có trần: mép giữa dài, thẳng, chỉ cong ở đoạn gần góc
    assert z_at(roof.mat, 10.0, 0.0) == pytest.approx(4.0, abs=1e-6)  # giữa mép trước: không vểnh
    c = roof.corners[0]
    assert c.lifted and c.p[2] == pytest.approx(4.0 + LIFT_H * r, abs=1e-6)
    # góc vươn ra ngoài theo cả hai trục
    assert c.p[0] == pytest.approx(-FLARE * r) and c.p[1] == pytest.approx(-FLARE * r)
    far = roof.corners[2].p
    assert far[0] == pytest.approx(20 + FLARE * r) and far[1] == pytest.approx(12 + FLARE * r)
    # mép trước cao dần từ giữa ra góc
    zs = [z_at(roof.mat, x, 0.0, 0.16) for x in (8.0, 3.0, 2.0, 1.0)]
    assert zs == sorted(zs) and zs[0] < zs[-1]


def test_roof_sags_between_eave_and_ridge(roof):
    assert roof.ridge is not None
    (ax, ay, az), (bx, by, bz) = roof.ridge
    assert (ax, bx, ay, by) == (6.0, 14.0, 6.0, 6.0)
    assert az == bz == pytest.approx(4.0 + TAN35 * 6)
    mid = z_at(roof.mat, 10.0, 3.0)  # nửa đường từ mép lên nóc
    assert mid == pytest.approx(4.0 + TAN35 * 6 * profile(0.5))
    assert mid < 4.0 + TAN35 * 3  # thấp hơn mái phẳng: mái võng


def test_hips_run_from_ridge_ends_down_to_the_corners(roof):
    assert len(roof.hips) == 4
    first = roof.hips[0]
    assert first[0][:2] == (6.0, 6.0) and first[-1] == roof.corners[0].p


def test_eave_height_puts_the_roof_on_the_wall():
    z = eave_for(3.6 + 0.15, 1.2, 6.0, 35.0)  # mặt lợp đi qua đỉnh tường ở 1,2 m từ mép mái
    assert z + TAN35 * 6 * profile(1.2 / 6) == pytest.approx(3.75)


def test_corners_can_stay_straight():
    r = curved_roof(OUTER, 4.0, 35.0, 0.15, lifted=(True, True, False, False))
    assert r.corners[2].p == (20.0, 12.0, 4.0) and not r.corners[2].lifted
    assert z_at(r.mat, 20.0, 12.0, 0.01) == pytest.approx(4.0)


def test_ring_roof_rises_to_the_inner_rectangle():
    inner = (3.0, 3.0, 17.0, 9.0)
    r = curved_roof(OUTER, 4.0, 35.0, 0.15, inner=inner)
    assert r.ridge is None and r.apex is None
    assert r.z_top == pytest.approx(4.0 + TAN35 * 3)
    for x, y, _ in r.mat.verts:  # không có mặt lợp bên trong hình chữ nhật trong
        assert not (3.0 + 1e-6 < x < 17.0 - 1e-6 and 3.0 + 1e-6 < y < 9.0 - 1e-6)
    whole = merged(r.mat, r.bung, r.diem)
    assert open_edges(whole) == 0 and volume(whole) > 0
    with pytest.raises(ValueError, match="lùi đều"):
        curved_roof(OUTER, 4.0, 35.0, 0.15, inner=(3.0, 2.0, 17.0, 9.0))


def test_square_roof_has_an_apex():
    r = curved_roof((0.0, 0.0, 8.0, 8.0), 3.0, 40.0, 0.12)
    assert r.ridge is None and r.apex is not None and r.apex[:2] == (4.0, 4.0)
    assert open_edges(merged(r.mat, r.bung, r.diem)) == 0


def test_ornaments_are_closed_and_horns_rise_beyond_the_corners(roof):
    m = ornaments(roof)
    assert volume(m) > 0
    single = tube([(0, 0, 0), (1, 0, 0.5), (2, 0, 0.6)], [0.3] * 3, [0.3] * 3, 0.1)
    assert open_edges(single) == 0 and volume(single) > 0
    c = roof.corners[0]
    tip_region = [p for p in m.verts if p[0] < c.p[0] - 0.1 and p[1] < c.p[1] - 0.1]
    assert tip_region and max(p[2] for p in tip_region) > c.p[2] + 0.6  # đầu đao vút cao hơn góc mái
    # góc không cong thì không có đầu đao
    r2 = curved_roof(OUTER, 4.0, 35.0, 0.15, lifted=(False,) * 4)
    m2 = ornaments(r2)
    assert not [p for p in m2.verts if p[0] < -0.3 and p[1] < -0.3]  # chỉ còn đầu bờ dải, không có sừng


# ───────────────────────── chánh điện chữ Đinh: bản thiết kế thử ─────────────────────────


def hall(**roof_kw) -> dict:
    """Tiền đường 5 gian có hiên (cột 6 × 4) nối thượng điện 3 gian phía sau, mái cong; thượng điện chồng diêm."""
    return {
        "khuon": "ban-thiet-ke/1", "ten": "chua-thu", "tieu_de": "Chùa thử", "loai_cong_trinh": "chua",
        "khu_dat": {"rong_m": 30, "dai_m": 36, "cot_san_m": -0.6},
        "phong_cach": {"goi": "truyen_thong_bac_bo"},
        "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 4.0}],
        "khoi": [
            {"id": "TD", "hcn": {"x": 6, "y": 6, "rong": 18, "sau": 10}, "tu_tang": "T1", "den_tang": "T1",
             "nhip_x_m": [3.3, 3.6, 4.2, 3.6, 3.3], "nhip_y_m": [2.0, 5.0, 3.0]},
            {"id": "TH", "hcn": {"x": 9.3, "y": 16, "rong": 11.4, "sau": 10}, "tu_tang": "T1", "den_tang": "T1",
             "nhip_x_m": [3.6, 4.2, 3.6], "nhip_y_m": [3.4, 3.3, 3.3]},
        ],
        "phong": [
            {"id": "HIEN", "ten": "Hiên trước", "tang": "T1", "loai": "hanh_lang",
             "hcn": {"x": 6, "y": 6, "rong": 18, "sau": 2}, "ho": "khong"},
            {"id": "TIEN", "ten": "Tiền đường", "tang": "T1", "loai": "tho",
             "hcn": {"x": 6, "y": 8, "rong": 18, "sau": 8}, "mo_thong": ["THUONG"]},
            {"id": "THUONG", "ten": "Thượng điện", "tang": "T1", "loai": "tho",
             "hcn": {"x": 9.3, "y": 16, "rong": 11.4, "sau": 10}, "mo_thong": ["TIEN"]},
        ],
        "cua": [
            {"id": f"BB{i}", "loai": "cua_di", "mau": "buc_ban", "phong": "TIEN", "canh": "truoc", "cach_m": c,
             "rong_m": w, "cao_m": 2.6}
            # mỗi cửa lọt giữa hai chân tảng rộng 0,544 m (luật cua_trung_cot); gian đầu hồi cột góc lùi vào trong tường
            for i, (c, w) in enumerate([(1.73, 2.55), (5.1, 3.05), (9.0, 3.65), (12.9, 3.05), (16.27, 2.55)], start=1)
        ],
        "bac": [{"id": "BAC", "hcn": {"x": 12, "y": 4.8, "rong": 6, "sau": 1.2}, "huong_xuong": "truoc"}],
        "mai": [
            {"id": "M-TD", "kieu": "cong", "hcn": {"x": 6, "y": 6, "rong": 18, "sau": 10}, "tren_tang": "T1",
             "doc_deg": 35, "vuon_m": 1.4},
            {"id": "M-TH", "kieu": "cong", "hcn": {"x": 9.3, "y": 16, "rong": 11.4, "sau": 10}, "tren_tang": "T1",
             "doc_deg": 35, "vuon_m": 1.2, "chong_diem": True, "lui_m": 2.0, "co_diem_m": 1.0, **roof_kw},
        ],
    }


def build(raw: dict) -> Assembly:
    return Assembly(BanThietKe.model_validate(raw)).run()


@pytest.fixture(scope="module")
def asm() -> Assembly:
    return build(hall())


def errors(raw: dict) -> dict[str, list]:
    out: dict[str, list] = {}
    for f in consistency(BanThietKe.model_validate(raw)):
        if f.muc == "loi":
            out.setdefault(f.ma, []).append(f)
    return out


def element(a: Assembly, eid: str):
    return next(e for e in a.model.elements if e.id == eid)


def test_hall_is_consistent_and_passes_the_rules(asm, tmp_path):
    from bim_agent.rules import check

    path = write(asm.model, tmp_path / "chua.ifc")
    found = [*consistency(asm.bt), *check(asm.bt, asm, path)]
    assert not [f for f in found if f.muc in ("loi", "canh_bao")], [str(f) for f in found if f.muc != "goi_y"]


def test_wood_frame_stands_on_stone_plinths(asm):
    cols = [e for e in asm.model.by_class("IfcColumn") if e.group == "ket_cau"]
    assert len(cols) == 36
    assert all(e.props["chan_tang"] == 1 and e.name == "Cột gỗ tròn Ø320 kê chân tảng" for e in cols)
    assert {it.style for e in cols for it in e.items} == {"go_lim", "da_xanh"}
    assert all(e.origin[2] == pytest.approx(0.0) for e in cols)  # kê trên mặt nền, không chôn xuống móng
    beams = [e for e in asm.model.by_class("IfcBeam") if e.props["loai"] != "giang"]
    assert beams and all(e.name.startswith("Xà gỗ 220×") and e.props["go"] == 1 and e.material == "go_lim"
                         for e in beams)
    ties = [e for e in asm.model.by_class("IfcBeam") if e.props["loai"] == "giang"]
    assert ties and all(e.material == "be_tong" and "go" not in e.props for e in ties)
    assert len(asm.model.by_class("IfcFooting")) == 36


def test_bays_follow_the_given_spans(asm):
    xs = sorted({round(c.src[0], 3) for c in asm.frame.columns if c.src[1] < 15})
    assert xs == [6.0, 9.3, 12.9, 17.1, 20.7, 24.0]
    ys = sorted({round(c.src[1], 3) for c in asm.frame.columns if abs(c.src[0] - 12.9) < 1e-6})
    assert ys == [6.0, 8.0, 13.0, 16.0, 19.4, 22.7, 26.0]


def test_panel_doors_fill_the_front_bays(asm):
    doors = asm.model.by_class("IfcDoor")
    assert len(doors) == 5 and all(d.name == "Cửa bức bàn" and d.props["mau"] == "buc_ban" for d in doors)


def test_corners_under_the_front_hall_roof_stay_straight(asm):
    front, back = element(asm, "M-TD"), element(asm, "M-TH")
    assert front.name == "Mái cong đầu đao" and front.props["so_dau_dao"] == 4
    # tầng mái dưới của thượng điện: hai góc trước nằm dưới mái tiền đường nên không vểnh → 2 + 4 tầng trên
    assert back.name == "Mái cong chồng diêm" and back.props["so_dau_dao"] == 6
    assert back.props["dien_tich_co_diem_m2"] == pytest.approx(2 * (7.4 + 6.0) * 1.0)
    assert front.props["dai_bo_m"] > 8.0 + 4 * 6.0  # nóc 8 m + bốn bờ dải dài hơn hình chiếu 6 m


def test_upper_tier_sits_above_the_lower_by_the_exposed_neck(asm):
    roof = element(asm, "M-TH")
    low, up = [it.mesh for it in roof.items if it.style == "ngoi_mui_hai"]
    z_top = max(p[2] for p in low.verts)
    # mép giữa phía trước của tầng trên: lùi 2 m vào trong mép tường rồi vươn ra 1,2 m
    assert z_at(up, 15.0, 16.0 + 2.0 - 1.2, 0.16) == pytest.approx(z_top + 1.0, abs=1e-6)
    band = next(it.mesh for it in roof.items if it.style == "go_lim" and it.mesh.verts
                and min(p[2] for p in it.mesh.verts) > 3.0 and max(p[0] for p in it.mesh.verts) < 19.0)
    assert min(p[2] for p in band.verts) < z_top  # cổ diêm cắm xuống dưới đỉnh mái dưới, không hở khe
    # đỉnh mái dưới đúng độ cao: mặt lợp đi qua đỉnh tường (4,0 m + dày mái) ở 1,2 m từ mép
    assert roof.props["co_diem_m"] == 1.0 and roof.props["lui_m"] == 2.0


def test_check_catches_bad_spans_and_bad_two_tier_roofs():
    raw = hall()
    raw["khoi"][0]["nhip_x_m"] = [3.3, 3.6, 4.2, 3.6, 3.0]
    assert "nhip_khoi" in errors(raw)
    raw = hall()
    raw["khoi"][1]["luoi_cot_m"] = 4.2
    assert "nhip_khoi" in errors(raw)
    assert "chong_diem" in errors(hall(lui_m=4.5))
    raw = hall()
    raw["mai"][1]["kieu"] = "chop"
    assert "chong_diem" in errors(raw)
    raw = hall()
    raw["mai"][0]["vuon"] = True
    assert "mai_chop_khong_vuon" in errors(raw)


def test_traditional_style_uses_timber_stone_and_courtyard_bricks(asm, tmp_path):
    import ifcopenshell

    assert asm.wood and asm.model.paving == "gach_bat"
    f = ifcopenshell.open(str(write(asm.model, tmp_path / "chua.ifc")))
    site = f.by_type("IfcSite")[0]
    props = {p.Name: p.NominalValue.wrappedValue for d in site.IsDefinedBy
             for p in getattr(d.RelatingPropertyDefinition, "HasProperties", [])}
    assert props["san_truoc"] == "gach_bat"
    assert len(f.by_type("IfcRoof")) == 2 and len(f.by_type("IfcColumn")) == 36


def test_bill_counts_timber_apart_from_concrete(asm, tmp_path):
    from bim_agent.cost import load_prices
    from bim_agent.quantities import take_off

    items, _ = take_off(asm, write(asm.model, tmp_path / "chua.ifc"))
    q = {i.ma: i.khoi_luong for i in items}
    assert "BT_COT" not in q and "COP_PHA_COT" not in q and "BT_DAM" not in q and "COP_PHA_DAM" not in q
    assert q["CHAN_TANG"] == 36
    assert q["GO_COT"] == pytest.approx(36 * math.pi / 4 * 0.32 ** 2 * (4.0 - 0.12), rel=1e-3)
    assert q["GO_XA"] > 1.0
    assert q["DAU_DAO"] == 10 and q["CO_DIEM"] == pytest.approx(26.8)
    assert q["BO_MAI"] == pytest.approx(element(asm, "M-TD").props["dai_bo_m"]
                                       + element(asm, "M-TH").props["dai_bo_m"], abs=1e-3)
    assert q["LOP_NGOI_MUI_HAI"] > 18 * 10 and "LOP_NGOI" not in q
    assert q["BT_MONG"] > 0 and q["BT_GIANG"] > 0  # móng, giằng dưới nền vẫn là bê tông
    # thép chỉ ước cho bê tông: móng, giằng (và sàn nền nếu có)
    prices = load_prices()["don_gia"]
    assert all(ma in prices for ma in q)


def test_sample_pagoda_builds_clean(tmp_path):
    from pathlib import Path

    from bim_agent.design.check import load
    from bim_agent.rules import check

    bt = load(Path(__file__).resolve().parents[1] / "designs" / "chua-mau.json")
    assert bt.loai_cong_trinh == "chua" and bt.phong_cach.goi == "truyen_thong_bac_bo"
    a = Assembly(bt).run()
    path = write(a.model, tmp_path / "chua.ifc")
    found = [*consistency(bt), *check(bt, a, path)]
    assert not [f for f in found if f.muc in ("loi", "canh_bao")], [str(f) for f in found if f.muc != "goi_y"]
    roofs = {e.id: e for e in a.model.by_class("IfcRoof")}
    assert roofs["MAI-TIEN"].props["so_dau_dao"] == 4 and roofs["MAI-GAC"].props["so_dau_dao"] == 8
    assert sum(e.name == "Cửa bức bàn" for e in a.model.by_class("IfcDoor")) == 10  # 7 trước, 1 sau, 2 gác
