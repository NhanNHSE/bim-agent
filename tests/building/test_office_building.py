"""Văn phòng: vách kính treo, lưới cột khai báo được, lam nhôm dọc, vườn trên mái, phòng văn phòng và
phòng kỹ thuật.

Mẫu thử: khối 25,2 × 16,8 m (x 4–29,2; y 4–20,8), lưới cột 8,4 m (đường lưới x 4 / 12,4 / 20,8 / 29,2; y 4 / 12,4 /
20,8). Tầng 1 sảnh cao 5 m, tầng 2–3 văn phòng (tầng 3 giống tầng 2). Lõi ở dải sau bên phải (x 20,8–29,2; y 12,4–20,8):
thang bộ, hành lang, thang máy, WC. Vách kính mặt trước tầng 1–3 (có cửa sảnh lắp vào vách) và mặt trái tầng 2–3. Lam
nhôm mặt phải tầng 2–3. Mái bằng có vườn.
"""

from __future__ import annotations

import copy
import math

import ifcopenshell
import pytest

from backend.building import facade
from backend.building.assembly.assembler import Assembly
from backend.building.assembly.flat_roof import GARDEN_WALK, ROOF_LAYER
from backend.building.ifc_writer import write
from backend.design.consistency import consistency
from backend.design.schema import BanThietKe
from backend.paths import DESIGNS


def _hcn(x, y, rong, sau):
    return {"x": x, "y": y, "rong": rong, "sau": sau}


def _room(i, ten, tang, loai, hcn, **kw):
    return {"id": i, "ten": ten, "tang": tang, "loai": loai, "hcn": hcn, **kw}


def _door(i, phong, canh, rong=1.0, cao=2.2, mau="go", **kw):
    return {"id": i, "loai": "cua_di", "mau": mau, "phong": phong, "canh": canh, "rong_m": rong, "cao_m": cao, **kw}


def _win(i, phong, canh, cach, rong=1.4, cao=1.6):
    return {"id": i, "loai": "cua_so", "mau": "chu_nhat", "phong": phong, "canh": canh, "cach_m": cach,
            "rong_m": rong, "cao_m": cao}


def _core(s: str) -> list[dict]:
    return [_room(f"S-{s}", "Cầu thang", s, "thang", _hcn(20.8, 12.4, 3, 8.4)),
            _room(f"HL-{s}", "Hành lang", s, "hanh_lang", _hcn(23.8, 12.4, 2.4, 6)),
            _room(f"TM-{s}", "Thang máy", s, "thang_may", _hcn(23.8, 18.4, 2.4, 2.4)),
            _room(f"WC-{s}", "WC", s, "wc", _hcn(26.2, 12.4, 3, 8.4))]


def _core_doors(s: str) -> list[dict]:
    return [_door(f"D-SHL-{s}", f"S-{s}", "phai", 1.0, cach_m=3),
            _door(f"D-TM-{s}", f"TM-{s}", "truoc", 1.0, 2.1, "thang_may"),
            _door(f"D-WC-{s}", f"WC-{s}", "trai", 0.9, cach_m=3),
            _win(f"W-WC-{s}", f"WC-{s}", "phai", 4.2, 0.8, 1.0)]


