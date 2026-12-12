"""Mô hình 3D cho trình duyệt (đợt 4, bước 4): IFC → glb, mỗi cấu kiện một node mang mã và thông số để bấm xem.

Dùng căn biệt thự mẫu (3 tầng): đọc lại file glb bằng tay (định dạng glTF 2.0 nhị phân) để kiểm cấu trúc.
"""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

import pytest

from bim_agent.build.assemble import assemble
from bim_agent.build.ifc_writer import write
from bim_agent.design.check import load
from bim_agent.web.mo_hinh_3d import tao_glb

ROOT = Path(__file__).resolve().parents[1]


def read_glb(path: Path) -> tuple[dict, bytes]:
    data = path.read_bytes()
    magic, version, length = struct.unpack_from("<4sII", data, 0)
    assert (magic, version, length) == (b"glTF", 2, len(data))
    n_json, kind = struct.unpack_from("<I4s", data, 12)
    assert kind == b"JSON"
    gltf = json.loads(data[20:20 + n_json])
    n_bin, kind = struct.unpack_from("<I4s", data, 20 + n_json)
    assert kind == b"BIN\x00"
    return gltf, data[28 + n_json:28 + n_json + n_bin]


@pytest.fixture(scope="module")
def villa(tmp_path_factory):
    d = tmp_path_factory.mktemp("glb")
    ifc = write(assemble(load(ROOT / "designs" / "biet-thu-mau.json")), d / "v001.ifc")
    return tao_glb(ifc, d / "mo-hinh.glb")


def test_one_node_per_visible_element_with_code_and_storey(villa):
    gltf, _ = read_glb(villa)
    nodes = gltf["nodes"]
    loai = {n["extras"]["loai"] for n in nodes}
    assert {"Tường", "Cửa sổ", "Cửa đi", "Sàn", "Mái"} <= loai
    assert not loai & {"Lỗ mở", "Phòng", "Dầm", "Móng"}  # lỗ mở, khối phòng, khung kết cấu khuất trong tường: bỏ
    assert len({n["name"] for n in nodes}) == len(nodes)  # tên node = mã cấu kiện, không trùng
    storeys = gltf["scenes"][0]["extras"]["tang"]
    assert [t["ten"] for t in storeys] == ["Tầng 1", "Tầng 2", "Tầng 3"]
    assert {n["extras"]["tang"] for n in nodes} <= {t["ten"] for t in storeys}
    assert gltf["scenes"][0]["nodes"] == list(range(len(nodes)))


def test_element_details_read_plainly(villa):
    gltf, _ = read_glb(villa)
    win = next(n for n in gltf["nodes"] if n["extras"]["loai"] == "Cửa sổ")["extras"]
    rows = dict(win["thong_so"])
    assert set(rows) >= {"Rộng × cao", "Bệ cửa"}
    assert re.fullmatch(r"\d+(,\d+)? × \d+(,\d+)? m", rows["Rộng × cao"])
    assert win["ten"] and win["id"] and win["vat_lieu"]
    wall = next(n for n in gltf["nodes"] if n["extras"]["loai"] == "Tường")["extras"]
    assert "Dày" in dict(wall["thong_so"])


def test_geometry_is_y_up_in_metres_with_coloured_materials(villa):
    gltf, blob = read_glb(villa)
    lo = [min(a["min"][i] for a in gltf["accessors"] if "min" in a) for i in range(3)]
    hi = [max(a["max"][i] for a in gltf["accessors"] if "max" in a) for i in range(3)]
    assert -1.0 < lo[1] < 0.5 and 9.0 < hi[1] < 16.0  # cao 3 tầng + mái, trục Y hướng lên
    assert 10 < hi[0] - lo[0] < 25 and 10 < hi[2] - lo[2] < 25  # mặt bằng cỡ 15 × 20 m
    colours = {tuple(m["pbrMetallicRoughness"]["baseColorFactor"][:3]) for m in gltf["materials"]}
    assert len(colours) >= 5  # tường, mái ngói, kính, khung cửa... mỗi thứ một màu
    glass = [m for m in gltf["materials"] if m.get("alphaMode") == "BLEND"]
    assert glass and all(m["pbrMetallicRoughness"]["baseColorFactor"][3] < 1 for m in glass)
    assert sum(v["byteLength"] for v in gltf["bufferViews"]) <= len(blob) == gltf["buffers"][0]["byteLength"]


def test_rerun_gives_the_same_file(villa, tmp_path):
    again = tao_glb(villa.parent / "v001.ifc", tmp_path / "lai.glb")
    assert again.read_bytes() == villa.read_bytes()


def test_exposed_frame_shows_like_in_the_render(tmp_path):
    """Khung tự sinh lộ ra (lo_ra = 1: hàng cột hiên, cột gỗ chùa) phải hiện trên trình xem 3D như trên ảnh render;
    khung khuất trong tường vẫn bỏ."""
    ifc = write(assemble(load(ROOT / "designs" / "chua-mau.json")), tmp_path / "v001.ifc")
    gltf, _ = read_glb(tao_glb(ifc, tmp_path / "mo-hinh.glb"))
    cols = [n["extras"] for n in gltf["nodes"] if n["extras"]["loai"] == "Cột"]
    assert len(cols) >= 8 and all(["Chân cột", "kê chân tảng đá"] in c["thong_so"] for c in cols)
    roof = next(n["extras"] for n in gltf["nodes"] if n["name"] == "MAI-GAC")
    assert ["Số đầu đao", "8"] in roof["thong_so"] and ["Cổ diêm cao", "1,4 m"] in roof["thong_so"]
    assert not [n for n in gltf["nodes"] if n["extras"]["loai"] == "Móng"]


def test_factory_steel_frame_roof_and_crane_read_plainly(tmp_path):
    """Nhà xưởng (đợt 5 bước 5): khung thép, xà gồ, cầu trục lộ ra trong lòng xưởng nên phải hiện trên trình xem 3D,
    kèm tiết diện, cao độ nóc, cửa trời, sức nâng viết kiểu Việt."""
    ifc = write(assemble(load(ROOT / "designs" / "nha-xuong-mau.json")), tmp_path / "v001.ifc")
    gltf, _ = read_glb(tao_glb(ifc, tmp_path / "mo-hinh.glb"))
    by_id = {n["name"]: n["extras"] for n in gltf["nodes"]}
    cols = [e for e in by_id.values() if e["loai"] == "Cột"]
    assert len(cols) >= 48 and all(dict(c["thong_so"])["Tiết diện"].startswith("I") for c in cols)
    assert any(k.startswith("M-XA-XG") for k in by_id) and any(k.startswith("M-XA-KEO") for k in by_id)
    roof = dict(by_id["M-XA"]["thong_so"])
    assert roof["Độ dốc theo %"] == "10 %" and roof["Cửa trời rộng"] == "3 m" and "Cao độ nóc" in roof
    crane = by_id["CT1"]
    assert crane["loai"] == "Cầu trục" and ["Sức nâng", "5 tấn"] in crane["thong_so"]
    assert ["Cao độ mặt ray", "6,5 m"] in crane["thong_so"] and ["Chạy ở nhịp số", "2"] in crane["thong_so"]
