"""Kiểm trên mô hình 3D: file IFC đúng lược đồ, mọi cấu kiện có hình, mái không xuyên vào khối cao hơn."""

from __future__ import annotations

from backend.building.geometry.mesh import Mesh, clip
from backend.building.model import MeshItem
from backend.design.queries import rect
from backend.rules.base import Context, error, rule

IFC_SKIP_GEOMETRY = ("IfcOpeningElement",)  # lỗ mở được kiểm gián tiếp qua tường chứa nó


@rule("ifc_hop_le", "mo_hinh", "File IFC đúng lược đồ IFC4", "ifc4", can_ifc=True)
def ifc_schema(ctx: Context):
    import ifcopenshell
    import ifcopenshell.validate

    f = ifcopenshell.open(str(ctx.ifc_path))
    log = ifcopenshell.validate.json_logger()
    ifcopenshell.validate.validate(f, log)
    for st in log.statements:
        inst = st.get("instance")
        where = f" ({inst.is_a()} #{inst.id()})" if inst is not None and hasattr(inst, "is_a") else ""
        yield error(f"IFC sai lược đồ{where}: {st['message']}"[:400])


@rule("thieu_hinh", "mo_hinh", "Mọi cấu kiện có hình học đọc được", "ifc4", can_ifc=True)
def ifc_geometry(ctx: Context):
    import ifcopenshell
    import ifcopenshell.geom

    f = ifcopenshell.open(str(ctx.ifc_path))
    products = [e for e in f.by_type("IfcElement") if not any(e.is_a(c) for c in IFC_SKIP_GEOMETRY)]
    for e in products:
        parts = [o for rel in e.IsDecomposedBy for o in rel.RelatedObjects]
        if e.Representation is None and not any(o.Representation is not None for o in parts):  # vách kính: hình ở đố
            yield error(f"{e.is_a()} {e.Name or ''} ({e.Tag or e.GlobalId}) không có hình học", e.Tag or e.GlobalId)
    with_rep = [e for e in products if e.Representation is not None]
    if not with_rep:
        return
    it = ifcopenshell.geom.iterator(ifcopenshell.geom.settings(), f, 2, include=with_rep)
    done: set[int] = set()
    if it.initialize():
        while True:
            done.add(it.get().id)
            if not it.next():
                break
    for e in with_rep:
        if e.id() not in done:
            yield error(f"{e.is_a()} {e.Name or ''} ({e.Tag or e.GlobalId}): không dựng được hình học",
                        e.Tag or e.GlobalId)


@rule("mai_xuyen_khoi", "mo_hinh", "Mái không đâm vào khối nhà cao hơn", "nguyen_tac")
def roof_intrusion(ctx: Context):
    bt = ctx.bt
    eps = 0.02
    for r in bt.mai:
        e = ctx.elements.get(r.id)
        if e is None:
            continue
        meshes = [Mesh([e.to_world(v) for v in it.mesh.verts], list(it.mesh.faces))
                  for it in e.items if isinstance(it, MeshItem)]
        above = bt.storey_index(r.tren_tang) + 1
        for k in bt.khoi:
            if not bt.storey_index(k.tu_tang) <= above <= bt.storey_index(k.den_tang):
                continue
            x0, y0, x1, y1 = rect(k.hcn)
            z0, z1 = bt.elevation(bt.tang[above].id), bt.top(k.den_tang)
            depth = 0.0
            for m in meshes:
                # phần mặt mái nằm hẳn trong hộp của khối (thu vào 2 cm để bỏ qua chỗ chạm mặt tường)
                for axis, value, below in ((0, x0 + eps, False), (0, x1 - eps, True), (1, y0 + eps, False),
                                           (1, y1 - eps, True), (2, z0 + eps, False), (2, z1 - eps, True)):
                    m = clip(m, axis, value, below)
                    if not m.faces:
                        break
                for p in m.verts if m.faces else []:
                    depth = max(depth, min(p[0] - x0, x1 - p[0], p[1] - y0, y1 - p[1]))
            if depth > 0:
                yield error(f"mái {r.id} đâm vào khối {k.id} tới {depth:.2f} m; mái phải dừng ở mặt tường khối cao hơn"
                            .replace(".", ","), r.id, k.id)
