"""Bảng khối lượng: từ các nhóm cấu kiện (parts.py) thành các hạng mục có mã ổn định, chia sáu phần.

Nguồn số liệu của từng hạng mục ghi ở `cach_tinh`. Thể tích, diện tích mặt tường, mặt ngói, cốp pha đo trên hình học
IFC; diện tích sàn, trần lấy theo lọt lòng phòng; đào đất, bê tông lót, cốt thép ước theo hệ số trong coefficients.json.
Mã hạng mục khớp với bảng đơn giá (outputs/cost). Thêm hạng mục: gọi `add` trong hàm của phần tương ứng.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from backend.building.assembly.assembler import Assembly
from backend.building.assembly.railings import PARAPET_T
from backend.building.assembly.slabs import BASEMENT_SLAB
from backend.building.assembly.stairs import floor_landings
from backend.building.library.door_shapes import DOOR_TEMPLATES
from backend.design.queries import floor_area
from backend.number_format import compact
from backend.outputs.quantities.measure import Measured
from backend.outputs.quantities.parts import Parts, volume

COEF_FILE = Path(__file__).with_name("coefficients.json")
STEEL_T_M3 = 7.85
STEEL_PARTS = {"mong": "móng", "giang": "giằng", "cot": "cột", "dam": "dầm", "san": "sàn", "thang": "thang"}
NO_TILES = ("thang", "thang_may", "de_xe", "xuong")  # phòng không lát gạch

Add = Callable[[str, str, str, float, str], None]  # (mã, tên, đơn vị, khối lượng, cách tính)


@dataclass(frozen=True)
class BillItem:
    ma: str
    phan: str
    ten: str
    don_vi: str
    khoi_luong: float
    cach_tinh: str


def load_coefficients() -> dict:
    return json.loads(COEF_FILE.read_text(encoding="utf-8"))


def bill(asm: Assembly, measured: dict[str, Measured], coef: dict | None = None) -> list[BillItem]:
    parts, coef = Parts(asm, measured), coef or load_coefficients()
    items: list[BillItem] = []
    for section, fill in _FILLERS.items():
        def add(ma: str, ten: str, don_vi: str, khoi_luong: float, cach_tinh: str, section: str = section) -> None:
            if khoi_luong > 1e-9:
                items.append(BillItem(ma, section, ten, don_vi, round(khoi_luong, 3), cach_tinh))

        fill(parts, coef, add)
    return items


# ───────────────────────── phần ngầm ─────────────────────────


def _foundations(p: Parts, coef: dict, add: Add) -> None:
    bt, frame = p.bt, p.frame
    widen, lean_t, lean_w = coef["mo_rong_ho_mong_m"], coef["lot_mong_day_m"], coef["lot_mong_mo_rong_m"]
    tie_beams = [b for b in frame.beams if b.level == "mong"]
    base_bottom = bt.elevation(bt.tang[0].id) - BASEMENT_SLAB if p.basements else p.site_level

    def dig_top(f) -> float:  # móng dưới tầng hầm đào từ đáy hố hầm
        return base_bottom if frame.column(f.column).storeys[0] in p.basements else p.site_level

    dig = sum((f.size + 2 * widen) ** 2 * (dig_top(f) - f.z_bottom + lean_t) for f in frame.footings)
    dig += sum((b.width + 2 * widen) * b.clear * (b.depth + lean_t) for b in tie_beams)
    add("DAO_MONG", "Đào đất hố móng, rãnh giằng", "m3", dig,
        f"hố mở rộng {compact(widen)} m mỗi bên, sâu từ mặt sân tới đáy lớp lót")
    lean = sum((f.size + 2 * lean_w) ** 2 * lean_t for f in frame.footings)
    lean += sum((b.width + 2 * lean_w) * b.clear * lean_t for b in tie_beams)
    add("BT_LOT", f"Bê tông lót móng, giằng dày {round(lean_t * 1000)} mm", "m3", lean,
        f"đáy móng và giằng mở rộng {compact(lean_w)} m mỗi bên")
    pit = sum(floor_area(bt, s) for s in p.basements if bt.storey_index(s) == 0) * max(0.0, p.site_level - base_bottom)
    add("DAO_HAM", "Đào đất tầng hầm, chở đổ đi", "m3", pit,
        "mặt bằng tầng hầm thấp nhất × sâu từ mặt sân tới đáy bản đáy hầm")
    add("BT_MONG", "Bê tông móng đơn", "m3", volume(p.footings), "đo thể tích trên IFC")
    add("BT_DAY_HAM", "Bê tông bản đáy tầng hầm", "m3", volume(p.basement_base), "đo thể tích trên IFC")
    add("TUONG_HAM", "Bê tông tường tầng hầm", "m3", p.net_volume(p.basement_walls),
        "thể tích tường hầm trên IFC (đã trừ lỗ mở) trừ phần cột, dầm nằm trong tường")
    add("BT_GIANG", "Bê tông giằng móng", "m3", volume(p.ties), "đo thể tích trên IFC")
    add("DAP_NEN", "Đắp cát tôn nền tầng 1, nền sảnh", "m3", volume(p.on_ground), "đo thể tích trên IFC")
    add("COP_PHA_MONG", "Cốp pha móng, giằng móng", "m2",
        sum(m.side for m in p.footings) + sum(m.face_long for m in p.ties),
        "mặt đứng của móng, hai mặt bên của giằng, đo trên IFC")


# ───────────────────────── phần thân ─────────────────────────


def _structure(p: Parts, coef: dict, add: Add) -> None:
    add("BT_COT", "Bê tông cột", "m3", volume(p.columns), "đo thể tích trên IFC (cột khung, kể cả đoạn dưới đất)")
    add("BT_DAM", "Bê tông dầm", "m3", volume(p.beams), "đo thể tích trên IFC (phần dầm dưới sàn)")
    add("BT_SAN", "Bê tông sàn, mái bằng, ban công", "m3", volume(p.slabs), "đo thể tích trên IFC, đã trừ lỗ thang")
    add("BT_THANG", "Bê tông cầu thang", "m3", volume(p.stairs), "đo thể tích trên IFC")
    add("COP_PHA_COT", "Cốp pha cột", "m2", sum(m.side for m in p.columns), "bốn mặt cột, đo trên IFC")
    add("COP_PHA_DAM", "Cốp pha dầm", "m2", sum(m.face_long + m.down for m in p.beams),
        "hai mặt bên và đáy dầm (không tính hai đầu tì vào cột), đo trên IFC")
    add("COP_PHA_SAN", "Cốp pha sàn, cầu thang", "m2", sum(m.side + m.down for m in p.slabs + p.stairs),
        "mặt đáy và mép sàn, mặt dưới bản thang")
    ratio = coef["ham_luong_thep_kg_m3"]
    steel = (volume(p.footings) * ratio["mong"] + volume(p.ties) * ratio["giang"] + volume(p.columns) * ratio["cot"]
             + volume(p.beams) * ratio["dam"] + volume(p.slabs) * ratio["san"]
             + volume(p.stairs) * ratio["thang"]) / 1000
    add("THEP", "Cốt thép (ước theo hàm lượng)", "tấn", steel,
        "thể tích bê tông × hàm lượng kg/m³: " + ", ".join(f"{ten} {ratio[k]}" for k, ten in STEEL_PARTS.items()))
    _timber_frame(p, add)
    _steel_frame(p, add)
    _masonry(p, add)


def _timber_frame(p: Parts, add: Add) -> None:
    columns = p.wood_columns
    add("GO_COT", "Cột gỗ lim tròn, bào, đẽo thon ngọn, lắp dựng", "m3",
        sum(math.pi / 4 * float(e.props["duong_kinh_m"]) ** 2 * float(e.props["cao_m"]) for e in columns),
        f"{len(columns)} cột, π/4 × đường kính chân cột² × cao cột (gỗ tròn mua theo đường kính lớn)")
    add("GO_XA", "Xà, câu đầu gỗ lim, gia công mộng, lắp dựng", "m3", volume(p.wood_beams), "đo thể tích trên IFC")
    add("CHAN_TANG", "Chân tảng đá xanh kê chân cột", "cái", len(columns), "mỗi cột gỗ một chân tảng")


def _steel_frame(p: Parts, add: Add) -> None:
    add("THEP_KET_CAU", "Kết cấu thép tiền chế (cột, kèo, dầm chữ I, dầm ray, vai cột), gia công, sơn, lắp dựng",
        "tấn", volume(p.frame_steel) * STEEL_T_M3,
        f"thể tích thép đo trên IFC × {STEEL_T_M3} tấn/m³ ({len(p.frame_steel)} cấu kiện)")
    add("XA_GO", "Xà gồ thép mạ kẽm chữ C (mái, tường), lắp dựng", "tấn", volume(p.purlins) * STEEL_T_M3,
        f"thể tích đo trên IFC × {STEEL_T_M3} tấn/m³ ({len(p.purlins)} thanh)")


def _masonry(p: Parts, add: Add) -> None:
    st = p.asm.st
    how = "thể tích tường trên IFC (đã trừ lỗ cửa) trừ phần cột, dầm nằm trong tường"
    add("XAY_NGOAI", f"Xây tường gạch dày {round(st.t_ext * 1000)} mm", "m3", p.net_volume(p.outer_walls), how)
    add("XAY_TRONG", f"Xây tường gạch dày {round(st.t_int * 1000)} mm", "m3", p.net_volume(p.partitions), how)
    add("BAC_TAM_CAP", "Bậc tam cấp xây gạch, ốp đá", "m3", volume(p.entrance_steps), "đo thể tích trên IFC")
    add("DOC_XE", "Dốc xe xuống hầm BTCT (bản dốc, tường chắn hai bên)", "m2",
        sum(float(e.props.get("dien_tich_m2", 0)) for e in p.model.by_class("IfcRamp")),
        "bề rộng dốc × chiều dài theo mặt dốc")


# ───────────────────────── hoàn thiện ─────────────────────────


def _upper_balconies(p: Parts):
    """Ban công, sân thượng nằm trên tầng 1."""
    return [b for b in p.bt.ban_cong if p.bt.storey_index(b.tang) > p.bt.ground_index]


def _finishes(p: Parts, coef: dict, add: Add) -> None:
    out_face = sum(m.face_out for m in p.outer_walls)
    in_face = sum(m.face_in for m in p.outer_walls + p.partitions + p.basement_walls)
    balconies = sum(b.hcn.area for b in _upper_balconies(p) if b.co_san)
    ceiling = sum(a for pid, a in p.rooms_clear.items() if p.asm.has_ceiling(pid)) + balconies
    add("TRAT_NGOAI", "Trát tường ngoài", "m2", out_face, "mặt ngoài tường bao, đo trên IFC, đã trừ lỗ cửa")
    add("TRAT_TRONG", "Trát tường trong", "m2", in_face,
        "mặt trong tường bao và hai mặt tường ngăn, đo trên IFC, đã trừ lỗ cửa")
    add("TRAT_TRAN", "Trát trần", "m2", ceiling,
        "diện tích lọt lòng các phòng có sàn bê tông phía trên + mặt dưới ban công tầng trên")
    add("SON_NGOAI", "Sơn tường ngoài (1 lót, 2 phủ)", "m2", out_face, "bằng diện tích trát ngoài")
    add("SON_TRONG", "Sơn tường trong và trần (1 lót, 2 phủ)", "m2", in_face + ceiling, "trát trong + trát trần")
    kind = {room.id: room.loai for room in p.bt.phong}
    add("LAT_NEN", "Lát nền gạch trong nhà", "m2",
        sum(a for pid, a in p.rooms_clear.items() if kind[pid] not in NO_TILES),
        "diện tích lọt lòng các phòng, trừ ô cầu thang, giếng thang máy, hầm để xe, xưởng")
    add("NEN_XUONG", "Nền xưởng bê tông mài, rắc tăng cứng bề mặt", "m2",
        sum(a for pid, a in p.rooms_clear.items() if kind[pid] == "xuong"), "diện tích lọt lòng các phòng xưởng")
    add("LAT_NGOAI", "Lát gạch ngoài trời (sảnh, ban công, sân thượng)", "m2",
        sum(b.hcn.area for b in p.bt.ban_cong), "diện tích mặt bằng ban công, sảnh, sân thượng")
    stair_finish = 0.0
    for e in p.model.by_class("IfcStair"):
        if "cao_bac_m" in e.props:
            s = e.props
            w = float(s["rong_ve_m"])
            stair_finish += int(s["so_bac"]) * (float(s["rong_bac_m"]) + float(s["cao_bac_m"])) * w
            stair_finish += float(s["sau_chieu_nghi_m"]) * (2 * w + 0.1)
    add("OP_THANG", "Ốp đá mặt bậc, cổ bậc, chiếu nghỉ, chiếu tới", "m2", stair_finish + floor_landings(p.asm),
        "số bậc × (rộng + cao bậc) × rộng vế + chiếu nghỉ + phần sàn trong ô thang")


# ───────────────────────── mái ─────────────────────────


def _roofs(p: Parts, coef: dict, add: Add) -> None:
    tile_style = p.asm.m("mai")
    curved = [m for m in p.roofs if p.props(m).get("kieu") == "cong"]
    metal = [m for m in p.roofs if p.els[m.tag].predefined == "GABLE_ROOF"]
    hipped = sum(m.up_by_style.get(tile_style, 0.0) for m in p.roofs if m not in curved and m not in metal)
    if tile_style.startswith("ton_"):
        add("LOP_TON", "Lợp tôn giả ngói trên xà gồ thép", "m2", hipped, "mặt tôn thật theo độ dốc, đo trên IFC")
    else:
        add("LOP_NGOI", "Lợp ngói trên hệ xà gồ, li tô thép", "m2", hipped, "mặt ngói thật theo độ dốc, đo trên IFC")
    add("LOP_NGOI_MUI_HAI", "Lợp ngói mũi hài hai lớp trên hệ hoành, rui, mè gỗ (mái cong)", "m2",
        sum(m.up_by_style.get(tile_style, 0.0) for m in curved), "mặt ngói thật theo độ cong, đo trên IFC")
    curved_props = [p.props(m) for m in curved]
    add("BO_MAI", "Bờ nóc, bờ dải xây gạch đắp vữa, kể cả đầu kìm hai đầu nóc", "m",
        sum(float(r["dai_bo_m"]) for r in curved_props), "dài theo đường bờ nóc và bờ dải trên mô hình")
    add("DAU_DAO", "Đầu đao đắp vữa ở góc mái cong", "cái",
        sum(int(r["so_dau_dao"]) for r in curved_props), "đếm các góc mái cong vút")
    add("CO_DIEM", "Cổ diêm gỗ giữa hai tầng mái chồng diêm (ván, song, cột trốn)", "m2",
        sum(float(r.get("dien_tich_co_diem_m2", 0)) for r in curved_props), "chu vi cổ diêm × chiều cao lộ ra")
    _metal_roofs(p, [p.props(m) for m in metal], add)
    _flat_roofs(p, add)


def _metal_roofs(p: Parts, roofs: list[dict], add: Add) -> None:
    add("LOP_TON_SONG", "Lợp tôn sóng mạ màu dày 0,45 mm trên xà gồ (mái tôn nhà xưởng, kể cả mái cửa trời)", "m2",
        sum(float(r["dien_tich_m2"]) for r in roofs), "mặt tôn theo độ dốc, tính từ hình học mái")
    add("CUA_TROI", "Cửa trời dọc nóc: khung, lá chớp tôn, tôn úp nóc", "m",
        sum(float(r.get("cua_troi_dai_m", 0)) for r in roofs), "chiều dài cửa trời dọc nóc")
    cut = sum((min(z1, cl.z1) - max(z0, cl.z0)) * (x1 - x0) for cl in p.asm.clads for x0, x1, z0, z1 in cl.opens
              if min(z1, cl.z1) > max(z0, cl.z0))
    clads = [e for e in p.model.by_class("IfcCovering") if e.predefined == "CLADDING"]
    gables = [e for e in clads if e.name == "Tôn ốp đầu hồi"]
    add("OP_TON_TUONG", "Ốp tôn sóng tường bao, đầu hồi trên xà gồ tường", "m2",
        sum(float(e.props["dien_tich_m2"]) for e in clads) - cut,
        f"dài × cao các tấm ốp, cộng {len(gables)} tam giác đầu hồi, trừ lỗ cửa")


def _flat_roofs(p: Parts, add: Add) -> None:
    flat = p.asm.m("mai_bang")
    add("MAI_BANG", "Chống thấm, láng vữa tạo dốc mái bằng", "m2",
        sum(m.up_by_style.get(flat, 0.0) for m in p.roofs), "mặt lớp chống thấm trên mái bằng, đo trên IFC")
    parapets = [e for e in p.model.by_class("IfcWall") if e.predefined == "PARAPET"]
    thick = round(p.asm.st.t_ext * 1000)
    add("TUONG_CHAN_MAI", f"Tường chắn mái xây gạch dày {thick} mm, trát sơn hai mặt, gờ đỉnh", "m2",
        sum(float(e.props["dai_m"]) * float(e.props["cao_m"]) for e in parapets), "dài theo mép mái × cao")
    lawns = [e for e in p.model.by_class("IfcCovering") if e.predefined == "ROOFING"]
    add("VUON_MAI", "Vườn trên mái: lớp thoát nước, vải lọc, đất trồng, thảm cỏ", "m2",
        sum(float(e.props["dien_tich_m2"]) for e in lawns), "diện tích thảm cỏ (trừ lối đi lát quanh mép)")


# ───────────────────────── cửa, lan can, trang trí ─────────────────────────


def _openings_and_trim(p: Parts, coef: dict, add: Add) -> None:
    _doors_and_windows(p, add)
    _railings(p, add)
    bt, model = p.bt, p.model
    add("PHAO_CHI", "Phào chỉ (chân tường, tầng, đỉnh tường, quanh cửa, mép ban công)", "m",
        sum(float(e.props.get("dai_m", 0)) for e in model.elements if e.predefined == "MOLDING"),
        "chiều dài theo đường chạy phào")
    add("COT_TRON", "Cột tròn tân cổ điển (thân, đầu, chân cột)", "cái",
        sum(c.mau == "tron_tan_co_dien" for c in bt.cot), "đếm theo bản thiết kế")
    add("COT_VUONG", "Cột vuông trang trí (đế, thân, mũ cột)", "cái", sum(c.mau == "vuong" for c in bt.cot),
        "đếm theo bản thiết kế")
    transport = model.by_class("IfcTransportElement")
    cranes = [e for e in transport if e.predefined == "CRANEWAY"]
    add("THANG_MAY", "Thang máy chở người, lắp đặt trọn bộ (cabin, cửa tầng, máy kéo)", "cái",
        len(transport) - len(cranes), "mỗi giếng thang một bộ")
    add("CAU_TRUC", "Cầu trục dầm đơn chạy trên ray, palăng điện, lắp đặt (tính theo sức nâng)", "tấn",
        sum(float(e.props["tai_trong_t"]) for e in cranes), f"{len(cranes)} bộ; dầm ray tính trong kết cấu thép")


def _doors_and_windows(p: Parts, add: Add) -> None:
    model = p.model

    def size(sel) -> float:
        return sum(float(e.props["rong_m"]) * float(e.props["cao_m"]) for e in sel)

    doors: dict[str, list] = {"go": [], "kinh": [], "cuon": []}
    for e in model.by_class("IfcDoor"):
        doors.setdefault(DOOR_TEMPLATES[str(e.props["mau"])][0], []).append(e)
    windows = model.by_class("IfcWindow")
    add("CUA_DI_GO", "Cửa đi gỗ", "m2", size(doors["go"]),
        f"{len(doors['go'])} bộ, rộng × cao (phần vòm tính đủ hình chữ nhật)")
    add("CUA_DI_KINH", "Cửa đi khung nhôm kính", "m2", size(doors["kinh"]), f"{len(doors['kinh'])} bộ, rộng × cao")
    add("CUA_SO", "Cửa sổ khung nhôm kính", "m2", size(windows), f"{len(windows)} bộ, rộng × cao")
    add("CUA_CUON", "Cửa cuốn thép khổ lớn, mô tơ điện", "m2", size(doors["cuon"]),
        f"{len(doors['cuon'])} bộ, rộng × cao")
    curtain = model.by_class("IfcCurtainWall")
    add("VACH_KINH", "Vách kính treo khung nhôm, kính hộp, kính mờ che đầu sàn", "m2",
        sum(float(e.props["dien_tich_m2"]) for e in curtain),
        f"{len(curtain)} mảng (mỗi mặt, mỗi tầng một mảng), dài × cao tầng; cửa đi lắp trong vách tính riêng")
    add("LAM_NHOM", "Lam nhôm dọc che nắng, sơn tĩnh điện", "m",
        sum(int(e.props["so_lam"]) * float(e.props["cao_m"]) for e in model.by_class("IfcShadingDevice")),
        "số lam × chiều cao mỗi lam")
    add("BON_CAY", "Bồn cây xây ốp đá trên mái, kể cả cây bụi", "cái",
        sum(int(e.props["so_bon"]) for e in model.by_class("IfcGeographicElement")), "đếm trên mô hình")


def _railings(p: Parts, add: Add) -> None:
    def length(kind: str) -> float:
        return sum(float(e.props.get("dai_m", 0)) for e in p.model.by_class("IfcRailing")
                   if e.props.get("kieu", "con_tien") == kind)

    add("LAN_CAN", "Lan can con tiện", "m", length("con_tien"), "chiều dài theo tay vịn")
    add("LAN_CAN_THEP", "Lan can song thép sơn tĩnh điện", "m", length("song_thep"), "chiều dài theo tay vịn")
    add("LAN_CAN_KINH", "Lan can kính cường lực, trụ và tay vịn thép", "m", length("kinh"), "chiều dài theo tay vịn")
    add("LAN_CAN_XAY", f"Lan can tường lửng xây gạch dày {round(PARAPET_T * 1000)} mm, có gờ đỉnh", "m",
        length("tuong_lung"), "chiều dài theo tim tường")


# ───────────────────────── mô hình không vẽ: ước theo diện tích sàn và số phòng vệ sinh ─────────────────────────


def _allowances(p: Parts, coef: dict, add: Add) -> None:
    toilets = [room for room in p.bt.phong if room.loai == "wc"]
    add("DIEN_NUOC", "Điện, cấp thoát nước trong nhà", "m2", sum(floor_area(p.bt, t.id) for t in p.bt.tang),
        "theo tổng diện tích sàn")
    wet = sum(p.rooms_clear[room.id] for room in toilets) + sum(b.hcn.area for b in _upper_balconies(p))
    add("CHONG_THAM", "Chống thấm sàn vệ sinh, ban công, sân thượng", "m2", wet,
        "lọt lòng phòng vệ sinh + ban công, sân thượng tầng trên")
    add("THIET_BI_VS", "Thiết bị vệ sinh (bồn cầu, lavabo, sen vòi)", "bộ", len(toilets), "mỗi phòng vệ sinh một bộ")


_FILLERS = {
    "Phần ngầm": _foundations,
    "Phần thân": _structure,
    "Hoàn thiện": _finishes,
    "Mái": _roofs,
    "Cửa, lan can, trang trí": _openings_and_trim,
    "Phần khác (ước theo diện tích)": _allowances,
}
SECTIONS = tuple(_FILLERS)
