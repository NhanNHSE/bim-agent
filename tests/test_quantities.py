"""Khối lượng đo từ IFC so với số tính tay.

Nhà thử: một tầng cao 3,3 m, khối 5 × 10 m, tường bao 220, sàn mái 120, một cửa đi 0,9 × 2,2 m và
một cửa sổ 1,2 × 1,4 m. Số tính tay dùng kích thước khung lấy từ structure.frame (độc lập với IFC).
"""

from __future__ import annotations

import math
from pathlib import Path

import ifcopenshell
import pytest

from bim_agent.build.assemble import Assembly
from bim_agent.build.ifc_writer import write
from bim_agent.design.check import load
from bim_agent.design.schema import BanThietKe
from bim_agent.quantities import take_off, write_qto
from bim_agent.rules import Context, check

ROOT = Path(__file__).resolve().parents[1]
H, T, SLAB = 3.3, 0.22, 0.12
WALL_H = H - SLAB


def tiny() -> BanThietKe:
    return BanThietKe.model_validate({
        "khuon": "ban-thiet-ke/1", "ten": "nha-nho", "tieu_de": "Nhà nhỏ", "khu_dat": {"rong_m": 20, "dai_m": 20},
        "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": H}],
        "khoi": [{"id": "A", "hcn": {"x": 2, "y": 2, "rong": 5, "sau": 10}, "tu_tang": "T1", "den_tang": "T1"}],
        "phong": [{"id": "P1", "ten": "Phòng", "tang": "T1", "loai": "khac",
                   "hcn": {"x": 2, "y": 2, "rong": 5, "sau": 10}}],
        "cua": [
            {"id": "D1", "loai": "cua_di", "mau": "go", "phong": "P1", "canh": "truoc", "rong_m": 0.9, "cao_m": 2.2},
            {"id": "W1", "loai": "cua_so", "mau": "chu_nhat", "phong": "P1", "canh": "sau", "rong_m": 1.2,
             "cao_m": 1.4},
        ],
    })


@pytest.fixture(scope="module")
def tiny_takeoff(tmp_path_factory):
    asm = Assembly(tiny()).run()
    path = write(asm.model, tmp_path_factory.mktemp("qto") / "nha.ifc")
    items, measured = take_off(asm, path)
    return asm, path, {i.ma: i.khoi_luong for i in items}, measured


def test_concrete_matches_frame_dimensions(tiny_takeoff):
    asm, _, q, _ = tiny_takeoff
    f = asm.frame
    tops = {m.column: m.z_bottom + m.thickness for m in f.footings}
    cols = sum(c.bx * c.by * (WALL_H - tops[c.id]) for c in f.columns)
    beams = sum(b.width * b.built_depth * b.clear for b in f.beams if b.level == "T1")
    ties = sum(b.width * b.built_depth * b.clear for b in f.beams if b.level == "mong")
    pads = sum(m.size ** 2 * m.thickness for m in f.footings)
    assert len(f.columns) == 8
    assert q["BT_COT"] == pytest.approx(cols, abs=1e-3)
    assert q["BT_DAM"] == pytest.approx(beams, abs=1e-3)
    assert q["BT_GIANG"] == pytest.approx(ties, abs=1e-3)
    assert q["BT_MONG"] == pytest.approx(pads, abs=1e-3)
    assert q["BT_SAN"] == pytest.approx(5 * 10 * SLAB, abs=1e-3)
    assert q["DAP_NEN"] == pytest.approx(5.1 * 10.1 * 0.45, abs=1e-3)  # nền nhô 5 cm làm chân nhà


def test_masonry_is_net_of_openings_and_frame(tiny_takeoff):
    asm, _, q, measured = tiny_takeoff
    ring = 5 * 10 - (5 - 2 * T) * (10 - 2 * T)
    openings = (0.9 * 2.2 + 1.2 * 1.4) * T
    gross = ring * WALL_H - openings
    assert sum(m.volume for m in measured.values() if m.ifc_class == "IfcWall") == pytest.approx(gross, abs=1e-3)
    f = asm.frame
    in_wall = sum(c.bx * c.by * WALL_H for c in f.columns)
    in_wall += sum(b.width * b.built_depth * b.clear for b in f.beams if b.level == "T1" and b.kind == "bien")
    assert q["XAY_NGOAI"] == pytest.approx(gross - in_wall, abs=1e-3)
    assert "XAY_TRONG" not in q