def office() -> dict:
    return {
        "ten": "van-phong-thu", "tieu_de": "Văn phòng thử", "loai_cong_trinh": "van_phong",
        "khu_dat": {"rong_m": 34, "dai_m": 30},
        "phong_cach": {"goi": "hien_dai"},
        "tang": [
            {"id": "T1", "ten": "Tầng 1", "cao_m": 5.0},
            {"id": "T2", "ten": "Tầng 2", "cao_m": 3.6},
            {"id": "T3", "ten": "Tầng 3", "cao_m": 3.6, "giong_tang": "T2"},
        ],
        "khoi": [{"id": "K", "hcn": _hcn(4, 4, 25.2, 16.8), "tu_tang": "T1", "den_tang": "T3", "luoi_cot_m": 8.4}],
        "phong": [
            _room("SANH", "Sảnh", "T1", "sanh", _hcn(4, 4, 16.8, 16.8)),
            _room("KT", "Phòng kỹ thuật", "T1", "ky_thuat", _hcn(20.8, 4, 8.4, 8.4)),
            *_core("T1"),
            _room("VP", "Văn phòng", "T2", "van_phong", _hcn(4, 4, 16.8, 16.8)),
            _room("VP2", "Văn phòng nhỏ", "T2", "van_phong", _hcn(20.8, 4, 8.4, 8.4), mo_thong=["VP"]),
            *_core("T2"),
        ],
        "cua": [
            _door("D-SANH", "SANH", "truoc", 2.4, 2.8, "kinh", cach_m=4.2),
            _door("D-SANH-S", "SANH", "phai", 1.2, cach_m=12),
            _door("D-KT", "KT", "sau", 1.0, cach_m=4.2),
            _win("W-KT", "KT", "phai", 4.2),
            *_core_doors("T1"),
            _door("D-VP-S", "VP", "phai", 1.2, cach_m=12),
            _door("D-VP2", "VP2", "sau", 1.2, cach_m=4.2),
            _win("W-VP2", "VP2", "phai", 4.2, 2.4, 1.8),
            *_core_doors("T2"),
        ],
        "mai": [{"id": "MAI", "kieu": "bang", "hcn": _hcn(4, 4, 25.2, 16.8), "tren_tang": "T3", "vuon": True}],
        "bac": [{"id": "BAC", "hcn": _hcn(6.4, 2.5, 3.6, 1.5), "huong_xuong": "truoc"}],
        "vach_kinh": [{"id": "VK-TRUOC", "khoi": "K", "canh": "truoc"},
                      {"id": "VK-TRAI", "khoi": "K", "canh": "trai", "tu_tang": "T2"}],
        "lam": [{"id": "LAM-PHAI", "khoi": "K", "canh": "phai", "tu_tang": "T2"}],
    }


def build(raw: dict) -> Assembly:
    return Assembly(BanThietKe.model_validate(raw)).run()


@pytest.fixture(scope="module")
def asm() -> Assembly:
    return build(office())


def errors(raw: dict) -> dict[str, list]:
    out: dict[str, list] = {}
    for f in consistency(BanThietKe.model_validate(raw)):
        if f.muc == "loi":
            out.setdefault(f.ma, []).append(f)
    return out


def parts(a: Assembly, parent: str, cls: str | None = None) -> list:
    return [e for e in a.model.elements if e.parent == parent and (cls is None or e.ifc_class == cls)]


def world_x_range(e) -> tuple[float, float]:
    xs = [e.to_world((x, y, 0))[0] for it in e.items for x, y in it.profile]
    return min(xs), max(xs)


# ───────────────────────── vách kính treo ─────────────────────────


def test_office_sample_is_consistent():
    assert errors(office()) == {}


def test_curtain_wall_replaces_the_exterior_wall_on_its_face(asm):
    for s in ("T2", "T3"):
        ext = [w for w in asm.walls[s] if w.kind == "ngoai"]
        on_front = [w for w in ext if abs(w.a[1] - 4) < 1e-6 and abs(w.b[1] - 4) < 1e-6]
        on_left = [w for w in ext if abs(w.a[0] - 4) < 1e-6 and abs(w.b[0] - 4) < 1e-6]
        assert on_front == [] and on_left == []
        assert any(abs(w.a[0] - 29.2) < 1e-6 and abs(w.b[0] - 29.2) < 1e-6 for w in ext)  # mặt phải vẫn là tường
    t1 = [w for w in asm.walls["T1"] if w.kind == "ngoai"]
    assert any(abs(w.a[0] - 4) < 1e-6 and abs(w.b[0] - 4) < 1e-6 for w in t1)  # VK-TRAI chỉ từ tầng 2


