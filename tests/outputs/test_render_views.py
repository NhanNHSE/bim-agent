"""Các góc ảnh render của từng công trình, hướng máy, tên phòng và mặt cắt của ảnh cắt ngang (không cần Blender)."""

from __future__ import annotations

import copy

import pytest

from backend.design.loader import load
from backend.design.schema import BanThietKe
from backend.outputs.render.blender.labels import BIGGEST, fit_label, wrap
from backend.outputs.render.blender.rings import with_holes
from backend.outputs.render.blender.viewpoints import (
    CORNERS,
    corner_azimuth,
    cut_view_angles,
    image_name,
    reading_turn,
)
from backend.outputs.render.views import COMMON_VIEWS, views_of
from backend.paths import ROOT
from tests.helpers.designs import HOUSE


def sample(name: str) -> BanThietKe:
    return load(ROOT / "designs" / f"{name}-mau.json")


def keys(bt: BanThietKe) -> list[str]:
    return [v.key for v in views_of(bt)]


# ───────────────────────── danh sách góc ─────────────────────────


def test_house_has_one_cut_per_storey():
    views = views_of(sample("biet-thu"))
    assert [(v.key, v.title) for v in views] == [
        ("phoi_canh", "Phối cảnh 3/4"), ("tam_mat", "Tầm mắt người đứng trước nhà"),
        ("cat_1", "Cắt ngang tầng 1"), ("cat_2", "Cắt ngang tầng 2"), ("cat_3", "Cắt ngang tầng 3")]
    assert {v.key: len(v.corners) for v in views} == {"phoi_canh": 4, "tam_mat": 1, "cat_1": 4, "cat_2": 4, "cat_3": 4}
    assert views[:2] == list(COMMON_VIEWS)


def test_typical_storeys_are_shot_once_and_the_note_names_the_rest():
    views = {v.key: v for v in views_of(sample("van-phong"))}
    assert list(views)[2:] == ["cat_1", "cat_2", "cat_8", "cat_9"]
    assert views["cat_2"].note == "Tầng 3 đến tầng 7 giống hệt tầng này."
    assert views["cat_9"].title == "Cắt ngang tum kỹ thuật" and views["cat_9"].note == ""
    school = {v.key: v for v in views_of(sample("truong-hoc"))}
    assert school["cat_2"].note == "Tầng 3 giống hệt tầng này."


@pytest.mark.parametrize("name", ["nha-xuong", "chua"])
def test_big_halls_also_get_a_view_from_inside(name):
    assert keys(sample(name))[2] == "ben_trong"


def storeys(change=None) -> BanThietKe:
    """Nhà thử ba tầng, tầng nào cũng có phòng riêng ghi đủ (không dùng tầng điển hình)."""
    d = copy.deepcopy(HOUSE)
    rooms, doors = d["phong"], d.get("cua", [])
    d["tang"] = [{**d["tang"][0], "id": f"T{k}", "ten": f"Tầng {k}"} for k in (1, 2, 3)]
    d["khoi"] = [{**b, "tu_tang": "T1", "den_tang": "T3"} for b in d["khoi"]]
    d["phong"] = [{**p, "id": f"{p['id']}-{k}", "tang": f"T{k}"} for k in (1, 2, 3) for p in rooms]
    d["cua"] = [{**c, "id": f"{c['id']}-{k}", "phong": f"{c['phong']}-{k}"} for k in (1, 2, 3) for c in doors]
    d["mai"] = [{**m, "tang": "T3"} if "tang" in m else m for m in d.get("mai", [])]
    if change:
        change(d)
    return BanThietKe.model_validate(d)


def test_storeys_drawn_alike_by_hand_are_shot_once_too():
    (cut,) = [v for v in views_of(storeys()) if v.key.startswith("cat_")]
    assert cut.key == "cat_1" and cut.note == "Tầng 2 và tầng 3 giống hệt tầng này."


