"""Nhà xưởng — khối thông tầng, khung thép chữ I, mái tôn có cửa trời, cầu trục, cửa cuốn."""

from __future__ import annotations

import copy

import pytest

from backend.building.library.styles import load_style
from backend.design.consistency import consistency
from backend.design.schema import BanThietKe
from backend.paths import DESIGNS
from tests.helpers.factory import xuong


def bt_of(d: dict) -> BanThietKe:
    return BanThietKe.model_validate(d)


def errors(d: dict) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for f in consistency(bt_of(d)):
        if f.muc == "loi":
            out.setdefault(f.ma, []).append(f.thong_diep)
    return out


def codes(d: dict) -> set[str]:
    return {f.ma for f in consistency(bt_of(d))}


def with_(change) -> dict:
    d = copy.deepcopy(xuong())
    change(d)
    return d


# ───────────────────────── khuôn mẫu, gói phong cách ─────────────────────────


def test_sample_factory_is_consistent_and_its_hall_void_raises_no_empty_floor_warning():
    assert errors(xuong()) == {}
    assert "san_chua_co_phong" not in codes(xuong())
    assert "tang_trong" not in codes(xuong())


def test_industrial_style_has_a_steel_frame_and_a_brick_base():
    st = load_style("cong_nghiep")
    assert st.frame == "thep"
    assert st.brick_h == pytest.approx(1.5)
    for role in ("ton_mai", "ton_tuong", "thep_ket_cau", "xa_go", "cua_cuon", "cau_truc"):
        assert role in st.roles
    for goi in ("hien_dai", "tan_co_dien", "truyen_thong_bac_bo"):  # mái tôn đặt được với mọi gói
        assert {"ton_mai", "xa_go", "thep_ket_cau", "ton_tuong"} <= set(load_style(goi).roles)


def test_factory_room_type_and_crane_ids_join_the_id_check():
    d = with_(lambda d: d["cau_truc"].append({"id": "XA", "khoi": "X", "nhip": 1}))
    assert "id_trung" in errors(d)


# ───────────────────────── tầng cao, nhịp lớn ─────────────────────────


def test_storeys_taller_than_6_m_only_for_factories():
    def tall(d):
        d["tang"][0]["cao_m"] = 8.0

    assert "tang_cao" not in errors(with_(tall))

    def house(d):
        tall(d)
        d["loai_cong_trinh"] = "nha_o"

    assert "tang_cao" in errors(with_(house))


def test_spans_longer_than_12_m_need_the_steel_frame():
    assert "nhip_lon" not in errors(xuong())
    msg = errors(with_(lambda d: d["phong_cach"].update(goi="hien_dai")))["nhip_lon"][0]
    assert "khung thép" in msg and "cong_nghiep" in msg


# ───────────────────────── khối thông tầng ─────────────────────────


def test_a_room_on_an_upper_storey_of_a_hall_must_sit_on_a_mezzanine_block():
    def loose(d):
        d["phong"].append({"id": "KHO2", "ten": "Kho", "tang": "T2", "loai": "kho",
                           "hcn": {"x": 20, "y": 30, "rong": 6, "sau": 6}})

    msg = errors(with_(loose))["phong_tren_khoang_thong"][0]
    assert "KHO2" in msg and "sàn lửng" in msg


def test_door_on_the_hall_perimeter_may_rise_through_the_hall_but_not_elsewhere():
    assert "cua_qua_cao" not in errors(xuong())  # cửa cuốn 6 m trên tầng 4,5 m: tường xưởng cao 9 m

    def office_door(d):
        d["cua"].append({"id": "C9", "loai": "cua_di", "mau": "cuon", "phong": "VP1", "canh": "sau", "rong_m": 3,
                         "cao_m": 5})

    assert "cua_qua_cao" in errors(with_(office_door))  # tường văn phòng chỉ cao một tầng


def test_only_roller_doors_may_exceed_6_by_5_m():
    def big(d):
        d["cua"][0].update(mau="chu_nhat", loai="cua_di", rong_m=7)

    assert "cua_qua_lon" in errors(with_(big))
    assert "cua_qua_lon" not in errors(with_(lambda d: d["cua"][0].update(rong_m=7.5, cao_m=6.5)))


