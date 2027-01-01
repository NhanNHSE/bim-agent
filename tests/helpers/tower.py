"""Chung cư thử: hầm, tầng 1 thương mại, hai tầng căn hộ (một tầng điển hình), tum thang."""

from __future__ import annotations


def _hcn(x, y, rong, sau):
    return {"x": x, "y": y, "rong": rong, "sau": sau}


def _room(i, ten, tang, loai, hcn, **kw):
    return {"id": i, "ten": ten, "tang": tang, "loai": loai, "hcn": hcn, **kw}


def _door(i, phong, canh, rong=1.0, cao=2.2, mau="go", **kw):
    return {"id": i, "loai": "cua_di", "mau": mau, "phong": phong, "canh": canh, "rong_m": rong, "cao_m": cao, **kw}


def _core(s: str, sanh: str) -> list[dict]:
    """Thang bộ và thang máy chồng thẳng nhau ở mọi tầng."""
    return [_room(f"S-{s}", "Cầu thang", s, "thang", _hcn(17, 13, 3, 7)),
            _room(f"TM-{s}", "Thang máy", s, "thang_may", _hcn(20, 17, 3, 3)),
            _room(f"HL-{s}", "Hành lang thang máy", s, "hanh_lang", _hcn(20, 13, 3, 4), mo_thong=[sanh])]


def tower() -> dict:
    return {
        "ten": "chung-cu-thu", "tieu_de": "Chung cư thử", "loai_cong_trinh": "chung_cu",
        "khu_dat": {"rong_m": 40, "dai_m": 45},
        "phong_cach": {"goi": "hien_dai"},
        "tang": [
            {"id": "H1", "ten": "Tầng hầm", "cao_m": 3.3, "ham": True},
            {"id": "T1", "ten": "Tầng 1", "cao_m": 4.2, "vat_lieu_tuong": "da_granite"},
            {"id": "T2", "ten": "Tầng 2", "cao_m": 3.3},
            {"id": "T3", "ten": "Tầng 3", "cao_m": 3.3, "giong_tang": "T2"},
            {"id": "TUM", "ten": "Tum thang", "cao_m": 3.0},
        ],
        "khoi": [
            {"id": "KH", "hcn": _hcn(5, 8, 18, 12), "tu_tang": "H1", "den_tang": "H1"},
            {"id": "K", "hcn": _hcn(5, 8, 24, 12), "tu_tang": "T1", "den_tang": "T3"},
            {"id": "KT", "hcn": _hcn(17, 13, 6, 7), "tu_tang": "TUM", "den_tang": "TUM"},
        ],
        "phong": [
            _room("HAM", "Hầm để xe", "H1", "de_xe", _hcn(5, 8, 12, 12)),
            _room("SH", "Sảnh hầm", "H1", "sanh", _hcn(17, 8, 6, 5)),
            *_core("H1", "SH"),
            _room("SHOP", "Cửa hàng", "T1", "thuong_mai", _hcn(5, 8, 12, 12)),
            _room("SANH", "Sảnh", "T1", "sanh", _hcn(17, 8, 12, 5)),
            _room("KHO", "Kho", "T1", "kho", _hcn(23, 13, 6, 7)),
            *_core("T1", "SANH"),
            _room("CH1", "Căn hộ 1", "T2", "can_ho", _hcn(5, 8, 12, 12)),
            _room("HL2", "Hành lang", "T2", "hanh_lang", _hcn(17, 8, 12, 5)),
            _room("CH2", "Căn hộ 2", "T2", "can_ho", _hcn(23, 13, 6, 7)),
            *_core("T2", "HL2"),
            _room("S-TUM", "Cầu thang", "TUM", "thang", _hcn(17, 13, 3, 7)),
            _room("TM-TUM", "Thang máy", "TUM", "thang_may", _hcn(20, 17, 3, 3)),
            _room("SNT", "Sảnh tum", "TUM", "sanh", _hcn(20, 13, 3, 4)),
        ],
        "cua": [
            _door("DHAM", "HAM", "phai", cach_m=3),
            _door("DSH", "S-H1", "truoc", 1.2, cach_m=1.5),
            _door("DTMH", "TM-H1", "truoc", 1.0, 2.1, "thang_may"),
            # mặt kính lọt giữa hai cột C-02, C-03 (nhịp 4 m); cửa sảnh tránh cột C-06 (luật cua_trung_cot)
            {"id": "WSHOP", "loai": "cua_so", "mau": "mat_kinh", "phong": "SHOP", "canh": "truoc", "cach_m": 6,
             "rong_m": 3.5, "cao_m": 3.4},
            _door("DSHOP", "SHOP", "truoc", 1.8, 2.6, "kinh", cach_m=9.5),
            _door("DSANH", "SANH", "truoc", 2.0, 2.6, "kinh", cach_m=4.8),
            _door("DS1", "SANH", "sau", 1.2, cach_m=1.5),
            _door("DTM1", "TM-T1", "truoc", 1.0, 2.1, "thang_may"),
            _door("DKHO", "KHO", "truoc", cach_m=3),
            _door("DCH1", "CH1", "phai", 0.9, cach_m=3),
            _door("DS2", "S-T2", "truoc", 1.2, cach_m=1.5),
            _door("DTM2", "TM-T2", "truoc", 1.0, 2.1, "thang_may"),
            _door("DCH2", "CH2", "truoc", 0.9, cach_m=3),
            {"id": "W1", "loai": "cua_so", "mau": "chu_nhat", "phong": "CH1", "canh": "truoc", "cach_m": 3,
             "rong_m": 1.4, "cao_m": 1.6},
            _door("DBC", "CH1", "truoc", 1.6, 2.4, "kinh", cach_m=9),
            {"id": "W2", "loai": "cua_so", "mau": "chu_nhat", "phong": "CH2", "canh": "phai", "cach_m": 3,
             "rong_m": 1.4, "cao_m": 1.4},
            _door("DST", "S-TUM", "phai", 1.0, cach_m=1.5),
            _door("DTMT", "TM-TUM", "truoc", 1.0, 2.1, "thang_may"),
        ],
        "ban_cong": [{"id": "BC1", "ten": "Ban công căn hộ 1", "tang": "T2", "hcn": _hcn(11, 6.6, 5, 1.4),
                      "lan_can": "kinh"}],
        "mai": [{"id": "MAI", "kieu": "bang", "hcn": _hcn(5, 8, 24, 12), "tren_tang": "T3"},
                {"id": "MAIT", "kieu": "bang", "hcn": _hcn(17, 13, 6, 7), "tren_tang": "TUM", "tuong_chan_m": 0.6}],
        "bac": [{"id": "BAC", "hcn": _hcn(21, 6.5, 4, 1.5), "huong_xuong": "truoc"}],
        # nằm gọn giữa hai cột ở x = 9 và 13
        "doc_xe": [{"id": "DX", "hcn": _hcn(9, 20, 4, 20), "huong_xuong": "truoc", "tang": "H1"}],
    }