def test_one_curtain_wall_per_storey_and_face_with_mullions_transoms_and_panels(asm):
    cws = asm.model.by_class("IfcCurtainWall")
    assert sorted((e.storey, e.props["vach_kinh"]) for e in cws) == [
        ("T1", "VK-TRUOC"), ("T2", "VK-TRAI"), ("T2", "VK-TRUOC"), ("T3", "VK-TRAI"), ("T3", "VK-TRUOC")]
    cw = next(e for e in cws if e.storey == "T2" and e.props["vach_kinh"] == "VK-TRUOC")
    assert cw.items == [] and cw.parent is None
    bays = math.ceil(25.2 / 1.5 - 1e-9)  # 17 ô đều nhau
    members = parts(asm, cw.id, "IfcMember")
    mullions = [m for m in members if m.predefined == "MULLION"]
    transoms = [m for m in members if m.predefined == "MEMBER"]
    assert len(mullions) == bays + 1 and len(transoms) >= 2
    plates = parts(asm, cw.id, "IfcPlate")
    vision = [p for p in plates if p.predefined == "CURTAIN_PANEL"]
    spandrel = [p for p in plates if p.predefined == "SHEET"]
    assert len(vision) == bays and len(spandrel) == bays
    assert {p.material for p in vision} == {asm.st.mat("kinh_vach")}
    assert {p.material for p in spandrel} == {asm.st.mat("kinh_mo")}
    assert {m.material for m in members} == {asm.st.mat("khung_vach")}
    assert cw.props["dien_tich_m2"] == pytest.approx(25.2 * 3.6, abs=0.01)


def test_curtain_wall_hangs_just_outside_the_slab_edge(asm):
    """Mặt kính nằm ngoài mép sàn (mép khối) vài cm; đố nhô ra ngoài mặt kính."""
    cw = next(e for e in asm.model.by_class("IfcCurtainWall")
              if e.storey == "T2" and e.props["vach_kinh"] == "VK-TRUOC")
    for e in parts(asm, cw.id):
        ys = [e.to_world((x, y, 0))[1] for it in e.items for x, y in it.profile] if e.items and hasattr(
            e.items[0], "profile") else []
        if ys:
            assert max(ys) <= 4 + 1e-6 and min(ys) >= 4 - 0.2  # mặt trước: phía ngoài là y < 4


def transom_levels(a: Assembly, cw_id: str) -> set[float]:
    return {round(m.items[0].frame.origin[2], 3) for m in parts(a, cw_id, "IfcMember") if m.predefined == "MEMBER"}


def test_tall_lobby_storey_gets_a_middle_transom(asm):
    from backend.building.facade import MID_TRANSOM_Z, SPANDREL, TRANSOM

    t1 = transom_levels(asm, "VK-TRUOC-T1")
    assert {0.0, MID_TRANSOM_Z, round(5.0 - SPANDREL - TRANSOM, 3)} <= t1
    assert transom_levels(asm, "VK-TRUOC-T2") == {0.0, round(3.6 - SPANDREL - TRANSOM, 3)}
    assert 2.8 in t1  # đố ngang trên đầu cửa sảnh


def test_door_on_a_curtain_wall_face_sits_in_the_wall_without_panels_behind_it(asm):
    assert not [f for f in asm.model.findings if f.muc == "loi"]
    door = next(e for e in asm.model.elements if e.id == "D-SANH")
    assert door.ifc_class == "IfcDoor" and door.fills is None and door.props["vach_kinh"] == "VK-TRUOC"
    cw = next(e for e in asm.model.by_class("IfcCurtainWall") if e.storey == "T1")
    lo, hi = 8.2 - 1.2, 8.2 + 1.2
    for p in parts(asm, cw.id, "IfcPlate"):
        x0, x1 = world_x_range(p)
        z0 = p.items[0].frame.origin[2]
        if z0 < 2.8 - 1e-6:  # tấm ở dưới đỉnh cửa
            assert x1 <= lo + 1e-6 or x0 >= hi - 1e-6, p.id


def test_columns_behind_the_glass_are_painted_as_exposed(asm):
    front = [e for e in asm.model.by_class("IfcColumn") if e.storey == "T2" and abs(e.origin[1] - 4) < 0.5]
    assert front and all(e.props.get("lo_ra") == 1 for e in front)
    back = [e for e in asm.model.by_class("IfcColumn")  # mặt sau, trừ cột góc trái (nằm trên vách kính mặt trái)
            if e.storey == "T2" and abs(e.origin[1] - 20.8) < 0.5 and e.origin[0] > 5]
    assert back and not any(e.props.get("lo_ra") for e in back)


