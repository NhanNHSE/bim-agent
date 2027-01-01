"""Khuôn ô nhập của màn chuyên sâu: nhãn, đơn vị, giới hạn, lựa chọn cho từng trường của bản thiết kế.

Giới hạn lấy từ khuôn mẫu pydantic, nhãn tiếng Việt ghi ở đây; test bắt buộc trường mới của khuôn mẫu phải có nhãn hoặc
được ẩn có chủ ý.
"""

from __future__ import annotations

import json
import typing
from functools import lru_cache
from typing import Any

import annotated_types as at
from pydantic import BaseModel

from backend.building.library.door_shapes import DOOR_TEMPLATES, WINDOW_TEMPLATES
from backend.building.library.styles import LIBRARY_DIR, available_styles, load_materials
from backend.design.schema import (
    HCN,
    Bac,
    BanCong,
    CauTruc,
    Cot,
    Cua,
    DocXe,
    Khoi,
    KhuDat,
    Lam,
    Mai,
    Phong,
    Tang,
    VachKinh,
)

SECTION_MODELS: dict[str, type[BaseModel]] = {"khu_dat": KhuDat, "tang": Tang, "khoi": Khoi, "phong": Phong, "cua": Cua,
                                               "cot": Cot, "ban_cong": BanCong, "mai": Mai, "bac": Bac, "doc_xe": DocXe,
                                               "vach_kinh": VachKinh, "lam": Lam, "cau_truc": CauTruc}
SECTION_LABELS = {"chung": "Bản thiết kế", "khu_dat": "Khu đất", "tang": "Tầng", "khoi": "Khối nhà", "phong": "Phòng",
                  "cua": "Cửa", "cot": "Cột", "ban_cong": "Ban công, sảnh", "mai": "Mái", "bac": "Bậc tam cấp",
                  "doc_xe": "Dốc xe", "vach_kinh": "Vách kính treo", "lam": "Lam che nắng", "cau_truc": "Cầu trục",
                  "phong_cach": "Phong cách"}
# trường không sửa trên form (vẫn có nhãn để so sánh phiên bản đọc được): đổi chúng làm đổi cấu trúc, nhờ agent thì hơn
HIDDEN_FIELDS: dict[str, tuple[str, ...]] = {"phong": ("id", "tang"), "cua": ("id", "loai", "phong"),
                                             "cot": ("id", "mau", "tang"),
                                             "ban_cong": ("id", "tang"), "mai": ("id", "kieu", "tren_tang"),
                                             "tang": ("id",), "khoi": ("id", "nhip_x_m", "nhip_y_m"), "bac": ("id",),
                                             "doc_xe": ("id",),
                                             "vach_kinh": ("id", "khoi"), "lam": ("id", "khoi"),
                                             "cau_truc": ("id", "khoi")}

RECT_FIELDS = [("hcn.x", "Cách mép trái khu đất (x)"), ("hcn.y", "Cách mép đường (y)"), ("hcn.rong", "Rộng"),
       ("hcn.sau", "Sâu")]
