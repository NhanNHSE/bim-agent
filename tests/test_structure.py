"""Khung BTCT sơ bộ tự sinh từ khối nhà."""

from pathlib import Path

import pytest

from bim_agent.design.check import load
from bim_agent.design.schema import BanThietKe
from bim_agent.structure.frame import FrameRules, beam_depth, derive_frame

ROOT = Path(__file__).resolve().parents[1]
VILLA = ROOT / "designs" / "biet-thu-mau.json"
T = 0.22
SLAB = 0.12


def design(khoi, tang=(("T1", 3.6), ("T2", 3.3)), cot=()):
    return BanThietKe.model_validate({
        "khuon": "ban-thiet-ke/1", "ten": "thu", "tieu_de": "Thử", "mo_ta": "",
        "khu_dat": {"rong_m": 30, "dai_m": 30},
        "tang": [{"id": i, "ten": i, "cao_m": h} for i, h in tang],
        "khoi": [{"id": k, "hcn": {"x": x, "y": y, "rong": w, "sau": d}, "tu_tang": a, "den_tang": b}
                 for k, (x, y, w, d, a, b) in khoi.items()],
        "phong": [{"id": "P1", "ten": "Phòng", "tang": tang[0][0], "loai": "khac",
                   "hcn": {"x": x, "y": y, "rong": w, "sau": d}}
                  for x, y, w, d, *_ in list(khoi.values())[:1]],
        "cua": [],
        "cot": [{"id": c, "x": x, "y": y, "tang": s} for c, (x, y, s) in cot.items()] if cot else [],
    })


def test_single_block_grid():
    f = derive_frame(design({"A": (0, 0, 5, 10, "T1", "T2")}), T, SLAB)
    # cạnh dài 10 m chia 3 nhịp (≤ 4,5 m) → 4 cột mỗi bên
    assert len(f.columns) == 8
    xs = sorted({c.x for c in f.columns})
    ys = sorted({c.y for c in f.columns})
    assert xs == [0.11, 4.89]  # lùi vào nửa bề dày tường
    assert ys == pytest.approx([0.11, 10 / 3, 20 / 3, 9.89])
    assert all(c.storeys == ("T1", "T2") and c.grounded for c in f.columns)
    assert all((c.bx, c.by) == (T, T) for c in f.columns)  # 2 tầng → cột 220×220
    # mỗi cao độ: 2 dầm cạnh ngắn + 6 dầm cạnh dài + 2 dầm ngang; cộng giằng móng
    for level in ("T1", "T2", "mong"):
        assert len([b for b in f.beams if b.level == level]) == 10
    cross = [b for b in f.beams if b.kind == "ngang"]
    assert {round(b.span, 3) for b in cross} == {4.78}
    assert all(b.depth == 0.40 and b.built_depth == pytest.approx(0.28) for b in cross)
    assert len(f.footings) == 8 and {m.size for m in f.footings} == {1.2}
    assert len([p for p in f.panels if p.level == "T1"]) == 3


def test_beam_tops_sit_under_slabs():
    f = derive_frame(design({"A": (0, 0, 5, 10, "T1", "T2")}), T, SLAB)
    assert {b.z_top for b in f.beams if b.level == "T1"} == {3.48}
    assert {b.z_top for b in f.beams if b.level == "T2"} == {6.78}
    assert {b.z_top for b in f.beams if b.level == "mong"} == {-0.45}


def test_beam_clear_length_is_face_to_face():
    f = derive_frame(design({"A": (0, 0, 5, 10, "T1", "T1")}, tang=(("T1", 3.6),)), T, SLAB)
    short = [b for b in f.beams if b.level == "T1" and abs(b.a[1] - b.b[1]) < 1e-9 and b.kind == "bien"]
    assert all(b.clear == pytest.approx(b.span - T) for b in short)


def test_shared_edge_has_one_line_of_columns_and_beams():
    # khối A cao 3 tầng, khối B thấp 2 tầng nằm sát bên trái A
    bt = design({"A": (4, 0, 5, 9, "T1", "T3"), "B": (0, 2, 4, 7, "T1", "T2")},
                tang=(("T1", 3.6), ("T2", 3.3), ("T3", 3.3)))
    f = derive_frame(bt, T, SLAB)
    shared = [c for c in f.columns if abs(c.src[0] - 4) < 1e-9]
    # cột trên cạnh chung lùi vào khối cao hơn (A), nên ở tầng 3 vẫn nằm trong tường của A
    assert shared and all(c.x == pytest.approx(4.11) for c in shared)
    assert all(c.storeys == ("T1", "T2", "T3") for c in shared)
    on_shared = [b for b in f.beams if b.level == "T1" and abs(b.a[0] - b.b[0]) < 1e-9
                 and abs(b.a[0] - 4.11) < 1e-9]
    lines = {b.a[0] for b in f.beams if b.level == "T1" and abs(b.a[0] - b.b[0]) < 1e-9 and 3.5 < b.a[0] < 4.5}
    assert on_shared and lines == {4.11}
    # B dùng lại đường chia của A khi rơi vào cạnh của B
    a_rows = {c.src[1] for c in f.columns if abs(c.src[0] - 9) < 1e-9}
    b_rows = {c.src[1] for c in f.columns if abs(c.src[0]) < 1e-9}
    assert b_rows - {2.0, 9.0} <= a_rows


def test_three_storey_columns_are_bigger():
    bt = design({"A": (0, 0, 5, 9, "T1", "T3")}, tang=(("T1", 3.6), ("T2", 3.3), ("T3", 3.3)))
    f = derive_frame(bt, T, SLAB)
    assert {tuple(sorted((c.bx, c.by))) for c in f.columns} == {(0.22, 0.30)}
    assert {m.size for m in f.footings} == {1.4}


def test_block_starting_upstairs_has_unsupported_columns():
    bt = design({"A": (0, 0, 5, 8, "T1", "T2"), "B": (5, 0, 3, 4, "T2", "T2")})
    f = derive_frame(bt, T, SLAB)
    hanging = [c for c in f.columns if not c.grounded]
    assert hanging and all(c.storeys == ("T2",) for c in hanging)
    assert {m.column for m in f.footings}.isdisjoint({c.id for c in hanging})


def test_declared_round_columns_get_footings():
    bt = design({"A": (0, 2, 5, 8, "T1", "T2")}, cot={"COT-1": (1.0, 1.0, "T1")})
    f = derive_frame(bt, T, SLAB)
    c = f.column("COT-1")
    assert c.round and c.grounded
    assert "M-COT-1" in {m.id for m in f.footings}


def test_beam_depth_rule():
    r = FrameRules()
    assert beam_depth(3.0, r) == 0.30
    assert beam_depth(5.4, r) == 0.45
    assert beam_depth(6.0, r) == 0.50


def test_villa_frame_is_deterministic_and_continuous():
    bt = load(VILLA)
    f1, f2 = derive_frame(bt, T, SLAB), derive_frame(bt, T, SLAB)
    assert f1 == f2
    assert all(c.grounded and not c.unsupported for c in f1.columns)
    assert max(b.span for b in f1.beams) <= 6.0
    ids = [x.id for x in f1.columns + f1.beams + f1.footings + f1.panels]
    assert len(ids) == len(set(ids))
