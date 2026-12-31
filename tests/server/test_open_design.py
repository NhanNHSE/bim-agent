"""Dự án không cần AI: mở từ căn mẫu đã duyệt, lưu bản thiết kế ra file rồi mở lại.

Máy chủ thật, tiến trình con thật; model giả được cấu hình nhưng không được gọi lần nào (đếm lượt gọi = 0).
"""

from __future__ import annotations

import copy
import json
import time

import pytest

from backend import rules
from backend.design.schema import BanThietKe
from backend.server import open_design
from backend.server.job_queue import JobQueue, add_job, read_job, requeue_stopped_export, write_job
from tests.helpers.designs import HOUSE
from tests.helpers.web import wait_for


def _mo(c, design):
    return c.post("/api/du-an/tu-file", content=json.dumps(design).encode())


def test_every_sample_is_listed_with_its_approved_picture_and_can_be_opened(web):
    ds = web.get("/api/can-mau").json()
    assert [m["ma"] for m in ds] == ["biet-thu", "chung-cu", "van-phong", "truong-hoc", "chua", "nha-xuong"]
    assert ds[0] == {"ma": "biet-thu", "ten": "Biệt thự tân cổ điển", "ta": "3 tầng · đất 15 × 20 m",
                     "anh": "/api/can-mau/biet-thu/anh"}
    for m in ds:
        r = web.get(m["anh"])
        assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
        assert open_design.check_design(open_design.read_sample(m["ma"]))
        _, found = rules.quick_check(BanThietKe.model_validate(open_design.read_sample(m["ma"])))
        assert not [f for f in found if f.muc == "loi"], m["ma"]
    assert web.get("/api/can-mau/khong-co/anh").status_code == 404
    assert web.post("/api/du-an/tu-mau", json={"ma": "../x"}).status_code == 404


def test_project_from_a_sample_is_built_without_calling_the_ai_and_is_editable(web):
    ma = web.post("/api/du-an/tu-mau", json={"ma": "chua"}).json()["ma"]
    assert ma.startswith("chua-mau")
    d = wait_for(web, ma, lambda d: d["trang_thai"] == "xong")
    assert [v["loai"] for v in d["viec"]] == ["mo_ban"] and d["usage"] == {}
    k = d["ket_qua"]
    assert d["phien_ban"] == 1 and k["ly_do"] == "mo_ban" and k["dem"]["loi"] == 0 and d["nhan"].startswith("Đạt")
    assert "ảnh mốc" not in d["mo_ta"]
    assert k["hoi_thoai"][-1]["noi_dung"].startswith("Mở từ căn mẫu, đã dựng xong: ")
    assert "Yêu cầu trong mô tả" not in [g["ten"] for g in k["nhom"]]  # không có báo cáo giả về việc agent đọc mô tả
    assert [b["tieu_de"] for b in d["buoc"]] == ["Mở từ căn mẫu", "Dựng mô hình 3D và kiểm tra (vòng 1)"]
    cs = web.get(f"/api/du-an/{ma}/chuyen-sau").json()
    assert cs["thiet_ke"]["khoa"] is None and cs["thiet_ke"]["ban_thiet_ke"] == open_design.read_sample("chua")
    assert cs["lich_su"][0]["ai"] == "Bạn" and cs["lich_su"][0]["noi_dung"] == "Mở từ căn mẫu"


def test_saved_design_file_opens_again_as_the_same_design(web):
    a = _mo(web, HOUSE).json()["ma"]
    d = wait_for(web, a, lambda d: d["trang_thai"] == "xong")
    link = next(f for f in d["ket_qua"]["tai_ve"] if f["ten"] == "Bản thiết kế")
    assert link["url"].endswith("/ban-thiet-ke/ban-v001.json")
    saved = web.get(link["url"])
    assert saved.status_code == 200 and saved.json() == HOUSE
    r = web.post("/api/du-an/tu-file", content=b"\xef\xbb\xbf" + saved.content)  # Notepad thêm BOM vẫn mở được
    b = r.json()["ma"]
    assert b != a
    wait_for(web, b, lambda d: d["trang_thai"] == "xong")
    assert web.get(f"/api/du-an/{b}/ban-thiet-ke/ban-v001.json").json() == HOUSE
    # agent sửa tiếp được dự án mở từ file
    assert web.post(f"/api/du-an/{b}/nhan", json={"noi_dung": "Đổi phòng ngủ thành phòng làm việc"}).status_code == 200
    d = wait_for(web, b, lambda d: d["trang_thai"] == "xong" and d["phien_ban"] == 2)
    assert d["ket_thuc"]["ly_do"] == "dat"


@pytest.mark.parametrize("ten", ["ban-v009.json", "state.json", "ban-..%2Fstate.json", "v001.json"])
def test_only_design_versions_can_be_downloaded(web, ten):  # noqa: F811
    ma = _mo(web, HOUSE).json()["ma"]
    assert web.get(f"/api/du-an/{ma}/ban-thiet-ke/{ten}").status_code == 404


