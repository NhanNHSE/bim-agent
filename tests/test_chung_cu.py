"""Chung cư (đợt 5 bước 2, quyết định 37–43): tầng hầm, dốc xe, mái bằng có tường chắn mái, tum thang, thang máy,
mặt kính cửa hàng, lan can kính, gói phong cách hiện đại, vật liệu tường theo tầng, khung nhà cao tầng.

Mẫu thử: khối 24 × 12 m (x 5–29, y 8–20), hầm nhỏ hơn (x 5–23), tầng 1 cửa hàng và sảnh, tầng 2–3 hai căn hộ (tầng 3
giống tầng 2), tum thang 6 × 6 m (x 17–23, y 14–20) trên mái bằng. Lõi: thang bộ x 17–20, y 14–20; thang máy x 20–23,
y 17–20 ở mọi tầng. Dốc xe x 8–12, y 20–40 xuống phía trước, chạm tường sau của hầm.
"""

from __future__ import annotations

import copy
import math

import ifcopenshell
import pytest

from bim_agent.build.assemble import Assembly
from bim_agent.build.ifc_writer import write
from bim_agent.build.model import Extrusion
from bim_agent.design.check import consistency
from bim_agent.design.schema import BanThietKe
from bim_agent.geometry.plan import point_in_loop
from bim_agent.library import components as lib
from bim_agent.library.styles import load_materials, load_style
from bim_agent.quantities import take_off
from bim_agent.rules import check
from bim_agent.structure.frame import column_section, footing_size


def _hcn(x, y, rong, sau):
    return {"x": x, "y": y, "rong": rong, "sau": sau}


def _room(i, ten, tang, loai, hcn, **kw):
    return {"id": i, "ten": ten, "tang": tang, "loai": loai, "hcn": hcn, **kw}


def _door(i, phong, canh, rong=1.0, cao=2.2, mau="go", **kw):
    return {"id": i, "loai": "cua_di", "mau": mau, "phong": phong, "canh": canh, "rong_m": rong, "cao_m": cao, **kw}


def _core(s: str, sanh: str) -> list[dict]:
    """Thang bộ và thang máy chồng thẳng nhau ở mọi tầng."""
    return [_room(f"S-{s}", "Cầu thang", s, "thang", _hcn(17, 14, 3, 6)),
            _room(f"TM-{s}", "Thang máy", s, "thang_may", _hcn(20, 17, 3, 3)),
            _room(f"HL-{s}", "Hành lang thang máy", s, "hanh_lang", _hcn(20, 14, 3, 3), mo_thong=[sanh])]


