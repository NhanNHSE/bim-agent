"""Render thật bằng Blender (chậm, ~25 s). Chạy riêng: pytest -m blender."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from backend.building.assembly.assembler import assemble
from backend.building.ifc_writer import write
from backend.design.loader import load
from backend.outputs.render.runner import render
from backend.paths import ROOT

pytestmark = pytest.mark.blender


def _png_size(path: Path) -> tuple[int, int]:
    head = path.read_bytes()[:24]
    assert head[:8] == b"\x89PNG\r\n\x1a\n", f"{path.name} không phải PNG"
    return struct.unpack(">II", head[16:24])


def test_render_villa(tmp_path: Path) -> None:
    ifc = tmp_path / "model.ifc"
    write(assemble(load(ROOT / "designs" / "biet-thu-mau.json")), ifc)
    outs = render(ifc, width=800, height=500, samples=8, out_dir=tmp_path / "render")
    pngs = {p.stem: p for p in outs if p.suffix == ".png"}
    assert set(pngs) == {"phoi_canh", "tam_mat"}
    for p in pngs.values():
        assert _png_size(p) == (800, 500)
        # ảnh một màu nén còn vài KB; ảnh có nhà, vân vật liệu và bóng đổ nặng hơn nhiều
        assert p.stat().st_size > 150_000, f"{p.name} quá nhỏ, có thể trống"
    glb = ifc.with_suffix(".glb")
    assert glb.exists() and glb.read_bytes()[:4] == b"glTF"
    assert glb.stat().st_size > 500_000


def test_cutaway_leaves_the_scene_as_it_was(tmp_path: Path) -> None:
    """Ảnh cắt ngang khác ảnh ngoài nhà; chụp xong thì ảnh kế tiếp không dính mặt cắt, tên phòng hay màu của nó."""
    ifc = tmp_path / "model.ifc"
    write(assemble(load(ROOT / "designs" / "biet-thu-mau.json")), ifc)

    def shoot(name: str, views: list[str], corner: str = "truoc_trai") -> dict[str, Path]:
        outs = render(ifc, views, width=480, height=300, samples=8, gltf=False, out_dir=tmp_path / name, corner=corner)
        return {p.stem: p for p in outs}

    with_cuts = shoot("co-cat", ["cat_1", "cat_3", "phoi_canh"])
    alone = shoot("rieng", ["phoi_canh"])
    assert list(with_cuts) == ["cat_1", "cat_3", "phoi_canh"]
    assert _difference(with_cuts["phoi_canh"], alone["phoi_canh"]) < 0.5
    assert _difference(with_cuts["cat_1"], with_cuts["phoi_canh"]) > 10
    assert _difference(with_cuts["cat_1"], with_cuts["cat_3"]) > 5
    behind = shoot("phia-sau", ["cat_1"], corner="sau_phai")
    assert list(behind) == ["cat_1-sau_phai"]
    assert _difference(behind["cat_1-sau_phai"], with_cuts["cat_1"]) > 5


def _difference(a: Path, b: Path) -> float:
    """Chênh lệch màu trung bình của hai ảnh (0–255)."""
    import numpy as np
    from matplotlib.image import imread

    return float(np.abs(imread(a)[..., :3] - imread(b)[..., :3]).mean()) * 255