def test_bad_files_are_refused_in_plain_words_and_leave_no_project(web):
    def loi(content: bytes) -> str:
        r = web.post("/api/du-an/tu-file", content=content)
        assert r.status_code == 400, r.text
        return r.json()["loi"]

    assert "không phải file .json" in loi(b"PK\x03\x04 khong phai json \xff")
    assert "không phải file .json" in loi(b"[" * 200_000)
    assert "không phải file bản thiết kế" in loi(b'{"a": 1}')
    assert "không phải file bản thiết kế" in loi(b"[]")
    assert "lớn quá 2 MB" in loi(b" " * (open_design.MAX_FILE + 1))
    assert "ban-thiet-ke/9" in loi(json.dumps({**HOUSE, "khuon": "ban-thiet-ke/9"}).encode())
    bad = copy.deepcopy(HOUSE)
    bad["phong"][0]["hcn"]["rong"] = -1
    assert f"phong {bad['phong'][0]['id']} hcn.rong phải lớn hơn 0" in loi(json.dumps(bad).encode())
    bad = copy.deepcopy(HOUSE)
    bad["phong"][0]["tang"] = "T9"
    assert "còn lỗi dữ liệu" in loi(json.dumps(bad).encode())
    assert web.get("/api/du-an").json() == []


def test_interrupted_opening_is_built_again_not_redesigned_by_the_agent(web, tmp_path):  # noqa: F811
    ma = _mo(web, HOUSE).json()["ma"]
    wait_for(web, ma, lambda d: d["trang_thai"] == "xong")
    d = tmp_path / "du-an" / ma  # dựng lại tình huống máy tắt giữa chừng: chưa có kết thúc, việc tạm dừng
    state = json.loads((d / "state.json").read_text(encoding="utf-8"))
    state.pop("ket_thuc")
    (d / "state.json").write_text(json.dumps(state), encoding="utf-8")
    f = d / "viec" / "001.json"
    write_job(f, {**read_job(f), "trang_thai": "tam_dung"})
    assert web.get(f"/api/du-an/{ma}").json()["trang_thai"] == "tam_dung"
    assert web.post(f"/api/du-an/{ma}/chay-tiep").status_code == 200
    d2 = wait_for(web, ma, lambda d: d["trang_thai"] == "xong")
    assert [v["loai"] for v in d2["viec"]] == ["mo_ban", "mo_ban"] and d2["phien_ban"] == 1


def test_rebuilding_an_edit_does_not_wait_for_the_old_version_to_finish_exporting(web, monkeypatch):  # noqa: F811
    monkeypatch.setenv("BIM_TU_XUAT", "1")
    ma = web.post("/api/du-an/tu-mau", json={"ma": "biet-thu"}).json()["ma"]  # xuất bản vẽ mất hơn một phút
    wait_for(web, ma, lambda d: any(v["loai"] == "xuat" and v["trang_thai"] == "dang_chay" for v in d["viec"]))
    monkeypatch.setenv("BIM_TU_XUAT", "0")
    r = web.put(f"/api/du-an/{ma}/nhap", json={"thao_tac": [{"lam": "xoa", "muc": "bac", "id": "BAC-sau"}]})
    assert r.status_code == 200 and r.json()["nhap"]["thay_doi"] == ["Bỏ bậc tam cấp BAC-sau"]
    assert web.post(f"/api/du-an/{ma}/nhap/dung").status_code == 200
    d = wait_for(web, ma, lambda d: d["phien_ban"] == 2 and d["trang_thai"] == "xong", giay=60)
    assert [(v["loai"], v["trang_thai"]) for v in d["viec"]] == [("mo_ban", "xong"), ("xuat", "tam_dung"),
                                                                 ("sua_tay", "xong")]
    assert d["ket_qua"]["phien_ban"] == 2 and d["ket_qua"]["ly_do"] == "sua_tay"


def test_export_set_aside_for_an_edit_is_queued_again_only_when_needed(tmp_path):
    d = tmp_path
    f = d / "viec" / "001.json"
    write_job(f, {**add_job(d, "xuat", {"phien_ban": 1}), "trang_thai": "xong"})
    requeue_stopped_export(d, 1)
    assert not (d / "viec" / "002.json").exists()  # đã xuất xong thì thôi
    write_job(f, {**read_job(f), "trang_thai": "tam_dung"})
    requeue_stopped_export(d, 2)
    assert not (d / "viec" / "002.json").exists()  # bản khác
    requeue_stopped_export(d, 1)
    assert read_job(d / "viec" / "002.json")["tham_so"] == {"phien_ban": 1}
    requeue_stopped_export(d, 1)
    assert not (d / "viec" / "003.json").exists()  # đang chờ rồi, không xếp trùng


def test_light_jobs_run_beside_a_heavy_job_of_another_project_only(tmp_path):
    a, b, c = (tmp_path / x for x in "abc")

    def dat(d, loai, trang_thai="cho", tao_luc=0.0):
        job = add_job(d, loai, {})
        write_job(d / "viec" / f"{job['so']:03d}.json", {**job, "trang_thai": trang_thai, "tao_luc": tao_luc,
                                                         "nhip": time.time()})
        return d / "viec" / f"{job['so']:03d}.json"

    h = JobQueue(tmp_path)
    nang = dat(a, "xuat", "dang_chay")
    dat(a, "sua_tay", tao_luc=1)  # cùng dự án: đợi, hai tiến trình không ghi chung một thư mục
    dat(b, "thiet_ke", tao_luc=2)  # việc nặng: đợi
    assert h._next_job() is None
    nhe = dat(c, "mo_ban", tao_luc=3)
    assert h._next_job() == nhe
    write_job(nhe, {**read_job(nhe), "trang_thai": "dang_chay"})
    dat(tmp_path / "d", "mo_ban", tao_luc=4)
    assert h._next_job() is None  # nhiều nhất hai việc cùng lúc
    write_job(nang, {**read_job(nang), "trang_thai": "xong"})
    assert h._next_job() is None  # việc nặng không chen vào khi việc nhẹ đang chạy
    write_job(nhe, {**read_job(nhe), "trang_thai": "xong"})
    assert h._next_job() == a / "viec" / "002.json"  # máy rảnh: theo thứ tự xếp hàng
