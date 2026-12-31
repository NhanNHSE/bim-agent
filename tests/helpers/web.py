"""Đồ dùng chung của test máy chủ: bản build giả, kịch bản model giả, chờ trạng thái, tạo dự án."""

from __future__ import annotations

import json
import time

from tests.helpers.designs import HOUSE


def fake_dist(tmp_path):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text("<!doctype html><title>BIM Agent</title><div id=root></div>", encoding="utf-8")
    (d / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    return d


BUILD = [
    {"calls": [["ghi_yeu_cau", {"yeu_cau": ["2 phòng"], "chua_dung_duoc": []}],
               ["viet_thiet_ke", {"ban_thiet_ke": HOUSE}]]},
    {"calls": [["dung_va_kiem_tra", {}]]},
    {"calls": [["hoan_tat", {"tom_tat": "Nhà hai phòng."}]]},
]
CONFLICT = {"mau_thuan": [{"van_de": "Lô 15 m² quá nhỏ cho 12 tầng.", "loai": "khong_du_cho",
                           "cach_xu_ly": ["Bớt còn 4 tầng", "Lô lớn hơn"], "khuyen_dung": 0}]}
RULES = [
    {"khi": {"loai": "thiet_ke", "mo_ta_chua": "12 tầng"}, "chat": [{"calls": [["hoi_lai", CONFLICT]]}]},
    {"khi": {"loai": "thiet_ke", "mo_ta_chua": "chậm"},
     "chat": [{"ngu": 3, "calls": [["ghi_yeu_cau", {"yeu_cau": ["x"]}]]}, {"ngu": 3, "calls": [["xem_thu_vien", {}]]}]
     + BUILD},
    {"khi": {"loai": "thiet_ke"}, "chat": BUILD},
    {"khi": {"loai": "tra_loi"}, "chat": BUILD},
    {"khi": {"loai": "tiep"}, "chat": BUILD},
    {"khi": {"loai": "sua_bang_loi"}, "chat": [
        {"calls": [["sua_thiet_ke", {"thao_tac": [{"lam": "sua", "muc": "phong", "id": "P2",
                                                   "gia_tri": {"ten": "Phòng làm việc"}}]}]]},
        {"calls": [["dung_va_kiem_tra", {}]]}, {"calls": [["hoan_tat", {"tom_tat": "Đã đổi tên phòng."}]]}]},
]
MO_TA = "Nhà một tầng hai phòng ngủ, mái dốc, trên lô 12 x 14 m."


def wait_for(c, ma, dieu_kien, giay=120):
    t0, d = time.monotonic(), None
    while time.monotonic() - t0 < giay:
        d = c.get(f"/api/du-an/{ma}").json()
        if dieu_kien(d):
            return d
        time.sleep(0.3)
    raise AssertionError(f"quá {giay} s mà chưa tới trạng thái mong đợi: {json.dumps(d, ensure_ascii=False)[:800]}")


def create_project(c, mo_ta=MO_TA):
    r = c.post("/api/du-an", json={"mo_ta": mo_ta})
    assert r.status_code == 200, r.text
    return r.json()["ma"]