def test_ifc_aggregates_curtain_wall_parts(asm, tmp_path):
    f = ifcopenshell.open(str(write(asm.model, tmp_path / "vp.ifc")))
    cws = f.by_type("IfcCurtainWall")
    assert len(cws) == 5
    for cw in cws:
        kids = [o for rel in cw.IsDecomposedBy for o in rel.RelatedObjects]
        assert {o.is_a() for o in kids} == {"IfcMember", "IfcPlate"}
    contained = {o.is_a() for rel in f.by_type("IfcRelContainedInSpatialStructure") for o in rel.RelatedElements}
    assert "IfcCurtainWall" in contained and "IfcPlate" not in contained and "IfcMember" not in contained


def test_window_on_a_curtain_wall_face_is_an_error():
    raw = office()
    raw["cua"].append(_win("W-VP", "VP", "truoc", 4.2))
    assert "cua_so_tren_vach_kinh" in errors(raw)
    raw = office()
    raw["cua"].append(_win("W-SANH-T", "SANH", "trai", 4.2))  # mặt trái tầng 1 chưa có vách kính: được
    assert "cua_so_tren_vach_kinh" not in errors(raw)


def test_curtain_wall_references_are_checked():
    raw = office()
    raw["vach_kinh"].append({"id": "VK-X", "khoi": "KHONG", "canh": "sau"})
    raw["lam"].append({"id": "LAM-X", "khoi": "K", "canh": "sau", "tu_tang": "T9"})
    e = errors(raw)
    assert {f.doi_tuong[0] for f in e["tham_chieu"]} >= {"VK-X", "LAM-X"}
    raw = office()
    raw["vach_kinh"].append({"id": "VK-2", "khoi": "K", "canh": "truoc", "tu_tang": "T3"})
    assert "vach_kinh_chong" in errors(raw)


def test_curtain_wall_cannot_go_into_a_basement():
    raw = copy.deepcopy(office())
    raw["tang"].insert(0, {"id": "H1", "ten": "Tầng hầm", "cao_m": 3.3, "ham": True})
    raw["khoi"][0]["tu_tang"] = "H1"
    raw["vach_kinh"][0]["tu_tang"] = "H1"
    assert "vach_kinh_ham" in errors(raw)


def test_floor_mouldings_skip_the_glass_faces(asm):
    """Phào tầng chạy theo tường xây, không cắt ngang mặt kính (băng kính mờ đã là gờ sàn)."""
    ph = {e.id: e for e in asm.model.elements if e.id.startswith("PHAO-")}
    assert ph["PHAO-T2"].props["dai_m"] == pytest.approx(25.2 + 16.8, abs=0.3)  # chỉ mặt phải và mặt sau
    # đỉnh tầng 1: mặt trái tầng 1 là tường xây nhưng tầng 2 phía trên là kính, nên cũng bỏ
    assert ph["PHAO-T1"].props["dai_m"] == pytest.approx(25.2 + 16.8, abs=0.3)
    assert ph["PHAO-CHAN"].props["dai_m"] == pytest.approx(25.2 + 2 * 16.8, abs=0.3)  # chân tường: trừ mặt trước


# ───────────────────────── lưới cột ─────────────────────────


def test_column_grid_puts_columns_at_every_grid_point_including_mid_floor(asm):
    cols = {(round(c.src[0], 3), round(c.src[1], 3)): c for c in asm.frame.columns if not c.round}
    grid = {(x, y) for x in (4.0, 12.4, 20.8, 29.2) for y in (4.0, 12.4, 20.8)}
    assert grid <= set(cols)
    for p in ((12.4, 12.4), (20.8, 12.4)):  # giữa sàn: cột vuông, đi từ móng lên mái
        c = cols[p]
        assert c.bx == c.by and c.storeys == ("T1", "T2", "T3") and (c.x, c.y) == p


def test_column_grid_beams_run_between_neighbouring_columns_and_panels_follow_the_grid(asm):
    inner = [b for b in asm.frame.beams if b.level == "T2" and b.kind == "ngang"]
    assert len(inner) == 2 * 2 + 3  # hai đường lưới dọc bên trong × 2 nhịp, một đường ngang × 3 nhịp
    assert all(8.2 < b.span <= 8.4 + 1e-6 for b in inner)  # tâm cột biên lùi vào nửa bề dày tường
    panels = [p for p in asm.frame.panels if p.level == "T2"]
    assert len(panels) == 6 and {p.spans for p in panels} == {(8.4, 8.4)}