def tower() -> dict:
    return {
        "ten": "chung-cu-thu", "tieu_de": "Chung cư thử", "loai_cong_trinh": "chung_cu",
        "khu_dat": {"rong_m": 40, "dai_m": 45},
        "phong_cach": {"goi": "hien_dai"},
        "tang": [
            {"id": "H1", "ten": "Tầng hầm", "cao_m": 3.3, "ham": True},
            {"id": "T1", "ten": "Tầng 1", "cao_m": 4.2, "vat_lieu_tuong": "da_granite"},
            {"id": "T2", "ten": "Tầng 2", "cao_m": 3.3},
            {"id": "T3", "ten": "Tầng 3", "cao_m": 3.3, "giong_tang": "T2"},
            {"id": "TUM", "ten": "Tum thang", "cao_m": 3.0},
        ],
        "khoi": [
            {"id": "KH", "hcn": _hcn(5, 8, 18, 12), "tu_tang": "H1", "den_tang": "H1"},
            {"id": "K", "hcn": _hcn(5, 8, 24, 12), "tu_tang": "T1", "den_tang": "T3"},
            {"id": "KT", "hcn": _hcn(17, 14, 6, 6), "tu_tang": "TUM", "den_tang": "TUM"},
        ],
        "phong": [
            _room("HAM", "Hầm để xe", "H1", "de_xe", _hcn(5, 8, 12, 12)),
            _room("SH", "Sảnh hầm", "H1", "sanh", _hcn(17, 8, 6, 6)),
            *_core("H1", "SH"),
            _room("SHOP", "Cửa hàng", "T1", "thuong_mai", _hcn(5, 8, 12, 12)),
            _room("SANH", "Sảnh", "T1", "sanh", _hcn(17, 8, 12, 6)),
            _room("KHO", "Kho", "T1", "kho", _hcn(23, 14, 6, 6)),
            *_core("T1", "SANH"),
            _room("CH1", "Căn hộ 1", "T2", "can_ho", _hcn(5, 8, 12, 12)),
            _room("HL2", "Hành lang", "T2", "hanh_lang", _hcn(17, 8, 12, 6)),
            _room("CH2", "Căn hộ 2", "T2", "can_ho", _hcn(23, 14, 6, 6)),
            *_core("T2", "HL2"),
            _room("S-TUM", "Cầu thang", "TUM", "thang", _hcn(17, 14, 3, 6)),
            _room("TM-TUM", "Thang máy", "TUM", "thang_may", _hcn(20, 17, 3, 3)),
            _room("SNT", "Sảnh tum", "TUM", "sanh", _hcn(20, 14, 3, 3)),
        ],
        "cua": [
            _door("DHAM", "HAM", "phai", cach_m=3),
            _door("DSH", "S-H1", "truoc", 1.2, cach_m=1.5),
            _door("DTMH", "TM-H1", "truoc", 1.0, 2.1, "thang_may"),
            # mặt kính lọt giữa hai cột C-02, C-03 (nhịp 4 m); cửa sảnh tránh cột C-06 (luật cua_trung_cot)
            {"id": "WSHOP", "loai": "cua_so", "mau": "mat_kinh", "phong": "SHOP", "canh": "truoc", "cach_m": 6,
             "rong_m": 3.5, "cao_m": 3.4},
            _door("DSHOP", "SHOP", "truoc", 1.8, 2.6, "kinh", cach_m=9.5),
            _door("DSANH", "SANH", "truoc", 2.0, 2.6, "kinh", cach_m=4.8),
            _door("DS1", "S-T1", "truoc", 1.2, cach_m=1.5),
            _door("DTM1", "TM-T1", "truoc", 1.0, 2.1, "thang_may"),
            _door("DKHO", "KHO", "truoc", cach_m=3),
            _door("DCH1", "CH1", "phai", 0.9, cach_m=3),
            _door("DS2", "S-T2", "truoc", 1.2, cach_m=1.5),
            _door("DTM2", "TM-T2", "truoc", 1.0, 2.1, "thang_may"),
            _door("DCH2", "CH2", "truoc", 0.9, cach_m=3),
            {"id": "W1", "loai": "cua_so", "mau": "chu_nhat", "phong": "CH1", "canh": "truoc", "cach_m": 3,
             "rong_m": 1.4, "cao_m": 1.6},
            _door("DBC", "CH1", "truoc", 1.6, 2.4, "kinh", cach_m=9),
            {"id": "W2", "loai": "cua_so", "mau": "chu_nhat", "phong": "CH2", "canh": "phai", "cach_m": 3,
             "rong_m": 1.4, "cao_m": 1.4},
            _door("DST", "S-TUM", "phai", 1.0, cach_m=1.5),
            _door("DTMT", "TM-TUM", "truoc", 1.0, 2.1, "thang_may"),
        ],
        "ban_cong": [{"id": "BC1", "ten": "Ban công căn hộ 1", "tang": "T2", "hcn": _hcn(11, 6.6, 5, 1.4),
                      "lan_can": "kinh"}],
        "mai": [{"id": "MAI", "kieu": "bang", "hcn": _hcn(5, 8, 24, 12), "tren_tang": "T3"},
                {"id": "MAIT", "kieu": "bang", "hcn": _hcn(17, 14, 6, 6), "tren_tang": "TUM", "tuong_chan_m": 0.6}],
        "bac": [{"id": "BAC", "hcn": _hcn(21, 6.5, 4, 1.5), "huong_xuong": "truoc"}],
        "doc_xe": [{"id": "DX", "hcn": _hcn(8, 20, 4, 20), "huong_xuong": "truoc", "tang": "H1"}],
    }


def build(raw: dict) -> Assembly:
    return Assembly(BanThietKe.model_validate(raw)).run()