# (khoá, nhãn) theo thứ tự hiện trên form; khoá có dấu chấm là trường lồng
FIELD_LABELS: dict[str, list[tuple[str, str]]] = {
    "khu_dat": [("rong_m", "Cạnh giáp đường"), ("dai_m", "Chiều sâu lô"),
                ("cot_san_m", "Cao độ sân so với sàn tầng 1")],
    "tang": [("ten", "Tên"), ("cao_m", "Chiều cao tầng"), ("giong_tang", "Giống tầng (tầng điển hình)"),
             ("ham", "Tầng hầm (dưới mặt đất)"), ("vat_lieu_tuong", "Vật liệu tường ngoài riêng của tầng")],
    "khoi": [*RECT_FIELDS, ("tu_tang", "Từ tầng"), ("den_tang", "Đến tầng"), ("luoi_cot_m", "Lưới cột"),
             ("thong_tang", "Thông tầng (cao suốt, không sàn giữa)"),
             ("cao_m", "Chiều cao riêng (khối một tầng đứng rời)"),
             ("nen_m", "Cốt nền riêng (khối một tầng đứng rời)")],
    "phong": [("ten", "Tên"), ("loai", "Công năng"), *RECT_FIELDS, ("mo_thong", "Thông với (không có tường ngăn)"),
              ("ho", "Hở ra ngoài trời (hành lang hở, hiên)"), ("dt_yeu_cau_m2", "Diện tích yêu cầu")],
    "cua": [("mau", "Kiểu cửa"), ("canh", "Nằm ở cạnh"), ("cach_m", "Tâm cửa cách đầu cạnh"), ("rong_m", "Rộng"),
            ("cao_m", "Cao, kể cả vòm"), ("be_cua_m", "Bệ cửa cách sàn")],
    "cot": [("x", "Cách mép trái khu đất (x)"), ("y", "Cách mép đường (y)"), ("duong_kinh_m", "Đường kính")],
    "ban_cong": [("ten", "Tên"), *RECT_FIELDS, ("lan_can", "Lan can"), ("canh_lan_can", "Lan can ở cạnh"),
                 ("co_san", "Có sàn riêng")],
    "mai": [("doc_deg", "Dốc"), ("vuon_m", "Vươn ra khỏi tường"), ("tuong_chan_m", "Tường chắn mái (mái bằng)"),
            ("lan_can", "Mép mái (mái bằng)"), ("vuon", "Vườn trên mái (mái bằng)"),
            ("chong_diem", "Chồng diêm: hai tầng mái (mái cong)"), ("lui_m", "Cổ diêm lùi vào từ mép tường"),
            ("co_diem_m", "Cổ diêm cao"), ("cua_troi", "Cửa trời dọc nóc (mái tôn)"),
            ("cua_troi_rong_m", "Cửa trời rộng"), ("xa_go_m", "Khoảng cách xà gồ (mái tôn)"), *RECT_FIELDS],
    "bac": [*RECT_FIELDS, ("huong_xuong", "Hướng bậc đi xuống")],
    "doc_xe": [*RECT_FIELDS, ("huong_xuong", "Đầu thấp (chạm tường hầm) ở phía"), ("tang", "Xuống tầng hầm")],
    "vach_kinh": [("canh", "Mặt nhà"), ("tu_tang", "Từ tầng"), ("den_tang", "Đến tầng"),
                  ("o_rong_m", "Khoảng cách đố dọc")],
    "lam": [("canh", "Mặt nhà"), ("tu_tang", "Từ tầng"), ("den_tang", "Đến tầng"), ("buoc_m", "Khoảng cách lam"),
            ("sau_m", "Bề sâu lam")],
    "cau_truc": [("nhip", "Chạy dọc nhịp số"), ("tai_trong_t", "Sức nâng"), ("cao_ray_m", "Cao độ mặt ray")],
}
HIDDEN_LABELS = {"id": "Mã", "tang": "Tầng", "loai": "Loại", "phong": "Phòng", "mau": "Mẫu", "kieu": "Kiểu",
                 "tren_tang": "Trên tầng", "khoi": "Khối", "nhip_x_m": "Các gian theo chiều rộng",
                 "nhip_y_m": "Các gian theo chiều sâu"}
EMPTY_TEXT = {("cua", "cach_m"): "giữa cạnh", ("cua", "be_cua_m"): "mặc định (cửa sổ 0,9 m, vách kính và cửa đi 0)",
              ("tang", "vat_lieu_tuong"): "theo gói phong cách",
              ("ban_cong", "canh_lan_can"): "mọi cạnh không giáp nhà", ("phong", "dt_yeu_cau_m2"): "chưa nêu",
              ("tang", "giong_tang"): "không (tầng có phòng riêng)", ("phong", "ho"): "không (phòng kín)",
              ("khoi", "luoi_cot_m"): "không (cột theo tường)", ("khoi", "cao_m"): "bằng chiều cao tầng",
              ("khoi", "nen_m"): "bằng sàn tầng 1",
              ("vach_kinh", "tu_tang"): "tầng thấp nhất của khối", ("vach_kinh", "den_tang"): "tầng cao nhất của khối",
              ("lam", "tu_tang"): "tầng thấp nhất của khối", ("lam", "den_tang"): "tầng cao nhất của khối"}
REFERENCES = {("khoi", "tu_tang"): "tang", ("khoi", "den_tang"): "tang", ("phong", "mo_thong"): "phong_cung_tang",
              ("tang", "giong_tang"): "tang", ("doc_xe", "tang"): "tang",
              ("vach_kinh", "tu_tang"): "tang", ("vach_kinh", "den_tang"): "tang", ("lam", "tu_tang"): "tang",
              ("lam", "den_tang"): "tang"}
