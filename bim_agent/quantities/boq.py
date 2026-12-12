"""Bảng khối lượng: gom số đo từ IFC (measure.py) và thông số mô hình thành các hạng mục có mã ổn định.

Nguồn số liệu của từng hạng mục ghi ở `cach_tinh`. Thể tích, diện tích mặt tường, mặt ngói, cốp pha đo trên
hình học IFC; diện tích sàn, trần lấy theo lọt lòng phòng; đào đất, bê tông lót, cốt thép ước theo hệ số
trong he_so.json. Mã hạng mục khớp với bảng đơn giá (bước chi phí).
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from shapely.geometry import Polygon

from bim_agent.build.assemble import BASEMENT_SLAB, PARAPET_T, Assembly
from bim_agent.build.model import Element, Extrusion
from bim_agent.design.check import floor_area
from bim_agent.library.components import DOOR_TEMPLATES
from bim_agent.quantities.measure import Measured

COEF_FILE = Path(__file__).with_name("he_so.json")
PHAN = ("Phần ngầm", "Phần thân", "Hoàn thiện", "Mái", "Cửa, lan can, trang trí", "Phần khác (ước theo diện tích)")


@dataclass(frozen=True)
class HangMuc:
    ma: str
    phan: str
    ten: str
    don_vi: str
    khoi_luong: float
    cach_tinh: str


def load_coefficients() -> dict:
    return json.loads(COEF_FILE.read_text(encoding="utf-8"))


def _vol(ms: Iterable[Measured]) -> float:
    return sum(m.volume for m in ms)


def bill(asm: Assembly, measured: dict[str, Measured], coef: dict | None = None) -> list[HangMuc]:
    coef = coef or load_coefficients()
    bt, model, frame = asm.bt, asm.model, asm.frame
    els = {e.id: e for e in model.elements}
    cot_san = bt.khu_dat.cot_san_m

    def of(cls: str, pred=lambda m: True) -> list[Measured]:
        return [m for m in measured.values() if m.ifc_class == cls and pred(m)]

    def structural(m: Measured) -> bool:
        e = els.get(m.tag)
        return e is not None and e.group == "ket_cau"

    ham = {t.id for t in bt.tang if t.ham}
    g = bt.ground_index
    footings = of("IfcFooting")
    def timber(m: Measured) -> bool:  # khung gỗ (gói truyền thống): không tính bê tông, cốp pha, thép
        p = els[m.tag].props if m.tag in els else {}
        return bool(p.get("go") or p.get("chan_tang"))

    def metal(m: Measured) -> bool:  # khung thép (gói công nghiệp): tính theo tấn, không vào bê tông, cốp pha
        return m.tag in els and bool(els[m.tag].props.get("thep"))

    ties = of("IfcBeam", lambda m: structural(m) and els[m.tag].props.get("loai") == "giang")
    beams = of("IfcBeam", lambda m: structural(m) and els[m.tag].props.get("loai") != "giang" and not timber(m)
               and not metal(m))
    columns = of("IfcColumn", lambda m: structural(m) and not timber(m) and not metal(m))
    purlin_kinds = ("xa_go", "xa_go_tuong")
    frame_steel = [m for m in measured.values() if metal(m) and els[m.tag].props.get("loai") not in purlin_kinds]
    purlins = [m for m in measured.values() if metal(m) and els[m.tag].props.get("loai") in purlin_kinds]
    wood_beams = of("IfcBeam", lambda m: structural(m) and timber(m))
    wood_columns = [e for e in model.by_class("IfcColumn") if e.props.get("chan_tang")]
    base_ham = of("IfcSlab", lambda m: m.predefined == "BASESLAB" and els[m.tag].storey in ham)
    on_ground = of("IfcSlab", lambda m: m.tag not in {b.tag for b in base_ham}
                   and (m.predefined == "BASESLAB" or m.zmin <= cot_san + 0.01))
    slabs = of("IfcSlab", lambda m: m.predefined != "BASESLAB" and m.zmin > cot_san + 0.01)
    stairs = of("IfcStair", lambda m: "cao_bac_m" in els[m.tag].props)
    steps = of("IfcStair", lambda m: "cao_bac_m" not in els[m.tag].props)
    walls_ham = of("IfcWall", lambda m: m.predefined == "SOLIDWALL" and els[m.tag].storey in ham)
    walls_ext = of("IfcWall", lambda m: m.predefined == "SOLIDWALL" and els[m.tag].storey not in ham)
    walls_int = of("IfcWall", lambda m: m.predefined == "PARTITIONING")
    roofs = of("IfcRoof")

    items: list[HangMuc] = []

    def add(ma: str, phan: int, ten: str, dv: str, kl: float, cach: str) -> None:
        if kl > 1e-9:
            items.append(HangMuc(ma, PHAN[phan], ten, dv, round(kl, 3), cach))

    overlap_all = embedded_volume(model.elements)

    # ───── phần ngầm
    widen, lean_t, lean_w = coef["mo_rong_ho_mong_m"], coef["lot_mong_day_m"], coef["lot_mong_mo_rong_m"]
    tie_beams = [b for b in frame.beams if b.level == "mong"]
    base_bottom = bt.elevation(bt.tang[0].id) - BASEMENT_SLAB if ham else cot_san

    def dig_top(f) -> float:  # móng dưới tầng hầm đào từ đáy hố hầm
        return base_bottom if frame.column(f.column).storeys[0] in ham else cot_san

    dig = sum((f.size + 2 * widen) ** 2 * (dig_top(f) - f.z_bottom + lean_t) for f in frame.footings)
    dig += sum((b.width + 2 * widen) * b.clear * (b.depth + lean_t) for b in tie_beams)
    add("DAO_MONG", 0, "Đào đất hố móng, rãnh giằng", "m3", dig,
        f"hố mở rộng {_vn(widen)} m mỗi bên, sâu từ mặt sân tới đáy lớp lót")
    lean = sum((f.size + 2 * lean_w) ** 2 * lean_t for f in frame.footings)
    lean += sum((b.width + 2 * lean_w) * b.clear * lean_t for b in tie_beams)
    add("BT_LOT", 0, f"Bê tông lót móng, giằng dày {round(lean_t * 1000)} mm", "m3", lean,
        f"đáy móng và giằng mở rộng {_vn(lean_w)} m mỗi bên")
    pit = sum(floor_area(bt, s) for s in ham if bt.storey_index(s) == 0) * max(0.0, cot_san - base_bottom)
    add("DAO_HAM", 0, "Đào đất tầng hầm, chở đổ đi", "m3", pit,
        "mặt bằng tầng hầm thấp nhất × sâu từ mặt sân tới đáy bản đáy hầm")
    add("BT_MONG", 0, "Bê tông móng đơn", "m3", _vol(footings), "đo thể tích trên IFC")
    add("BT_DAY_HAM", 0, "Bê tông bản đáy tầng hầm", "m3", _vol(base_ham), "đo thể tích trên IFC")
    add("TUONG_HAM", 0, "Bê tông tường tầng hầm", "m3",
        _vol(walls_ham) - sum(overlap_all.get(m.tag, 0.0) for m in walls_ham),
        "thể tích tường hầm trên IFC (đã trừ lỗ mở) trừ phần cột, dầm nằm trong tường")
    add("BT_GIANG", 0, "Bê tông giằng móng", "m3", _vol(ties), "đo thể tích trên IFC")
    add("DAP_NEN", 0, "Đắp cát tôn nền tầng 1, nền sảnh", "m3", _vol(on_ground), "đo thể tích trên IFC")
    add("COP_PHA_MONG", 0, "Cốp pha móng, giằng móng", "m2",
        sum(m.side for m in footings) + sum(m.face_long for m in ties),
        "mặt đứng của móng, hai mặt bên của giằng, đo trên IFC")

    # ───── phần thân
    add("BT_COT", 1, "Bê tông cột", "m3", _vol(columns), "đo thể tích trên IFC (cột khung, kể cả đoạn dưới đất)")
    add("BT_DAM", 1, "Bê tông dầm", "m3", _vol(beams), "đo thể tích trên IFC (phần dầm dưới sàn)")
    add("BT_SAN", 1, "Bê tông sàn, mái bằng, ban công", "m3", _vol(slabs), "đo thể tích trên IFC, đã trừ lỗ thang")
    add("BT_THANG", 1, "Bê tông cầu thang", "m3", _vol(stairs), "đo thể tích trên IFC")
    add("COP_PHA_COT", 1, "Cốp pha cột", "m2", sum(m.side for m in columns), "bốn mặt cột, đo trên IFC")
    add("COP_PHA_DAM", 1, "Cốp pha dầm", "m2", sum(m.face_long + m.down for m in beams),
        "hai mặt bên và đáy dầm (không tính hai đầu tì vào cột), đo trên IFC")
    add("COP_PHA_SAN", 1, "Cốp pha sàn, cầu thang", "m2", sum(m.side + m.down for m in slabs + stairs),
        "mặt đáy và mép sàn, mặt dưới bản thang")
    ratio = coef["ham_luong_thep_kg_m3"]
    steel = (_vol(footings) * ratio["mong"] + _vol(ties) * ratio["giang"] + _vol(columns) * ratio["cot"]
             + _vol(beams) * ratio["dam"] + _vol(slabs) * ratio["san"] + _vol(stairs) * ratio["thang"]) / 1000
    add("THEP", 1, "Cốt thép (ước theo hàm lượng)", "tấn", steel,
        "thể tích bê tông × hàm lượng kg/m³: " + ", ".join(f"{k} {v}" for k, v in ratio.items()))
    add("GO_COT", 1, "Cột gỗ lim tròn, bào, đẽo thon ngọn, lắp dựng", "m3",
        sum(math.pi / 4 * float(e.props["duong_kinh_m"]) ** 2 * float(e.props["cao_m"]) for e in wood_columns),
        f"{len(wood_columns)} cột, π/4 × đường kính chân cột² × cao cột (gỗ tròn mua theo đường kính lớn)")
    add("GO_XA", 1, "Xà, câu đầu gỗ lim, gia công mộng, lắp dựng", "m3", _vol(wood_beams), "đo thể tích trên IFC")
    add("CHAN_TANG", 1, "Chân tảng đá xanh kê chân cột", "cái", len(wood_columns), "mỗi cột gỗ một chân tảng")
    rho = 7.85
    add("THEP_KET_CAU", 1, "Kết cấu thép tiền chế (cột, kèo, dầm chữ I, dầm ray, vai cột), gia công, sơn, lắp dựng",
        "tấn", _vol(frame_steel) * rho, f"thể tích thép đo trên IFC × {rho} tấn/m³ ({len(frame_steel)} cấu kiện)")
    add("XA_GO", 1, "Xà gồ thép mạ kẽm chữ C (mái, tường), lắp dựng", "tấn", _vol(purlins) * rho,
        f"thể tích đo trên IFC × {rho} tấn/m³ ({len(purlins)} thanh)")
    overlap = overlap_all
    t_ext, t_int = asm.st.t_ext, asm.st.t_int
    add("XAY_NGOAI", 1, f"Xây tường gạch dày {round(t_ext * 1000)} mm", "m3",
        _vol(walls_ext) - sum(overlap.get(m.tag, 0.0) for m in walls_ext),
        "thể tích tường trên IFC (đã trừ lỗ cửa) trừ phần cột, dầm nằm trong tường")
    add("XAY_TRONG", 1, f"Xây tường gạch dày {round(t_int * 1000)} mm", "m3",
        _vol(walls_int) - sum(overlap.get(m.tag, 0.0) for m in walls_int),
        "thể tích tường trên IFC (đã trừ lỗ cửa) trừ phần cột, dầm nằm trong tường")
    add("BAC_TAM_CAP", 1, "Bậc tam cấp xây gạch, ốp đá", "m3", _vol(steps), "đo thể tích trên IFC")
    add("DOC_XE", 1, "Dốc xe xuống hầm BTCT (bản dốc, tường chắn hai bên)", "m2",
        sum(float(e.props.get("dien_tich_m2", 0)) for e in model.by_class("IfcRamp")),
        "bề rộng dốc × chiều dài theo mặt dốc")

    # ───── hoàn thiện
    out_face = sum(m.face_out for m in walls_ext)
    in_face = sum(m.face_in for m in walls_ext + walls_int + walls_ham)
    rooms_clear = {p.id: _area(asm.clear_rect(p)) for p in bt.phong}
    upper_balconies = sum(b.hcn.area for b in bt.ban_cong if bt.storey_index(b.tang) > g and b.co_san)
    ceiling = sum(a for pid, a in rooms_clear.items() if asm.has_ceiling(pid)) + upper_balconies
    add("TRAT_NGOAI", 2, "Trát tường ngoài", "m2", out_face, "mặt ngoài tường bao, đo trên IFC, đã trừ lỗ cửa")
    add("TRAT_TRONG", 2, "Trát tường trong", "m2", in_face,
        "mặt trong tường bao và hai mặt tường ngăn, đo trên IFC, đã trừ lỗ cửa")
    add("TRAT_TRAN", 2, "Trát trần", "m2", ceiling,
        "diện tích lọt lòng các phòng có sàn bê tông phía trên + mặt dưới ban công tầng trên")
    add("SON_NGOAI", 2, "Sơn tường ngoài (1 lót, 2 phủ)", "m2", out_face, "bằng diện tích trát ngoài")
    add("SON_TRONG", 2, "Sơn tường trong và trần (1 lót, 2 phủ)", "m2", in_face + ceiling,
        "trát trong + trát trần")
    no_tiles = ("thang", "thang_may", "de_xe", "xuong")
    kind = {p.id: p.loai for p in bt.phong}
    floor = sum(a for pid, a in rooms_clear.items() if kind[pid] not in no_tiles)
    add("LAT_NEN", 2, "Lát nền gạch trong nhà", "m2", floor,
        "diện tích lọt lòng các phòng, trừ ô cầu thang, giếng thang máy, hầm để xe, xưởng")
    add("NEN_XUONG", 2, "Nền xưởng bê tông mài, rắc tăng cứng bề mặt", "m2",
        sum(a for pid, a in rooms_clear.items() if kind[pid] == "xuong"), "diện tích lọt lòng các phòng xưởng")
    add("LAT_NGOAI", 2, "Lát gạch ngoài trời (sảnh, ban công, sân thượng)", "m2",
        sum(b.hcn.area for b in bt.ban_cong), "diện tích mặt bằng ban công, sảnh, sân thượng")
    stair_finish = 0.0
    for e in model.by_class("IfcStair"):
        if "cao_bac_m" in e.props:
            p = e.props
            w = float(p["rong_ve_m"])
            stair_finish += int(p["so_bac"]) * (float(p["rong_bac_m"]) + float(p["cao_bac_m"])) * w
            stair_finish += float(p["sau_chieu_nghi_m"]) * (2 * w + 0.1)
    add("OP_THANG", 2, "Ốp đá mặt bậc, cổ bậc, chiếu nghỉ", "m2", stair_finish,
        "số bậc × (rộng + cao bậc) × rộng vế + chiếu nghỉ")

    # ───── mái
    tile_style = asm.m("mai")
    curved_roofs = [m for m in roofs if els[m.tag].props.get("kieu") == "cong"]
    metal_roofs = [els[m.tag] for m in roofs if els[m.tag].predefined == "GABLE_ROOF"]
    roof_area = sum(m.up_by_style.get(tile_style, 0.0) for m in roofs
                    if m not in curved_roofs and els[m.tag].predefined != "GABLE_ROOF")
    if tile_style.startswith("ton_"):
        add("LOP_TON", 3, "Lợp tôn giả ngói trên xà gồ thép", "m2", roof_area, "mặt tôn thật theo độ dốc, đo trên IFC")
    else:
        add("LOP_NGOI", 3, "Lợp ngói trên hệ xà gồ, li tô thép", "m2", roof_area,
            "mặt ngói thật theo độ dốc, đo trên IFC")
    curved = [els[m.tag] for m in curved_roofs]
    add("LOP_NGOI_MUI_HAI", 3, "Lợp ngói mũi hài hai lớp trên hệ hoành, rui, mè gỗ (mái cong)", "m2",
        sum(m.up_by_style.get(tile_style, 0.0) for m in curved_roofs), "mặt ngói thật theo độ cong, đo trên IFC")
    add("BO_MAI", 3, "Bờ nóc, bờ dải xây gạch đắp vữa, kể cả đầu kìm hai đầu nóc", "m",
        sum(float(e.props["dai_bo_m"]) for e in curved), "dài theo đường bờ nóc và bờ dải trên mô hình")
    add("DAU_DAO", 3, "Đầu đao đắp vữa ở góc mái cong", "cái",
        sum(int(e.props["so_dau_dao"]) for e in curved), "đếm các góc mái cong vút")
    add("CO_DIEM", 3, "Cổ diêm gỗ giữa hai tầng mái chồng diêm (ván, song, cột trốn)", "m2",
        sum(float(e.props.get("dien_tich_co_diem_m2", 0)) for e in curved), "chu vi cổ diêm × chiều cao lộ ra")

    add("LOP_TON_SONG", 3, "Lợp tôn sóng mạ màu dày 0,45 mm trên xà gồ (mái tôn nhà xưởng, kể cả mái cửa trời)",
        "m2", sum(float(e.props["dien_tich_m2"]) for e in metal_roofs), "mặt tôn theo độ dốc, tính từ hình học mái")
    add("CUA_TROI", 3, "Cửa trời dọc nóc: khung, lá chớp tôn, tôn úp nóc", "m",
        sum(float(e.props.get("cua_troi_dai_m", 0)) for e in metal_roofs), "chiều dài cửa trời dọc nóc")
    cut = sum((min(z1, cl.z1) - max(z0, cl.z0)) * (x1 - x0) for cl in asm.clads for x0, x1, z0, z1 in cl.opens
              if min(z1, cl.z1) > max(z0, cl.z0))
    gables = [e for e in model.by_class("IfcCovering") if e.predefined == "CLADDING" and e.name == "Tôn ốp đầu hồi"]
    add("OP_TON_TUONG", 3, "Ốp tôn sóng tường bao, đầu hồi trên xà gồ tường", "m2",
        sum(float(e.props["dien_tich_m2"]) for e in model.by_class("IfcCovering") if e.predefined == "CLADDING") - cut,
        f"dài × cao các tấm ốp, cộng {len(gables)} tam giác đầu hồi, trừ lỗ cửa")

    flat = asm.m("mai_bang")
    add("MAI_BANG", 3, "Chống thấm, láng vữa tạo dốc mái bằng", "m2",
        sum(m.up_by_style.get(flat, 0.0) for m in roofs), "mặt lớp chống thấm trên mái bằng, đo trên IFC")
    parapets = [e for e in model.by_class("IfcWall") if e.predefined == "PARAPET"]
    add("TUONG_CHAN_MAI", 3, f"Tường chắn mái xây gạch dày {round(t_ext * 1000)} mm, trát sơn hai mặt, gờ đỉnh", "m2",
        sum(float(e.props["dai_m"]) * float(e.props["cao_m"]) for e in parapets), "dài theo mép mái × cao")
    lawns = [e for e in model.by_class("IfcCovering") if e.predefined == "ROOFING"]
    add("VUON_MAI", 3, "Vườn trên mái: lớp thoát nước, vải lọc, đất trồng, thảm cỏ", "m2",
        sum(float(e.props["dien_tich_m2"]) for e in lawns), "diện tích thảm cỏ (trừ lối đi lát quanh mép)")

    # ───── cửa, lan can, trang trí
    def opening_area(pred) -> tuple[float, int]:
        sel = [e for e in model.elements if e.ifc_class in ("IfcDoor", "IfcWindow") and pred(e)]
        return sum(float(e.props["rong_m"]) * float(e.props["cao_m"]) for e in sel), len(sel)

    def door_kind(e) -> str:
        return DOOR_TEMPLATES[str(e.props["mau"])][0]

    wood, n_wood = opening_area(lambda e: e.ifc_class == "IfcDoor" and door_kind(e) == "go")
    roll, n_roll = opening_area(lambda e: e.ifc_class == "IfcDoor" and door_kind(e) == "cuon")
    glass, n_glass = opening_area(lambda e: e.ifc_class == "IfcDoor" and door_kind(e) == "kinh")
    win, n_win = opening_area(lambda e: e.ifc_class == "IfcWindow")
    add("CUA_DI_GO", 4, "Cửa đi gỗ", "m2", wood, f"{n_wood} bộ, rộng × cao (phần vòm tính đủ hình chữ nhật)")
    add("CUA_DI_KINH", 4, "Cửa đi khung nhôm kính", "m2", glass, f"{n_glass} bộ, rộng × cao")
    add("CUA_SO", 4, "Cửa sổ khung nhôm kính", "m2", win, f"{n_win} bộ, rộng × cao")
    add("CUA_CUON", 4, "Cửa cuốn thép khổ lớn, mô tơ điện", "m2", roll, f"{n_roll} bộ, rộng × cao")
    cws = model.by_class("IfcCurtainWall")
    add("VACH_KINH", 4, "Vách kính treo khung nhôm, kính hộp, kính mờ che đầu sàn", "m2",
        sum(float(e.props["dien_tich_m2"]) for e in cws),
        f"{len(cws)} mảng (mỗi mặt, mỗi tầng một mảng), dài × cao tầng; cửa đi lắp trong vách tính riêng")
    fins = model.by_class("IfcShadingDevice")
    add("LAM_NHOM", 4, "Lam nhôm dọc che nắng, sơn tĩnh điện", "m",
        sum(int(e.props["so_lam"]) * float(e.props["cao_m"]) for e in fins), "số lam × chiều cao mỗi lam")
    add("BON_CAY", 4, "Bồn cây xây ốp đá trên mái, kể cả cây bụi", "cái",
        sum(int(e.props["so_bon"]) for e in model.by_class("IfcGeographicElement")), "đếm trên mô hình")
    def rails(kind: str) -> float:
        return sum(float(e.props.get("dai_m", 0)) for e in model.by_class("IfcRailing")
                   if e.props.get("kieu", "con_tien") == kind)

    add("LAN_CAN", 4, "Lan can con tiện", "m", rails("con_tien"), "chiều dài theo tay vịn")
    add("LAN_CAN_THEP", 4, "Lan can song thép sơn tĩnh điện", "m", rails("song_thep"), "chiều dài theo tay vịn")
    add("LAN_CAN_KINH", 4, "Lan can kính cường lực, trụ và tay vịn thép", "m", rails("kinh"), "chiều dài theo tay vịn")
    add("LAN_CAN_XAY", 4, f"Lan can tường lửng xây gạch dày {round(PARAPET_T * 1000)} mm, có gờ đỉnh", "m",
        rails("tuong_lung"), "chiều dài theo tim tường")
    add("PHAO_CHI", 4, "Phào chỉ (chân tường, tầng, đỉnh tường, quanh cửa, mép ban công)", "m",
        sum(float(e.props.get("dai_m", 0)) for e in model.elements if e.predefined == "MOLDING"),
        "chiều dài theo đường chạy phào")
    add("COT_TRON", 4, "Cột tròn tân cổ điển (thân, đầu, chân cột)", "cái",
        sum(c.mau == "tron_tan_co_dien" for c in bt.cot),
        "đếm theo bản thiết kế")
    add("COT_VUONG", 4, "Cột vuông trang trí (đế, thân, mũ cột)", "cái", sum(c.mau == "vuong" for c in bt.cot),
        "đếm theo bản thiết kế")
    transport = model.by_class("IfcTransportElement")
    add("THANG_MAY", 4, "Thang máy chở người, lắp đặt trọn bộ (cabin, cửa tầng, máy kéo)", "cái",
        sum(e.predefined != "CRANEWAY" for e in transport), "mỗi giếng thang một bộ")
    cranes = [e for e in transport if e.predefined == "CRANEWAY"]
    add("CAU_TRUC", 4, "Cầu trục dầm đơn chạy trên ray, palăng điện, lắp đặt (tính theo sức nâng)", "tấn",
        sum(float(e.props["tai_trong_t"]) for e in cranes), f"{len(cranes)} bộ; dầm ray tính trong kết cấu thép")

    # ───── phần mô hình không vẽ: ước theo diện tích sàn và số phòng vệ sinh
    gfa = sum(floor_area(bt, t.id) for t in bt.tang)
    wcs = [p for p in bt.phong if p.loai == "wc"]
    add("DIEN_NUOC", 5, "Điện, cấp thoát nước trong nhà", "m2", gfa, "theo tổng diện tích sàn")
    wet = sum(rooms_clear[p.id] for p in wcs) + sum(b.hcn.area for b in bt.ban_cong if bt.storey_index(b.tang) > g)
    add("CHONG_THAM", 5, "Chống thấm sàn vệ sinh, ban công, sân thượng", "m2", wet,
        "lọt lòng phòng vệ sinh + ban công, sân thượng tầng trên")
    add("THIET_BI_VS", 5, "Thiết bị vệ sinh (bồn cầu, lavabo, sen vòi)", "bộ", len(wcs), "mỗi phòng vệ sinh một bộ")
    return items


def _vn(v: float) -> str:
    """Số thập phân kiểu Việt Nam: 0,2 thay cho 0.2."""
    return f"{v:g}".replace(".", ",")


def _area(r: tuple[float, float, float, float]) -> float:
    return (r[2] - r[0]) * (r[3] - r[1])


def _plan_prism(e: Element) -> tuple[Polygon, float, float] | None:
    """Lăng trụ đứng của cấu kiện một khối đùn (tường, cột, dầm): đa giác mặt bằng + khoảng cao độ."""
    if len(e.items) != 1 or not isinstance(e.items[0], Extrusion):
        return None
    it = e.items[0]
    if it.frame.n != (0.0, 0.0, 1.0) or it.holes:
        return None
    pts = [e.to_world(it.frame.at(u, v))[:2] for u, v in it.profile]
    z0 = e.origin[2] + it.frame.origin[2]
    return Polygon(pts), z0, z0 + it.depth


def embedded_volume(elements: list[Element]) -> dict[str, float]:
    """Thể tích bê tông (cột, dầm khung) nằm trong từng tường, theo id tường."""
    walls = [(e.id, _plan_prism(e)) for e in elements if e.ifc_class == "IfcWall"]
    frame = [_plan_prism(e) for e in elements if e.group == "ket_cau" and e.ifc_class in ("IfcColumn", "IfcBeam")]
    out: dict[str, float] = {}
    for wid, w in walls:
        if w is None:
            continue
        wp, wz0, wz1 = w
        total = 0.0
        for k in frame:
            if k is None:
                continue
            kp, kz0, kz1 = k
            dz = min(wz1, kz1) - max(wz0, kz0)
            if dz <= 0 or not wp.intersects(kp):
                continue
            total += wp.intersection(kp).area * dz
        out[wid] = total
    return out