# ───────────────────────── mái tôn ─────────────────────────


def test_metal_roof_slope_is_3_to_15_degrees_and_tiled_roofs_keep_15_or_more():
    assert "mai_doc" in errors(with_(lambda d: d["mai"][0].update(doc_deg=30)))
    assert "mai_doc" in errors(with_(lambda d: d["mai"][0].update(kieu="chop", doc_deg=10, cua_troi=False)))


def test_roof_monitor_only_on_metal_roofs_and_narrower_than_a_third_of_the_span():
    assert "cua_troi" in errors(with_(lambda d: d["mai"][0].update(kieu="chop", doc_deg=30)))
    assert "cua_troi" in errors(with_(lambda d: d["mai"][0]["hcn"].update(rong=12)
                                      or d["mai"][0].update(cua_troi_rong_m=5)))


# ───────────────────────── cầu trục ─────────────────────────


def test_crane_must_name_a_block_and_one_of_its_spans():
    assert "tham_chieu" in errors(with_(lambda d: d["cau_truc"][0].update(khoi="Z")))
    msg = errors(with_(lambda d: d["cau_truc"][0].update(nhip=3)))["cau_truc"][0]
    assert "2 nhịp" in msg


def test_crane_rail_leaves_room_under_the_eaves():
    msg = errors(with_(lambda d: d["cau_truc"][0].update(cao_ray_m=8.0)))["cau_truc"][0]
    assert "1,5 m" in msg


def test_crane_cannot_run_through_a_bay_with_a_tall_office_in_it():
    msg = errors(with_(lambda d: d["cau_truc"][0].update(nhip=1)))["cau_truc"][0]
    assert "vướng khối VP" in msg  # văn phòng hai tầng cao 9 m, ray ở 6,5 m

    def low_office(d):
        d["cau_truc"][0]["nhip"] = 1
        d["khoi"][1]["den_tang"] = "T1"  # cao 4,5 m: cầu trục chạy phía trên
        d["phong"] = [p for p in d["phong"] if p["id"] != "VP2"]
        d["cua"] = [c for c in d["cua"] if c["phong"] != "VP2"]

    assert "cau_truc" not in errors(with_(low_office))


# ───────────────────────── dựng: tường, sàn, khung thép ─────────────────────────


@pytest.fixture(scope="module")
def asm():
    from backend.building.assembly.assembler import Assembly

    return Assembly(bt_of(xuong())).run()


def els(asm, cls: str, pre: str | None = None) -> list:
    return [e for e in asm.model.elements if e.ifc_class == cls and (pre is None or e.predefined == pre)]


def top_of(e) -> float:
    it = e.items[0]
    return e.origin[2] + it.frame.origin[2] + it.depth


def test_hall_walls_are_a_brick_base_then_metal_cladding_rising_in_one_piece(asm):
    assert asm.model.errors() == []
    walls = els(asm, "IfcWall", "SOLIDWALL")
    assert len(walls) == 4 and all(e.storey == "T1" and e.items[0].depth == pytest.approx(1.5) for e in walls)
    assert {e.material for e in walls} == {"gach_xay_son"}
    clad = [e for e in els(asm, "IfcCovering", "CLADDING") if e.name == "Tôn sóng ốp tường"]
    assert len(clad) == 4 and all(e.storey == "T1" and e.material == "ton_song_tuong" for e in clad)
    for e in clad:  # liền một tấm từ đỉnh chân gạch tới mặt dưới tôn mái (trên đỉnh cột 9 m có xà gồ 0,2 m)
        assert e.origin[2] == pytest.approx(1.5) and top_of(e) == pytest.approx(9.2)
    assert sum(e.props["dai_m"] for e in clad) == pytest.approx(2 * (30 + 40), abs=0.01)
    assert not [e for e in els(asm, "IfcWall", "SOLIDWALL") if e.storey == "T2"]