def test_column_grid_divides_each_side_evenly_without_exceeding_the_grid():
    from backend.building.frame import _even

    assert _even(0, 30, 8.4) == [0, 7.5, 15, 22.5, 30]
    assert _even(4, 29.2, 8.4) == [4, 12.4, 20.8, 29.2]


def test_column_standing_in_a_stair_or_lift_is_an_error_for_every_building_type():
    from backend.rules import check

    raw = office()
    # lưới 8 m: x 4 / 10,3 / 16,6 / 22,9 / 29,2; y 4 / 9,6 / 15,2 / 20,8; cột (22,9; 15,2) đứng giữa thang
    raw["khoi"][0]["luoi_cot_m"] = 8.0
    hits = [f for f in check(BanThietKe.model_validate(raw)) if f.ma == "cot_trong_loi"]
    assert hits and all(f.muc == "loi" for f in hits) and any("S-T" in " ".join(f.doi_tuong) for f in hits)
    assert not [f for f in check(BanThietKe.model_validate(office())) if f.ma == "cot_trong_loi"]


# ───────────────────────── lam nhôm dọc ─────────────────────────


def world_points(e) -> list[tuple[float, float, float]]:
    return [e.to_world((x, y, it.frame.origin[2])) for it in e.items for x, y in it.profile]


def test_fins_are_one_shading_device_standing_off_the_face(asm):
    (lam,) = asm.model.by_class("IfcShadingDevice")
    assert (lam.id, lam.object_type, lam.storey, lam.material) == ("LAM-PHAI", "LOUVER", "T2", "nhom_bac")
    assert (lam.props["so_lam"], lam.props["sau_m"], lam.props["buoc_m"]) == (28, 0.35, 0.6)
    assert lam.props["cao_m"] == pytest.approx(7.2)
    assert len(lam.items) == 28 and all(it.depth == pytest.approx(7.2) for it in lam.items)
    assert lam.origin[2] == pytest.approx(asm.bt.elevation("T2"))
    pts = world_points(lam)
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    assert min(xs) == pytest.approx(29.2) and max(xs) == pytest.approx(29.55)  # nhô ra ngoài mặt phải
    assert 4 < min(ys) < 4.4 and 20.4 < max(ys) < 20.8
    widths = {round(max(x for x, _ in it.profile) - min(x for x, _ in it.profile), 6) for it in lam.items}
    assert widths == {facade.FIN_T}


def test_fins_on_a_glass_face_stand_outside_the_mullions():
    raw = office()
    raw["lam"] = [{"id": "LAM-TRAI", "khoi": "K", "canh": "trai", "tu_tang": "T2", "sau_m": 0.4}]
    (lam,) = build(raw).model.by_class("IfcShadingDevice")
    xs = [p[0] for p in world_points(lam)]
    assert max(xs) == pytest.approx(4 - facade.CW_OUT) and min(xs) == pytest.approx(4 - facade.CW_OUT - 0.4)


def test_fins_skip_the_part_of_a_face_that_another_block_covers():
    raw = office()
    raw["tang"].append({"id": "T4", "ten": "Tầng 4", "cao_m": 3.6})
    raw["khoi"].append({"id": "K2", "hcn": _hcn(29.2, 4, 6, 8), "tu_tang": "T1", "den_tang": "T4"})
    raw["phong"] += [_room(f"P2-{s}", "Kho", s, "kho", _hcn(29.2, 4, 6, 8)) for s in ("T1", "T2", "T4")]
    (lam,) = build(raw).model.by_class("IfcShadingDevice")
    ys = [p[1] for p in world_points(lam)]
    assert min(ys) > 12  # khối K2 che mặt phải từ y 4 tới 12
    assert lam.props["so_lam"] < 28


def test_fins_in_front_of_a_door_are_an_error():
    raw = office()
    raw["lam"] = [{"id": "LAM-TRUOC", "khoi": "K", "canh": "truoc"}]  # từ tầng 1: che cửa sảnh
    (f,) = errors(raw)["lam_che_cua"]
    assert set(f.doi_tuong) == {"LAM-TRUOC", "D-SANH"}
    raw["lam"][0]["tu_tang"] = "T2"
    assert "lam_che_cua" not in errors(raw)