@pytest.fixture(scope="module")
def asm() -> Assembly:
    return build(tower())


def els(a: Assembly, cls: str, **match):
    return [e for e in a.model.by_class(cls) if all(getattr(e, k) == v for k, v in match.items())]


def zrange(e):
    zs = [p[2] for p in _world_points(e)]
    return min(zs), max(zs)


def _world_points(e):
    for it in e.items:
        if isinstance(it, Extrusion):
            f = it.frame
            for x, y in it.profile:
                for w in (0.0, it.depth):
                    yield e.to_world(f.at(x, y, w))
        else:
            for p in it.mesh.verts:
                yield e.to_world(p)


def xy_bbox(e):
    pts = list(_world_points(e))
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


# ───────────────────────── tầng hầm ─────────────────────────


def test_basement_sits_below_zero_and_ground_floor_is_zero(asm):
    bt = asm.bt
    assert [bt.elevation(s) for s in ("H1", "T1", "T2", "T3", "TUM")] == pytest.approx([-3.3, 0, 4.2, 7.5, 10.8])
    assert bt.top("TUM") == pytest.approx(13.8)
    assert bt.tang_1 == "T1"
    assert {s.id: s.elevation for s in asm.model.storeys}["H1"] == pytest.approx(-3.3)


def test_basement_walls_are_concrete_and_ground_walls_use_the_storey_material(asm):
    st = asm.st
    assert st.mat("tuong_ham") == "be_tong"
    ham = [w for w in asm.walls["H1"] if w.kind == "ngoai"]
    assert ham and {w.element.material for w in ham} == {"be_tong"}
    assert {w.element.material for w in asm.walls["T1"] if w.kind == "ngoai"} == {"da_granite"}
    assert {w.element.material for w in asm.walls["T2"] if w.kind == "ngoai"} == {st.mat("tuong_ngoai")}


def test_basement_has_a_base_slab_and_the_ground_plinth_only_covers_ground_floor_outside_the_basement(asm):
    base = [e for e in els(asm, "IfcSlab") if e.predefined == "BASESLAB"]
    ham = [e for e in base if e.storey == "H1"]
    assert len(ham) == 1
    z0, z1 = zrange(ham[0])
    assert z1 == pytest.approx(-3.3) and z0 < -3.3
    ground = [e for e in base if e.storey == "T1"]
    assert len(ground) == 1
    x0, y0, x1, y1 = xy_bbox(ground[0])
    assert x0 == pytest.approx(23, abs=0.06) and x1 == pytest.approx(29, abs=0.06)
    assert zrange(ground[0]) == pytest.approx((-0.45, 0.0))
    # sàn ở cốt ±0.00 chỉ phủ phần trên hầm; phần ngoài hầm đã có nền
    floor0 = [e for e in els(asm, "IfcSlab") if e.predefined == "FLOOR" and zrange(e)[1] == pytest.approx(0.0)]
    assert floor0 and max(xy_bbox(e)[2] for e in floor0) == pytest.approx(23)


def test_basement_footings_sit_under_the_base_slab(asm):
    f = asm.frame
    ham_cols = {c.id for c in f.columns if c.storeys[0] == "H1"}
    other = {c.id for c in f.columns if c.storeys[0] == "T1" and c.grounded}
    assert ham_cols and other
    for m in f.footings:
        top = m.z_bottom + m.thickness
        if m.column in ham_cols:
            assert top <= -3.3 - 0.3 + 1e-6
        if m.column in other:
            assert top == pytest.approx(asm.bt.khu_dat.cot_san_m - f.rules.footing_depth + f.rules.footing_t)


def test_ground_floor_things_belong_to_the_first_storey_above_the_basement(asm):
    steps = els(asm, "IfcStair", id="BAC")
    assert steps and steps[0].storey == "T1"
    found = [*consistency(asm.bt), *check(asm.bt)]
    assert not [f for f in found if f.ma == "loi_di"], [str(f) for f in found if f.ma == "loi_di"]


def test_basement_storeys_must_come_first():
    raw = tower()
    raw["tang"] = [raw["tang"][1], raw["tang"][0], *raw["tang"][2:]]
    assert any(f.ma == "tang_ham_thu_tu" for f in consistency(BanThietKe.model_validate(raw)))
    raw = tower()
    for t in raw["tang"]:
        t["ham"] = True
    assert any(f.ma == "tang_ham_thu_tu" for f in consistency(BanThietKe.model_validate(raw)))