def test_hall_wall_continues_above_a_lower_annex():
    """Khối một tầng áp vào xưởng: tường xưởng phía trên nóc khối đó vẫn phải có, không hở vào lòng xưởng."""
    from backend.building.assembly.assembler import Assembly

    d = xuong()
    d["khoi"].append({"id": "KHO", "hcn": {"x": 35, "y": 10, "rong": 5, "sau": 10}, "tu_tang": "T1", "den_tang": "T1"})
    d["phong"].append({"id": "KHO", "ten": "Kho", "tang": "T1", "loai": "kho",
                       "hcn": {"x": 35, "y": 10, "rong": 5, "sau": 10}})
    a = Assembly(bt_of(d)).run()
    walls = [w for w in a.walls["T2"] if abs(w.a[0] - 35) < 1e-6 and abs(w.b[0] - 35) < 1e-6]
    spans = sorted(tuple(sorted((w.a[1], w.b[1]))) for w in walls)
    assert spans == [(5, 10), (10, 20), (20, 45)]  # kín cả mặt phải của xưởng
    above = next(w for w in walls if sorted((w.a[1], w.b[1])) == [10, 20])
    assert [e.name for e, _, _ in above.parts] == ["Tôn sóng ốp tường"]  # không có chân gạch ở lưng chừng
    bottom, top = above.parts[0][1], above.parts[-1][2]
    assert bottom < 4.5 < top and top == pytest.approx(max(z1 for w in walls for _, _, z1 in w.parts))
    # cột xưởng cạnh khối đó cũng đứng sau lớp tôn, không lòi ra trên nóc
    beside = [x + dx / 2 for x, y, dx, _ in a.steel_cols.values() if 34 < x < 36 and 9 < y < 21]
    assert len(beside) >= 2 and max(beside) <= 35 - a.st.t_ext + 1e-6


def test_openings_cut_each_wall_layer_they_cross(asm):
    by_id = {e.id: e for e in asm.model.elements}
    holes = {o.id: e.id for e in asm.model.elements for o in e.openings}
    # cửa cuốn 6 m cắt cả chân gạch lẫn tôn ốp; cửa lấp vào lỗ ở chân gạch
    assert holes["C1-LO"].endswith(("TN01", "TN02", "TN03", "TN04")) and "-OT" in holes["C1-LO2"]
    assert by_id[holes["C1-LO"]].ifc_class == "IfcWall" and by_id["C1"].fills == "C1-LO"
    # cửa sổ văn phòng tầng 2 (bệ 5,4 m) chỉ khoét tôn ốp của tường xưởng dựng ở tầng 1
    assert by_id[holes["W2-LO"]].ifc_class == "IfcCovering" and "W2-LO2" not in holes
    assert by_id["W2"].props["tuong"] == holes["W2-LO"]


def test_wall_girts_stop_at_door_openings(asm):
    girts = [e for e in els(asm, "IfcMember", "MEMBER") if e.props.get("loai") == "xa_go_tuong"]
    assert girts and all(e.items[0].shape[0] == "C" for e in girts)
    door = next(e for e in asm.model.elements if e.id == "C1")  # cửa cuốn sau, tâm x = 12,5, rộng 6, cao 6
    x0, x1 = 12.5 - 3, 12.5 + 3
    for g in girts:
        if abs(g.origin[1] - 45) > 0.01 or g.origin[2] > 6:
            continue
        a = g.origin[0]
        b = a + g.xdir[0] * g.items[0].depth
        assert max(a, b) <= x0 + 0.01 or min(a, b) >= x1 - 0.01, g.id
    assert door.ifc_class == "IfcDoor"


def test_mezzanine_partitions_and_floor_only_under_the_office(asm):
    parts = els(asm, "IfcWall", "PARTITIONING")
    assert sorted(e.storey for e in parts) == ["T1", "T1", "T2", "T2"]  # quanh văn phòng ở cả hai tầng
    floors = els(asm, "IfcSlab", "FLOOR")
    assert len(floors) == 1
    xs = [p[0] for p in floors[0].items[0].profile]
    ys = [p[1] for p in floors[0].items[0].profile]
    assert (min(xs), max(xs), min(ys), max(ys)) == pytest.approx((5, 11, 5, 13))
    assert not els(asm, "IfcSlab", "ROOF")  # mái tôn đặt thẳng lên khung, không có sàn mái


