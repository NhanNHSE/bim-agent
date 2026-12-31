"""Bậc tam cấp dẫn lên sàn, lan can sảnh chừa lối lên, góc phối cảnh theo hình dáng nhà, cây chỉ trồng ngoài lô đất."""

from __future__ import annotations

import copy
import math

import pytest

from backend import rules
from backend.building.assembly.assembler import Assembly
from backend.building.assembly.spans import cut_runs
from backend.building.model import MeshItem
from backend.design.schema import BanThietKe
from backend.outputs.render.blender.viewpoints import AZIMUTH, ELEVATION, tree_spots, view_angles
from tests.helpers.designs import HOUSE


def H(x, y, w, d):
    return {"x": x, "y": y, "rong": w, "sau": d}


def house(bac=None, sanh=None) -> BanThietKe:
    """Nhà ở x 2–10, y 2–8; cửa chính mặt trước."""
    d = copy.deepcopy(HOUSE)
    d["bac"] = [{"id": "B", "hcn": bac, "huong_xuong": "truoc"}] if bac else []
    d["ban_cong"] = [{"id": "S", "ten": "Sảnh", "tang": "T1", "lan_can": "con_tien", **sanh}] if sanh else []
    return BanThietKe.model_validate(d)


def step_errors(bt) -> list[str]:
    return [f.thong_diep for f in rules.check(bt) if f.ma == "bac_len_san"]


def test_steps_against_the_house_are_fine():
    assert step_errors(house(bac=H(3, 1, 2, 1))) == []


def test_steps_in_the_yard_are_an_error():
    (msg,) = step_errors(house(bac=H(3, 0, 2, 1)))  # đỉnh bậc y = 1, nhà bắt đầu ở y = 2
    assert "không dẫn lên sàn nào" in msg


def test_porch_fills_the_gap():
    assert step_errors(house(bac=H(3, 0, 2, 0.8), sanh={"hcn": H(2.5, 0.8, 3, 1.2)})) == []


def test_steps_wider_than_the_porch_are_an_error():
    assert step_errors(house(bac=H(2, 0, 8, 0.8), sanh={"hcn": H(2.5, 0.8, 3, 1.2)}))


def rail_points(bt):
    e = next(e for e in Assembly(bt).run().model.elements if e.id == "S-LC")
    return [e.to_world(v) for it in e.items if isinstance(it, MeshItem) for v in it.mesh.verts], e


def test_porch_railing_leaves_the_steps_open():
    sanh = {"hcn": H(2.5, 0.8, 5, 1.2)}
    closed, whole = rail_points(house(sanh=sanh))
    opened, cut = rail_points(house(bac=H(4, 0, 2, 0.8), sanh=sanh))
    assert any(4.2 < x < 5.8 and y < 1.1 for x, y, _ in closed)
    assert not any(4.2 < x < 5.8 and y < 1.1 for x, y, _ in opened)
    assert whole.props["dai_m"] - cut.props["dai_m"] == pytest.approx(2.0, abs=1e-3)


def test_cut_keeps_corners_and_drops_crumbs():
    path = [(0.0, 2.0), (0.0, 0.0), (5.0, 0.0), (5.0, 2.0)]
    assert cut_runs([path], (1.0, -0.1), (3.0, -0.1), 0.2) == [
        [(0.0, 2.0), (0.0, 0.0), (1.0, 0.0)], [(3.0, 0.0), (5.0, 0.0), (5.0, 2.0)]]
    assert cut_runs([path[::-1]], (1.0, -0.1), (3.0, -0.1), 0.2) == [
        [(5.0, 2.0), (5.0, 0.0), (3.0, 0.0)], [(1.0, 0.0), (0.0, 0.0), (0.0, 2.0)]]
    assert cut_runs([[(0.0, 0.0), (5.0, 0.0)]], (0.2, 0.0), (5.0, 0.0), 0.2) == []  # mẩu 0,2 m bỏ
    assert cut_runs([path], (1.0, -1.0), (3.0, -1.0), 0.2) == [path]  # bậc không áp sát thì giữ nguyên


def test_camera_turns_to_the_facade_of_narrow_houses_only():
    assert view_angles(11.8, 10.2) == (AZIMUTH, ELEVATION)
    assert view_angles(72, 96) == view_angles(20, 80) == (AZIMUTH, ELEVATION)
    az, el = view_angles(4.6, 18.5)
    assert AZIMUTH < az <= -18 and el < ELEVATION
    a = math.radians(-az)
    assert 18.5 * math.sin(a) <= 1.45 * 4.6 * math.cos(a)  # tường hông không lấn át mặt tiền


def test_trees_stay_outside_the_site():
    spots = tree_spots(15, 20)
    assert len(spots) > 20 and spots == tree_spots(15, 20)  # chạy lại ra cùng ảnh
    assert not any(-2 < x < 17 and -9 < y < 22 for x, y, *_ in spots)