def test_storey_wall_material_must_exist():
    raw = tower()
    raw["tang"][1]["vat_lieu_tuong"] = "khong_co"
    assert any(f.ma == "vat_lieu" for f in consistency(BanThietKe.model_validate(raw)))


# ───────────────────────── dốc xe ─────────────────────────


def test_ramp_runs_from_the_yard_down_to_the_basement_floor(asm):
    ramps = els(asm, "IfcRamp")
    assert len(ramps) == 1
    r = ramps[0]
    assert r.id == "DX" and r.storey == "H1" and r.predefined == "STRAIGHT_RUN_RAMP"
    assert r.props["doc_phan_tram"] == pytest.approx(2.85 / 20 * 100, abs=0.05)
    roles = {it.style for it in r.items}
    assert asm.st.mat("doc_xe") in roles and asm.st.mat("tuong_ngoai") in roles
    z0, z1 = zrange(r)
    assert z0 < -3.3 and z1 == pytest.approx(asm.bt.khu_dat.cot_san_m + 0.9)
    x0, y0, x1, y1 = xy_bbox(r)
    assert (x0, y0, x1, y1) == pytest.approx((8, 20, 12, 40), abs=1e-6)


def test_ramp_cuts_a_car_opening_in_the_basement_wall(asm):
    wall = next(w for w in asm.walls["H1"] if w.kind == "ngoai" and any(o.id == "DX-LO" for o in w.element.openings))
    assert wall.a[1] == pytest.approx(20) and wall.b[1] == pytest.approx(20)
    op = next(o for o in wall.element.openings if o.id == "DX-LO")
    assert op.origin[2] == pytest.approx(-3.3)


def test_ramp_checks():
    raw = tower()
    raw["doc_xe"][0]["hcn"] = _hcn(8, 20, 4, 10)  # 2,85 m trên 10 m: 28,5 %
    assert any(f.ma == "doc_xe_qua_doc" and f.muc == "canh_bao" for f in consistency(BanThietKe.model_validate(raw)))
    raw = tower()
    raw["doc_xe"][0]["hcn"] = _hcn(8, 22, 4, 20)  # không chạm hầm
    assert any(f.ma == "doc_xe_khong_cham_ham" for f in consistency(BanThietKe.model_validate(raw)))
    raw = tower()
    raw["doc_xe"][0]["hcn"] = _hcn(8, 15, 4, 20)  # chồng lên nhà
    assert any(f.ma == "doc_xe_trong_nha" for f in consistency(BanThietKe.model_validate(raw)))
    raw = tower()
    raw["doc_xe"][0]["tang"] = "T1"
    assert any(f.ma == "doc_xe_khong_cham_ham" for f in consistency(BanThietKe.model_validate(raw)))


# ───────────────────────── mái bằng, tường chắn mái, tum ─────────────────────────


def parapets(a: Assembly, mai: str):
    return [e for e in els(a, "IfcWall") if e.predefined == "PARAPET" and e.id == f"{mai}-TC"]


def test_flat_roof_has_a_waterproof_layer_except_under_the_stair_tower(asm):
    roof = els(asm, "IfcRoof", id="MAI")
    assert len(roof) == 1 and roof[0].predefined == "FLAT_ROOF" and roof[0].storey == "T3"
    assert {it.style for it in roof[0].items} == {asm.st.mat("mai_bang")}
    z0, z1 = zrange(roof[0])
    assert z0 == pytest.approx(10.8)
    area = 0.0
    for it in roof[0].items:
        area += _poly_area(it.profile) - sum(_poly_area(h) for h in it.holes)
    assert area == pytest.approx(24 * 12 - 6 * 6, abs=0.01)


def _poly_area(pts):
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1], strict=True))) / 2


