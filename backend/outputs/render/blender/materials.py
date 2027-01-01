"""Vật liệu Blender theo bảng vật liệu của thư viện: màu, độ nhám, kính, ảnh vân PBR, tôn sóng."""

from __future__ import annotations

import json
import math
from pathlib import Path

import bpy
from settings import ARGS

MATERIALS: dict = json.loads(Path(ARGS["materials"]).read_text(encoding="utf-8"))
TEXTURES = Path(ARGS["textures"]) if ARGS.get("textures") else None
_cache: dict[str, bpy.types.Material] = {}


def srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def hex_rgb(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    return tuple(srgb_to_linear(int(h[i : i + 2], 16) / 255) for i in (0, 2, 4))


def material(key: str) -> bpy.types.Material:
    """Vật liệu tên `key` trong bảng của thư viện; dựng một lần."""
    if key not in _cache:
        _cache[key] = build_material(key, MATERIALS.get(key, {"mau": "#CCCCCC", "nham": 0.8}))
    return _cache[key]


def build_material(name: str, spec: dict) -> bpy.types.Material:
    m = bpy.data.materials.new(name)
    graph = NodeGraph(m.node_tree)
    bsdf = graph.surface
    rgb = hex_rgb(spec["mau"])
    bsdf.inputs["Base Color"].default_value = (*rgb, 1.0)
    bsdf.inputs["Roughness"].default_value = spec.get("nham", 0.8)
    tr = spec.get("trong_suot", 0.0)
    if tr > 0:  # kính ban ngày: tối, phản chiếu trời, chỉ hơi thấy bên trong
        bsdf.inputs["IOR"].default_value = 1.52
        bsdf.inputs["Alpha"].default_value = 1.0 - tr * 0.35
        if hasattr(m, "surface_render_method"):
            m.surface_render_method = "BLENDED"
        if tr >= 1.0 and hasattr(m, "use_transparent_shadow"):  # vách kính: nắng lọt vào, thấy sàn và cột bên trong
            m.use_transparent_shadow = True
    tex = TEXTURES / spec["van"] if TEXTURES and spec.get("van") else None
    if tex is not None and (tex / "Color.jpg").exists():
        _add_texture(graph, tex, spec, rgb)
    elif spec.get("song_m"):
        _add_corrugation(graph, float(spec["song_m"]))
    return m


class NodeGraph:
    """Nối các nút của một vật liệu. Đầu vào của mỗi phép là số/bộ số (hằng) hoặc đầu ra của nút khác."""

    def __init__(self, tree):
        self.tree = tree
        self.surface = tree.nodes.get("Principled BSDF")

    def node(self, kind: str, **attrs):
        n = self.tree.nodes.new(kind)
        for key, value in attrs.items():
            setattr(n, key, value)
        return n

    def connect(self, value, socket) -> None:
        if isinstance(value, bpy.types.NodeSocket):
            self.tree.links.new(value, socket)
        else:
            socket.default_value = value

    def vector(self, operation: str, a, b=None):
        n = self.node("ShaderNodeVectorMath", operation=operation)
        self.connect(a, n.inputs[0])
        if b is not None:
            self.connect(b, n.inputs["Scale"] if operation == "SCALE" else n.inputs[1])
        return n.outputs["Value"] if operation == "DOT_PRODUCT" else n.outputs[0]

    def math(self, operation: str, a, b=None):
        n = self.node("ShaderNodeMath", operation=operation)
        self.connect(a, n.inputs[0])
        if b is not None:
            self.connect(b, n.inputs[1])
        return n.outputs[0]

    def bump(self, height, strength: float, distance: float) -> None:
        """Làm gồ ghề bề mặt theo `height`."""
        n = self.node("ShaderNodeBump")
        n.inputs["Strength"].default_value = strength
        n.inputs["Distance"].default_value = distance
        self.connect(height, n.inputs["Height"])
        self.connect(n.outputs["Normal"], self.surface.inputs["Normal"])

    def slope_axes(self, geo):
        """(hướng xuôi dốc nằm ngang, toạ độ ngang dốc) của mặt tấm."""
        downhill = self.vector("NORMALIZE", self.vector("MULTIPLY", geo.outputs["Normal"], (1.0, 1.0, 0.0)))
        across = self.vector("CROSS_PRODUCT", downhill, (0.0, 0.0, 1.0))
        return downhill, self.vector("DOT_PRODUCT", geo.outputs["Position"], across)


def tile_material() -> bpy.types.Material:
    """Gạch lát trong nhà 60 × 60 cm màu kem, đúng loại mà bảng khối lượng tính."""
    m = build_material("gach_trong_nha", {"mau": "#DDD3C1", "nham": 0.45})
    graph = NodeGraph(m.node_tree)
    brick = graph.node("ShaderNodeTexBrick", offset=0.0, squash=1.0)
    for name, value in (("Scale", 1.0), ("Brick Width", 0.6), ("Row Height", 0.6), ("Mortar Size", 0.006),
                        ("Mortar Smooth", 0.0), ("Bias", 0.0)):
        brick.inputs[name].default_value = value
    for name, colour in (("Color1", "#CFC4B0"), ("Color2", "#C8BCA6"), ("Mortar", "#9C917E")):
        brick.inputs[name].default_value = (*hex_rgb(colour), 1.0)
    graph.connect(graph.node("ShaderNodeNewGeometry").outputs["Position"], brick.inputs["Vector"])
    graph.connect(brick.outputs["Color"], graph.surface.inputs["Base Color"])
    return m


def _add_corrugation(graph: NodeGraph, pitch: float) -> None:
    """Tôn sóng không cần ảnh: gồ ghề hình sin theo phương ngang trên mặt tấm (trục cắt giữa mặt tấm và mặt phẳng
    ngang). Mái dốc: sóng chạy xuôi dốc; tường đứng: sóng chạy dọc chiều cao."""
    _, across = graph.slope_axes(graph.node("ShaderNodeNewGeometry"))
    sine = graph.math("SINE", graph.math("MULTIPLY", across, 2 * math.pi / pitch))
    clamp = graph.node("ShaderNodeClamp")  # sóng vuông vức hơn hình sin: nhân rồi kẹp
    clamp.inputs["Min"].default_value = -1.0
    clamp.inputs["Max"].default_value = 1.0
    graph.connect(graph.math("MULTIPLY", sine, 2.0), clamp.inputs["Value"])
    graph.bump(clamp.outputs[0], strength=0.6, distance=0.015)


def _roof_coords(graph: NodeGraph, geo):
    """Toạ độ trải phẳng trên mặt mái dốc: ngang dốc và dài theo dốc, để viên ngói không bị kéo dãn."""
    downhill, across = graph.slope_axes(geo)
    level = graph.vector("DOT_PRODUCT", geo.outputs["Position"], downhill)
    normal = graph.node("ShaderNodeSeparateXYZ")
    graph.connect(geo.outputs["Normal"], normal.inputs[0])
    coords = graph.node("ShaderNodeCombineXYZ")
    graph.connect(across, coords.inputs["X"])
    graph.connect(graph.math("DIVIDE", level, graph.math("MAXIMUM", normal.outputs["Z"], 0.2)), coords.inputs["Y"])
    return coords.outputs[0]


def _add_texture(graph: NodeGraph, folder: Path, spec: dict, rgb) -> None:
    """Ảnh vân PBR không cần UV: chiếu hộp theo toạ độ thế giới, hoặc trải dọc dốc mái."""
    geo = graph.node("ShaderNodeNewGeometry")
    on_roof = spec.get("anh_xa") == "mai"
    coords = graph.vector("SCALE", _roof_coords(graph, geo) if on_roof else geo.outputs["Position"],
                          1.0 / float(spec.get("co_van_m", 1.0)))
    bsdf = graph.surface

    def image(kind: str, colour: bool = False):
        n = graph.node("ShaderNodeTexImage", projection="FLAT" if on_roof else "BOX", projection_blend=0.3)
        n.image = bpy.data.images.load(str(folder / f"{kind}.jpg"), check_existing=True)
        if not colour:
            n.image.colorspace_settings.name = "Non-Color"
        graph.connect(coords, n.inputs["Vector"])
        return n.outputs["Color"]

    tint = graph.node("ShaderNodeMix", data_type="RGBA", blend_type="MULTIPLY")
    tint.inputs["Factor"].default_value = float(spec.get("nhuom", 0.0))
    graph.connect(image("Color", colour=True), tint.inputs["A"])
    tint.inputs["B"].default_value = (*rgb, 1.0)
    graph.connect(tint.outputs["Result"], bsdf.inputs["Base Color"])
    rough = graph.node("ShaderNodeMix", data_type="FLOAT")
    rough.inputs["Factor"].default_value = 0.5
    graph.connect(image("Roughness"), rough.inputs["A"])
    rough.inputs["B"].default_value = float(spec.get("nham", 0.8))
    graph.connect(rough.outputs["Result"], bsdf.inputs["Roughness"])
    if spec.get("loi", 0) > 0 and (folder / "Displacement.jpg").exists():
        graph.bump(image("Displacement"), strength=float(spec["loi"]), distance=0.02)


def vary_brightness(m: bpy.types.Material) -> None:
    """Chỗ đậm chỗ nhạt theo mảng lớn (thảm cỏ), đỡ thấy ảnh vân lặp lại."""
    graph = NodeGraph(m.node_tree)
    base = graph.surface.inputs["Base Color"]
    if not base.links:
        return
    source = base.links[0].from_socket
    noise = graph.node("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 0.11
    noise.inputs["Detail"].default_value = 5.0
    graph.connect(graph.node("ShaderNodeNewGeometry").outputs["Position"], noise.inputs["Vector"])
    level = graph.node("ShaderNodeMapRange")
    level.inputs["From Min"].default_value, level.inputs["From Max"].default_value = 0.3, 0.7
    level.inputs["To Min"].default_value, level.inputs["To Max"].default_value = 0.7, 1.15
    graph.connect(noise.outputs[0], level.inputs["Value"])
    graph.connect(graph.vector("SCALE", source, level.outputs["Result"]), base)