def test_finishes(tiny_takeoff):
    _, _, q, _ = tiny_takeoff
    holes = 0.9 * 2.2 + 1.2 * 1.4
    inner = (5 - 2 * T) * (10 - 2 * T)
    assert q["TRAT_NGOAI"] == pytest.approx(30 * WALL_H - holes, abs=1e-3)
    assert q["TRAT_TRONG"] == pytest.approx(2 * ((5 - 2 * T) + (10 - 2 * T)) * WALL_H - holes, abs=1e-3)
    assert q["TRAT_TRAN"] == pytest.approx(inner, abs=1e-3)
    assert q["LAT_NEN"] == pytest.approx(inner, abs=1e-3)
    assert q["SON_TRONG"] == pytest.approx(q["TRAT_TRONG"] + q["TRAT_TRAN"], abs=1e-3)
    assert q["CUA_DI_GO"] == pytest.approx(1.98) and q["CUA_SO"] == pytest.approx(1.68)
    # phào chân + phào tầng chạy quanh chu vi 30 m; chỉ cửa đi 2,2 + 2,2 + 0,9; chỉ cửa sổ cả bốn cạnh
    assert q["PHAO_CHI"] == pytest.approx(30 + 30 + 5.3 + 5.2, abs=1e-3)


def test_formwork(tiny_takeoff):
    asm, _, q, _ = tiny_takeoff
    f = asm.frame
    tops = {m.column: m.z_bottom + m.thickness for m in f.footings}
    assert q["COP_PHA_COT"] == pytest.approx(sum(2 * (c.bx + c.by) * (WALL_H - tops[c.id]) for c in f.columns),
                                             abs=1e-3)
    assert q["COP_PHA_DAM"] == pytest.approx(
        sum((b.width + 2 * b.built_depth) * b.clear for b in f.beams if b.level == "T1"), abs=1e-3)
    assert q["COP_PHA_SAN"] == pytest.approx(50 + 30 * SLAB, abs=1e-3)
    pads = sum(4 * m.size * m.thickness for m in f.footings)
    ties = sum(2 * b.built_depth * b.clear for b in f.beams if b.level == "mong")
    assert q["COP_PHA_MONG"] == pytest.approx(pads + ties, abs=1e-3)


def test_steel_from_ratios(tiny_takeoff):
    _, _, q, _ = tiny_takeoff
    expected = (q["BT_MONG"] * 90 + q["BT_GIANG"] * 120 + q["BT_COT"] * 160 + q["BT_DAM"] * 150
                + q["BT_SAN"] * 100) / 1000
    assert q["THEP"] == pytest.approx(expected, abs=1e-3)


def test_qto_written_into_ifc_and_rewrite_is_idempotent(tiny_takeoff, tmp_path):
    asm, src, _, measured = tiny_takeoff
    path = tmp_path / "qto.ifc"
    path.write_bytes(src.read_bytes())
    n1 = write_qto(path, measured)
    n2 = write_qto(path, measured)
    assert n1 == n2 > 0
    f = ifcopenshell.open(str(path))
    qtos = [q for q in f.by_type("IfcElementQuantity") if q.MethodOfMeasurement == "bim_agent"]
    assert len(qtos) == n1
    wall = next(e for e in f.by_type("IfcWall"))
    qto = next(r.RelatingPropertyDefinition for r in wall.IsDefinedBy
               if r.RelatingPropertyDefinition.is_a("IfcElementQuantity"))
    vol = next(x.VolumeValue for x in qto.Quantities if x.Name == "NetVolume")
    assert vol == pytest.approx(measured[wall.Tag].volume, abs=1e-6)
    assert [x for x in check(asm.bt, asm=asm, ifc_path=path, groups=["mo_hinh"]) if x.muc == "loi"] == []


def test_villa_roof_tiles_and_ratios(tmp_path):
    bt = load(ROOT / "designs" / "biet-thu-mau.json")
    asm = Assembly(bt).run()
    path = write(asm.model, tmp_path / "villa.ifc")
    items, _ = take_off(asm, path)
    q = {i.ma: i.khoi_luong for i in items}
    # mái chóp một độ dốc: diện tích ngói = diện tích mặt bằng mái / cos(độ dốc); mái trái tựa khối giữa
    # nên cạnh phải không vươn
    plan = (5.4 + 1.6) * (10.2 + 1.6) + (3.2 + 0.8) * (8.8 + 1.6)
    assert q["LOP_NGOI"] == pytest.approx(plan / math.cos(math.radians(35)), rel=1e-3)
    ctx = Context(bt, asm)
    floor = sum(ctx.footprint_area(t.id) for t in bt.tang)
    concrete = sum(q[k] for k in ("BT_MONG", "BT_GIANG", "BT_COT", "BT_DAM", "BT_SAN", "BT_THANG"))
    assert 0.2 < concrete / floor < 0.4
    assert 20 < q["THEP"] * 1000 / floor < 50
    assert all(i.khoi_luong > 0 and i.cach_tinh for i in items)
    assert len({i.ma for i in items}) == len(items)
