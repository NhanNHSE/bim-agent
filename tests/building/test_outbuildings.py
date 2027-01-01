"""Nhà phụ đứng rời (quyết định 97): khối một tầng có chiều cao, cốt nền riêng, như nhà bảo vệ, nhà xe trên sân."""

from __future__ import annotations

import copy
import json

import pytest

from backend.building.assembly.assembler import Assembly
from backend.building.frame import derive_frame
from backend.design.consistency import consistency
from backend.design.schema import BanThietKe
from backend.paths import DESIGNS
from backend.rules import quick_check

GUARD = {"x": 1.0, "y": 1.0, "rong": 3.6, "sau": 3.0}
SHED = {"x": 1.0, "y": 10.5, "rong": 5.0, "sau": 15.0}  # cách nhà bảo vệ 6,5 m: nhà xe để hở phải cách hơn 6 m


def school(**block) -> dict:
    """Trường học mẫu thêm nhà bảo vệ cao 3 m và nhà xe để hở cao 2,8 m. `block`: sửa khối nhà bảo vệ."""
    d = json.loads((DESIGNS / "truong-hoc-mau.json").read_text(encoding="utf-8"))
    one = {"tu_tang": "T1", "den_tang": "T1"}
    d["khoi"] += [{"id": "NBV", "hcn": GUARD, **one, "cao_m": 3.0, "nen_m": -0.3, **block},
                  {"id": "NXE", "hcn": SHED, **one, "cao_m": 2.8, "nen_m": -0.4, "luoi_cot_m": 5}]
    d["phong"] += [{"id": "BV", "ten": "Phòng bảo vệ", "tang": "T1", "loai": "khac", "hcn": GUARD},
                   {"id": "XE", "ten": "Nhà để xe", "tang": "T1", "loai": "de_xe", "hcn": SHED, "ho": "khong"}]
    d["cua"].append({"id": "DBV", "loai": "cua_di", "mau": "go", "phong": "BV", "canh": "sau", "rong_m": 0.9,
                     "cao_m": 2.1})
    roof = {"kieu": "chop", "doc_deg": 25, "vuon_m": 0.4, "tren_tang": "T1"}
    d["mai"] += [{"id": "MBV", "hcn": GUARD, **roof}, {"id": "MXE", "hcn": SHED, **roof}]
    return d


@pytest.fixture(scope="module")
def asm() -> Assembly:
    return Assembly(BanThietKe.model_validate(school())).run()


def inside(p, h) -> bool:
    return h["x"] - 0.01 <= p[0] <= h["x"] + h["rong"] + 0.01 and h["y"] - 0.01 <= p[1] <= h["y"] + h["sau"] + 0.01


def test_levels_depend_on_where_you_stand():
    bt = BanThietKe.model_validate(school())
    guard, shed, main = (2, 2), (3, 14), (20, 40)
    assert [bt.elevation("T1", p) for p in (guard, shed, main)] == [-0.3, -0.4, 0.0]
    assert [bt.top("T1", p) for p in (guard, shed, main)] == [2.7, 2.4, bt.tang[0].cao_m]
    assert bt.top("T2", guard) == bt.top("T2")  # tầng 2 không có khối thấp


def test_walls_columns_and_roof_stop_at_the_own_height(asm):
    walls = [w.element for w in asm.walls["T1"] if inside(w.a, GUARD) and inside(w.b, GUARD)]
    assert len(walls) == 4
    for w in walls:
        assert w.origin[2] == -0.3
        assert w.origin[2] + w.items[0].depth <= 2.7
    main = [w.element for w in asm.walls["T1"] if w.a[1] > 30]
    assert {w.origin[2] for w in main} == {0.0}


def test_shed_is_open_with_columns_only(asm):
    assert not [w for w in asm.walls["T1"] if inside(w.a, SHED) and inside(w.b, SHED)]
    columns = {c.src for c in asm.frame.columns if inside(c.src, SHED)}
    assert columns == {(x, y) for x in (1.0, 6.0) for y in (10.5, 15.5, 20.5, 25.5)}


def test_nothing_sticks_up_along_the_open_sides(asm):
    """Phào chân tường cao hơn mặt sàn: chạy qua mép để hở thì xe không lăn vào được, người vấp."""
    skirting = [i for e in asm.model.elements if e.id.startswith("PHAO-CHAN") for i in e.items]
    assert skirting
    points = [p for i in skirting for p in i.mesh.verts]
    assert not [p for p in points if inside(p, SHED)]
    assert [p for p in points if inside(p, GUARD)]
    corridor = next(p.hcn for p in asm.bt.phong if p.id == "HLA-1")  # hành lang hở của trường
    mid = corridor.x + corridor.rong / 4
    assert not [p for p in points if abs(p[1] - corridor.y) < 0.1 and abs(p[0] - mid) < 5]


@pytest.mark.parametrize("name", ["biet-thu", "van-phong", "truong-hoc", "chung-cu", "nha-xuong"])
def test_columns_of_the_main_house_ignore_a_detached_block(name):
    """Hàng cột chỉ mượn trong một nhà: thêm hay dời nhà phụ thì cột, dầm nhà chính đứng yên."""
    d = json.loads((DESIGNS / f"{name}-mau.json").read_text(encoding="utf-8"))

    def frame(extra: list[dict]):
        bt = BanThietKe.model_validate({**copy.deepcopy(d), "khoi": [*d["khoi"], *extra]})
        f = derive_frame(bt, 0.22, 0.12)
        return {c.src for c in f.columns if c.src[1] >= 0}, {(b.a, b.b, b.level) for b in f.beams}

    columns, beams = frame([])
    far = {"id": "PHU", "hcn": {"x": 0.37, "y": -9.0, "rong": 3.1, "sau": 2.9}, "tu_tang": "T1", "den_tang": "T1"}
    more_columns, more_beams = frame([far])
    assert more_columns == columns
    assert beams <= more_beams


def test_sample_with_outbuildings_has_no_new_findings():
    def found(d: dict) -> set[tuple[str, str]]:
        data, rules = quick_check(BanThietKe.model_validate(d))
        return {(f.ma, f.thong_diep) for f in [*data, *rules] if f.muc != "goi_y"}

    base = json.loads((DESIGNS / "truong-hoc-mau.json").read_text(encoding="utf-8"))
    assert found(school()) <= found(base)


@pytest.mark.parametrize(("block", "says"), [
    ({"den_tang": "T2"}, "khối một tầng"),
    ({"cao_m": 5.5}, "chiều cao tầng"),
    ({"nen_m": -0.44}, "cao hơn mặt sân"),
    ({"hcn": {"x": 40.0, "y": 14.0, "rong": 3.6, "sau": 3.0}}, "phải đứng rời"),
])
def test_wrong_low_blocks_are_explained(block, says):
    found = [f.thong_diep for f in consistency(BanThietKe.model_validate(school(**block))) if f.ma == "khoi_thap"]
    assert len(found) == 1 and says in found[0]


def test_front_yard_stays_paved_up_to_the_main_house(asm):
    """Sân lát tính tới mặt nhà chính, không dừng ở nhà bảo vệ đứng sát đường."""
    assert asm.model.yard == (0.0, 50.6, 17.0)
    plain = json.loads((DESIGNS / "truong-hoc-mau.json").read_text(encoding="utf-8"))
    assert Assembly(BanThietKe.model_validate(plain)).model.yard is None