def test_parapet_runs_round_the_roof_edge_but_not_along_the_stair_tower(asm):
    tc = parapets(asm, "MAI")
    assert len(tc) == 1
    p = tc[0]
    assert p.storey == "T3" and p.props["cao_m"] == pytest.approx(1.1)
    assert p.props["dai_m"] == pytest.approx(72 - 6, abs=0.01)
    z0, z1 = zrange(p)
    assert z0 == pytest.approx(10.8) and z1 == pytest.approx(11.9)
    x0, y0, x1, y1 = xy_bbox(p)
    assert x0 >= 5 - 0.031 and x1 <= 29 + 0.031 and y0 >= 8 - 0.031 and y1 <= 20 + 0.031  # mặt ngoài thẳng mặt tường
    tum = parapets(asm, "MAIT")
    assert len(tum) == 1 and tum[0].props["cao_m"] == pytest.approx(0.6)
    assert tum[0].props["dai_m"] == pytest.approx(24, abs=0.01)
    assert zrange(tum[0])[1] == pytest.approx(13.8 + 0.6)


def test_parapet_height_zero_means_no_parapet():
    raw = tower()
    raw["mai"][1]["tuong_chan_m"] = 0
    a = build(raw)
    assert not parapets(a, "MAIT") and parapets(a, "MAI")


def test_two_flat_roofs_side_by_side_share_no_parapet():
    raw = tower()
    raw["mai"][0] = {"id": "MAI", "kieu": "bang", "hcn": _hcn(5, 8, 12, 12), "tren_tang": "T3"}
    raw["mai"].append({"id": "MAI2", "kieu": "bang", "hcn": _hcn(17, 8, 12, 12), "tren_tang": "T3"})
    a = build(raw)
    total = sum(p.props["dai_m"] for m in ("MAI", "MAI2") for p in parapets(a, m))
    assert total == pytest.approx(72 - 6, abs=0.01)


def test_flat_roof_storey_keeps_a_floor_band_not_an_eaves_cornice(asm):
    band = next(e for e in els(asm, "IfcCovering") if e.id == "PHAO-T3")
    assert band.name == "Phào tầng"
    assert not [e for e in els(asm, "IfcCovering") if e.id == "PHAO-H1"]  # hầm không có phào


def test_stairs_climb_from_the_basement_to_the_stair_tower(asm):
    stairs = [e for e in els(asm, "IfcStair") if e.id.startswith("CT-")]
    assert sorted(e.storey for e in stairs) == sorted(["H1", "T1", "T2", "T3"])


# ───────────────────────── thang máy ─────────────────────────


def test_lift_shaft_is_one_transport_element_with_holes_through_every_floor(asm):
    lifts = els(asm, "IfcTransportElement")
    assert len(lifts) == 1
    lift = lifts[0]
    assert lift.predefined == "ELEVATOR" and lift.storey == "H1" and lift.props["so_tang"] == 5
    x0, y0, x1, y1 = xy_bbox(lift)
    assert 20 < x0 < x1 < 23 and 17 < y0 < y1 < 20
    assert zrange(lift)[0] == pytest.approx(-3.3)
    for level in (0.0, 4.2, 7.5, 10.8):
        slabs = [e for e in els(asm, "IfcSlab") if e.predefined in ("FLOOR", "ROOF")
                 and zrange(e)[1] == pytest.approx(level)]
        holes = [h for e in slabs for it in e.items for h in it.holes]
        assert any(point_in_loop((21.5, 18.5), h) for h in holes), level


def test_lift_door_is_a_steel_sliding_door(asm):
    d = next(e for e in els(asm, "IfcDoor") if e.id == "DTM1")
    assert d.props["mau"] == "thang_may"
    assert asm.st.mat("thang_may") in {it.style for it in d.items}
    assert not [e for e in els(asm, "IfcCovering") if e.id == "CHI-DTM1"]


def test_lifts_link_storeys_for_the_access_rule():
    raw = tower()
    raw["cua"] = [c for c in raw["cua"] if c.get("id") not in ("DS2", "DST")]  # tầng 2 trở lên chỉ đi bằng thang máy
    raw["phong"] = [p for p in raw["phong"] if p["id"] not in ("S-T2", "S-TUM")]
    raw["phong"] += [_room("S-T2", "Kho", "T2", "kho", _hcn(17, 14, 3, 6)),
                     _room("S-TUM", "Kho", "TUM", "kho", _hcn(17, 14, 3, 6))]
    raw["cua"] += [_door("DS2", "S-T2", "truoc", 1.2, cach_m=1.5), _door("DST", "S-TUM", "phai", 1.0, cach_m=1.5)]
    bt = BanThietKe.model_validate(raw)
    assert not [f for f in check(bt) if f.ma == "loi_di"]


