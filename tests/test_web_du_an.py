"""Dự án, hàng đợi việc nặng, cập nhật trực tiếp (đợt 4, bước 2).

Chạy trên máy chủ thật (TestClient có lifespan) với tiến trình con thật; agent dùng model giả đọc kịch bản từ file
(`BIM_AI=gia:<file>`), không render (`BIM_RENDER=0`). Mỗi lúc chỉ một việc chạy; tắt máy giữa chừng thì việc thành
"tạm dừng" và chạy tiếp được.
"""

from __future__ import annotations

import json
import time

import pytest
from fastapi.testclient import TestClient

from bim_agent.web.app import create_app
from bim_agent.web.hang_doi import doc_viec, ghi_viec
from tests.test_agent_tools import HOUSE
from tests.test_web_app import _dist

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


@pytest.fixture
def web(tmp_path, monkeypatch):
    rules = tmp_path / "kich-ban.json"
    rules.write_text(json.dumps(RULES, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("BIM_AI", f"gia:{rules}")
    monkeypatch.setenv("BIM_RENDER", "0")
    monkeypatch.setenv("BIM_TU_XUAT", "0")
    with TestClient(create_app(du_an=tmp_path / "du-an", dist=_dist(tmp_path))) as c:
        yield c


def doi(c, ma, dieu_kien, giay=120):
    t0, d = time.monotonic(), None
    while time.monotonic() - t0 < giay:
        d = c.get(f"/api/du-an/{ma}").json()
        if dieu_kien(d):
            return d
        time.sleep(0.3)
    raise AssertionError(f"quá {giay} s mà chưa tới trạng thái mong đợi: {json.dumps(d, ensure_ascii=False)[:800]}")


def tao(c, mo_ta=MO_TA):
    r = c.post("/api/du-an", json={"mo_ta": mo_ta})
    assert r.status_code == 200, r.text
    return r.json()["ma"]


def test_new_project_runs_agent_in_background_and_shows_in_list(web):
    ma = tao(web)
    assert ma.startswith("nha-mot-tang")
    ds = web.get("/api/du-an").json()
    assert [d["ma"] for d in ds] == [ma] and ds[0]["trang_thai"] in ("dang_lam", "xong")
    d = doi(web, ma, lambda d: d["trang_thai"] == "xong")
    assert d["ket_thuc"]["ly_do"] == "dat" and d["phien_ban"] == 1 and d["nhan"].startswith("Đạt")
    assert d["tieu_de"] == "Nhà thử" and d["mo_ta"] == MO_TA
    assert d["viec"][-1]["loai"] == "thiet_ke" and d["viec"][-1]["trang_thai"] == "xong"
    assert [b["tieu_de"] for b in d["buoc"]] == ["Hiểu mô tả", "Phác khối và mặt bằng",
                                                 "Dựng mô hình 3D và kiểm tra (vòng 1)", "Hoàn tất"]
    assert d["van_de"][0]["vong"] == 1 and d["vong_toi_da"] == 8 and d["anh_xem"] is None
    assert web.get("/api/du-an").json()[0]["nhan"].startswith("Đạt")


def test_finished_design_is_exported_by_a_follow_up_job(web, monkeypatch):
    monkeypatch.setenv("BIM_TU_XUAT", "1")
    ma = tao(web)
    d = doi(web, ma, lambda d: d["trang_thai"] == "xong" and any(v["loai"] == "xuat" and v["trang_thai"] == "xong"
                                                                   for v in d["viec"]), giay=240)
    assert d["xuat"] == [1]
    r = web.get(f"/api/du-an/{ma}/file/xuat/v001/xuat.json")
    assert r.status_code == 200 and r.json()["kiem_tra"]["loi"] == 0 and r.json()["chi_phi"]["tong"] > 0


def test_only_one_heavy_job_runs_at_a_time(web):
    a, b = tao(web, "Nhà chậm một tầng hai phòng."), tao(web)
    for ma in (a, b):
        doi(web, ma, lambda d: d["trang_thai"] == "xong")
    ja = web.get(f"/api/du-an/{a}").json()["viec"][0]
    jb = web.get(f"/api/du-an/{b}").json()["viec"][0]
    assert ja["xong_luc"] <= jb["bat_dau"]  # b xếp sau a, chỉ chạy khi a xong


def test_stop_button_stops_agent_at_next_turn(web):
    ma = tao(web, "Nhà chậm một tầng.")
    doi(web, ma, lambda d: d["viec"] and d["viec"][-1]["trang_thai"] == "dang_chay")
    assert web.post(f"/api/du-an/{ma}/dung").status_code == 200
    d = doi(web, ma, lambda d: d["trang_thai"] == "xong")
    assert d["ket_thuc"]["ly_do"] == "dung" and d["nhan"] == "Đã dừng"


def test_ask_back_waits_for_answer_then_continues(web):
    ma = tao(web, "Nhà 12 tầng trên lô 3 x 5 m.")
    d = doi(web, ma, lambda d: d["trang_thai"] == "hoi_lai")
    assert d["mau_thuan"][0]["van_de"].startswith("Lô 15 m²") and d["nhan"] == "Agent đang chờ bạn trả lời"
    assert web.post(f"/api/du-an/{ma}/nhan", json={"noi_dung": "  "}).status_code == 400
    assert web.post(f"/api/du-an/{ma}/nhan", json={"noi_dung": "Bớt còn 4 tầng."}).status_code == 200
    d = doi(web, ma, lambda d: d["trang_thai"] == "xong")
    assert d["ket_thuc"]["ly_do"] == "dat" and [v["loai"] for v in d["viec"]] == ["thiet_ke", "tra_loi"]


def test_fake_render_shows_preview_image_on_the_working_page(tmp_path, monkeypatch):
    png = tmp_path / "mau.png"
    png.write_bytes(b"\x89PNG anh mau")
    rules = tmp_path / "kich-ban.json"
    chat = [BUILD[0], BUILD[1], {"calls": [["render_va_cham", {}]]}, BUILD[2]]
    scored = {"tieu_chi": [{"ten": "hình khối", "diem": 8, "nhan_xet": "ổn"}], "diem_chung": 8, "can_sua": []}
    rules.write_text(json.dumps([{"chat": chat, "json": [scored]}], ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("BIM_AI", f"gia:{rules}")
    monkeypatch.setenv("BIM_RENDER", f"gia:{png}")
    monkeypatch.setenv("BIM_TU_XUAT", "0")
    with TestClient(create_app(du_an=tmp_path / "du-an", dist=_dist(tmp_path))) as c:
        ma = tao(c)
        d = doi(c, ma, lambda d: d["trang_thai"] == "xong")
        assert d["ket_thuc"]["ly_do"] == "dat" and d["anh_xem"] == f"/api/du-an/{ma}/file/xem/v001/phoi_canh.png"
        assert c.get(d["anh_xem"]).content == b"\x89PNG anh mau"
        assert d["buoc"][-2]["anh"] == d["anh_xem"] and d["buoc"][-2]["chi_tiet"] == "Ảnh tự chấm 8/10 (cần 7)"


def test_ask_back_shows_options_and_rewriting_the_description_starts_over(web):
    ma = tao(web, "Nhà 12 tầng trên lô 3 x 5 m.")
    d = doi(web, ma, lambda d: d["trang_thai"] == "hoi_lai")
    assert d["mau_thuan"][0]["cach_xu_ly"] == ["Bớt còn 4 tầng", "Lô lớn hơn"]
    assert d["mau_thuan"][0]["loai_ten"] == "Không đủ chỗ" and d["mau_thuan"][0]["khuyen_dung"] == 0
    assert [b["tieu_de"] for b in d["buoc"]] == ["Dừng lại hỏi bạn"]
    assert web.post(f"/api/du-an/{ma}/mo-ta", json={"mo_ta": " "}).status_code == 400
    r = web.post(f"/api/du-an/{ma}/mo-ta", json={"mo_ta": MO_TA})
    assert r.status_code == 200, r.text
    d = doi(web, ma, lambda d: d["trang_thai"] == "xong")
    assert d["mo_ta"] == MO_TA and d["ket_thuc"]["ly_do"] == "dat"
    assert d["buoc"][0] == {**d["buoc"][0], "tieu_de": "Bạn trả lời"} and "lời mô tả mới" in d["buoc"][0]["chi_tiet"]
    r = web.post(f"/api/du-an/{ma}/mo-ta", json={"mo_ta": MO_TA})
    assert r.status_code == 409 and "nhắn" in r.json()["loi"]  # đã có thiết kế: sửa bằng lời, không viết lại mô tả


def test_result_screen_data_and_3d_model(web):
    ma = tao(web)
    d = doi(web, ma, lambda d: d["trang_thai"] == "xong")
    k = d["ket_qua"]
    assert k["phien_ban"] == 1 and k["mo_hinh_3d"] == f"/api/du-an/{ma}/mo-hinh/1" and k["hoan_tac"] is None
    r = web.get(k["mo_hinh_3d"])
    assert r.status_code == 200 and r.content[:4] == b"glTF" and r.headers["content-type"] == "model/gltf-binary"
    assert web.get(k["mo_hinh_3d"]).content == r.content  # lần sau đọc file đã sinh
    assert web.get(f"/api/du-an/{ma}/mo-hinh/9").status_code == 404
    assert web.get(k["tai_ve"][0]["url"]).status_code == 200  # file IFC tải được ngay, trước khi xuất xong


def test_undo_restores_the_version_before_the_last_message(web):
    ma = tao(web)
    doi(web, ma, lambda d: d["trang_thai"] == "xong")
    assert web.post(f"/api/du-an/{ma}/hoan-tac").status_code == 409  # chưa nhắn sửa gì thì không có gì để hoàn tác
    r = web.post(f"/api/du-an/{ma}/nhan", json={"noi_dung": "Đổi phòng ngủ thành phòng làm việc."})
    assert r.status_code == 200
    d = doi(web, ma, lambda d: d["trang_thai"] == "xong" and d["phien_ban"] == 2)
    assert d["ket_qua"]["hoan_tac"] == {"ve_ban": 1}
    assert web.post(f"/api/du-an/{ma}/hoan-tac").status_code == 200
    d = doi(web, ma, lambda d: d["trang_thai"] == "xong" and d["phien_ban"] == 3)
    assert d["ket_thuc"]["ly_do"] == "hoan_tac" and "v001" in d["ket_thuc"]["tom_tat"]
    assert d["ket_qua"]["hoan_tac"] == {"ve_ban": 2}  # bấm lần nữa là làm lại bản đã sửa
    assert d["nhan"].startswith("Đạt") and [v["loai"] for v in d["viec"]][-1] == "hoan_tac"
    assert d["ket_qua"]["hoi_thoai"][-2]["noi_dung"] == "Hoàn tác về bản v001"
    assert d["buoc"][0]["tieu_de"] == "Bạn bấm hoàn tác"
    folder = web.app.state.kho.dir(ma)
    assert (folder / "v003.json").read_text(encoding="utf-8") == (folder / "v001.json").read_text(encoding="utf-8")


def test_server_restart_pauses_running_job_and_resume_finishes(tmp_path, monkeypatch):
    rules = tmp_path / "kich-ban.json"
    rules.write_text(json.dumps(RULES, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("BIM_AI", f"gia:{rules}")
    monkeypatch.setenv("BIM_RENDER", "0")
    monkeypatch.setenv("BIM_TU_XUAT", "0")
    root = tmp_path / "du-an"
    app = create_app(du_an=root, dist=_dist(tmp_path), chay_nen=False)  # chỉ tạo dự án, chưa chạy việc
    with TestClient(app) as c:
        ma = tao(c)
    f = root / ma / "viec" / "001.json"
    job = doc_viec(f)
    job.update(trang_thai="dang_chay", bat_dau=time.time() - 600, nhip=time.time() - 600, pid=999999)
    ghi_viec(f, job)  # như máy tắt đột ngột khi việc đang chạy
    with TestClient(create_app(du_an=root, dist=_dist(tmp_path))) as c:
        d = doi(c, ma, lambda d: d["trang_thai"] == "tam_dung")
        assert "Chạy tiếp" in d["viec"][-1]["thong_diep"]
        assert c.post(f"/api/du-an/{ma}/chay-tiep").status_code == 200
        d = doi(c, ma, lambda d: d["trang_thai"] == "xong")
        assert d["ket_thuc"]["ly_do"] == "dat"


def test_event_stream_sends_project_snapshot(web):
    ma = tao(web)
    with web.stream("GET", f"/api/du-an/{ma}/su-kien") as r:
        assert r.headers["content-type"].startswith("text/event-stream")
        first = ""
        for chunk in r.iter_text():
            first += chunk
            if "\n\n" in first:
                break
    snap = json.loads(first.split("data: ", 1)[1])
    assert first.startswith("event: du-an\ndata: ") and snap["ma"] == ma and "buoc" in snap


def test_bad_input_and_paths_are_refused(web):
    assert web.post("/api/du-an", json={"mo_ta": "   "}).status_code == 400
    assert web.post("/api/du-an", json={"mo_ta": "x" * 6001}).status_code == 400
    assert web.get("/api/du-an/khong-co").status_code == 404
    assert web.get("/api/du-an/..%2F..%2Fetc").status_code == 404
    ma = tao(web)
    assert web.get(f"/api/du-an/{ma}/file/..%2F..%2Fkich-ban.json").status_code == 404
    assert web.get(f"/api/du-an/{ma}/file/state.json").status_code == 404  # chỉ phát file đầu ra, không phát trạng thái
