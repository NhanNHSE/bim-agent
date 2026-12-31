"""Dựng căn mẫu: mô hình trung gian, file IFC tất định, hợp lệ, đạt điều kiện của ca 03."""

from __future__ import annotations

import tomllib

import ifcopenshell
import ifcopenshell.util.element
import ifcopenshell.util.unit
import ifcopenshell.validate
import pytest

from backend.building.assembly.assembler import assemble
from backend.building.ifc_writer import write
from backend.design.loader import load
from backend.paths import ROOT

VILLA = ROOT / "designs" / "biet-thu-mau.json"


@pytest.fixture(scope="module")
def model():
    return assemble(load(VILLA))


@pytest.fixture(scope="module")
def ifc_path(tmp_path_factory, model):
    return write(model, tmp_path_factory.mktemp("ifc") / "model.ifc")


@pytest.fixture(scope="module")
def ifc(ifc_path):
    return ifcopenshell.open(str(ifc_path))


def test_every_opening_found_its_wall(model):
    assert model.errors() == []
    bt = load(VILLA)
    windows_doors = {e.id for e in model.elements if e.ifc_class in ("IfcWindow", "IfcDoor")}
    assert windows_doors == {c.id for c in bt.cua}


def test_each_window_fills_an_opening_in_a_wall(model):
    voids = {op.id for e in model.elements for op in e.openings}
    for e in model.elements:
        if e.ifc_class in ("IfcWindow", "IfcDoor"):
            assert e.fills in voids


def test_build_is_deterministic(tmp_path, model):
    a = write(assemble(load(VILLA)), tmp_path / "a" / "model.ifc")
    b = write(assemble(load(VILLA)), tmp_path / "b" / "model.ifc")
    assert a.read_bytes() == b.read_bytes()


def test_ifc_valid(ifc):
    logger = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(ifc, logger)
    assert logger.statements == []


def test_units_are_metres(ifc):
    assert ifcopenshell.util.unit.calculate_unit_scale(ifc) == 1.0


def test_windows_doors_are_hosted_and_filled(ifc):
    for el in ifc.by_type("IfcWindow") + ifc.by_type("IfcDoor"):
        (fill,) = el.FillsVoids
        host = fill.RelatingOpeningElement.VoidsElements[0].RelatingBuildingElement
        assert host.is_a("IfcWall")


def test_materials_and_styles_named(ifc):
    names = {m.Name for m in ifc.by_type("IfcMaterial")}
    assert any("Ngói" in n for n in names) and any("Kính" in n for n in names)
    styles = {s.Name for s in ifc.by_type("IfcSurfaceStyle")}
    assert {"son_kem", "ngoi_nau_do", "kinh"} <= styles


def _case(case_id):
    data = tomllib.loads((ROOT / "eval" / "cases.toml").read_text(encoding="utf-8"))
    return next(c for c in data["ca"] if c["id"] == case_id)


def test_villa_meets_case_03(ifc):
    exp = _case("03-biet-thu-tan-co-dien")["mong_doi"]
    storeys = ifc.by_type("IfcBuildingStorey")
    assert exp["so_tang"][0] <= len(storeys) <= exp["so_tang"][1]
    for cls, n in exp["cau_kien"].items():
        assert len(ifc.by_type(cls)) >= n, cls
    spaces = [s.Name for s in ifc.by_type("IfcSpace")]
    for kw, n in exp["phong"].items():
        assert sum(kw.lower() in s.lower() for s in spaces) >= n, kw
    mats = " ".join(m.Name.lower() for m in ifc.by_type("IfcMaterial"))
    for kw in exp["vat_lieu"]:
        assert kw.lower() in mats, kw


def test_villa_size_and_height_meet_case_03(model):
    exp = _case("03-biet-thu-tan-co-dien")["mong_doi"]
    xs, ys, zs = [], [], []
    for e in model.elements:
        if e.ifc_class in ("IfcWall", "IfcRoof", "IfcColumn"):
            for it in e.items:
                pts = it.mesh.verts if hasattr(it, "mesh") else [(*p, 0.0) for p in it.profile]
                for p in pts:
                    w = e.to_world(p)
                    xs.append(w[0])
                    ys.append(w[1])
                    zs.append(w[2])
    walls = [e for e in model.elements if e.ifc_class == "IfcWall"]
    wx = [e.to_world((*p, 0.0)) for e in walls for p in e.items[0].profile]
    rong = max(p[0] for p in wx) - min(p[0] for p in wx)
    dai = max(p[1] for p in wx) - min(p[1] for p in wx)
    short, long_ = sorted((rong, dai))
    assert exp["rong_m"][0] <= short <= exp["rong_m"][1]
    assert exp["dai_m"][0] <= long_ <= exp["dai_m"][1]
    assert exp["cao_m"][0] <= max(zs) <= exp["cao_m"][1]


def test_structure_frame_in_ifc(ifc):
    psets = {e.Tag: ifcopenshell.util.element.get_psets(e) for e in ifc.by_type("IfcElement")}
    structural = {tag for tag, ps in psets.items() if "BimAgent_KetCau" in ps}
    footings = {e.Tag for e in ifc.by_type("IfcFooting")}
    beams = {e.Tag for e in ifc.by_type("IfcBeam")}
    assert footings and beams and footings | beams <= structural
    rc_columns = {e.Tag for e in ifc.by_type("IfcColumn") if e.Tag.startswith("C-")}
    assert rc_columns and rc_columns <= structural
    # cột tròn ở sảnh là kiến trúc, không bị ẩn khi render, nhưng có móng riêng
    assert {"C1", "C2", "C3", "C4"}.isdisjoint(structural)
    assert {"M-C1", "M-C2", "M-C3", "M-C4"} <= footings
    for tag in structural:
        el = next(e for e in ifc.by_type("IfcElement") if e.Tag == tag)
        assert ifcopenshell.util.element.get_material(el).Name == "Bê tông cốt thép"


def test_structure_volumes_are_plausible(ifc):
    import ifcopenshell.geom
    import ifcopenshell.util.shape

    s = ifcopenshell.geom.settings()
    vol = {}
    for cls in ("IfcFooting", "IfcBeam"):
        vol[cls] = sum(ifcopenshell.util.shape.get_volume(ifcopenshell.geom.create_shape(s, e).geometry)
                       for e in ifc.by_type(cls))
    # 22 móng 1,2–1,4 m × 0,35 m: khoảng 10–20 m³; dầm và giằng: vài chục m³
    assert 8 < vol["IfcFooting"] < 20
    assert 5 < vol["IfcBeam"] < 40
