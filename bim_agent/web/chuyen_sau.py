"""Màn chuyên sâu (màn 5): sửa thông số bản thiết kế qua bản nháp có kiểm tra nhanh tức thì, so sánh và quay lại phiên
bản, nhật ký công cụ agent đã gọi, cài đặt agent.

    du-an/<mã>/nhap.json   {tu_ban, luc, ban_thiet_ke, thay_doi}   bản nháp đang sửa (mỗi dự án một bản)

Sửa tay đi qua đúng thao tác của công cụ `sua_thiet_ke` (apply_ops) và cùng khuôn mẫu, cùng bộ luật với agent. Bản nháp
chưa phải phiên bản: chỉ khi bấm "Kiểm tra đầy đủ và dựng lại" mới lưu thành phiên bản mới (việc `sua_tay`, không gọi
AI).
Nhãn và giới hạn của ô nhập lấy từ khuôn mẫu pydantic (giới hạn) cộng bảng nhãn tiếng Việt ở đây; test bắt buộc trường
mới của khuôn mẫu phải có nhãn hoặc được ẩn có chủ ý.
"""

from __future__ import annotations

import json
import os
import re
import threading
import time
import typing
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

import annotated_types as at
from pydantic import BaseModel, ValidationError

from bim_agent.agent.session import Session, replace_file
from bim_agent.agent.tools import LIST_SECTIONS, EditError, apply_ops
from bim_agent.design.schema import (
    HCN,
    TEN_LOAI_CONG_TRINH,
    Bac,
    BanCong,
    BanThietKe,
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
from bim_agent.library.components import DOOR_TEMPLATES, WINDOW_TEMPLATES
from bim_agent.library.styles import HERE as LIBRARY
from bim_agent.library.styles import available_styles, load_materials
from bim_agent.web.cai_dat import GIOI_HAN, MAC_DINH, doc_cai_dat
from bim_agent.web.hang_doi import HOAT_DONG, danh_sach_viec, them_viec, xuat_lai_neu_bi_ngung
from bim_agent.web.ket_qua import ban_giao
from bim_agent.web.tien_trinh import _dem, _thao_tac, cac_luot, doc_nhat_ky, tieu_de_luot

NHAP = "nhap.json"
_khoa = threading.Lock()  # hai lần sửa cùng lúc (hai thẻ trình duyệt) không ghi đè nhau

MO_HINH: dict[str, type[BaseModel]] = {"khu_dat": KhuDat, "tang": Tang, "khoi": Khoi, "phong": Phong, "cua": Cua,
                                        "cot": Cot, "ban_cong": BanCong, "mai": Mai, "bac": Bac, "doc_xe": DocXe,
                                        "vach_kinh": VachKinh, "lam": Lam, "cau_truc": CauTruc}
NHAN_MUC = {"chung": "Bản thiết kế", "khu_dat": "Khu đất", "tang": "Tầng", "khoi": "Khối nhà", "phong": "Phòng",
            "cua": "Cửa", "cot": "Cột", "ban_cong": "Ban công, sảnh", "mai": "Mái", "bac": "Bậc tam cấp",
            "doc_xe": "Dốc xe", "vach_kinh": "Vách kính treo", "lam": "Lam che nắng", "cau_truc": "Cầu trục",
            "phong_cach": "Phong cách"}
# trường không sửa trên form (vẫn có nhãn để so sánh phiên bản đọc được): đổi chúng làm đổi cấu trúc, nhờ agent thì hơn
AN: dict[str, tuple[str, ...]] = {"phong": ("id", "tang"), "cua": ("id", "loai", "phong"), "cot": ("id", "mau", "tang"),
                                  "ban_cong": ("id", "tang"), "mai": ("id", "kieu", "tren_tang"),
                                  "tang": ("id",), "khoi": ("id", "nhip_x_m", "nhip_y_m"), "bac": ("id",),
                                  "doc_xe": ("id",),
                                  "vach_kinh": ("id", "khoi"), "lam": ("id", "khoi"), "cau_truc": ("id", "khoi")}

O_HCN = [("hcn.x", "Cách mép trái khu đất (x)"), ("hcn.y", "Cách mép đường (y)"), ("hcn.rong", "Rộng"),
       ("hcn.sau", "Sâu")]
# (khoá, nhãn) theo thứ tự hiện trên form; khoá có dấu chấm là trường lồng
TRUONG: dict[str, list[tuple[str, str]]] = {
    "khu_dat": [("rong_m", "Cạnh giáp đường"), ("dai_m", "Chiều sâu lô"),
                ("cot_san_m", "Cao độ sân so với sàn tầng 1")],
    "tang": [("ten", "Tên"), ("cao_m", "Chiều cao tầng"), ("giong_tang", "Giống tầng (tầng điển hình)"),
             ("ham", "Tầng hầm (dưới mặt đất)"), ("vat_lieu_tuong", "Vật liệu tường ngoài riêng của tầng")],
    "khoi": [*O_HCN, ("tu_tang", "Từ tầng"), ("den_tang", "Đến tầng"), ("luoi_cot_m", "Lưới cột"),
             ("thong_tang", "Thông tầng (cao suốt, không sàn giữa)")],
    "phong": [("ten", "Tên"), ("loai", "Công năng"), *O_HCN, ("mo_thong", "Thông với (không có tường ngăn)"),
              ("ho", "Hở ra ngoài trời (hành lang hở, hiên)"), ("dt_yeu_cau_m2", "Diện tích yêu cầu")],
    "cua": [("mau", "Kiểu cửa"), ("canh", "Nằm ở cạnh"), ("cach_m", "Tâm cửa cách đầu cạnh"), ("rong_m", "Rộng"),
            ("cao_m", "Cao, kể cả vòm"), ("be_cua_m", "Bệ cửa cách sàn")],
    "cot": [("x", "Cách mép trái khu đất (x)"), ("y", "Cách mép đường (y)"), ("duong_kinh_m", "Đường kính")],
    "ban_cong": [("ten", "Tên"), *O_HCN, ("lan_can", "Lan can"), ("canh_lan_can", "Lan can ở cạnh"),
                 ("co_san", "Có sàn riêng")],
    "mai": [("doc_deg", "Dốc"), ("vuon_m", "Vươn ra khỏi tường"), ("tuong_chan_m", "Tường chắn mái (mái bằng)"),
            ("lan_can", "Mép mái (mái bằng)"), ("vuon", "Vườn trên mái (mái bằng)"),
            ("chong_diem", "Chồng diêm: hai tầng mái (mái cong)"), ("lui_m", "Cổ diêm lùi vào từ mép tường"),
            ("co_diem_m", "Cổ diêm cao"), ("cua_troi", "Cửa trời dọc nóc (mái tôn)"),
            ("cua_troi_rong_m", "Cửa trời rộng"), ("xa_go_m", "Khoảng cách xà gồ (mái tôn)"), *O_HCN],
    "bac": [*O_HCN, ("huong_xuong", "Hướng bậc đi xuống")],
    "doc_xe": [*O_HCN, ("huong_xuong", "Đầu thấp (chạm tường hầm) ở phía"), ("tang", "Xuống tầng hầm")],
    "vach_kinh": [("canh", "Mặt nhà"), ("tu_tang", "Từ tầng"), ("den_tang", "Đến tầng"),
                  ("o_rong_m", "Khoảng cách đố dọc")],
    "lam": [("canh", "Mặt nhà"), ("tu_tang", "Từ tầng"), ("den_tang", "Đến tầng"), ("buoc_m", "Khoảng cách lam"),
            ("sau_m", "Bề sâu lam")],
    "cau_truc": [("nhip", "Chạy dọc nhịp số"), ("tai_trong_t", "Sức nâng"), ("cao_ray_m", "Cao độ mặt ray")],
}
NHAN_AN = {"id": "Mã", "tang": "Tầng", "loai": "Loại", "phong": "Phòng", "mau": "Mẫu", "kieu": "Kiểu",
           "tren_tang": "Trên tầng", "khoi": "Khối", "nhip_x_m": "Các gian theo chiều rộng",
           "nhip_y_m": "Các gian theo chiều sâu"}
TRONG = {("cua", "cach_m"): "giữa cạnh", ("cua", "be_cua_m"): "mặc định (cửa sổ 0,9 m, vách kính và cửa đi 0)",
         ("tang", "vat_lieu_tuong"): "theo gói phong cách",
         ("ban_cong", "canh_lan_can"): "mọi cạnh không giáp nhà", ("phong", "dt_yeu_cau_m2"): "chưa nêu",
         ("tang", "giong_tang"): "không (tầng có phòng riêng)", ("phong", "ho"): "không (phòng kín)",
         ("khoi", "luoi_cot_m"): "không (cột theo tường)",
         ("vach_kinh", "tu_tang"): "tầng thấp nhất của khối", ("vach_kinh", "den_tang"): "tầng cao nhất của khối",
         ("lam", "tu_tang"): "tầng thấp nhất của khối", ("lam", "den_tang"): "tầng cao nhất của khối"}
THAM_CHIEU = {("khoi", "tu_tang"): "tang", ("khoi", "den_tang"): "tang", ("phong", "mo_thong"): "phong_cung_tang",
              ("tang", "giong_tang"): "tang", ("doc_xe", "tang"): "tang",
              ("vach_kinh", "tu_tang"): "tang", ("vach_kinh", "den_tang"): "tang", ("lam", "tu_tang"): "tang",
              ("lam", "den_tang"): "tang"}
BUOC = {"doc_deg": 1, "cot_san_m": 0.05, "dt_yeu_cau_m2": 0.5, "nhip": 1, "tai_trong_t": 1}

LOAI_PHONG = {"khach": "Phòng khách", "an": "Phòng ăn", "bep": "Bếp", "ngu": "Phòng ngủ", "wc": "WC",
              "thang": "Cầu thang", "sanh": "Sảnh", "hanh_lang": "Hành lang", "tho": "Phòng thờ", "giat": "Giặt phơi",
              "sinh_hoat": "Sinh hoạt chung", "lam_viec": "Phòng làm việc", "kho": "Kho", "hoc": "Phòng học",
              "can_ho": "Căn hộ", "thuong_mai": "Cửa hàng, thương mại", "thang_may": "Thang máy",
              "de_xe": "Để xe", "van_phong": "Văn phòng", "ky_thuat": "Phòng kỹ thuật", "xuong": "Xưởng sản xuất",
              "khac": "Khác"}
CANH = {"truoc": "Phía trước (giáp đường)", "sau": "Phía sau", "trai": "Bên trái", "phai": "Bên phải"}
LAN_CAN = {"con_tien": "Con tiện", "song_thep": "Song thép", "tuong_lung": "Tường lửng", "kinh": "Kính",
           "khong": "Không có"}
MAU_CUA = {"vom": "Vòm bán nguyệt", "vom_thap": "Vòm thấp", "chu_nhat": "Chữ nhật", "mat_kinh": "Vách kính khổ lớn",
           "vom_go": "Gỗ, ô kính vòm", "go": "Gỗ pano", "kinh": "Kính khung nhôm", "vom_kinh": "Kính, đỉnh vòm",
           "thang_may": "Cửa thang máy", "buc_ban": "Cửa bức bàn (gỗ, song trên, pano dưới)",
           "cuon": "Cửa cuốn thép"}
KIEU_MAI = {"chop": "Mái chóp", "bang": "Mái bằng", "cong": "Mái cong đầu đao", "ton": "Mái tôn dốc thấp"}
LUA_CHON = {"loai": LOAI_PHONG, "canh": CANH, "huong_xuong": CANH, "canh_lan_can": CANH, "lan_can": LAN_CAN,
            "ho": LAN_CAN, "kieu": KIEU_MAI}
LUA_CHON_MUC = {("mai", "lan_can"): {"tuong": "Tường chắn mái", "kinh": "Lan can kính"}}  # cùng tên trường, khác nghĩa
VAI_TRO = {"tuong_ngoai": "Tường ngoài", "tuong_trong": "Tường trong", "phao": "Phào chỉ", "mai": "Mái",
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
TEN_LOAI_CUA = {"cua_so": "Cửa sổ", "cua_di": "Cửa đi"}


# ───────────────────────── khuôn mẫu cho ô nhập ─────────────────────────


def _gioi_han(model: type[BaseModel], name: str) -> dict[str, float]:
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


def _kieu(muc: str, name: str) -> str:
    tp = MO_HINH[muc].model_fields[name].annotation
    if tp is bool:
        return "bat"
    if typing.get_origin(tp) is list or "list[" in str(tp):
        return "nhieu"
    if _literal(tp) or (muc, name) in THAM_CHIEU or name == "mau":
        return "chon"
    return "chu" if tp is str else "so"


def _truong(muc: str, khoa: str, nhan: str) -> dict[str, Any]:
    model = MO_HINH[muc]
    name, _, sub = khoa.partition(".")
    if sub:  # hcn.x…: giới hạn lấy từ khuôn HCN
        return {"khoa": khoa, "nhan": nhan, "kieu": "so", "don_vi": "m", "buoc": 0.05, **_gioi_han(HCN, sub)}
    f: dict[str, Any] = {"khoa": khoa, "nhan": nhan, "kieu": _kieu(muc, name), **_gioi_han(model, name)}
    if f["kieu"] == "so":
        f["don_vi"] = ("°" if name.endswith("_deg") else "m²" if name.endswith("_m2") else "tấn"
                       if name.endswith("_t") else "m" if name.endswith("_m") or name in ("x", "y") else "")
        f["buoc"] = BUOC.get(name, 0.05)
    if vals := _literal(model.model_fields[name].annotation):
        labels = _nhan_lua_chon(muc, name)
        f["lua_chon"] = [[v, labels[v]] for v in vals]
    if (muc, name) in THAM_CHIEU:
        f["tham_chieu"] = THAM_CHIEU[(muc, name)]
    if (muc, name) in TRONG:
        f["trong"] = TRONG[(muc, name)]
    if muc == "cua" and name == "mau":
        f["lua_chon_theo"] = {"cua_so": [[k, MAU_CUA[k]] for k in WINDOW_TEMPLATES],
                              "cua_di": [[k, MAU_CUA[k]] for k in DOOR_TEMPLATES]}
    desc = model.model_fields[name].description
    if desc and f["kieu"] != "chon":
        f["goi_y"] = desc
    return f


def _nhan_lua_chon(muc: str, name: str) -> dict[str, str]:
    return LUA_CHON_MUC.get((muc, name)) or LUA_CHON.get(name, {})


@lru_cache(maxsize=1)
def khuon_mau() -> dict[str, Any]:
    """Mô tả ô nhập cho từng mục: nhãn, kiểu, đơn vị, giới hạn, lựa chọn. Kèm danh mục phong cách và vật liệu."""
    styles = {}
    for key in available_styles():
        raw = json.loads((LIBRARY / "styles" / f"{key}.json").read_text(encoding="utf-8"))
        styles[key] = raw
    mats = load_materials()
    return {
        "muc": {m: {"nhan": NHAN_MUC[m], "truong": [_truong(m, k, n) for k, n in TRUONG[m]]} for m in MO_HINH},
        "phong_cach": {"goi": [[k, v["ten"]] for k, v in styles.items()],
                       "vai_tro": {k: v["vat_lieu"] for k, v in styles.items()},
                       "nhan_vai_tro": VAI_TRO, "vat_lieu": [[k, m.ten] for k, m in mats.items()],
                       "khung": {k: v.get("khung", "btct") for k, v in styles.items()}},
        "ten_loai_cua": TEN_LOAI_CUA,
        "ten_kieu_mai": KIEU_MAI,
    }


# ───────────────────────── tên đọc được ─────────────────────────


def _so(x: Any) -> str:
    return f"{round(float(x), 3):g}".replace(".", ",")


def _ten_muc(muc: str, it: dict[str, Any]) -> str:
    """'Cửa sổ W-07', 'Phòng ngủ (P2)', 'Tầng 2'…"""
    i = it.get("id", "")
    if muc == "cua":
        return f"{TEN_LOAI_CUA.get(it.get('loai'), 'Cửa')} {i}"
    if muc == "phong":
        return f"{it.get('ten') or 'Phòng'} ({i})"
    if muc in ("tang", "ban_cong"):
        return str(it.get("ten") or i)
    head = {"khoi": "Khối", "cot": "Cột", "mai": "Mái", "bac": "Bậc tam cấp", "doc_xe": "Dốc xe",
            "vach_kinh": "Vách kính", "lam": "Lam", "cau_truc": "Cầu trục"}[muc]
    return f"{head} {i}"


def _nhan_truong(muc: str, khoa: str) -> tuple[str, str]:
    """(nhãn viết thường, đơn vị) của một trường để viết câu so sánh."""
    for k, n in TRUONG.get(muc, []):
        if k == khoa:
            f = _truong(muc, k, n)
            return n[:1].lower() + n[1:], f.get("don_vi", "")
    n = NHAN_AN.get(khoa, khoa)
    return n[:1].lower() + n[1:], ""


def _gia_tri(muc: str, khoa: str, v: Any, don_vi: str) -> str:
    name = khoa.split(".")[-1]
    if v is None or v == []:
        return TRONG.get((muc, name), "không có" if v == [] else "mặc định")
    if isinstance(v, bool):
        return "có" if v else "không"
    if isinstance(v, (int, float)):
        return _so(v) + ("" if don_vi == "°" else " ") + don_vi if don_vi else _so(v)
    labels = _nhan_lua_chon(muc, name)
    if isinstance(v, list):
        return ", ".join(labels.get(x, str(x)).lower() if labels else str(x) for x in v)
    if labels:
        return labels.get(v, str(v)).lower()
    if name == "mau" and muc == "cua":
        return MAU_CUA.get(v, str(v)).lower()
    return f"“{v}”"


def _phang(it: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in it.items():
        if isinstance(v, dict):
            out.update(_phang(v, f"{prefix}{k}."))
        else:
            out[f"{prefix}{k}"] = v
    return out


def _cau_sua(muc: str, a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    fa, fb = _phang(a), _phang(b)
    order = [k for k, _ in TRUONG.get(muc, [])]
    keys = sorted(set(fa) | set(fb), key=lambda k: (order.index(k) if k in order else len(order), k))
    parts = []
    for k in keys:
        va, vb = fa.get(k), fb.get(k)
        if va in (None, []) and vb in (None, []) or va == vb:
            continue
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)) and not isinstance(va, bool) \
                and abs(float(va) - float(vb)) < 1e-9:
            continue
        nhan, dv = _nhan_truong(muc, k)
        if isinstance(va, (int, float)) and isinstance(vb, (int, float)) and not isinstance(va, bool) and dv:
            parts.append(f"{nhan} {_so(va)} → {_so(vb)}{' ' if dv == 'm' else ''}{dv}")
        else:
            parts.append(f"{nhan} {_gia_tri(muc, k, va, dv)} → {_gia_tri(muc, k, vb, dv)}")
    return parts


def _vat_lieu(pc: dict[str, Any] | None) -> tuple[str, dict[str, str]]:
    pc = pc or {}
    goi = pc.get("goi") or "tan_co_dien"
    roles = dict(khuon_mau()["phong_cach"]["vai_tro"].get(goi, {}))
    roles.update(pc.get("vat_lieu") or {})
    return goi, roles


def so_sanh(a: dict[str, Any], b: dict[str, Any]) -> list[str]:
    """Danh sách thay đổi từ bản a sang bản b, mỗi dòng một câu thường."""
    out: list[str] = []
    if a.get("tieu_de") != b.get("tieu_de"):
        out.append(f"Tiêu đề: “{a.get('tieu_de', '')}” → “{b.get('tieu_de', '')}”")
    if a.get("mo_ta", "") != b.get("mo_ta", ""):
        out.append("Sửa lời mô tả lưu trong bản thiết kế")
    la, lb = a.get("loai_cong_trinh") or "nha_o", b.get("loai_cong_trinh") or "nha_o"
    if la != lb:
        out.append(f"Loại công trình: {TEN_LOAI_CONG_TRINH.get(la, la)} → {TEN_LOAI_CONG_TRINH.get(lb, lb)}")
    if parts := _cau_sua("khu_dat", a.get("khu_dat") or {}, b.get("khu_dat") or {}):
        out.append(f"Khu đất: {'; '.join(parts)}")
    (ga, ra), (gb, rb) = _vat_lieu(a.get("phong_cach")), _vat_lieu(b.get("phong_cach"))
    mats = dict(khuon_mau()["phong_cach"]["vat_lieu"])
    parts = []
    if ga != gb:
        parts.append(f"gói {ga} → {gb}")
    for role in sorted(set(ra) | set(rb), key=lambda r: list(VAI_TRO).index(r) if r in VAI_TRO else 99):
        if ra.get(role) != rb.get(role):
            def ten(m: str | None) -> str:
                t = mats.get(m or "", m or "không có")
                return t[:1].lower() + t[1:]
            parts.append(f"vật liệu {VAI_TRO.get(role, role).lower()} {ten(ra.get(role))} → {ten(rb.get(role))}")
    if parts:
        out.append(f"Phong cách: {'; '.join(parts)}")
    if (a.get("gia_dinh") or []) != (b.get("gia_dinh") or []):
        out.append("Sửa danh sách điều agent tự quyết")
    for muc in LIST_SECTIONS:
        la = [x for x in a.get(muc) or [] if isinstance(x, dict)]
        lb = [x for x in b.get(muc) or [] if isinstance(x, dict)]
        ib = {x.get("id"): x for x in lb}
        ia = {x.get("id") for x in la}
        for it in la:
            other = ib.get(it.get("id"))
            if other is None:
                ten = _ten_muc(muc, it)
                out.append(f"Bỏ {ten[:1].lower() + ten[1:]}")
            elif parts := _cau_sua(muc, it, other):
                out.append(f"{_ten_muc(muc, it)}: {'; '.join(parts)}")
        for it in lb:
            if it.get("id") not in ia:
                ten = _ten_muc(muc, it)
                out.append(f"Thêm {ten[:1].lower() + ten[1:]}")
    return out


# ───────────────────────── kiểm tra nhanh ─────────────────────────


def _kiem(design: dict[str, Any]) -> tuple[list[dict[str, Any]], bool]:
    """Kiểm trên bản thiết kế (không dựng IFC): tính nhất quán và bộ luật. Trả (phát hiện, còn lỗi dữ liệu)."""
    from bim_agent import rules
    from bim_agent.rules import NHOM_TEN

    bt = BanThietKe.model_validate(design)
    cons, found = rules.quick_check(bt)
    data_err = any(f.muc == "loi" for f in cons)
    tagged = [(f, "Dữ liệu bản thiết kế") for f in cons]
    tagged += [(f, NHOM_TEN.get(f.nhom, "Dựng mô hình")) for f in found]
    order = {"loi": 0, "canh_bao": 1, "goi_y": 2}
    tagged.sort(key=lambda x: order[x[0].muc])
    return [{"muc": f.muc, "ma": f.ma, "noi_dung": f.thong_diep, "doi_tuong": list(f.doi_tuong), "nhom_ten": ten}
            for f, ten in tagged], data_err


@lru_cache(maxsize=32)
def _kiem_ban(path: str, mtime: int) -> tuple[tuple[dict[str, Any], ...], bool]:
    found, err = _kiem(json.loads(Path(path).read_text(encoding="utf-8")))
    return tuple(found), err


def _dau(f: dict[str, Any]) -> tuple:
    return (f["muc"], f["ma"], tuple(f["doi_tuong"]))


def kiem_tra(d: Path, base: int, design: dict[str, Any]) -> dict[str, Any]:
    """Kiểm nhanh bản đang xem và đối chiếu với bản gốc: vấn đề mới phát sinh, vấn đề đã hết."""
    f = d / f"v{base:03d}.json"
    old, _ = _kiem_ban(str(f), f.stat().st_mtime_ns)
    found, data_err = _kiem(design)
    old_keys, new_keys = {_dau(x) for x in old}, {_dau(x) for x in found}
    dem = {m: sum(x["muc"] == m for x in found) for m in ("loi", "canh_bao", "goi_y")}
    return {"dem": dem, "phat_hien": [x for x in found if x["muc"] != "goi_y"][:60],
            "moi": [x for x in found if _dau(x) not in old_keys and x["muc"] != "goi_y"],
            "het": [x for x in old if _dau(x) not in new_keys and x["muc"] != "goi_y"],
            "dung_duoc": not data_err}


# ───────────────────────── bản nháp ─────────────────────────


class LoiKhuon(ValueError):
    """Thao tác sửa sai khuôn mẫu: báo theo từng ô để giao diện hiện dưới đúng ô."""

    def __init__(self, msg: str, loi_truong: list[dict[str, Any]] | None = None):
        super().__init__(msg)
        self.loi_truong = loi_truong or []


def _loi_viet(err: dict[str, Any]) -> str:
    t, ctx = err.get("type", ""), err.get("ctx") or {}
    if t == "greater_than":
        return f"phải lớn hơn {_so(ctx['gt'])}"
    if t == "greater_than_equal":
        return f"ít nhất {_so(ctx['ge'])}"
    if t == "less_than":
        return f"phải nhỏ hơn {_so(ctx['lt'])}"
    if t == "less_than_equal":
        return f"tối đa {_so(ctx['le'])}"
    if t in ("float_parsing", "float_type", "int_parsing", "int_type"):
        return "phải là số"
    if t == "literal_error":
        return f"phải là một trong: {ctx.get('expected', '')}"
    if t == "string_pattern_mismatch":
        return "chỉ dùng chữ không dấu, số và gạch ngang"
    if t == "missing":
        return "thiếu, cần điền"
    if t == "bool_parsing" or t == "bool_type":
        return "phải là có hoặc không"
    return str(err.get("msg", "sai"))


def _loi_truong(design: dict[str, Any], e: ValidationError) -> list[dict[str, Any]]:
    out = []
    for err in e.errors():
        loc = [str(p) for p in err["loc"]]
        muc, ident, truong = (loc[0] if loc else ""), None, ".".join(loc[1:])
        if muc in LIST_SECTIONS and len(loc) > 1 and loc[1].isdigit():
            items = design.get(muc) or []
            k = int(loc[1])
            ident = items[k].get("id") if k < len(items) and isinstance(items[k], dict) else None
            truong = ".".join(loc[2:])
        out.append({"muc": muc, "id": ident, "truong": truong, "thong_diep": _loi_viet(err)})
    return out


def doc_nhap(d: Path) -> dict[str, Any] | None:
    f = Path(d) / NHAP
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) and isinstance(data.get("ban_thiet_ke"), dict) else None


def _ghi_nhap(d: Path, data: dict[str, Any]) -> None:
    tmp = d / f"{NHAP}.{os.getpid()}.tmp"
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    replace_file(tmp, d / NHAP)


def _khoa_sua(viec: list[dict[str, Any]]) -> str | None:
    if any(v["trang_thai"] in HOAT_DONG and v["loai"] != "xuat" for v in viec):
        return "Agent đang làm. Đợi xong rồi hãy sửa thông số."
    return None


def thiet_ke(d: Path) -> dict[str, Any]:
    """Bản đang xem ở màn chuyên sâu: bản nháp nếu có, không thì bản đã giao; kèm kết quả kiểm tra nhanh."""
    d = Path(d)
    s = Session(d)
    base = ban_giao(s)
    lock = _khoa_sua(danh_sach_viec(d))
    if base is None:
        return {"phien_ban": None, "moi_nhat": s.latest, "ban_thiet_ke": None, "nhap": None, "kiem_tra": None,
                "khoa": lock or "Chưa có bản nào dựng xong để sửa."}
    nhap = doc_nhap(d)
    design = nhap["ban_thiet_ke"] if nhap else s.version(base)
    return {
        "phien_ban": base, "moi_nhat": s.latest, "ban_thiet_ke": design,
        "nhap": {"tu_ban": nhap.get("tu_ban"), "luc": nhap.get("luc"), "thay_doi": nhap.get("thay_doi", []),
                 "cu": nhap.get("tu_ban") != base} if nhap else None,
        "kiem_tra": kiem_tra(d, base, design), "khoa": lock,
    }


def _ne_cot(design: dict[str, Any], thao_tac: list[dict[str, Any]], keo: Iterable[str] = ()) -> dict[str, Any]:
    """Cửa vừa thêm hoặc vừa kéo trên mặt bằng (`keo`) mà đè lên cột (giao diện không biết cột khuất trong tường): dời
    tới chỗ gần nhất luật gợi ý, nếu ở đó hết lỗi mà không sinh lỗi khác. Không có chỗ thì để nguyên, kiểm tra nhanh
    sẽ báo."""
    ids = {str(_dict(op.get("gia_tri")).get("id")) for op in thao_tac if op.get("lam") == "them" and
           op.get("muc") == "cua"} | set(keo)
    if not ids or len(ids) > 2:  # cả tầng chép lại thì để người dùng xem từng cửa
        return design

    def loi(x: dict[str, Any]) -> dict[tuple, str]:
        return {_dau(f): f["noi_dung"] for f in _kiem(x)[0] if f["muc"] == "loi"}

    found = loi(design)
    for (_, ma, ob), msg in list(found.items()):
        if ma != "cua_trung_cot" or ob[0] not in ids:
            continue
        for m in re.findall(r"dời cửa tới (.*)", msg):
            for so in re.findall(r"cach_m = ([0-9]+(?:,[0-9]+)?)", m):
                thu = apply_ops(design, [{"lam": "sua", "muc": "cua", "id": ob[0],
                                          "gia_tri": {"cach_m": float(so.replace(",", "."))}}])
                if set(sau := loi(thu)) < set(found):
                    design, found = thu, sau
                    break
    return design


def sua_nhap(d: Path, thao_tac: list[dict[str, Any]], keo: Iterable[str] = ()) -> dict[str, Any]:
    """Áp một lô thao tác (đúng dạng của công cụ sua_thiet_ke) lên bản nháp. `keo`: mã cửa vừa kéo, được tự né cột.
    Bản nháp trùng bản gốc thì tự bỏ."""
    d = Path(d)
    with _khoa:
        s = Session(d)
        if msg := _khoa_sua(danh_sach_viec(d)):
            raise ValueError(msg)
        base = ban_giao(s)
        if base is None:
            raise ValueError("Chưa có bản nào dựng xong để sửa.")
        nhap = doc_nhap(d)
        tu_ban = nhap["tu_ban"] if nhap else base
        current = nhap["ban_thiet_ke"] if nhap else s.version(base)
        try:
            design = apply_ops(current, thao_tac)
        except EditError as e:
            raise LoiKhuon(str(e)) from None
        try:
            BanThietKe.model_validate(design)
        except ValidationError as e:
            loi = _loi_truong(design, e)
            raise LoiKhuon("Chưa lưu: " + "; ".join(f"{x['truong'] or x['muc']} {x['thong_diep']}" for x in loi),
                           loi) from None
        design = _ne_cot(design, thao_tac, keo)
        changes = so_sanh(s.version(tu_ban), design)
        if changes:
            _ghi_nhap(d, {"tu_ban": tu_ban, "luc": time.time(), "ban_thiet_ke": design, "thay_doi": changes})
        else:
            (d / NHAP).unlink(missing_ok=True)
    return thiet_ke(d)


def bo_nhap(d: Path) -> dict[str, Any]:
    with _khoa:
        (Path(d) / NHAP).unlink(missing_ok=True)
        if not _khoa_sua(danh_sach_viec(d)):
            xuat_lai_neu_bi_ngung(d, ban_giao(Session(d)))
    return thiet_ke(d)


def dung_nhap(d: Path) -> int:
    """Bấm "Kiểm tra đầy đủ và dựng lại": xếp việc sua_tay. Còn lỗi dữ liệu thì không dựng được, báo lý do."""
    d = Path(d)
    with _khoa:
        if msg := _khoa_sua(danh_sach_viec(d)):
            raise ValueError(msg)
        nhap = doc_nhap(d)
        if not nhap:
            raise ValueError("Chưa sửa gì nên không có gì để dựng lại.")
        found, data_err = _kiem(nhap["ban_thiet_ke"])
        if data_err:
            first = next(f["noi_dung"] for f in found if f["muc"] == "loi")
            raise ValueError(f"Bản nháp còn lỗi dữ liệu nên chưa dựng được: {first}")
        job = them_viec(d, "sua_tay", {"tu_ban": nhap["tu_ban"]})
    return int(job["so"])


def tom_tat_nhap(d: Path) -> dict[str, Any] | None:
    """Gọn cho ảnh chụp dự án (đầu trang): có bản nháp chưa dựng không."""
    nhap = doc_nhap(d)
    return {"tu_ban": nhap.get("tu_ban"), "so_thay_doi": len(nhap.get("thay_doi", []))} if nhap else None


# ───────────────────────── lịch sử phiên bản, nhật ký công cụ ─────────────────────────


def _luc(t: float | str) -> str:
    """Giờ:phút nếu là hôm nay, không thì ngày/tháng giờ:phút. Nhận số giây hoặc chuỗi giờ của nhật ký."""
    if isinstance(t, str):
        try:
            lt = time.strptime(t, "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return ""
    else:
        lt = time.localtime(t)
    return time.strftime("%H:%M" if lt[:3] == time.localtime()[:3] else "%d/%m %H:%M", lt)


def _dict(x: Any) -> dict[str, Any]:
    return x if isinstance(x, dict) else {}


def lich_su(d: Path, s: Session) -> list[dict[str, Any]]:
    """Mọi phiên bản, mới nhất trước: ai làm, làm gì, kiểm tra ra sao, đã giao chưa, quay lại được không."""
    luot = cac_luot(s)
    current = ban_giao(s)
    delivered = {int(r["phien_ban"]) for *_, r in luot if r and r.get("phien_ban")}
    info: dict[int, tuple[str, str]] = {}
    when: dict[int, str] = {}  # giờ tạo bản theo nhật ký (chép dự án sang máy khác thì giờ sửa file không còn đúng)
    for _, _, opened, result in luot:
        if opened and (opened.get("hoan_tac") or opened.get("sua_tay")) and result and result.get("phien_ban"):
            n = int(result["phien_ban"])
            when.setdefault(n, str(opened.get("thoi_gian", "")))
            if opened.get("sua_tay"):
                info[n] = ("Bạn, sửa tay", str(opened.get("noi_dung", "")).removeprefix("Sửa tay: "))
            else:
                info[n] = ("Bạn, hoàn tác", str(opened.get("noi_dung", "")))
    for n, x in (s.data.get("nguon_ban") or {}).items():
        info[int(n)] = (x.get("ai", ""), x.get("noi_dung", ""))
    first = True
    for row in doc_nhat_ky(d):
        r, a = _dict(row.get("ket_qua")), _dict(row.get("doi_so"))
        if row["cong_cu"] not in ("viet_thiet_ke", "sua_thiet_ke") or not r.get("ok") or not r.get("phien_ban"):
            continue
        n = int(r["phien_ban"])
        when.setdefault(n, str(row.get("thoi_gian", "")))
        opened = next((o for st, en, o, _ in luot if st <= row["dong"] < en), None)
        ai = "Agent" if opened is None else ("Agent, theo câu trả lời của bạn"
                                            if (opened.get("truoc") or {}).get("ly_do") == "hoi_lai"
                                            else "Agent, theo lời nhắn của bạn")
        if row["cong_cu"] == "viet_thiet_ke":
            what = "Bản phác đầu tiên từ mô tả" if first else "Viết lại cả bản thiết kế"
            first = False
        else:
            ops = _thao_tac(a.get("thao_tac"))
            what = ops[:1].upper() + ops[1:] if ops else "Sửa bản thiết kế"
        info.setdefault(n, (ai, what))
    built = s.data.get("kiem_tra", {})
    scores = s.data.get("cham", {})
    out = []
    for n in range(s.latest or 0, 0, -1):
        f = d / f"v{n:03d}.json"
        if not f.exists():
            continue
        ai, what = info.get(n, ("", ""))
        b = built.get(str(n))
        res = _dem(b["dem"]) if b else "chưa dựng"
        if str(n) in scores:
            res += f" · ảnh {_so(scores[str(n)]['diem_chung'])}/10"
        luc = _luc(when[n]) if when.get(n) else _luc(f.stat().st_mtime)
        out.append({"so": n, "luc": luc, "ai": ai, "noi_dung": what, "ket_qua": res,
                    "da_giao": n in delivered, "hien_tai": n == current,
                    "quay_lai_duoc": bool(b) and n != current})
    return out


def _tom_tat_cong_cu(row: dict[str, Any]) -> tuple[str, bool]:
    tool, out = row["cong_cu"], row.get("ket_qua")
    r, a = _dict(out), _dict(row.get("doi_so"))
    if not isinstance(out, dict):
        return "kết quả dài, nhật ký đã cắt bớt", False
    if r.get("ok") is False:
        if r.get("loi_khuon_mau"):
            return f"sai khuôn mẫu: {len(r['loi_khuon_mau'])} chỗ, chưa lưu", True
        return str(r.get("loi", "lỗi"))[:160], True
    quick = f" · kiểm nhanh: {_dem(r['dem'])}" if isinstance(r.get("dem"), dict) else ""
    if tool == "ghi_yeu_cau":
        text = f"{len(a.get('yeu_cau') or [])} yêu cầu, {len(a.get('tu_quyet') or [])} điều tự quyết"
        if a.get("chua_dung_duoc"):
            text += f", {len(a['chua_dung_duoc'])} điều chưa dựng được"
        return text, False
    if tool == "viet_thiet_ke":
        return f"viết cả bản → v{int(r.get('phien_ban', 0)):03d}{quick}", False
    if tool == "sua_thiet_ke":
        return f"{_thao_tac(a.get('thao_tac')) or 'sửa'} → v{int(r.get('phien_ban', 0)):03d}{quick}", False
    if tool == "xem_thiet_ke":
        return f"đọc {a.get('muc') or 'cả bản'} của v{int(r.get('phien_ban', 0)):03d}", False
    if tool == "dung_va_kiem_tra":
        return f"v{int(r.get('phien_ban', 0)):03d}: {_dem(r.get('dem', {}))}", False
    if tool == "render_va_cham":
        return f"v{int(r.get('phien_ban', 0)):03d}: ảnh {_so(r.get('diem_chung', 0))}/10", False
    if tool == "hoi_lai":
        return f"hỏi lại {len(a.get('mau_thuan') or [])} chỗ mâu thuẫn", False
    if tool == "hoan_tat":
        if r.get("dat"):
            return f"đạt, giao v{int(r.get('phien_ban', 0)):03d}", False
        return "chưa đạt: " + "; ".join(str(x) for x in r.get("ly_do") or []), True
    return json.dumps(r, ensure_ascii=False)[:160], False


def nhat_ky(d: Path, s: Session) -> list[dict[str, Any]]:
    """Nhật ký công cụ theo từng lượt (lượt mới nhất trước), mỗi lần gọi một dòng ngắn."""
    rows = doc_nhat_ky(d)
    out = []
    for start, end, opened, _ in cac_luot(s):
        lines = []
        for row in rows:
            if start <= row["dong"] < end:
                text, err = _tom_tat_cong_cu(row)
                lines.append({"gio": str(row.get("thoi_gian", ""))[-8:], "cong_cu": row["cong_cu"], "tom_tat": text,
                              "loi": err})
        out.append({"tieu_de": tieu_de_luot(opened), "dong": lines})
    return out[::-1]


# ───────────────────────── cài đặt agent ─────────────────────────


def _hom_nay(t: Any) -> bool:
    return isinstance(t, (int, float)) and time.localtime(t)[:3] == time.localtime()[:3]


def luot_hom_nay(root: Path) -> int:
    """Lượt gọi AI hôm nay qua giao diện web: cộng từ các việc agent bắt đầu hôm nay (việc đang chạy tính tới lúc
    này)."""
    root = Path(root)
    total = 0
    for d in [p for p in root.iterdir() if (p / "viec").is_dir()] if root.exists() else []:
        usage = None
        for v in danh_sach_viec(d):
            if not _hom_nay(v.get("bat_dau")):
                continue
            if "luot_goi" in v:
                total += int(v["luot_goi"])
            elif v.get("trang_thai") in HOAT_DONG and "luot_dau" in v:
                if usage is None:
                    usage = Session(d).data.get("usage", {}).get("luot_goi", 0)
                total += max(0, int(usage) - int(v["luot_dau"]))
    return total


def _ten_model() -> str:
    if os.environ.get("BIM_AI", "").startswith("gia:"):
        return "Model giả (kịch bản thử, không gọi AI)"
    from bim_agent.ai.config import load_settings

    return load_settings().model  # chỉ lấy tên model, không bao giờ đọc ra key


def cai_dat_xem(root: Path) -> dict[str, Any]:
    return {**doc_cai_dat(root), "gioi_han": {k: list(v) for k, v in GIOI_HAN.items()}, "mac_dinh": MAC_DINH,
            "model": _ten_model(), "luot_hom_nay": luot_hom_nay(root), "viec_nang": 1, "luong_render": 4}


def luu_cai_dat(root: Path, data: dict[str, Any]) -> dict[str, Any]:
    """Ghi du-an/cai-dat.json (dùng chung mọi dự án, áp từ lần agent chạy sau). Sai thì ValueError, không ghi gì."""
    root = Path(root)
    unknown = set(data) - set(MAC_DINH)
    if unknown:
        raise ValueError(f"Không có cài đặt {', '.join(sorted(unknown))}.")
    cur = doc_cai_dat(root)
    for k, v in data.items():
        lo, hi = GIOI_HAN[k]
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ValueError(f"{k} phải là số.")
        if k == "so_vong" and int(v) != v:
            raise ValueError("Số vòng phải là số nguyên.")
        if not lo <= v <= hi:
            raise ValueError(f"{k} phải từ {_so(lo)} tới {_so(hi)}.")
        cur[k] = int(v) if k == "so_vong" else float(v)
    root.mkdir(parents=True, exist_ok=True)
    tmp = root / "cai-dat.json.tmp"
    tmp.write_text(json.dumps(cur, ensure_ascii=False), encoding="utf-8")
    replace_file(tmp, root / "cai-dat.json")
    return cai_dat_xem(root)
