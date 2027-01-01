"""Cầu thang quay về phía có lối vào, vế đi lên nằm bên ít vướng cửa (quyết định 96).

Nhà thử: khối 8 × 8 m (x 1–9, y 1–9), hành lang sâu 2 m chắn một đầu buồng thang rộng 2,7 m, phòng lớn bên cạnh. Bản
soi gương của nó phải dựng ra đúng hình soi gương: bậc, lan can, lỗ sàn.
"""

from __future__ import annotations

import copy

import pytest

from backend.building.assembly.assembler import Assembly
from backend.design.schema import BanThietKe
from backend.rules import check
from backend.rules.base import element_points

TURN = {"truoc": "trai", "sau": "phai"}  # đổi trục x với trục y
FLIP = {"truoc": "sau", "sau": "truoc"}
STAIR_PARTS = ("IfcStair", "IfcRailing", "IfcSlab")


def _hcn(x, y, rong, sau):
    return {"x": x, "y": y, "rong": rong, "sau": sau}


def house(corridor: tuple[str, ...] = ("truoc", "truoc", "truoc"), door: bool = False) -> dict:
    """`corridor`: hành lang ở phía nào của buồng thang, từng tầng. `door`: vào thang qua cửa, không mở thông."""
    ids = [f"T{i + 1}" for i in range(len(corridor))]
    phong, cua = [], []
    for s, side in zip(ids, corridor, strict=True):
        hall, rest = (1, 3) if side == "truoc" else (7, 1)
        phong += [{"id": f"H{s}", "ten": "Hành lang", "tang": s, "loai": "hanh_lang", "hcn": _hcn(1, hall, 8, 2)},
                  {"id": f"P{s}", "ten": "Thang", "tang": s, "loai": "thang", "hcn": _hcn(1, rest, 2.7, 6),
                   **({} if door else {"mo_thong": [f"H{s}"]})},
                  {"id": f"K{s}", "ten": "Phòng lớn", "tang": s, "loai": "lam_viec", "hcn": _hcn(3.7, rest, 5.3, 6)}]
        if door:
            cua.append({"id": f"D{s}", "loai": "cua_di", "mau": "go", "phong": f"H{s}", "canh": FLIP[side],
                        "cach_m": 1.35, "rong_m": 0.9, "cao_m": 2.1})
    return {
        "ten": "nha-thang", "tieu_de": "Nhà thử chân thang", "khu_dat": {"rong_m": 10, "dai_m": 10},
        "tang": [{"id": s, "ten": f"Tầng {i + 1}", "cao_m": 3.3} for i, s in enumerate(ids)],
        "khoi": [{"id": "K", "hcn": _hcn(1, 1, 8, 8), "tu_tang": "T1", "den_tang": ids[-1]}],
        "phong": phong, "cua": cua, "mai": [{"id": "MAI", "hcn": _hcn(1, 1, 8, 8), "tren_tang": ids[-1]}],
    }


def transposed(raw: dict) -> dict:
    """Đổi trục x với trục y: buồng thang chạy ngang, hành lang phía trước thành bên trái."""
    out = copy.deepcopy(raw)
    for item in [*out["khoi"], *out["phong"], *out["mai"]]:
        h = item["hcn"]
        item["hcn"] = _hcn(h["y"], h["x"], h["sau"], h["rong"])
    for c in out["cua"]:
        c["canh"] = TURN[c["canh"]]
    return out


def build(raw: dict) -> Assembly:
    return Assembly(BanThietKe.model_validate(copy.deepcopy(raw))).run()


def _points(asm: Assembly, axis: int, mirrored: bool) -> dict[str, list]:
    """Đỉnh của bậc, lan can, sàn; `mirrored`: soi gương qua giữa nhà (toạ độ 5 trên trục dọc buồng thang)."""
    def point(p):
        q = [round(v, 4) for v in p]
        if mirrored:
            q[axis] = round(10 - p[axis], 4)
        return tuple(q)

    return {e.id: sorted(point(p) for p in element_points(e)) for e in asm.model.elements
            if e.ifc_class in STAIR_PARTS}


@pytest.mark.parametrize("door", [False, True])
@pytest.mark.parametrize("axis", [0, 1])
def test_a_corridor_at_the_other_end_builds_the_mirror_image(axis, door):
    near, far = house(door=door), house(("sau",) * 3, door=door)
    if axis == 0:
        near, far = transposed(near), transposed(far)
    one, two = build(near), build(far)
    assert [st.lay.flip for st in one.stairs.values()] == [False, False]
    assert [st.lay.flip for st in two.stairs.values()] == [True, True]
    assert _points(one, axis, mirrored=True) == _points(two, axis, mirrored=False)
    codes = [sorted((f.ma, f.doi_tuong[:1]) for f in check(BanThietKe.model_validate(r))) for r in (near, far)]
    assert codes[0] == codes[1]


def test_the_end_used_by_more_storeys_wins_and_a_tie_keeps_the_front():
    flips = [{st.lay.flip for st in build(house(c)).stairs.values()} for c in
             (("sau", "truoc", "sau"), ("truoc", "sau", "truoc"), ("truoc", "sau"))]
    assert flips == [{True}, {False}, {False}]  # cả chồng thang chung một đầu


def test_a_door_beside_the_stairs_swaps_the_flights_of_the_mirror_image():
    # cửa phòng lớn ở hông buồng thang, tầng 1, chỗ 3–3,9 m từ chân thang: dưới vế 2 thì đứng được, cạnh vế 1 là bậc
    near = house()
    near["cua"] = [{"id": "DK", "loai": "cua_di", "mau": "go", "phong": "KT1", "canh": "trai", "cach_m": 2.6,
                    "rong_m": 0.9, "cao_m": 2.1}]
    far = copy.deepcopy(near)
    for item in [*far["khoi"], *far["phong"], *far["mai"]]:
        item["hcn"]["x"] = round(10 - item["hcn"]["x"] - item["hcn"]["rong"], 6)
    far["cua"][0]["canh"] = "phai"
    one, two = build(near), build(far)
    assert [(st.lay.flip, st.lay.swap) for st in one.stairs.values()] == [(False, False)] * 2
    assert [(st.lay.flip, st.lay.swap) for st in two.stairs.values()] == [(False, True)] * 2
    assert _points(one, 0, mirrored=True) == _points(two, 0, mirrored=False)