# ───────────────────────── mặt kính, lan can kính, phong cách hiện đại ─────────────────────────


def test_storefront_window_starts_at_the_floor_and_is_split_into_panes(asm):
    w = next(e for e in els(asm, "IfcWindow") if e.id == "WSHOP")
    assert w.props["be_cua_m"] == 0.0 and w.props["mau"] == "mat_kinh"
    parts = lib.storefront(6.0, 3.4)
    glass = [m for m, r in parts if r == "kinh"]
    assert len(glass) == 8  # 4 ô đứng (≤ 1,5 m) × 2 hàng (có đố ngang vì cao trên 3 m)
    assert len([m for m, r in lib.storefront(3.0, 2.8) if r == "kinh"]) == 2


def test_glass_railing(asm):
    r = next(e for e in els(asm, "IfcRailing") if e.id == "BC1-LC")
    # chung cư: lan can cao 1,4 m (QCVN 04:2021/BXD mục 2.2.12)
    assert r.props["kieu"] == "kinh" and r.name == "Lan can kính" and r.props["cao_m"] == pytest.approx(1.4)
    assert {it.style for it in r.items} == {asm.st.mat("kinh"), asm.st.mat("lan_can_thep")}
    parts = lib.glass_railing([(0.0, 0.0), (4.0, 0.0)], 1.1)
    panes = [m for m, role in parts if role == "kinh"]
    assert len(panes) >= 3  # trụ cách nhau tối đa 1,5 m
    assert max(max(v[2] for v in m.verts) for m, _ in parts) == pytest.approx(1.1)


def test_modern_style_has_grey_aluminium_frames_and_no_window_surrounds(asm):
    st = load_style("hien_dai")
    assert st.mat("khung_cua") == "nhom_xam" and st.railing_h >= 1.1
    assert "chi_cua" not in st.profiles
    assert not [e for e in els(asm, "IfcCovering") if e.id.startswith("CHI-")]
    w = next(e for e in els(asm, "IfcWindow") if e.id.startswith("W1"))
    assert "nhom_xam" in {it.style for it in w.items}
    mats = load_materials()
    for k in ("nhom_xam", "chong_tham_xam", "inox"):
        assert k in mats, k


def test_classic_style_has_the_new_roles_too():
    st = load_style("tan_co_dien")
    for role in ("mai_bang", "tuong_ham", "doc_xe", "thang_may"):
        assert st.mat(role) in load_materials(), role


# ───────────────────────── khung nhà cao tầng ─────────────────────────


def test_tall_buildings_get_bigger_columns_and_footings_but_houses_keep_the_old_sizes():
    t = 0.22
    assert [column_section(n, t) for n in (1, 2, 3, 4)] == [(t, t), (t, t), (t, 0.30), (t, 0.35)]
    assert column_section(5, t) == (t, 0.40)
    assert column_section(11, t)[1] >= 0.6
    assert [footing_size(n) for n in (1, 2, 3, 4, 5)] == [1.0, 1.2, 1.4, 1.6, 1.8]
    assert footing_size(11) > footing_size(5)


# ───────────────────────── IFC, khối lượng ─────────────────────────


def test_tower_writes_valid_ifc_and_bill(tmp_path, asm):
    path = write(asm.model, tmp_path / "chung-cu.ifc")
    f = ifcopenshell.open(str(path))
    assert len(f.by_type("IfcBuildingStorey")) == 5
    assert len(f.by_type("IfcTransportElement")) == 1 and len(f.by_type("IfcRamp")) == 1
    assert {w.PredefinedType for w in f.by_type("IfcWall")} >= {"SOLIDWALL", "PARTITIONING", "PARAPET"}
    found = check(asm.bt, asm, path)
    assert not [x for x in found if x.muc == "loi"], [str(x) for x in found if x.muc == "loi"]
    items, _ = take_off(asm, path)
    q = {i.ma: i.khoi_luong for i in items}
    for code in ("MAI_BANG", "TUONG_CHAN_MAI", "TUONG_HAM", "DOC_XE", "THANG_MAY", "LAN_CAN_KINH"):
        assert q.get(code, 0) > 0, code
    assert q["THANG_MAY"] == 1
    assert q["DOC_XE"] == pytest.approx(4 * math.hypot(20, 2.85), rel=0.05)
    assert q["LAN_CAN_KINH"] == pytest.approx(sum(e.props["dai_m"] for e in els(asm, "IfcRailing")
                                                  if e.props["kieu"] == "kinh"), abs=1e-3)


