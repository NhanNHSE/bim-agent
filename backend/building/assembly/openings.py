"""Cửa đi, cửa sổ: khoét lỗ trên tường (hoặc lắp vào vách kính), lắp cánh cửa, phào quanh cửa."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from backend.building import facade
from backend.building.assembly.records import WallRef
from backend.building.assembly.spans import EPS
from backend.building.geometry.mesh import P2, Frame
from backend.building.geometry.plan import polyline_length
from backend.building.library import door_shapes
from backend.building.model import Element, Extrusion, MeshItem, Opening
from backend.design.schema import Cua, Phong

if TYPE_CHECKING:
    from backend.building.assembly.assembler import Assembly

def add_opening(asm: Assembly, c: Cua) -> None:
    p = asm.rooms[c.phong]
    ref, centre = asm.find_wall(p, c)
    if ref is None and add_glass_door(asm, c, p, centre):
        return
    if ref is None:
        asm.finding("loi", "khong_co_tuong", f"cửa {c.id}: cạnh {c.canh} của phòng {p.id} không có tường "
                     "đủ dài ở vị trí này", c.id)
        return
    u = ref.u
    left = (-u[1], u[0])
    if ref.kind == "ngoai":
        base = centre
    else:
        base = (centre[0] - left[0] * ref.t / 2, centre[1] - left[1] * ref.t / 2)
    z = asm.bt.elevation(p.tang, p.hcn.centre) + c.sill
    origin = (round(base[0], 6), round(base[1], 6), round(z, 6))
    if c.loai == "cua_so":
        kind, ratio = "kinh", door_shapes.WINDOW_TEMPLATES[c.mau]
    else:
        kind, ratio = door_shapes.DOOR_TEMPLATES[c.mau]
    storefront = c.mau == "mat_kinh"
    rise = door_shapes.rise_of(c.rong_m, ratio)
    rise = min(rise, c.cao_m - 0.3)
    outline = door_shapes.opening_outline(c.rong_m, c.cao_m, rise)
    void = Opening(f"{c.id}-LO", origin, u, [Extrusion(
        outline, ref.t + 0.1, "", Frame((0.0, ref.t + 0.05, 0.0), (1.0, 0.0, 0.0), (0.0, 0.0, 1.0)))])
    host = cut_wall_layers(asm, ref, void, z, z + c.cao_m, centre, c.rong_m)
    if c.mau == "buc_ban":
        parts = door_shapes.panel_door(c.rong_m, c.cao_m, ref.t, exterior=ref.kind == "ngoai")
    elif kind == "cuon":
        parts = door_shapes.roller_door(c.rong_m, c.cao_m, ref.t)
    elif kind == "go":
        parts = door_shapes.wood_door(c.rong_m, c.cao_m, rise, ref.t, exterior=ref.kind == "ngoai")
    elif kind == "thep":
        parts = door_shapes.lift_door(c.rong_m, c.cao_m, ref.t)
    elif storefront:
        parts = door_shapes.storefront(c.rong_m, c.cao_m, setback=0.05 if ref.kind == "ngoai" else (ref.t - 0.1) / 2)
    else:
        setback = 0.05 if ref.kind == "ngoai" else (ref.t - 0.07) / 2
        parts = door_shapes.glazed_unit(c.rong_m, c.cao_m, rise, setback=setback)
    cls = "IfcWindow" if c.loai == "cua_so" else "IfcDoor"
    name = {"IfcWindow": "Cửa sổ", "IfcDoor": "Cửa đi"}[cls] + (" vòm" if rise > 0 else "")
    name = {"thep": "Cửa thang máy"}.get(kind, "Vách kính" if storefront else name)
    name = "Cửa bức bàn" if c.mau == "buc_ban" else "Cửa cuốn thép" if kind == "cuon" else name
    main = {"kinh": "khung_cua", "thep": "thang_may", "cuon": "cua_cuon"}.get(kind, "canh_cua")
    asm.add(Element(
        id=c.id, ifc_class=cls, predefined="WINDOW" if cls == "IfcWindow" else "DOOR", name=name,
        storey=p.tang, material=asm.m(main), origin=origin, xdir=u, fills=void.id,
        items=[MeshItem(mesh, asm.m(role)) for mesh, role in parts],
        props={"rong_m": c.rong_m, "cao_m": c.cao_m, "be_cua_m": c.sill, "mau": c.mau,
               "tuong": host.id, "tuong_bao": int(ref.kind == "ngoai")},
    ))
    if ref.kind == "ngoai" and "chi_cua" in asm.st.profiles and kind not in ("thep", "cuon") and not storefront:
        sur = door_shapes.surround(c.rong_m, c.cao_m, rise, asm.st.profiles["chi_cua"], sill=c.loai == "cua_so")
        # chỉ chạy quanh lỗ trừ cạnh dưới; cửa sổ có thêm bậu dưới
        run = polyline_length(outline, closed=True) - (0.0 if c.loai == "cua_so" else c.rong_m)
        asm.add(Element(
            id=f"CHI-{c.id}", ifc_class="IfcCovering", predefined="MOLDING", name="Phào chỉ quanh cửa",
            storey=p.tang, material=asm.m("phao"), origin=origin, xdir=u,
            items=[MeshItem(mesh, asm.m(role)) for mesh, role in sur], props={"dai_m": round(run, 3)},
        ))


def cut_wall_layers(asm: Assembly, ref: WallRef, void: Opening, z0: float, z1: float, centre: P2,
                    width: float) -> Element:
    """Khoét lỗ cửa qua mọi lớp tường mà cửa cắt qua (chân gạch, tôn ốp); trả về lớp mà cửa lấp vào."""
    layers = ref.parts or [(ref.element, -math.inf, math.inf)]
    hit = [e for e, a, b in layers if min(z1, b) - max(z0, a) > EPS] or [layers[0][0]]
    for j, e in enumerate(hit):
        e.openings.append(void if j == 0 else Opening(f"{void.id}{j + 1}", void.origin, void.xdir, void.items))
    u = ref.u
    d = (centre[0] - ref.a[0]) * u[0] + (centre[1] - ref.a[1]) * u[1]
    for cl in asm.clads:
        if cl.element in hit:
            cl.opens.append((d - width / 2, d + width / 2, z0, z1))
    return hit[0]


def add_glass_door(asm: Assembly, c: Cua, p: Phong, centre: P2) -> bool:
    """Cửa đi nằm trên một đoạn vách kính treo: lắp khung cửa kính thẳng vào vách (không khoét tường)."""
    if c.loai != "cua_di":
        return False
    for run in asm.glass_runs.get(p.tang, []):
        u = run.u
        d = (centre[0] - run.a[0]) * u[0] + (centre[1] - run.a[1]) * u[1]
        off = -(centre[0] - run.a[0]) * u[1] + (centre[1] - run.a[1]) * u[0]
        if abs(off) > EPS or not (c.rong_m / 2 + 0.05 <= d + EPS and d + c.rong_m / 2 + 0.05 <= run.length + EPS):
            continue
        top = c.sill + c.cao_m
        height = asm.bt.top(p.tang, p.hcn.centre) - asm.bt.elevation(p.tang, p.hcn.centre)
        room = height - facade.SPANDREL - facade.TRANSOM
        if top > room + EPS:
            asm.finding("loi", "cua_qua_cao", f"cửa {c.id} cao tới {top:g} m, vượt phần kính của vách kính "
                         f"{run.vach} (tối đa {room:g} m trên sàn)".replace(".", ","), c.id)
            return True
        run.doors.append((round(d - c.rong_m / 2, 6), round(d + c.rong_m / 2, 6), round(top, 6)))
        z = asm.bt.elevation(p.tang, p.hcn.centre) + c.sill
        parts = door_shapes.glazed_unit(c.rong_m, c.cao_m, 0.0, setback=-facade.DOOR_SETBACK)
        asm.add(Element(
            id=c.id, ifc_class="IfcDoor", predefined="DOOR", name="Cửa đi kính", storey=p.tang,
            material=asm.m("khung_vach"), origin=(round(centre[0], 6), round(centre[1], 6), round(z, 6)), xdir=u,
            items=[MeshItem(mesh, asm.m("khung_vach" if role == "khung_cua" else role)) for mesh, role in parts],
            props={"rong_m": c.rong_m, "cao_m": c.cao_m, "be_cua_m": c.sill, "mau": c.mau, "vach_kinh": run.vach,
                   "tuong_bao": 1},
        ))
        return True
    return False