# ───────────────────────── vườn trên mái ─────────────────────────


def element(a: Assembly, eid: str):
    return next(e for e in a.model.elements if e.id == eid)


def test_roof_garden_lays_grass_inside_a_walkway_along_the_parapet(asm):
    grass = element(asm, "MAI-CO")
    assert (grass.ifc_class, grass.predefined, grass.material) == ("IfcCovering", "ROOFING", "co_mai")
    inset = asm.st.t_ext + GARDEN_WALK
    pts = world_points(grass)
    assert min(p[0] for p in pts) == pytest.approx(4 + inset) and max(p[0] for p in pts) == pytest.approx(29.2 - inset)
    assert min(p[1] for p in pts) == pytest.approx(4 + inset)
    assert max(p[1] for p in pts) == pytest.approx(20.8 - inset)
    assert grass.origin[2] == pytest.approx(asm.bt.top("T3") + ROOF_LAYER)
    assert grass.props["dien_tich_m2"] == pytest.approx((25.2 - 2 * inset) * (16.8 - 2 * inset), abs=1e-3)


def test_roof_garden_planters_line_the_grass_edge_and_hold_shrubs(asm):
    bon = element(asm, "MAI-BON")
    assert bon.ifc_class == "IfcGeographicElement"
    assert bon.props["so_bon"] >= 8 and len(bon.items) == 2 * bon.props["so_bon"]
    assert {it.style for it in bon.items} == {"da_granite", "cay_bui"}
    inset = asm.st.t_ext + GARDEN_WALK
    z_grass = asm.bt.top("T3") + ROOF_LAYER
    for it in bon.items:
        xs = [v[0] for v in it.mesh.verts]
        ys = [v[1] for v in it.mesh.verts]
        zs = [bon.origin[2] + v[2] for v in it.mesh.verts]
        assert 4 + inset - 1e-6 <= min(xs) and max(xs) <= 29.2 - inset + 1e-6
        assert 4 + inset - 1e-6 <= min(ys) and max(ys) <= 20.8 - inset + 1e-6
        assert min(zs) >= z_grass - 1e-6


def test_roof_garden_goes_around_a_block_standing_on_the_roof():
    raw = office()
    raw["tang"].append({"id": "TUM", "ten": "Tum kỹ thuật", "cao_m": 3.0})
    raw["khoi"].append({"id": "KT", "hcn": _hcn(20.8, 12.4, 8.4, 8.4), "tu_tang": "TUM", "den_tang": "TUM"})
    raw["phong"].append(_room("P-TUM", "Phòng kỹ thuật mái", "TUM", "ky_thuat", _hcn(20.8, 12.4, 8.4, 8.4)))
    raw["mai"].append({"id": "MAI-TUM", "kieu": "bang", "hcn": _hcn(20.8, 12.4, 8.4, 8.4), "tren_tang": "TUM"})
    a = build(raw)
    pts = world_points(element(a, "MAI-CO"))
    assert not any(20.8 - GARDEN_WALK + 1e-6 < x < 29.2 and 12.4 - GARDEN_WALK + 1e-6 < y < 20.8 for x, y, _ in pts)
    for it in element(a, "MAI-BON").items:
        assert not any(20.8 - 1e-6 < v[0] and 12.4 - 1e-6 < v[1] for v in it.mesh.verts)


def test_roof_without_garden_has_no_grass_or_planters():
    raw = office()
    raw["mai"][0]["vuon"] = False
    ids = {e.id for e in build(raw).model.elements}
    assert "MAI-CO" not in ids and "MAI-BON" not in ids


def test_flat_roof_edge_can_be_a_glass_railing_instead_of_a_parapet():
    raw = office()
    raw["mai"][0]["lan_can"] = "kinh"
    a = build(raw)
    ids = {e.id for e in a.model.elements}
    assert "MAI-TC" not in ids
    lc = element(a, "MAI-LC")
    assert (lc.ifc_class, lc.props["kieu"]) == ("IfcRailing", "kinh")
    assert lc.props["cao_m"] >= 1.1
    t = a.st.t_ext
    assert lc.props["dai_m"] == pytest.approx(2 * (25.2 - t + 16.8 - t), abs=1e-3)
    assert lc.origin[2] == pytest.approx(a.bt.top("T3"))


