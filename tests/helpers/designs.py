"""Bản thiết kế thử dùng chung cho test luật an toàn cháy.

`office(length=30)`: khối `length` × 12 m, 2 tầng cao 3,6 m, đặt ở x = 5, y = 5. Mỗi tầng: dải trước 3 phòng bằng
nhau sâu 6 m (y 5–11), hành lang dài `length − 6` rộng 2 m (y 11–13), thang TA ở đầu trái và TB ở đầu phải (3 × 6 m,
y 11–17), dải sau 2 phòng bằng nhau sâu 4 m (y 13–17). Tầng 1: phòng đầu trái là sảnh có cửa ra đường; thang TB có
cửa ra sân. Với length = 30, tâm các cửa: DA (11; 11), DB (20; 11), DC (29; 11), DD (14; 13), DE (26; 13), DTA (8; 12),
DTB (32; 12), D-SANH (10; 5), D-TB-RA (35; 14).
"""

from __future__ import annotations

from backend.design.loader import load
from backend.design.schema import BanThietKe
from backend.paths import ROOT
from backend.rules import Context


def H(x, y, w, d):
    return {"x": x, "y": y, "rong": w, "sau": d}


def room(i, tang, loai, x, y, w, d, **kw):
    return {"id": i, "ten": i, "tang": tang, "loai": loai, "hcn": H(x, y, w, d), **kw}


def door(i, phong, canh, cach_m, rong=0.9, cao=2.2):
    return {"id": i, "loai": "cua_di", "mau": "go", "phong": phong, "canh": canh, "cach_m": cach_m, "rong_m": rong,
            "cao_m": cao}


def office(length: float = 30, stair_b: bool = True, loai: str = "van_phong") -> dict:
    f, b = length / 3, (length - 6) / 2  # bề rộng phòng dải trước, dải sau
    rooms, doors = [], []
    for n in ("1", "2"):
        s = f"T{n}"
        rooms += [
            room(f"A-{n}", s, "sanh" if n == "1" else "van_phong", 5, 5, f, 6),
            room(f"B-{n}", s, "van_phong", 5 + f, 5, f, 6),
            room(f"C-{n}", s, "van_phong", 5 + 2 * f, 5, f, 6),
            room(f"HL-{n}", s, "hanh_lang", 8, 11, length - 6, 2),
            room(f"TA-{n}", s, "thang", 5, 11, 3, 6),
            room(f"TB-{n}", s, "thang" if stair_b else "kho", 2 + length, 11, 3, 6),
            room(f"D-{n}", s, "van_phong", 8, 13, b, 4),
            room(f"E-{n}", s, "van_phong", 8 + b, 13, b, 4),
        ]
        doors += [
            door(f"DA-{n}", f"A-{n}", "sau", 0.6 * f),
            door(f"DB-{n}", f"B-{n}", "sau", f / 2),
            door(f"DC-{n}", f"C-{n}", "sau", 0.4 * f),
            door(f"DD-{n}", f"D-{n}", "truoc", b / 2),
            door(f"DE-{n}", f"E-{n}", "truoc", b / 2),
            door(f"DTA-{n}", f"TA-{n}", "phai", 1),
            door(f"DTB-{n}", f"TB-{n}", "trai", 1),
        ]
    doors += [door("D-SANH", "A-1", "truoc", 5, rong=1.8), door("D-TB-RA", "TB-1", "phai", 3, rong=1.2)]
    return {
        "khuon": "ban-thiet-ke/1", "ten": "van-phong-thu", "tieu_de": "Văn phòng thử", "loai_cong_trinh": loai,
        "khu_dat": {"rong_m": length + 10, "dai_m": 30},
        "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 3.6}, {"id": "T2", "ten": "Tầng 2", "cao_m": 3.6}],
        "khoi": [{"id": "K", "hcn": H(5, 5, length, 12), "tu_tang": "T1", "den_tang": "T2"}],
        "phong": rooms,
        "cua": doors,
    }


def find(d: dict, coll: str, i: str) -> dict:
    return next(x for x in d[coll] if x["id"] == i)


def bt_of(d: dict | str) -> BanThietKe:
    return load(ROOT / "designs" / f"{d}.json") if isinstance(d, str) else BanThietKe.model_validate(d)


def ctx_of(d: dict | str) -> Context:
    return Context(bt_of(d))



HOUSE = {
    "khuon": "ban-thiet-ke/1", "ten": "nha-thu", "tieu_de": "Nhà thử", "khu_dat": {"rong_m": 12, "dai_m": 14},
    "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 3.3}],
    "khoi": [{"id": "A", "hcn": {"x": 2, "y": 2, "rong": 8, "sau": 6}, "tu_tang": "T1", "den_tang": "T1"}],
    "phong": [
        {"id": "P1", "ten": "Phòng khách", "tang": "T1", "loai": "khach",
         "hcn": {"x": 2, "y": 2, "rong": 4.5, "sau": 6}},
        {"id": "P2", "ten": "Phòng ngủ", "tang": "T1", "loai": "ngu", "hcn": {"x": 6.5, "y": 2, "rong": 3.5, "sau": 6}},
    ],
    "cua": [
        {"id": "D1", "loai": "cua_di", "mau": "go", "phong": "P1", "canh": "truoc", "rong_m": 1.6, "cao_m": 2.4},
        {"id": "D2", "loai": "cua_di", "mau": "go", "phong": "P2", "canh": "trai", "cach_m": 1.0, "rong_m": 0.9,
         "cao_m": 2.2},
        {"id": "W1", "loai": "cua_so", "mau": "chu_nhat", "phong": "P2", "canh": "sau", "rong_m": 1.2, "cao_m": 1.4},
        {"id": "W2", "loai": "cua_so", "mau": "chu_nhat", "phong": "P1", "canh": "trai", "rong_m": 1.2, "cao_m": 1.4},
    ],
    "mai": [{"id": "M1", "hcn": {"x": 2, "y": 2, "rong": 8, "sau": 6}, "tren_tang": "T1", "doc_deg": 30}],
}
NO_DOOR = {**HOUSE, "cua": [c for c in HOUSE["cua"] if c["id"] != "D1"]}  # không có cửa ra ngoài: lỗi lối đi
