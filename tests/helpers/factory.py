"""Nhà xưởng thử hai nhịp có cầu trục, văn phòng trong góc và cửa trời dọc nóc."""

from __future__ import annotations


def xuong() -> dict:
    """Xưởng 30 × 40 m hai nhịp 15 m, bước cột 8 m, cao 9 m (hai tầng 4,5 m thông nhau); văn phòng 6 × 8 m hai tầng
    trong góc trước bên trái (khối thường chồng trong lòng xưởng)."""
    return {
        "ten": "xuong-thu", "tieu_de": "Xưởng thử", "loai_cong_trinh": "nha_xuong",
        "khu_dat": {"rong_m": 50, "dai_m": 60},
        "phong_cach": {"goi": "cong_nghiep"},
        "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 4.5}, {"id": "T2", "ten": "Tầng 2", "cao_m": 4.5}],
        "khoi": [
            {"id": "X", "hcn": {"x": 5, "y": 5, "rong": 30, "sau": 40}, "tu_tang": "T1", "den_tang": "T2",
             "thong_tang": True, "nhip_x_m": [15, 15], "nhip_y_m": [8, 8, 8, 8, 8]},
            {"id": "VP", "hcn": {"x": 5, "y": 5, "rong": 6, "sau": 8}, "tu_tang": "T1", "den_tang": "T2"},
        ],
        "phong": [
            {"id": "XA", "ten": "Xưởng", "tang": "T1", "loai": "xuong", "hcn": {"x": 11, "y": 5, "rong": 24, "sau": 8},
             "mo_thong": ["XB"]},
            {"id": "XB", "ten": "Xưởng", "tang": "T1", "loai": "xuong", "hcn": {"x": 5, "y": 13, "rong": 30, "sau": 32},
             "mo_thong": ["XA"]},
            {"id": "VP1", "ten": "Văn phòng", "tang": "T1", "loai": "van_phong",
             "hcn": {"x": 5, "y": 5, "rong": 6, "sau": 8}},
            {"id": "VP2", "ten": "Văn phòng", "tang": "T2", "loai": "van_phong",
             "hcn": {"x": 5, "y": 5, "rong": 6, "sau": 8}},
        ],
        "cua": [
            {"id": "C1", "loai": "cua_di", "mau": "cuon", "phong": "XB", "canh": "sau", "cach_m": 7.5,
             "rong_m": 6, "cao_m": 6},
            {"id": "C2", "loai": "cua_di", "mau": "cuon", "phong": "XA", "canh": "truoc", "cach_m": 12,
             "rong_m": 6, "cao_m": 6},
            {"id": "C3", "loai": "cua_di", "mau": "go", "phong": "VP1", "canh": "phai", "rong_m": 0.9, "cao_m": 2.2},
            {"id": "W1", "loai": "cua_so", "mau": "chu_nhat", "phong": "VP1", "canh": "truoc", "rong_m": 1.5,
             "cao_m": 1.4},
            {"id": "W2", "loai": "cua_so", "mau": "chu_nhat", "phong": "VP2", "canh": "truoc", "rong_m": 1.5,
             "cao_m": 1.4},
        ],
        "mai": [{"id": "M1", "kieu": "ton", "hcn": {"x": 5, "y": 5, "rong": 30, "sau": 40}, "tren_tang": "T2",
                 "doc_deg": 5.71, "vuon_m": 0.6, "cua_troi": True, "cua_troi_rong_m": 3}],
        "cau_truc": [{"id": "CT1", "khoi": "X", "nhip": 2, "tai_trong_t": 5, "cao_ray_m": 6.5}],
    }