def test_ifc_has_the_fins_grass_and_planters(asm, tmp_path):
    f = ifcopenshell.open(str(write(asm.model, tmp_path / "vp.ifc")))
    (lam,) = f.by_type("IfcShadingDevice")
    assert (lam.PredefinedType, lam.ObjectType) == ("USERDEFINED", "LOUVER")
    assert [c.Name for c in f.by_type("IfcCovering") if c.PredefinedType == "ROOFING"] == ["Thảm cỏ trên mái"]
    assert len(f.by_type("IfcGeographicElement")) == 1


def test_3d_viewer_places_curtain_wall_parts_on_their_storey_and_names_new_classes(asm, tmp_path):
    from backend.server.glb import _read_ifc

    _, els = _read_ifc(write(asm.model, tmp_path / "vp.ifc"))
    by_id = {e["id"]: e for e in els}
    pane = by_id["VK-TRUOC-T2-K001"]
    assert (pane["loai"], pane["tang"]) == ("Tấm", "Tầng 2")
    assert by_id["LAM-PHAI"]["loai"] == "Lam che nắng"
    assert by_id["MAI-BON"]["loai"] == "Cây xanh"
    assert ["Số lam", "28"] in by_id["LAM-PHAI"]["thong_so"]


def test_bill_counts_curtain_wall_fins_and_roof_garden(asm, tmp_path):
    from backend.outputs.cost.estimate import load_prices
    from backend.outputs.quantities.qto import take_off

    items, _ = take_off(asm, write(asm.model, tmp_path / "vp.ifc"))
    q = {i.ma: i.khoi_luong for i in items}
    cws = asm.model.by_class("IfcCurtainWall")
    assert q["VACH_KINH"] == pytest.approx(sum(e.props["dien_tich_m2"] for e in cws), abs=1e-3)
    assert q["LAM_NHOM"] == pytest.approx(28 * 7.2, abs=1e-3)
    assert q["VUON_MAI"] == pytest.approx(element(asm, "MAI-CO").props["dien_tich_m2"], abs=1e-3)
    assert q["BON_CAY"] == element(asm, "MAI-BON").props["so_bon"]
    prices = load_prices()["don_gia"]
    assert all(code in prices for code in q)


def test_door_onto_the_flat_roof_of_the_storey_below_is_a_terrace_when_railed():
    from backend.rules import check

    raw = office()
    raw["tang"].append({"id": "T4", "ten": "Tầng 4", "cao_m": 3.6})
    raw["khoi"].append({"id": "K4", "hcn": _hcn(20.8, 12.4, 8.4, 8.4), "tu_tang": "T4", "den_tang": "T4"})
    raw["phong"] += [_room("S-T4", "Cầu thang", "T4", "thang", _hcn(20.8, 12.4, 3, 8.4)),
                     _room("P4", "Phòng kỹ thuật mái", "T4", "ky_thuat", _hcn(23.8, 12.4, 5.4, 8.4))]
    raw["cua"] += [_door("D-S4", "S-T4", "phai", 1.0, cach_m=3), _door("D-RA", "P4", "truoc", 1.0, cach_m=1.2)]
    raw["mai"][0]["lan_can"] = "kinh"
    raw["mai"].append({"id": "MAI-4", "kieu": "bang", "hcn": _hcn(20.8, 12.4, 8.4, 8.4), "tren_tang": "T4"})

    def void_doors(r):
        return [f for f in check(BanThietKe.model_validate(r)) if f.ma == "loi_di" and "D-RA" in f.doi_tuong]

    assert void_doors(raw) == []
    raw["mai"][0]["lan_can"] = "tuong"
    raw["mai"][0]["tuong_chan_m"] = 0.5  # tường chắn thấp: không phải sân thượng đi ra được
    assert void_doors(raw)


def test_curtain_wall_without_own_shape_is_not_missing_geometry(asm, tmp_path):
    from backend.rules import check

    path = write(asm.model, tmp_path / "vp.ifc")
    found = [f for f in check(asm.bt, asm, path) if f.ma == "thieu_hinh"]
    assert found == []  # hình học của vách kính nằm ở đố và tấm kính gộp vào nó