def test_steel_columns_are_real_i_sections_running_the_full_hall_height_inside_the_walls(asm):
    cols = els(asm, "IfcColumn")
    assert len(cols) == 22  # 3 × 6 cột khung + 4 cột quanh văn phòng
    for e in cols:
        it = e.items[0]
        assert it.shape is not None and it.shape[0] == "I" and e.props["thep"] == 1 and e.props["lo_ra"] == 1
        assert e.storey == "T1" and top_of(e) >= 9.0 - 1e-6  # suốt chiều cao xưởng, không ngắt ở sàn lửng
        b, d = it.shape[1][:2]
        dx, dy = (d, b) if e.xdir == (0.0, -1.0) else (b, d)
        x, y = e.origin[:2]
        assert x - dx / 2 >= 5 + 0.2 - 1e-6 and x + dx / 2 <= 35 - 0.2 + 1e-6  # sau lớp tường bao 0,2 m
        assert y - dy / 2 >= 5 + 0.2 - 1e-6 and y + dy / 2 <= 45 - 0.2 + 1e-6
    mid = [e for e in cols if abs(e.origin[0] - 20) < 0.01]  # hàng cột giữa đỡ nóc: cao tới mặt dưới kèo
    assert len(mid) == 6 and all(top_of(e) > 9.5 for e in mid)


def test_beams_only_under_the_mezzanine_and_rafters_replace_the_roof_beams(asm):
    beams = [e for e in els(asm, "IfcBeam") if e.name.startswith("Dầm thép")]
    assert beams and all(e.storey == "T1" for e in beams)
    for e in beams:
        a = e.origin[:2]
        b = (a[0] + e.xdir[0] * e.items[0].depth, a[1] + e.xdir[1] * e.items[0].depth)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        assert 5 - 0.5 <= mid[0] <= 11 + 0.5 and 5 - 0.5 <= mid[1] <= 13 + 0.5, e.id
    rafters = [e for e in els(asm, "IfcBeam") if e.name.startswith("Kèo thép")]
    assert len(rafters) == 2 * 6  # hai mái trên mỗi hàng cột ngang
    assert all(e.items[0].shape[0] == "I" and e.props["lo_ra"] == 1 for e in rafters)


def test_steel_sections_are_written_as_standard_ifc_profiles(asm, tmp_path):
    import ifcopenshell

    from backend.building.ifc_writer import write

    f = ifcopenshell.open(str(write(asm.model, tmp_path / "x.ifc")))
    assert len(f.by_type("IfcIShapeProfileDef")) >= 22 + 12 + 7
    assert len(f.by_type("IfcCShapeProfileDef")) >= 100
    mats = {m.Name for m in f.by_type("IfcMaterial")}
    for word in ("Thép", "Tôn", "gạch", "Bê tông"):
        assert any(word.lower() in m.lower() for m in mats), word


# ───────────────────────── mái tôn ─────────────────────────


def test_metal_roof_slope_ridge_monitor_and_gables(asm):
    roof = next(e for e in asm.model.elements if e.id == "M1")
    assert roof.ifc_class == "IfcRoof" and roof.predefined == "GABLE_ROOF"
    p = roof.props
    assert p["doc_phan_tram"] == pytest.approx(10.0, abs=0.1)
    assert p["cao_do_noc_m"] == pytest.approx(9.2 + 1.5 + 0.04, abs=0.02)  # nhịp 30 m, nửa 15 m dốc 10 %
    assert p["cua_troi_dai_m"] == pytest.approx(40 - 2 * 8, abs=0.01)  # lùi một bước cột 8 m mỗi đầu hồi
    top = max(v[2] for it in roof.items for v in it.mesh.verts)
    assert 11.0 < top < 12.2  # cửa trời nâng ~1 m trên nóc
    gables = [e for e in els(asm, "IfcCovering", "CLADDING") if e.name == "Tôn ốp đầu hồi"]
    assert len(gables) == 2


def test_purlins_cover_each_slope_at_the_declared_spacing_and_skip_the_monitor_gap(asm):
    purl = els(asm, "IfcMember", "PURLIN")
    assert all(e.items[0].shape[0] == "C" for e in purl)
    rows = {round(e.origin[0], 3) for e in purl}
    left = sorted(x for x in rows if x < 20)
    gaps = [b - a for a, b in zip(left, left[1:], strict=False)]
    assert max(gaps) <= 1.5 + 1e-6  # xa_go_m mặc định 1,5 m (đo trên mặt bằng, ≤ đo theo dốc)
    assert not [x for x in rows if abs(x - 20) < 1.5]  # khe cửa trời rộng 3 m không có xà gồ mái chính


