"""Khối lượng đo từ IFC: đo hình học (measure), lập bảng hạng mục (boq), ghi Qto ngược vào IFC.

    items, measured = take_off(asm, ifc_path)   # bảng khối lượng
    write_qto(ifc_path, measured)               # thêm Qto_*BaseQuantities vào file IFC
"""

from __future__ import annotations

import uuid
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid

from bim_agent.build.assemble import Assembly
from bim_agent.build.ifc_writer import NAMESPACE
from bim_agent.quantities.boq import PHAN, HangMuc, bill, load_coefficients
from bim_agent.quantities.measure import Measured, measure_ifc

__all__ = ["PHAN", "HangMuc", "Measured", "bill", "load_coefficients", "measure_ifc", "take_off", "write_qto"]

METHOD = "bim_agent"


def take_off(asm: Assembly, ifc_path: str | Path) -> tuple[list[HangMuc], dict[str, Measured]]:
    measured = measure_ifc(ifc_path)
    return bill(asm, measured), measured


def _qto_values(m: Measured, e) -> tuple[str, list[tuple[str, str, float]]] | None:
    """(tên bộ Qto, [(loại, tên, giá trị)]) theo lớp IFC; None nếu lớp này không ghi."""
    vol = ("IfcQuantityVolume", "NetVolume", m.volume)
    if m.ifc_class == "IfcWall":
        side = m.face_out if m.predefined == "SOLIDWALL" else m.face_in / 2
        return "Qto_WallBaseQuantities", [vol, ("IfcQuantityArea", "NetSideArea", side)]
    if m.ifc_class == "IfcColumn":
        return "Qto_ColumnBaseQuantities", [vol]
    if m.ifc_class == "IfcBeam":
        return "Qto_BeamBaseQuantities", [vol]
    if m.ifc_class == "IfcFooting":
        return "Qto_FootingBaseQuantities", [vol]
    if m.ifc_class == "IfcSlab":
        return "Qto_SlabBaseQuantities", [vol, ("IfcQuantityArea", "NetArea", m.up)]
    if m.ifc_class == "IfcRoof":
        return "Qto_RoofBaseQuantities", [("IfcQuantityArea", "NetArea", m.up)]
    if m.ifc_class in ("IfcDoor", "IfcWindow") and e.OverallWidth and e.OverallHeight:
        w, h = float(e.OverallWidth), float(e.OverallHeight)
        return f"Qto_{m.ifc_class[3:]}BaseQuantities", [
            ("IfcQuantityLength", "Width", w), ("IfcQuantityLength", "Height", h), ("IfcQuantityArea", "Area", w * h)]
    return None


def write_qto(ifc_path: str | Path, measured: dict[str, Measured]) -> int:
    """Ghi các bộ Qto vào file IFC (thay bộ cũ do bim_agent ghi nếu có). Trả số cấu kiện được ghi."""
    path = Path(ifc_path)
    f = ifcopenshell.open(str(path))
    for q in f.by_type("IfcElementQuantity"):
        if q.MethodOfMeasurement == METHOD:
            for rel in q.DefinesOccurrence or ():
                f.remove(rel)
            for x in q.Quantities:
                f.remove(x)
            f.remove(q)
    kind_attr = {"IfcQuantityVolume": "VolumeValue", "IfcQuantityArea": "AreaValue", "IfcQuantityLength": "LengthValue"}
    by_tag = {e.Tag: e for e in f.by_type("IfcElement") if e.Tag}
    n = 0
    for tag, m in measured.items():
        e = by_tag.get(tag)
        spec = _qto_values(m, e) if e is not None else None
        if spec is None:
            continue
        name, values = spec
        quantities = [f.create_entity(k, Name=qn, **{kind_attr[k]: round(float(v), 6)}) for k, qn, v in values]
        qto = f.create_entity("IfcElementQuantity", GlobalId=_guid(e.GlobalId, "qto"), Name=name,
                              MethodOfMeasurement=METHOD, Quantities=quantities)
        f.create_entity("IfcRelDefinesByProperties", GlobalId=_guid(e.GlobalId, "qto-rel"), RelatedObjects=[e],
                        RelatingPropertyDefinition=qto)
        n += 1
    f.write(str(path))
    return n


def _guid(base: str, key: str) -> str:
    return ifcopenshell.guid.compress(uuid.uuid5(NAMESPACE, f"{base}/{key}").hex)