def test_tower_has_no_errors():
    bt = BanThietKe.model_validate(tower())
    found = [*consistency(bt), *check(bt)]
    assert not [f for f in found if f.muc == "loi"], [str(f) for f in found if f.muc == "loi"]


def test_houses_without_basement_are_unchanged():
    """Bản không có hầm: tầng 1 vẫn là tầng đầu (giữ test IFC giống từng byte của biệt thự mẫu ở test_build)."""
    raw = copy.deepcopy(tower())
    raw["tang"] = raw["tang"][1:]
    raw["khoi"] = raw["khoi"][1:]
    raw["phong"] = [p for p in raw["phong"] if p["tang"] != "H1"]
    raw["cua"] = [c for c in raw["cua"] if c["id"] not in ("DHAM", "DSH", "DTMH")]
    raw["doc_xe"] = []
    bt = BanThietKe.model_validate(raw)
    assert bt.tang_1 == "T1" and bt.elevation("T1") == 0


def test_hanging_balcony_slab_is_painted_with_tile_only_on_top(asm):
    """Mặt dưới và mép ban công treo sơn màu tường ngoài; chỉ lớp trên cùng là gạch lát."""
    slab = next(e for e in els(asm, "IfcSlab") if e.id.endswith("-SAN") and e.storey != asm.bt.tang_1)
    body, tile = slab.items
    assert body.style == asm.st.mat("tuong_ngoai") and tile.style == asm.st.mat("san_ngoai")
    assert tile.depth == pytest.approx(0.02) and tile.frame.origin[2] == pytest.approx(body.depth)


# ───────────────────────── căn chung cư mẫu ─────────────────────────


def test_apartment_sample_builds_clean():
    """designs/chung-cu-mau.json (ảnh ★ Lörrach): 7 tầng, tầng 3–7 giống tầng 2, 6 căn mỗi tầng có ban công,
    tầng 1 cửa hàng mặt kính, lõi thang máy, tum thang trên mái bằng có tường chắn mái."""
    from pathlib import Path

    from bim_agent.design.check import load

    bt = load(Path(__file__).resolve().parents[1] / "designs" / "chung-cu-mau.json")
    assert bt.loai_cong_trinh == "chung_cu" and bt.phong_cach.goi == "hien_dai"
    assert sum(not t.ham for t in bt.tang) == 8 and [t.giong_tang for t in bt.tang[2:7]] == ["T2"] * 5
    assert not [f for f in [*consistency(bt), *check(bt)] if f.muc in ("loi", "canh_bao")]
    a = Assembly(bt).run()
    assert sum(p.loai == "can_ho" for p in a.bt.phong) == 36
    flats = {p.id for p in a.bt.phong if p.loai == "can_ho"}
    with_balcony = {c.phong for c in a.bt.cua if c.phong in flats and c.mau == "kinh"}
    assert with_balcony == flats  # căn nào cũng có cửa ra ban công
    assert len(els(a, "IfcTransportElement")) == 1
    roofs = els(a, "IfcRoof")
    assert roofs and {r.predefined for r in roofs} == {"FLAT_ROOF"}
    assert any(w.predefined == "PARAPET" for w in els(a, "IfcWall"))
    assert {c.mau for c in a.bt.cua if c.phong in ("CH1", "CH2", "SANH")} >= {"mat_kinh", "kinh"}
    assert {"son_xam_dam", "nhom_xam", "kinh"} <= set(a.model.materials)
    assert not [f for f in a.model.findings if f.muc == "loi"]