def test_two_metal_roofs_side_by_side_meet_at_a_valley_without_overhang():
    from backend.building.assembly.assembler import Assembly

    def two(d):
        d["mai"] = [{"id": "MA", "kieu": "ton", "hcn": {"x": 5, "y": 5, "rong": 15, "sau": 40}, "tren_tang": "T2",
                     "doc_deg": 5.71, "vuon_m": 0.6},
                    {"id": "MB", "kieu": "ton", "hcn": {"x": 20, "y": 5, "rong": 15, "sau": 40}, "tren_tang": "T2",
                     "doc_deg": 5.71, "vuon_m": 0.6}]

    a = Assembly(bt_of(with_(two))).run()
    assert a.model.errors() == []
    ma, mb = a.metal["MA"], a.metal["MB"]
    assert ma.over[3] == 0.0 and mb.over[2] == 0.0  # khe mái ở x = 20
    xs_a = [v[0] for v in a.model.elements[[e.id for e in a.model.elements].index("MA")].items[0].mesh.verts]
    assert max(xs_a) == pytest.approx(20.0, abs=1e-6)


# ───────────────────────── cầu trục, cửa cuốn, phòng, khối lượng ─────────────────────────


def test_crane_runs_on_runway_beams_along_its_span(asm):
    crane = next(e for e in asm.model.elements if e.id == "CT1")
    assert crane.ifc_class == "IfcTransportElement" and crane.predefined == "CRANEWAY"
    assert crane.props["tai_trong_t"] == 5 and crane.props["cao_ray_m"] == 6.5
    runway = [e for e in els(asm, "IfcBeam") if e.props.get("loai") == "dam_ray"]
    assert len(runway) == 2 * 5 and all(e.items[0].shape[0] == "I" for e in runway)
    xs = {round(e.origin[0], 3) for e in runway}
    assert len(xs) == 2 and all(20 < x < 35 for x in xs)  # nhịp 2: giữa hàng cột x = 20 và x = 35
    assert all(e.origin[2] == pytest.approx(6.4) for e in runway)  # mặt dầm dưới mặt ray 0,1 m
    zs = [v[2] for it in crane.items for v in it.mesh.verts]
    assert max(zs) < 9.0 and min(zs) > 0  # nằm dưới đỉnh cột, móc cẩu chưa chạm sàn
    assert len([e for e in els(asm, "IfcMember") if e.props.get("loai") == "vai_cot"]) == 2 * 6


def test_crane_ignores_columns_of_another_house_on_the_same_rows(tmp_path):
    """Nhà thứ hai đứng nối đuôi, trùng hàng cột: dầm ray chỉ chạy trong khối có cầu trục, mô hình ghi ra được."""
    from backend.building.assembly.assembler import Assembly
    from backend.building.ifc_writer import write

    d = xuong()
    hall = next(k for k in d["khoi"] if k["id"] == d["cau_truc"][0]["khoi"])
    length = hall["hcn"]["sau"]
    d["khu_dat"]["dai_m"] += length + 10
    twin = copy.deepcopy(hall)
    twin.update(id="X2", hcn={**hall["hcn"], "y": hall["hcn"]["y"] + length + 6})
    d["khoi"].append(twin)
    d["phong"].append({"id": "P-X2", "ten": "Xưởng 2", "tang": "T1", "loai": "xuong", "hcn": dict(twin["hcn"])})
    a = Assembly(bt_of(d)).run()
    runway = [e for e in els(a, "IfcBeam") if e.props.get("loai") == "dam_ray"]
    assert len(runway) == 2 * 5 and sum(e.props["dai_m"] for e in runway) == pytest.approx(2 * length)
    write(a.model, tmp_path / "hai-nha.ifc")


def test_roller_door_has_slats_guides_and_a_coil_box(asm):
    door = next(e for e in asm.model.elements if e.id == "C1")
    assert door.name == "Cửa cuốn thép" and door.material == "cua_cuon_thep"
    assert {it.style for it in door.items} >= {"cua_cuon_thep", "thep_son_xam"}
    top = max(v[2] for it in door.items for v in it.mesh.verts)
    assert top > 6.0  # hộp cuốn trên đầu lỗ