def test_room_label_moves_off_a_column_at_the_room_centre():
    from backend.outputs.drawings.elements import RoomLabel
    from backend.outputs.drawings.plan_view import _overlap_area, place_room_names

    col = (20.6, 12.2, 21.0, 12.6)
    lb = RoomLabel((0.0, 0.0), "Khu làm việc", "282,2 m²", 16.8, 16.8)
    (box,) = place_room_names([lb], [(20.8, 12.4)], [(col, 1.0)], 0.1)
    assert _overlap_area(box, col) == 0.0 and abs(lb.pos[0] - 20.8) + abs(lb.pos[1] - 12.4) < 3.0
    place_room_names([lb], [(16.0, 9.0)], [(col, 1.0)], 0.1)
    assert lb.pos == (16.0, 9.0)  # xa cột: giữ nguyên


def test_office_sample_builds_clean(tmp_path):
    """designs/van-phong-mau.json (ảnh ★ Quebec): 8 tầng lưới cột 8,4 m, vách kính mặt trước và mặt phải, lam ở mặt
    trái, tầng 8 lùi vào có sân thượng lan can kính, mái có vườn và tum kỹ thuật."""

    from backend.design.loader import load
    from backend.rules import check

    bt = load(DESIGNS / "van-phong-mau.json")
    assert bt.loai_cong_trinh == "van_phong" and bt.phong_cach.goi == "hien_dai"
    assert sum(not t.ham for t in bt.tang if t.id != "TUM") == 8
    a = Assembly(bt).run()
    path = write(a.model, tmp_path / "vp.ifc")
    found = [*consistency(bt), *check(bt, a, path)]
    # cao PCCC 31,6 m (> 28 m) nên luôn nhắc buồng thang N1: bản thiết kế không có ô ghi loại buồng thang. Kết cấu
    # (người dùng duyệt giữ 2026-12-17): ô sàn 8,4 × 8,4 m với sàn 120 mm; cột góc tầng 8 lùi đứng trên dầm sàn tầng 7
    # (có dầm đỡ khung tự thêm dưới mép khối tầng 8) → dầm chuyển
    assert sorted(f.ma for f in found if f.muc == "canh_bao") == [
        "cot_khong_do_cong_trinh", "nha_cao_tren_28m", "o_san_cong_trinh"]
    assert {i for f in found if f.ma == "cot_khong_do_cong_trinh" for i in f.doi_tuong} >= {"C-06", "C-07", "C-08",
                                                                                            "C-12"}
    assert not [f for f in found if f.muc == "loi"], [str(f) for f in found if f.muc != "goi_y"]
    assert {(e.props["vach_kinh"], e.storey) for e in a.model.by_class("IfcCurtainWall")} >= {
        ("VK-TRUOC", "T2"), ("VK-PHAI", "T1"), ("VK8-TRUOC", "T8")}
    assert [e.id for e in a.model.by_class("IfcShadingDevice")] == ["LAM-TRAI"]
    assert {e.id for e in a.model.elements} >= {"MAI-CO", "MAI-BON", "MAI-LC", "MAI-T7-LC"}
    assert "MAI-T7-TC" not in {e.id for e in a.model.elements}


def test_glass_on_all_four_faces_builds_without_mouldings_on_those_storeys():
    """Ca 07 (2026-12-11): agent phủ vách kính cả bốn mặt → phào bị cắt hết, trước đây văng IndexError."""
    raw = office()
    raw["cua"] = [c for c in raw["cua"] if c["loai"] == "cua_di" or c["canh"] != "phai"]
    raw["vach_kinh"] = [{"id": f"VK-{c.upper()}", "khoi": "K", "canh": c} for c in ("truoc", "sau", "trai", "phai")]
    raw["lam"] = []
    raw["cua"] = [c for c in raw["cua"] if not (c["loai"] == "cua_so")]
    a = build(raw)
    assert len(a.model.by_class("IfcCurtainWall")) == 12
    ids = {e.id for e in a.model.elements}
    assert "PHAO-T2" not in ids and "PHAO-CHAN" not in ids
    assert not [w for s in ("T1", "T2", "T3") for w in a.walls[s] if w.kind == "ngoai"]