def test_a_different_room_name_or_door_gives_the_storey_its_own_picture():
    def rename(d):
        next(p for p in d["phong"] if p["tang"] == "T2")["ten"] = "Phòng thờ"

    def wider(d):
        next(c for c in d["cua"] if c["phong"].endswith("-3"))["rong_m"] += 0.1

    assert keys(storeys(rename))[2:] == ["cat_1", "cat_2"]
    assert keys(storeys(wider))[2:] == ["cat_1", "cat_3"]


def test_storey_number_in_room_names_does_not_matter():
    def numbered(d):
        for p in d["phong"]:
            p["ten"] += f" T{p['tang'][1]}" if p["id"].startswith("P1") else f" tầng {p['tang'][1]}"

    assert keys(storeys(numbered))[2:] == ["cat_1"]


def test_wall_taken_out_between_two_rooms_makes_a_different_storey():
    def open_up(d):
        a, b = [p for p in d["phong"] if p["tang"] == "T2"][:2]
        a["mo_thong"] = [b["id"]]

    assert keys(storeys(open_up))[2:] == ["cat_1", "cat_2"]


def test_storey_without_rooms_has_no_cut():
    def empty_top(d):
        d["phong"] = [p for p in d["phong"] if p["tang"] != "T3"]
        d["cua"] = [c for c in d["cua"] if not c["phong"].endswith("-3")]

    (cut,) = [v for v in views_of(storeys(empty_top)) if v.key.startswith("cat_")]
    assert cut.note == "Tầng 2 giống hệt tầng này."


# ───────────────────────── hướng máy, tên file ─────────────────────────


def test_corners_go_round_the_house():
    assert [corner_azimuth(-38.0, c) for c in CORNERS] == [-38.0, 38.0, 142.0, -142.0]


def test_deep_plan_is_shot_from_the_side():
    assert cut_view_angles(20, 12) == (-24.0, 58.0)
    assert cut_view_angles(5, 18) == (-66.0, 58.0)


def test_default_corner_keeps_the_plain_file_name():
    assert image_name("cat_1") == image_name("cat_1", "truoc_trai") == "cat_1.png"
    assert image_name("cat_1", "sau_phai") == "cat_1-sau_phai.png"


@pytest.mark.parametrize("azimuth, turn", [(-24, 0), (24, 0), (156, 180), (-156, 180), (-66, 270), (66, 90)])
def test_room_names_read_upright_from_where_the_camera_stands(azimuth, turn):
    assert reading_turn(azimuth) == turn


# ───────────────────────── tên phòng ─────────────────────────


def test_name_is_split_evenly():
    assert wrap("Phòng vệ sinh dùng chung".split(), 2) == ["Phòng vệ sinh", "dùng chung"]


def test_name_stays_on_one_line_when_it_fits_and_wraps_when_narrow():
    assert fit_label("Phòng khách", 6.0, 4.0, 12.0) == (["Phòng khách"], pytest.approx(BIGGEST * 12))
    lines, size = fit_label("Phòng khách", 1.6, 4.0, 12.0)
    assert lines == ["Phòng", "khách"] and 0.15 < size < 0.45


def test_name_too_small_to_read_is_left_out():
    assert fit_label("Hộp kỹ thuật", 0.5, 0.4, 40.0) is None


def test_big_buildings_get_bigger_letters():
    small, big = (fit_label("Sảnh", 9.0, 9.0, span)[1] for span in (12.0, 60.0))
    assert big == pytest.approx(5 * small)


# ───────────────────────── mặt cắt ─────────────────────────


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def test_hole_is_filled_together_with_the_ring_around_it():
    assert with_holes([box(0, 0, 10, 10), box(2, 2, 4, 4), box(20, 0, 30, 10)]) == [[0, 1], [2]]


def test_solid_standing_in_a_hole_is_its_own_group():
    assert with_holes([box(4, 4, 5, 5), box(0, 0, 10, 10), box(2, 2, 8, 8)]) == [[0], [1, 2]]


def test_touching_neighbours_are_not_holes():
    assert with_holes([box(0, 0, 5, 5), box(5, 0, 6, 5), box(0, 5, 5, 6)]) == [[0], [1], [2]]