def test_factory_rooms_are_as_tall_as_the_hall_and_the_office_a_storey(asm):
    h = {sp.id: sp.height for sp in asm.model.spaces}
    assert h["XA"] == pytest.approx(9.2) and h["XB"] == pytest.approx(9.2)
    assert h["VP1"] == pytest.approx(4.5 - 0.15) and h["VP2"] == pytest.approx(4.5 - 0.15)


def test_floor_area_counts_the_mezzanine_but_not_the_hall_void():
    from backend.design.queries import floor_area

    bt = bt_of(xuong())
    assert floor_area(bt, "T1") == pytest.approx(30 * 40)
    assert floor_area(bt, "T2") == pytest.approx(6 * 8)


def test_bill_prices_steel_by_the_tonne_and_keeps_it_out_of_concrete(asm, tmp_path):
    from backend.building.ifc_writer import write
    from backend.outputs.cost.estimate import load_prices
    from backend.outputs.quantities.qto import take_off

    items, _ = take_off(asm, write(asm.model, tmp_path / "x.ifc"))
    q = {i.ma: i.khoi_luong for i in items}
    assert "BT_COT" not in q and "COP_PHA_COT" not in q and "BT_DAM" not in q  # khung thép, không bê tông
    assert 20 < q["THEP_KET_CAU"] < 80 and 3 < q["XA_GO"] < 15
    assert q["LOP_TON_SONG"] > 30 * 40 and q["CUA_TROI"] == pytest.approx(40 - 2 * 8, abs=0.01)
    assert q["OP_TON_TUONG"] > 2 * (30 + 40) * (9.2 - 1.5) - 2 * 36 - 10
    assert q["CUA_CUON"] == pytest.approx(2 * 36) and q["CAU_TRUC"] == 5
    assert "THANG_MAY" not in q  # cầu trục không tính là thang máy
    assert q["NEN_XUONG"] > 1000 and q["LAT_NEN"] < 100  # nền xưởng bê tông mài, chỉ văn phòng lát gạch
    assert q["TRAT_TRAN"] < 60  # xưởng dưới mái tôn không trát trần
    assert "LOP_TON" not in q and "LOP_NGOI" not in q
    prices = load_prices()["don_gia"]
    assert all(ma in prices for ma in q)


def test_factory_sample_builds_clean(tmp_path):
    """designs/nha-xuong-mau.json (ảnh ★ Tema): xưởng chữ L, khối dài 96 × 36 m hai nhịp 18 m có cửa trời và cầu trục,
    khối ngắn 48 × 36 m, văn phòng 2 tầng ở góc; mỗi khối một mái tôn, máng xối giữa hai mái."""

    from backend.building.assembly.assembler import Assembly
    from backend.building.ifc_writer import write
    from backend.design.loader import load
    from backend.rules import check

    bt = load(DESIGNS / "nha-xuong-mau.json")
    assert bt.loai_cong_trinh == "nha_xuong" and bt.phong_cach.goi == "cong_nghiep"
    a = Assembly(bt).run()
    path = write(a.model, tmp_path / "xuong.ifc")
    found = [*consistency(bt), *check(bt, a, path)]
    assert not [f for f in found if f.muc in ("loi", "canh_bao")], [str(f) for f in found if f.muc != "goi_y"]
    n = {c: len(a.model.by_class(c)) for c in ("IfcColumn", "IfcBeam", "IfcMember", "IfcRoof", "IfcTransportElement",
                                               "IfcCovering", "IfcDoor")}
    assert n["IfcColumn"] >= 48 and n["IfcBeam"] >= 32 and n["IfcMember"] >= 60, n
    assert n["IfcRoof"] == 2 and n["IfcTransportElement"] == 1 and n["IfcCovering"] >= 1, n
    roller = [e for e in a.model.by_class("IfcDoor") if e.name == "Cửa cuốn thép"]
    assert len(roller) == 9
    assert all(e.items[0].shape and e.items[0].shape[0] == "I" for e in a.model.by_class("IfcColumn"))
