"""Mô hình trung gian → file IFC4 (đơn vị mét). Tất định: GUID băm từ tên, header có dấu thời gian cố định."""

from __future__ import annotations

import uuid
from pathlib import Path

import ifcopenshell
import ifcopenshell.guid

from backend.building.geometry.mesh import Frame
from backend.building.model import Element, Extrusion, Item, MeshItem, Model

FIXED_TIME = "2026-01-01T00:00:00"
NAMESPACE = uuid.UUID("6f1d2c3e-0b7a-4c55-9a51-62b1a3c0de01")
PSET = "BimAgent_ThongSo"
PSET_STRUCTURE = "BimAgent_KetCau"  # cấu kiện của khung tự sinh; render bỏ qua vì nằm khuất trong tường


def stable_guid(model_name: str, key: str) -> str:
    """GUID tất định: băm tên mô hình và khoá (vd 'storey/T1', 'el/<id>')."""
    return ifcopenshell.guid.compress(uuid.uuid5(NAMESPACE, f"{model_name}/{key}").hex)


def write(model: Model, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    f = to_ifc(model)
    f.header.file_name.name = path.name
    f.write(str(path))
    return path


def to_ifc(model: Model) -> ifcopenshell.file:
    return _Writer(model).run()


class _Writer:
    def __init__(self, model: Model):
        self.model = model
        self.f = ifcopenshell.file(schema="IFC4")
        self.f.header.file_name.time_stamp = FIXED_TIME
        self.f.header.file_name.organization = ("bim-agent",)
        self.styles: dict[str, ifcopenshell.entity_instance] = {}

    def guid(self, key: str) -> str:
        return stable_guid(self.model.name, key)

    def c(self, cls: str, **kw):
        return self.f.create_entity(cls, **kw)

    def point(self, p) -> ifcopenshell.entity_instance:
        return self.c("IfcCartesianPoint", Coordinates=tuple(float(round(v, 6)) for v in p))

    def direction(self, d) -> ifcopenshell.entity_instance:
        return self.c("IfcDirection", DirectionRatios=tuple(float(round(v, 9)) for v in d))

    def axis(self, origin=(0.0, 0.0, 0.0), z=None, x=None) -> ifcopenshell.entity_instance:
        return self.c("IfcAxis2Placement3D", Location=self.point(origin),
                      Axis=self.direction(z) if z is not None else None,
                      RefDirection=self.direction(x) if x is not None else None)

    def placement(self, rel_to, origin=(0.0, 0.0, 0.0), xdir=(1.0, 0.0)) -> ifcopenshell.entity_instance:
        has_rot = abs(xdir[0] - 1.0) > 1e-9 or abs(xdir[1]) > 1e-9
        ax = self.axis(origin, (0.0, 0.0, 1.0) if has_rot else None, (xdir[0], xdir[1], 0.0) if has_rot else None)
        return self.c("IfcLocalPlacement", PlacementRelTo=rel_to, RelativePlacement=ax)

    # ───────────────────────── chính ─────────────────────────

    def run(self) -> ifcopenshell.file:
        m = self.model
        ctx = self.c("IfcGeometricRepresentationContext", ContextIdentifier=None, ContextType="Model",
                     CoordinateSpaceDimension=3, Precision=1e-5, WorldCoordinateSystem=self.axis())
        self.body = self.c("IfcGeometricRepresentationSubContext", ContextIdentifier="Body", ContextType="Model",
                           ParentContext=ctx, TargetView="MODEL_VIEW")
        units = self.c("IfcUnitAssignment", Units=[
            self.c("IfcSIUnit", UnitType="LENGTHUNIT", Name="METRE"),
            self.c("IfcSIUnit", UnitType="AREAUNIT", Name="SQUARE_METRE"),
            self.c("IfcSIUnit", UnitType="VOLUMEUNIT", Name="CUBIC_METRE"),
            self.c("IfcSIUnit", UnitType="PLANEANGLEUNIT", Name="RADIAN"),
        ])
        project = self.c("IfcProject", GlobalId=self.guid("project"), Name=m.title, Description=m.description or None,
                         RepresentationContexts=[ctx], UnitsInContext=units)
        site_pl = self.placement(None)
        site = self.c("IfcSite", GlobalId=self.guid("site"), Name="Khu đất", ObjectPlacement=site_pl,
                      CompositionType="ELEMENT")
        bld_pl = self.placement(site_pl)
        building = self.c("IfcBuilding", GlobalId=self.guid("building"), Name=m.title, ObjectPlacement=bld_pl,
                          CompositionType="ELEMENT")
        self.rel_agg("project", project, [site])
        self.pset("site", site, "BimAgent_KhuDat",
                  {"rong_m": float(m.site[0]), "dai_m": float(m.site[1]), "cot_san_m": float(m.site[2]),
                   **({"san_truoc": m.paving} if m.paving else {}),
                   **(dict(zip(("san_x0_m", "san_x1_m", "san_sau_m"), m.yard, strict=True)) if m.yard else {})})
        self.rel_agg("site", site, [building])
        storeys = {}
        self.storey_pl = {}
        for s in m.storeys:
            pl = self.placement(bld_pl, (0.0, 0.0, s.elevation))
            storeys[s.id] = self.c("IfcBuildingStorey", GlobalId=self.guid(f"storey/{s.id}"), Name=s.name,
                                   ObjectPlacement=pl, CompositionType="ELEMENT", Elevation=float(s.elevation))
            self.storey_pl[s.id] = (pl, s.elevation)
        self.rel_agg("building", building, [storeys[s.id] for s in m.storeys])
        if m.assumptions:
            self.pset("building", building, "BimAgent_GiaDinh",
                      {f"gia_dinh_{i:02d}": a for i, a in enumerate(m.assumptions, start=1)}, text=True)

        products: dict[str, ifcopenshell.entity_instance] = {}
        openings: dict[str, ifcopenshell.entity_instance] = {}
        contained: dict[str, list] = {s.id: [] for s in m.storeys}
        children: dict[str, list] = {}
        for e in m.elements:
            prod = self.element(e)
            products[e.id] = prod
            if e.parent:
                children.setdefault(e.parent, []).append(prod)
            else:
                contained[e.storey].append(prod)
            for op in e.openings:
                pl, elev = self.storey_pl[e.storey]
                rep = self.shape(op.items)
                o = self.c("IfcOpeningElement", GlobalId=self.guid(f"op/{op.id}"), Name="Lỗ mở", Tag=op.id,
                           ObjectPlacement=self.placement(pl, _rel(op.origin, elev), op.xdir), Representation=rep,
                           PredefinedType="OPENING")
                self.c("IfcRelVoidsElement", GlobalId=self.guid(f"rel/void/{op.id}"), RelatingBuildingElement=prod,
                       RelatedOpeningElement=o)
                openings[op.id] = o
        for e in m.elements:
            if e.fills:
                self.c("IfcRelFillsElement", GlobalId=self.guid(f"rel/fill/{e.fills}"),
                       RelatingOpeningElement=openings[e.fills], RelatedBuildingElement=products[e.id])
        for pid, kids in children.items():
            self.rel_agg(f"el/{pid}", products[pid], kids)
        for sid, prods in contained.items():
            if prods:
                self.c("IfcRelContainedInSpatialStructure", GlobalId=self.guid(f"rel/contain/{sid}"),
                       RelatedElements=prods, RelatingStructure=storeys[sid])
        self.spaces(storeys)
        self.materials(products)
        return self.f

    def element(self, e: Element) -> ifcopenshell.entity_instance:
        pl, elev = self.storey_pl[e.storey]
        kw = {}
        if e.ifc_class in ("IfcWindow", "IfcDoor"):
            kw = {"OverallWidth": float(e.props["rong_m"]), "OverallHeight": float(e.props["cao_m"])}
        if e.predefined == "USERDEFINED":
            kw["ObjectType"] = e.object_type or e.name
        prod = self.c(e.ifc_class, GlobalId=self.guid(f"el/{e.id}"), Name=e.name, Tag=e.id,
                      ObjectPlacement=self.placement(pl, _rel(e.origin, elev), e.xdir),
                      Representation=self.shape(e.items) if e.items else None, PredefinedType=e.predefined, **kw)
        if e.props:
            self.pset(e.id, prod, PSET_STRUCTURE if e.group == "ket_cau" else PSET, e.props)
        if e.ifc_class == "IfcWall":
            self.pset(f"{e.id}/common", prod, "Pset_WallCommon",
                      {"IsExternal": e.predefined in ("SOLIDWALL", "PARAPET")})
        return prod

    def shape(self, items: list[Item]) -> ifcopenshell.entity_instance:
        kinds = {type(it) for it in items}
        if len(kinds) != 1:
            raise ValueError("một cấu kiện chỉ được dùng một loại hình học (đùn hoặc lưới)")
        rep_type = "SweptSolid" if Extrusion in kinds else "Tessellation"
        ifc_items = [self.item(it) for it in items]
        rep = self.c("IfcShapeRepresentation", ContextOfItems=self.body, RepresentationIdentifier="Body",
                     RepresentationType=rep_type, Items=ifc_items)
        return self.c("IfcProductDefinitionShape", Representations=[rep])

    def item(self, it: Item) -> ifcopenshell.entity_instance:
        if isinstance(it, Extrusion):
            if it.shape is not None and it.shape[0] == "I":
                b, d, tw, tf = (float(round(v, 6)) for v in it.shape[1])
                prof = self.c("IfcIShapeProfileDef", ProfileType="AREA", OverallWidth=b, OverallDepth=d,
                              WebThickness=tw, FlangeThickness=tf)
            elif it.shape is not None and it.shape[0] == "C":
                d, b, t, lip = (float(round(v, 6)) for v in it.shape[1])
                prof = self.c("IfcCShapeProfileDef", ProfileType="AREA", Depth=d, Width=b, WallThickness=t,
                              Girth=lip)
            elif it.holes:
                prof = self.c("IfcArbitraryProfileDefWithVoids", ProfileType="AREA",
                              OuterCurve=self.polyline(it.profile), InnerCurves=[self.polyline(h) for h in it.holes])
            else:
                prof = self.c("IfcArbitraryClosedProfileDef", ProfileType="AREA", OuterCurve=self.polyline(it.profile))
            fr = it.frame
            pos = self.axis(fr.origin) if fr == Frame() else self.axis(fr.origin, fr.n, fr.u)
            depth = float(round(it.depth, 6))
            if depth <= 0:
                raise ValueError(f"chiều dài đùn phải dương, nhận {depth}")
            solid = self.c("IfcExtrudedAreaSolid", SweptArea=prof, Position=pos,
                           ExtrudedDirection=self.direction((0.0, 0.0, 1.0)), Depth=depth)
        else:
            assert isinstance(it, MeshItem)
            pts = self.c("IfcCartesianPointList3D",
                         CoordList=[tuple(float(round(v, 6)) for v in p) for p in it.mesh.verts])
            faces = [self.c("IfcIndexedPolygonalFace", CoordIndex=tuple(i + 1 for i in face)) for face in it.mesh.faces]
            solid = self.c("IfcPolygonalFaceSet", Coordinates=pts, Faces=faces)
        if it.style:
            self.c("IfcStyledItem", Item=solid, Styles=[self.style(it.style)])
        return solid

    def polyline(self, pts) -> ifcopenshell.entity_instance:
        ps = [self.c("IfcCartesianPoint", Coordinates=(float(round(x, 6)), float(round(y, 6)))) for x, y in pts]
        return self.c("IfcPolyline", Points=ps + [ps[0]])

    def style(self, key: str) -> ifcopenshell.entity_instance:
        if key not in self.styles:
            md = self.model.materials.get(key)
            r, g, b = _hex(md.mau) if md else (0.8, 0.8, 0.8)
            colour = self.c("IfcColourRgb", Red=r, Green=g, Blue=b)
            shading = self.c("IfcSurfaceStyleRendering", SurfaceColour=colour,
                             Transparency=float(md.trong_suot) if md else 0.0, ReflectanceMethod="NOTDEFINED")
            self.styles[key] = self.c("IfcSurfaceStyle", Name=key, Side="BOTH", Styles=[shading])
        return self.styles[key]

    def materials(self, products: dict[str, ifcopenshell.entity_instance]) -> None:
        """Mỗi khoá vật liệu một IfcMaterial. Cấu kiện dùng một vật liệu thì gắn thẳng; dùng nhiều (vd cửa sổ:
        khung + kính) thì gắn IfcMaterialConstituentSet, vật liệu chính đứng đầu."""
        mats: dict[str, ifcopenshell.entity_instance] = {}
        for key in sorted(self.model.materials):
            md = self.model.materials[key]
            mat = self.c("IfcMaterial", Name=md.ten, Category=key)
            styled = self.c("IfcStyledItem", Styles=[self.style(key)])
            rep = self.c("IfcStyledRepresentation", ContextOfItems=self.body, RepresentationIdentifier="Style",
                         RepresentationType="Material", Items=[styled])
            self.c("IfcMaterialDefinitionRepresentation", Representations=[rep], RepresentedMaterial=mat)
            mats[key] = mat
        groups: dict[tuple[str, ...], list] = {}
        for e in self.model.elements:
            keys = [e.material] + sorted({it.style for it in e.items if it.style and it.style != e.material})
            groups.setdefault(tuple(keys), []).append(products[e.id])
        for keys in sorted(groups):
            if len(keys) == 1:
                relating = mats[keys[0]]
            else:
                relating = self.c("IfcMaterialConstituentSet", Name=" + ".join(keys), MaterialConstituents=[
                    self.c("IfcMaterialConstituent", Name=k, Material=mats[k]) for k in keys])
            self.c("IfcRelAssociatesMaterial", GlobalId=self.guid(f"rel/mat/{'+'.join(keys)}"),
                   RelatedObjects=groups[keys], RelatingMaterial=relating)

    def spaces(self, storeys: dict[str, ifcopenshell.entity_instance]) -> None:
        by_storey: dict[str, list] = {}
        for sp in self.model.spaces:
            pl, elev = self.storey_pl[sp.storey]
            solid = self.c("IfcExtrudedAreaSolid",
                           SweptArea=self.c("IfcArbitraryClosedProfileDef", ProfileType="AREA",
                                            OuterCurve=self.polyline(sp.polygon)),
                           Position=self.axis(), ExtrudedDirection=self.direction((0.0, 0.0, 1.0)),
                           Depth=float(sp.height))
            rep = self.c("IfcShapeRepresentation", ContextOfItems=self.body, RepresentationIdentifier="Body",
                         RepresentationType="SweptSolid", Items=[solid])
            space = self.c("IfcSpace", GlobalId=self.guid(f"space/{sp.id}"), Name=sp.name, LongName=sp.name,
                           Description=sp.id, ObjectType=sp.loai,
                           ObjectPlacement=self.placement(pl, (0.0, 0.0, round(sp.z0 - elev, 6))),
                           Representation=self.c("IfcProductDefinitionShape", Representations=[rep]),
                           CompositionType="ELEMENT", PredefinedType="INTERNAL")
            by_storey.setdefault(sp.storey, []).append(space)
        for sid, spaces in by_storey.items():
            self.rel_agg(f"storey/{sid}/spaces", storeys[sid], spaces)

    def rel_agg(self, key: str, whole, parts: list) -> None:
        self.c("IfcRelAggregates", GlobalId=self.guid(f"rel/agg/{key}"), RelatingObject=whole, RelatedObjects=parts)

    def pset(self, key: str, obj, name: str, values: dict, text: bool = False) -> None:
        props = []
        for k, v in values.items():
            if isinstance(v, bool):
                val = self.f.create_entity("IfcBoolean", v)
            elif isinstance(v, int):
                val = self.f.create_entity("IfcInteger", v)
            elif isinstance(v, float):
                val = self.f.create_entity("IfcReal", v)
            else:
                val = self.f.create_entity("IfcText" if text else "IfcLabel", str(v))
            props.append(self.c("IfcPropertySingleValue", Name=k, NominalValue=val))
        ps = self.c("IfcPropertySet", GlobalId=self.guid(f"pset/{key}/{name}"), Name=name, HasProperties=props)
        self.c("IfcRelDefinesByProperties", GlobalId=self.guid(f"rel/pset/{key}/{name}"), RelatedObjects=[obj],
               RelatingPropertyDefinition=ps)


def _rel(origin, elev: float) -> tuple[float, float, float]:
    return (origin[0], origin[1], round(origin[2] - elev, 6))


def _hex(h: str) -> tuple[float, float, float]:
    h = h.lstrip("#")
    r, g, b = (round(int(h[i : i + 2], 16) / 255, 4) for i in (0, 2, 4))
    return (r, g, b)
