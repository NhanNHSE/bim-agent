"""Khu đất có nhiều ngôi nhà đứng riêng: quy chuẩn kiểm từng nhà, điều khoản của cả khu đất thì tính chung."""

from __future__ import annotations

import copy
import json

from backend.design.houses import houses
from backend.paths import DESIGNS
from backend.rules import check
from tests.helpers.designs import bt_of, office


def two_offices(gap: float = 6, **kw) -> dict:
    """Văn phòng thử và bản sao của nó đặt bên phải, cách nhau `gap` mét."""
    d = office(**kw)
    dx = d["khoi"][0]["hcn"]["rong"] + gap
    for muc in ("khoi", "phong", "cua"):
        for x in copy.deepcopy(d[muc]):
            x["id"] += "-N2"
            if "hcn" in x:
                x["hcn"]["x"] += dx
            if "phong" in x:
                x["phong"] += "-N2"
            d[muc].append(x)
    d["khu_dat"]["rong_m"] += dx
    return d


def of(d: dict, ma: str) -> list[str]:
    return [f.thong_diep for f in check(bt_of(d)) if f.ma == ma]


def test_blocks_are_grouped_into_houses():
    one, two = bt_of(office()), bt_of(two_offices())
    assert houses(one) == [one]
    left, right = houses(two)
    assert [k.id for k in left.khoi] == ["K"] and [k.id for k in right.khoi] == ["K-N2"]
    assert {p.id for p in right.phong} == {p.id for p in two.phong if p.id.endswith("-N2")}
    assert {c.phong for c in left.cua} <= {p.id for p in left.phong}
    assert len(houses(bt_of(two_offices(gap=0)))) == 1  # xây liền là một nhà


def test_storeys_and_outdoor_items_follow_their_house():
    d = two_offices()
    d["khoi"][1]["den_tang"] = "T1"
    d["phong"] = [p for p in d["phong"] if not p["id"].endswith("-2-N2")]
    rooms = {p["id"] for p in d["phong"]}
    d["cua"] = [c for c in d["cua"] if c["phong"] in rooms]
    d["bac"] = [{"id": "B1", "hcn": {"x": 45, "y": 4, "rong": 2, "sau": 1}, "huong_xuong": "truoc"}]
    left, right = houses(bt_of(d))
    assert [t.id for t in left.tang] == ["T1", "T2"] and [t.id for t in right.tang] == ["T1"]
    assert (left.bac, [b.id for b in right.bac]) == ([], ["B1"])


def test_one_house_cannot_borrow_the_stairs_of_the_other():
    """Mỗi nhà một cầu thang: đếm chung cả tầng thì tưởng có hai lối ra."""
    d = two_offices(length=60, stair_b=False)
    alone = of(office(length=60, stair_b=False), "so_loi_ra_tang")
    assert alone
    found = of(d, "so_loi_ra_tang")
    assert len(found) == 2 * len(alone)
    assert sum(m.startswith("nhà gồm khối K: ") for m in found) == len(alone)
    assert sum(m.startswith("nhà gồm khối K-N2: ") for m in found) == len(alone)


def test_people_are_not_added_up_across_houses():
    assert not of(office(), "kich_thuoc_loi_ra")
    assert not of(two_offices(), "kich_thuoc_loi_ra")


def test_porch_columns_and_steps_stay_with_their_porch():
    """Nhà bảo vệ đứng gần bậc, cột sảnh hơn cả nhà chính: bậc, cột vẫn là của nhà chính."""
    d = json.loads((DESIGNS / "biet-thu-mau.json").read_text(encoding="utf-8"))
    d["khoi"].append({"id": "NBV", "hcn": {"x": 9.3, "y": 0.5, "rong": 3.6, "sau": 3.0}, "tu_tang": "T1",
                      "den_tang": "T1", "cao_m": 3.0, "nen_m": -0.3})
    villa, guard = houses(bt_of(d))
    assert (guard.cot, guard.bac, guard.ban_cong) == ([], [], [])
    assert (len(villa.cot), len(villa.bac)) == (len(d["cot"]), len(d["bac"]))