NUMBER_STEP = {"doc_deg": 1, "cot_san_m": 0.05, "dt_yeu_cau_m2": 0.5, "nhip": 1, "tai_trong_t": 1}

ROOM_TYPES = {"khach": "Phòng khách", "an": "Phòng ăn", "bep": "Bếp", "ngu": "Phòng ngủ", "wc": "WC",
              "thang": "Cầu thang", "sanh": "Sảnh", "hanh_lang": "Hành lang", "tho": "Phòng thờ", "giat": "Giặt phơi",
              "sinh_hoat": "Sinh hoạt chung", "lam_viec": "Phòng làm việc", "kho": "Kho", "hoc": "Phòng học",
              "can_ho": "Căn hộ", "thuong_mai": "Cửa hàng, thương mại", "thang_may": "Thang máy",
              "de_xe": "Để xe", "van_phong": "Văn phòng", "ky_thuat": "Phòng kỹ thuật", "xuong": "Xưởng sản xuất",
              "khac": "Khác"}
SIDES = {"truoc": "Phía trước (giáp đường)", "sau": "Phía sau", "trai": "Bên trái", "phai": "Bên phải"}
RAILINGS = {"con_tien": "Con tiện", "song_thep": "Song thép", "tuong_lung": "Tường lửng", "kinh": "Kính",
            "khong": "Không có"}
DOOR_NAMES = {"vom": "Vòm bán nguyệt", "vom_thap": "Vòm thấp", "chu_nhat": "Chữ nhật", "mat_kinh": "Vách kính khổ lớn",
              "vom_go": "Gỗ, ô kính vòm", "go": "Gỗ pano", "kinh": "Kính khung nhôm", "vom_kinh": "Kính, đỉnh vòm",
              "thang_may": "Cửa thang máy", "buc_ban": "Cửa bức bàn (gỗ, song trên, pano dưới)",
              "cuon": "Cửa cuốn thép"}
ROOF_KINDS = {"chop": "Mái chóp", "bang": "Mái bằng", "cong": "Mái cong đầu đao", "ton": "Mái tôn dốc thấp"}
CHOICES = {"loai": ROOM_TYPES, "canh": SIDES, "huong_xuong": SIDES, "canh_lan_can": SIDES, "lan_can": RAILINGS,
           "ho": RAILINGS, "kieu": ROOF_KINDS}
SECTION_CHOICES = {("mai", "lan_can"): {"tuong": "Tường chắn mái",
                                        "kinh": "Lan can kính"}}  # cùng tên trường, khác nghĩa
MATERIAL_ROLES = {"tuong_ngoai": "Tường ngoài", "tuong_trong": "Tường trong", "phao": "Phào chỉ", "mai": "Mái",
                  "diem_mai": "Diềm mái", "bung_mai": "Bụng mái", "san": "Sàn", "ket_cau": "Kết cấu",
                  "san_ngoai": "Sàn ngoài trời", "nen": "Nền", "bac": "Bậc", "cau_thang": "Cầu thang",
                  "khung_cua": "Khung cửa", "canh_cua": "Cánh cửa", "kinh": "Kính", "cot": "Cột", "lan_can": "Lan can",
                  "lan_can_thep": "Lan can thép", "mai_bang": "Mái bằng (chống thấm)", "tuong_ham": "Tường hầm",
                  "doc_xe": "Dốc xe", "thang_may": "Thang máy", "kinh_vach": "Kính vách kính treo",
                  "kinh_mo": "Kính mờ che đầu sàn", "khung_vach": "Khung nhôm vách kính", "lam": "Lam che nắng",
                  "co_mai": "Cỏ trên mái", "bon_cay": "Bồn cây", "cay": "Cây bụi", "khung_go": "Khung gỗ (cột, xà)",
                  "chan_tang": "Chân tảng đá", "bo_mai": "Bờ nóc, bờ dải, đầu đao", "co_diem": "Cổ diêm",
                  "san_truoc": "Sân trước (lát)", "ton_mai": "Tôn lợp mái", "ton_tuong": "Tôn ốp tường",
                  "thep_ket_cau": "Khung thép", "xa_go": "Xà gồ thép", "cua_cuon": "Cửa cuốn", "cau_truc": "Cầu trục"}
OPENING_KINDS = {"cua_so": "Cửa sổ", "cua_di": "Cửa đi"}


# ───────────────────────── khuôn mẫu cho ô nhập ─────────────────────────


def _limits(model: type[BaseModel], name: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for m in model.model_fields[name].metadata:
        for cls, key, attr in ((at.Gt, "lon_hon", "gt"), (at.Ge, "toi_thieu", "ge"), (at.Lt, "nho_hon", "lt"),
                               (at.Le, "toi_da", "le")):
            if isinstance(m, cls):
                out[key] = float(getattr(m, attr))
    return out


def _literal(tp: Any) -> tuple[str, ...]:
    """Các giá trị Literal trong một kiểu (kể cả list[Literal] | None)."""
    if typing.get_origin(tp) is typing.Literal:
        return tuple(typing.get_args(tp))
    for a in typing.get_args(tp):
        if vals := _literal(a):
            return vals
    return ()


def _field_type(muc: str, name: str) -> str:
    tp = SECTION_MODELS[muc].model_fields[name].annotation
    if tp is bool:
        return "bat"
    if typing.get_origin(tp) is list or "list[" in str(tp):
        return "nhieu"
    if _literal(tp) or (muc, name) in REFERENCES or name == "mau":
        return "chon"
    return "chu" if tp is str else "so"


def field_spec(muc: str, khoa: str, nhan: str) -> dict[str, Any]:
    model = SECTION_MODELS[muc]
    name, _, sub = khoa.partition(".")
    if sub:  # hcn.x…: giới hạn lấy từ khuôn HCN
        return {"khoa": khoa, "nhan": nhan, "kieu": "so", "don_vi": "m", "buoc": 0.05, **_limits(HCN, sub)}
    f: dict[str, Any] = {"khoa": khoa, "nhan": nhan, "kieu": _field_type(muc, name), **_limits(model, name)}
    if f["kieu"] == "so":
        f["don_vi"] = ("°" if name.endswith("_deg") else "m²" if name.endswith("_m2") else "tấn"
                       if name.endswith("_t") else "m" if name.endswith("_m") or name in ("x", "y") else "")
        f["buoc"] = NUMBER_STEP.get(name, 0.05)
    if vals := _literal(model.model_fields[name].annotation):
        labels = choice_labels(muc, name)
        f["lua_chon"] = [[v, labels[v]] for v in vals]
    if (muc, name) in REFERENCES:
        f["tham_chieu"] = REFERENCES[(muc, name)]
    if (muc, name) in EMPTY_TEXT:
        f["trong"] = EMPTY_TEXT[(muc, name)]
    if muc == "cua" and name == "mau":
        f["lua_chon_theo"] = {"cua_so": [[k, DOOR_NAMES[k]] for k in WINDOW_TEMPLATES],
                              "cua_di": [[k, DOOR_NAMES[k]] for k in DOOR_TEMPLATES]}
    desc = model.model_fields[name].description
    if desc and f["kieu"] != "chon":
        f["goi_y"] = desc
    return f


def choice_labels(muc: str, name: str) -> dict[str, str]:
    return SECTION_CHOICES.get((muc, name)) or CHOICES.get(name, {})


@lru_cache(maxsize=1)
def editor_form() -> dict[str, Any]:
    """Mô tả ô nhập cho từng mục: nhãn, kiểu, đơn vị, giới hạn, lựa chọn. Kèm danh mục phong cách và vật liệu."""
    styles = {}
    for key in available_styles():
        raw = json.loads((LIBRARY_DIR / "styles" / f"{key}.json").read_text(encoding="utf-8"))
        styles[key] = raw
    mats = load_materials()
    return {
        "muc": {m: {"nhan": SECTION_LABELS[m], "truong": [field_spec(m, k, n) for k, n in FIELD_LABELS[m]]}
                for m in SECTION_MODELS},
        "phong_cach": {"goi": [[k, v["ten"]] for k, v in styles.items()],
                       "vai_tro": {k: v["vat_lieu"] for k, v in styles.items()},
                       "nhan_vai_tro": MATERIAL_ROLES, "vat_lieu": [[k, m.ten] for k, m in mats.items()],
                       "khung": {k: v.get("khung", "btct") for k, v in styles.items()}},
        "ten_loai_cua": OPENING_KINDS,
        "ten_kieu_mai": ROOF_KINDS,
    }


# ───────────────────────── tên đọc được ─────────────────────────


def number_text(x: Any) -> str:
    return f"{round(float(x), 3):g}".replace(".", ",")
