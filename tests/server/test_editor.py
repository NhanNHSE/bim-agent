"""Màn chuyên sâu: bản nháp sửa tay có kiểm tra nhanh tức thì, so sánh phiên bản, lịch sử, nhật ký
công cụ, cài đặt agent; "kiểm tra đầy đủ và dựng lại" thành phiên bản mới không gọi AI.

Phiên mẫu (helpers/agent_runs.py: three_rounds): v001 thiếu cửa, v002 thêm cửa D1, v003 mái dốc 35° (bản giao).
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest

from backend.agent import tools
from backend.agent.session import Session
from backend.design.schema import BanThietKe
from backend.server import agent_settings, design_diff, draft, editor_form, history
from backend.server.agent_settings import read_settings
from backend.server.job_queue import add_job, write_job
from tests.helpers.agent_runs import three_rounds, with_follow_up
from tests.helpers.designs import HOUSE
from tests.helpers.web import create_project, wait_for

WIDER_D1 = [{"lam": "sua", "muc": "cua", "id": "D1", "gia_tri": {"rong_m": 1.2}}]


# ── khuôn mẫu cho ô nhập ──


def test_field_table_covers_every_schema_field_with_limits_from_the_schema():
    k = editor_form.editor_form()
    for muc, model in editor_form.SECTION_MODELS.items():
        keys = {f["khoa"].split(".")[0] for f in k["muc"][muc]["truong"]} | set(editor_form.HIDDEN_FIELDS.get(muc, ()))
        assert keys == set(model.model_fields), muc  # trường mới trong schema phải có nhãn hoặc được ẩn có chủ ý
    cua = {f["khoa"]: f for f in k["muc"]["cua"]["truong"]}
    assert cua["rong_m"]["lon_hon"] == 0.3 and cua["rong_m"]["toi_da"] == 8.0 and cua["rong_m"]["don_vi"] == "m"
    assert cua["cach_m"]["trong"] == "giữa cạnh"  # để trống = về mặc định
    assert dict(cua["canh"]["lua_chon"])["truoc"] == "Phía trước (giáp đường)"
    assert {m for m, _ in cua["mau"]["lua_chon_theo"]["cua_so"]} == {"vom", "vom_thap", "chu_nhat", "mat_kinh"}
    assert {m for m, _ in cua["mau"]["lua_chon_theo"]["cua_di"]} == {"vom_go", "go", "kinh", "vom_kinh", "thang_may",
                                                                     "buc_ban", "cuon"}
    phong = {f["khoa"]: f for f in k["muc"]["phong"]["truong"]}
    assert dict(phong["loai"]["lua_chon"])["ngu"] == "Phòng ngủ" and phong["hcn.rong"]["lon_hon"] == 0
    assert phong["mo_thong"]["kieu"] == "nhieu" and phong["mo_thong"]["tham_chieu"] == "phong_cung_tang"
    yc = phong["dt_yeu_cau_m2"]
    assert yc["kieu"] == "so" and yc["don_vi"] == "m²" and yc["trong"] == "chưa nêu" and yc["lon_hon"] == 0
    pc = k["phong_cach"]
    assert ["tan_co_dien", "Tân cổ điển"] in pc["goi"]
    assert pc["vai_tro"]["tan_co_dien"]["mai"] == "ngoi_nau_do" and dict(pc["vat_lieu"])["kinh"] == "Kính trong"
    assert all(r in editor_form.MATERIAL_ROLES for r in pc["vai_tro"]["tan_co_dien"])  # mọi vai trò vật liệu có nhãn


def test_open_room_field_and_new_railing_types_have_plain_labels():
    k = editor_form.editor_form()
    phong = {f["khoa"]: f for f in k["muc"]["phong"]["truong"]}
    ho = phong["ho"]
    assert ho["kieu"] == "chon" and ho["trong"] == "không (phòng kín)" and ho["nhan"].startswith("Hở ra ngoài trời")
    assert dict(ho["lua_chon"]) == {"con_tien": "Con tiện", "song_thep": "Song thép", "tuong_lung": "Tường lửng",
                                    "kinh": "Kính", "khong": "Không có"}
    assert dict(phong["loai"]["lua_chon"])["hoc"] == "Phòng học"
    bc = {f["khoa"]: f for f in k["muc"]["ban_cong"]["truong"]}
    assert dict(bc["lan_can"]["lua_chon"])["tuong_lung"] == "Tường lửng"
    assert editor_form.MATERIAL_ROLES["lan_can_thep"] == "Lan can thép"
    assert dict(k["phong_cach"]["vat_lieu"])["ton_gia_ngoi_do"] == "Tôn giả ngói màu đỏ"


# ── bản nháp, kiểm tra nhanh ──


def test_design_view_without_draft_is_the_handed_over_version(tmp_path):
    s = three_rounds(tmp_path)
    t = draft.editor_view(s.dir)
    assert t["phien_ban"] == 3 and t["moi_nhat"] == 3 and t["nhap"] is None and t["khoa"] is None
    assert t["ban_thiet_ke"] == s.version(3)
    assert t["kiem_tra"]["moi"] == [] and t["kiem_tra"]["het"] == [] and t["kiem_tra"]["dung_duoc"] is True


def test_editing_saves_a_draft_not_a_version(tmp_path):
    s = three_rounds(tmp_path)
    t = draft.edit_draft(s.dir, WIDER_D1)
    assert t["nhap"]["tu_ban"] == 3 and t["nhap"]["thay_doi"] == ["Cửa đi D1: rộng 1,6 → 1,2 m"]
    assert next(c for c in t["ban_thiet_ke"]["cua"] if c["id"] == "D1")["rong_m"] == 1.2
    assert Session(s.dir).latest == 3 and s.version(3)["cua"][-1]["rong_m"] == 1.6  # phiên bản không đổi
    saved = json.loads((s.dir / draft.DRAFT_FILE).read_text(encoding="utf-8"))
    assert saved["tu_ban"] == 3 and saved["ban_thiet_ke"] == t["ban_thiet_ke"]
    # sửa tiếp cộng dồn trên bản nháp
    t = draft.edit_draft(s.dir, [{"lam": "sua", "muc": "mai", "id": "M1", "gia_tri": {"doc_deg": 40}}])
    assert t["nhap"]["thay_doi"] == ["Cửa đi D1: rộng 1,6 → 1,2 m", "Mái M1: dốc 35 → 40°"]
    assert draft.editor_view(s.dir)["nhap"]["thay_doi"] == t["nhap"]["thay_doi"]


def test_quick_check_reports_new_problems_and_blocks_rebuild_on_data_errors(tmp_path):
    s = three_rounds(tmp_path)
    t = draft.edit_draft(s.dir, [{"lam": "sua", "muc": "cua", "id": "D1", "gia_tri": {"rong_m": 4.4}}])
    new = t["kiem_tra"]["moi"]
    assert [(f["muc"], f["ma"], f["doi_tuong"]) for f in new] == [
        ("loi", "cua_ra_ngoai_canh", ["D1"]), ("loi", "loi_di", [])]  # cửa chính hỏng nên nhà cũng mất lối vào
    assert new[0]["nhom_ten"] == "Dữ liệu bản thiết kế" and "cạnh quá ngắn" in new[0]["noi_dung"]
    assert t["kiem_tra"]["dung_duoc"] is False
    with pytest.raises(ValueError, match="chưa dựng được"):
        draft.build_draft(s.dir)
    # sửa lại về đúng thì hết vấn đề và bản nháp trùng bản gốc tự bỏ
    t = draft.edit_draft(s.dir, [{"lam": "sua", "muc": "cua", "id": "D1", "gia_tri": {"rong_m": 1.6}}])
    assert t["nhap"] is None and not (s.dir / draft.DRAFT_FILE).exists() and t["kiem_tra"]["moi"] == []


def test_requested_area_is_editable_and_checked_at_once(tmp_path):
    s = three_rounds(tmp_path)
    t = draft.edit_draft(s.dir, [{"lam": "sua", "muc": "phong", "id": "P2", "gia_tri": {"dt_yeu_cau_m2": 25}}])
    assert t["nhap"]["thay_doi"] == ["Phòng ngủ (P2): diện tích yêu cầu chưa nêu → 25 m²"]
    assert [(f["muc"], f["ma"], f["doi_tuong"]) for f in t["kiem_tra"]["moi"]] == [
        ("canh_bao", "dien_tich_yeu_cau", ["P2"])]
    assert t["kiem_tra"]["dung_duoc"] is True  # cảnh báo không chặn dựng lại


def test_schema_errors_are_refused_field_by_field_in_vietnamese(tmp_path):
    s = three_rounds(tmp_path)
    with pytest.raises(draft.SchemaError) as e:
        draft.edit_draft(s.dir, [{"lam": "sua", "muc": "cua", "id": "D1", "gia_tri": {"rong_m": 0.2, "cao_m": "cao"}}])
    assert {(x["muc"], x["id"], x["truong"]): x["thong_diep"] for x in e.value.loi_truong} == {
        ("cua", "D1", "rong_m"): "phải lớn hơn 0,3", ("cua", "D1", "cao_m"): "phải là số"}
    with pytest.raises(draft.SchemaError, match="không có cua id 'X9'"):
        draft.edit_draft(s.dir, [{"lam": "sua", "muc": "cua", "id": "X9", "gia_tri": {"rong_m": 1}}])
    assert not (s.dir / draft.DRAFT_FILE).exists()


def test_undoing_the_last_change_waits_for_a_reader_of_the_draft(tmp_path):
    """Hoàn tác về bản gốc là xoá file bản nháp; Windows không cho xoá file đang có chỗ khác đọc, nên phải đợi."""
    s = three_rounds(tmp_path)
    draft.edit_draft(s.dir, WIDER_D1)
    reader = (s.dir / draft.DRAFT_FILE).open(encoding="utf-8")
    closing = threading.Timer(0.3, reader.close)
    closing.start()
    back = [{"lam": "sua", "muc": "cua", "id": "D1", "gia_tri": {"rong_m": 1.6}}]
    assert draft.edit_draft(s.dir, back)["nhap"] is None
    closing.join()
    assert not (s.dir / draft.DRAFT_FILE).exists()


def test_draft_can_be_discarded_and_editing_is_locked_while_the_agent_works(tmp_path):
    s = three_rounds(tmp_path)
    draft.edit_draft(s.dir, WIDER_D1)
    assert draft.discard_draft(s.dir)["nhap"] is None and not (s.dir / draft.DRAFT_FILE).exists()
    job = add_job(s.dir, "sua_bang_loi", {"noi_dung": "x"})
    with pytest.raises(ValueError, match="Agent đang làm"):
        draft.edit_draft(s.dir, WIDER_D1)
    assert draft.editor_view(s.dir)["khoa"].startswith("Agent đang làm")
    write_job(s.dir / "viec" / f"{job['so']:03d}.json", {**job, "trang_thai": "xong"})
    add_job(s.dir, "xuat", {"phien_ban": 3})  # đang xuất thì vẫn sửa được
    assert draft.edit_draft(s.dir, WIDER_D1)["nhap"] is not None


def test_draft_from_an_older_version_is_flagged(tmp_path):
    s = with_follow_up(tmp_path)  # bản giao v004 (đổi tên phòng P2)
    (s.dir / draft.DRAFT_FILE).write_text(json.dumps({"tu_ban": 3, "luc": time.time(), "ban_thiet_ke": s.version(3),
                                                      "thay_doi": ["x"]}, ensure_ascii=False), encoding="utf-8")
    t = draft.editor_view(s.dir)
    assert t["phien_ban"] == 4 and t["nhap"]["tu_ban"] == 3 and t["nhap"]["cu"] is True


# ── so sánh, lịch sử, nhật ký ──


def test_compare_lists_changes_in_plain_words():
    a = json.loads(json.dumps(HOUSE))
    b = json.loads(json.dumps(HOUSE))
    b["phong"][1]["ten"] = "Phòng làm việc"
    b["phong"][1]["hcn"]["rong"] = 4
    b["cua"] = [c for c in b["cua"] if c["id"] != "W2"]
    b["cua"][1]["cach_m"] = None
    b["cot"] = [{"id": "C1", "x": 3, "y": 2, "tang": "T1"}]
    b["khu_dat"]["rong_m"] = 13
    b["phong_cach"] = {"vat_lieu": {"mai": "go_nau"}}
    b["tieu_de"] = "Nhà thử 2"
    assert design_diff.compare_designs(a, b) == [
        "Tiêu đề: “Nhà thử” → “Nhà thử 2”",
        "Khu đất: cạnh giáp đường 12 → 13 m",
        "Phong cách: vật liệu mái ngói đất nung màu nâu đỏ → gỗ tự nhiên sơn màu nâu",
        "Phòng ngủ (P2): tên “Phòng ngủ” → “Phòng làm việc”; rộng 3,5 → 4 m",
        "Cửa đi D2: tâm cửa cách đầu cạnh 1 m → giữa cạnh",
        "Bỏ cửa sổ W2",
        "Thêm cột C1",
    ]
    assert design_diff.compare_designs(a, a) == []
    b = {**a, "phong": [*a["phong"], {"id": "WC1", "ten": "WC nam", "tang": "T1", "loai": "ve_sinh",
                                      "hcn": {"x": 0, "y": 0, "rong": 2, "sau": 2}}]}
    assert design_diff.compare_designs(a, b) == ["Thêm WC nam (WC1)"]  # chữ viết tắt không thành "wC"


def test_moving_a_block_with_everything_in_it_is_one_line():
    """Dời khối nhà thì mọi phòng, mái, cột đi theo: nói một câu, không liệt kê từng mục; mục khác đi thì vẫn nói."""
    d = json.loads(Path("designs/truong-hoc-mau.json").read_text(encoding="utf-8"))

    def shifted(items, dx, dy):
        return [{**x, "hcn": {**x["hcn"], "x": round(x["hcn"]["x"] + dx, 3), "y": round(x["hcn"]["y"] + dy, 3)}}
                for x in items]

    house = {muc: shifted(d.get(muc) or [], -2, 1.5) for muc in ("khoi", "phong", "mai", "ban_cong", "bac")}
    b = {**d, **house}
    assert design_diff.compare_designs(d, b) == [
        "Dời các khối K-A, K-B cùng mọi thứ trong đó sang trái 2 m, ra phía sau 1,5 m"]
    b["phong"] = [{**b["phong"][0], "ten": "Phòng đổi tên"}, *b["phong"][1:]]
    assert len(design_diff.compare_designs(d, b)) == 2
    alone = {**d, "khoi": [*d["khoi"][:-1], *shifted(d["khoi"][-1:], 3, 0)]}
    assert design_diff.compare_designs(d, alone) == ["Dời khối K-B sang phải 3 m"]


def test_version_history_says_who_made_each_version_and_how_it_checked(tmp_path):
    s = with_follow_up(tmp_path)
    h = {v["so"]: v for v in history.version_history(s.dir, Session(s.dir))}
    assert list(h) == [4, 3, 2, 1]  # mới nhất trước
    assert h[1]["ai"] == "Agent" and h[1]["noi_dung"] == "Bản phác đầu tiên từ mô tả"
    assert h[1]["ket_qua"] == "1 lỗi" and h[1]["da_giao"] is False and h[1]["quay_lai_duoc"] is True
    assert h[2]["noi_dung"] == "Thêm 1 cửa (D1)" and h[2]["ket_qua"].startswith("không thấy lỗi")
    assert h[3]["da_giao"] is True and h[3]["ket_qua"].endswith("ảnh 8/10")
    assert h[4]["ai"] == "Agent, theo lời nhắn của bạn" and h[4]["noi_dung"] == "Sửa 1 phòng (P2)"
    assert h[4]["hien_tai"] is True and h[4]["quay_lai_duoc"] is False and h[4]["da_giao"] is True
    assert all(len(v["luc"]) == 5 for v in h.values())  # cùng ngày: chỉ giờ:phút


def test_tool_log_groups_calls_by_turn_with_short_summaries(tmp_path):
    s = with_follow_up(tmp_path)
    log = history.tool_log(s.dir, Session(s.dir))
    assert [x["tieu_de"] for x in log] == ["Bạn nhắn: Đổi phòng ngủ thành phòng làm việc.", "Thiết kế ban đầu"]
    last = [(r["cong_cu"], r["tom_tat"]) for r in log[0]["dong"]]
    assert last == [("sua_thiet_ke", "sửa 1 phòng (P2) → v004 · kiểm nhanh: không thấy lỗi"),
                    ("dung_va_kiem_tra", "v004: không thấy lỗi"), ("hoan_tat", "đạt, giao v004")]
    first = {r["cong_cu"]: r["tom_tat"] for r in log[1]["dong"]}
    assert first["ghi_yeu_cau"] == "2 yêu cầu, 1 điều tự quyết"
    assert first["render_va_cham"] == "v003: ảnh 8/10"
    assert all(len(r["gio"]) == 8 for r in log[1]["dong"]) and not any(r["loi"] for r in log[1]["dong"])


# ── cài đặt ──


def test_settings_are_validated_and_saved_for_every_project(tmp_path):
    root = tmp_path / "du-an"
    v = agent_settings.settings_view(root)
    assert v["so_vong"] == 8 and v["diem_anh"] == 7.0 and v["gioi_han"]["so_vong"] == [1, 15]
    assert v["luot_hom_nay"] == 0 and v["viec_nang"] == 1 and "api" not in json.dumps(v).lower()
    v = agent_settings.save_settings(root, {"so_vong": 5, "diem_anh": 6.5})
    assert v["so_vong"] == 5 and read_settings(root) == {"so_vong": 5, "diem_anh": 6.5}
    for bad in ({"so_vong": 0}, {"so_vong": 2.5}, {"diem_anh": 9.5}, {"diem_anh": "cao"}, {"la": 1}):
        with pytest.raises(ValueError):
            agent_settings.save_settings(root, bad)
    assert read_settings(root) == {"so_vong": 5, "diem_anh": 6.5}


def test_ai_calls_today_are_counted_from_jobs(tmp_path):
    root = tmp_path / "du-an"
    d = root / "a"
    (d / "viec").mkdir(parents=True)
    now = time.time()
    jobs = [{"so": 1, "loai": "thiet_ke", "trang_thai": "xong", "bat_dau": now, "luot_goi": 12},
            {"so": 2, "loai": "sua_bang_loi", "trang_thai": "xong", "bat_dau": now - 3 * 86400, "luot_goi": 50},
            {"so": 3, "loai": "xuat", "trang_thai": "xong", "bat_dau": now},
            {"so": 4, "loai": "tiep", "trang_thai": "dang_chay", "bat_dau": now, "luot_dau": 7}]
    for j in jobs:
        write_job(d / "viec" / f"{j['so']:03d}.json", j)
    (d / "state.json").write_text(json.dumps({"usage": {"luot_goi": 10}}), encoding="utf-8")
    assert agent_settings.calls_today(root) == 12 + (10 - 7)


# ── trọn luồng trên máy chủ thật ──


def test_manual_edit_rebuilds_as_a_new_version_without_ai(web):
    ma = create_project(web)
    wait_for(web, ma, lambda d: d["trang_thai"] == "xong")
    base = f"/api/du-an/{ma}"
    r = web.put(f"{base}/nhap", json={"thao_tac": WIDER_D1})
    assert r.status_code == 200 and r.json()["nhap"]["thay_doi"] == ["Cửa đi D1: rộng 1,6 → 1,2 m"]
    bad = web.put(f"{base}/nhap", json={"thao_tac": [{"lam": "sua", "muc": "cua", "id": "D1",
                                                       "gia_tri": {"rong_m": 0}}]})
    assert bad.status_code == 400 and bad.json()["loi_truong"][0]["truong"] == "rong_m"
    assert web.get(base).json()["nhap"] == {"tu_ban": 1, "so_thay_doi": 1}
    page = web.get(f"{base}/chuyen-sau").json()
    assert page["thiet_ke"]["nhap"]["tu_ban"] == 1 and page["lich_su"][0]["so"] == 1 and page["nhat_ky"]
    assert web.post(f"{base}/nhap/dung").status_code == 200
    d = wait_for(web, ma, lambda d: d["trang_thai"] == "xong" and d["phien_ban"] == 2
            and d["viec"][-1]["trang_thai"] not in ("cho", "dang_chay"))
    assert d["ket_thuc"]["ly_do"] == "sua_tay" and d["ket_thuc"]["phien_ban"] == 2 and d["nhap"] is None
    assert d["viec"][-1]["loai"] == "sua_tay" and d["ket_qua"]["hoan_tac"] == {"ve_ban": 1}
    assert d["ket_qua"]["hoi_thoai"][-2]["noi_dung"] == "Sửa tay: Cửa đi D1: rộng 1,6 → 1,2 m"
    assert d["buoc"][0]["tieu_de"] == "Bạn sửa tay"
    folder = web.app.state.store.dir(ma)
    assert BanThietKe.model_validate(json.loads((folder / "v002.json").read_text(encoding="utf-8")))
    assert not (folder / draft.DRAFT_FILE).exists()
    page = web.get(f"{base}/chuyen-sau").json()
    assert page["lich_su"][0] | {"luc": ""} == {
        "so": 2, "luc": "", "ai": "Bạn, sửa tay", "noi_dung": "Cửa đi D1: rộng 1,6 → 1,2 m",
        "ket_qua": "không thấy lỗi", "da_giao": True, "hien_tai": True, "quay_lai_duoc": False}
    assert web.get(f"{base}/so-sanh/1/2").json() == {"thay_doi": ["Cửa đi D1: rộng 1,6 → 1,2 m"]}
    assert web.get(f"{base}/so-sanh/1/9").status_code == 404
    # quay lại bản 1 = hoàn tác về bản đó
    assert web.post(f"{base}/quay-lai", json={"phien_ban": 2}).status_code == 409  # đang là bản giao
    assert web.post(f"{base}/quay-lai", json={"phien_ban": 1}).status_code == 200
    d = wait_for(web, ma, lambda d: d["trang_thai"] == "xong" and d["phien_ban"] == 3)
    assert d["ket_thuc"]["ly_do"] == "hoan_tac" and d["ket_qua"]["hoi_thoai"][-2]["noi_dung"] == "Quay lại bản v001"


def test_settings_and_field_table_over_http(web):
    assert web.get("/api/khuon-mau").json()["muc"]["cua"]["nhan"] == "Cửa"
    assert web.put("/api/cai-dat", json={"so_vong": 99}).status_code == 400
    r = web.put("/api/cai-dat", json={"so_vong": 4, "diem_anh": 7.5})
    assert r.status_code == 200 and r.json()["so_vong"] == 4
    assert web.get("/api/cai-dat").json()["diem_anh"] == 7.5


def test_typical_storey_field_and_building_type_change_read_plainly():
    tang = {f["khoa"]: f for f in editor_form.editor_form()["muc"]["tang"]["truong"]}
    g = tang["giong_tang"]
    assert g["kieu"] == "chon" and g["tham_chieu"] == "tang" and g["trong"] == "không (tầng có phòng riêng)"
    a = {**HOUSE, "tang": [*HOUSE["tang"], {"id": "T2", "ten": "Tầng 2", "cao_m": 3.3}]}
    b = {**a, "loai_cong_trinh": "truong_hoc",
         "tang": [*HOUSE["tang"], {"id": "T2", "ten": "Tầng 2", "cao_m": 3.3, "giong_tang": "T1"}]}
    assert design_diff.compare_designs(a, b) == ["Loại công trình: nhà ở → trường học",
                                                 "Tầng 2: giống tầng (tầng điển hình) không (tầng có phòng riêng) → "
                                                 "“T1”"]


def test_apartment_vocabulary_has_plain_labels():
    """Tầng hầm, vật liệu tường theo tầng, mái bằng, dốc xe, loại phòng và vai trò vật liệu mới."""
    k = editor_form.editor_form()
    tang = {f["khoa"]: f for f in k["muc"]["tang"]["truong"]}
    assert tang["ham"]["kieu"] == "bat" and tang["vat_lieu_tuong"]["trong"] == "theo gói phong cách"
    mai = {f["khoa"]: f for f in k["muc"]["mai"]["truong"]}
    assert mai["tuong_chan_m"]["toi_da"] == 1.5 and mai["tuong_chan_m"]["don_vi"] == "m"
    assert k["ten_kieu_mai"]["bang"] == "Mái bằng"
    dx = {f["khoa"]: f for f in k["muc"]["doc_xe"]["truong"]}
    assert k["muc"]["doc_xe"]["nhan"] == "Dốc xe" and dx["tang"]["tham_chieu"] == "tang"
    phong = {f["khoa"]: f for f in k["muc"]["phong"]["truong"]}
    loai = dict(phong["loai"]["lua_chon"])
    assert loai["can_ho"] == "Căn hộ" and loai["thang_may"] == "Thang máy" and loai["de_xe"] == "Để xe"
    assert all(r in editor_form.MATERIAL_ROLES for r in k["phong_cach"]["vai_tro"]["hien_dai"])
    assert ["hien_dai", "Hiện đại"] in k["phong_cach"]["goi"]


def test_pagoda_vocabulary_has_plain_labels():
    """Mái cong, chồng diêm, chia gian, cửa bức bàn, vai trò vật liệu gỗ, khung theo gói."""
    k = editor_form.editor_form()
    roof = {f["khoa"]: f for f in k["muc"]["mai"]["truong"]}
    assert roof["chong_diem"]["kieu"] == "bat" and roof["lui_m"]["don_vi"] == "m"
    assert roof["co_diem_m"]["toi_thieu"] == 0.5 and roof["co_diem_m"]["toi_da"] == 2.5
    assert k["ten_kieu_mai"]["cong"] == "Mái cong đầu đao"
    assert {"nhip_x_m", "nhip_y_m"} <= set(editor_form.HIDDEN_FIELDS["khoi"])
    assert editor_form.HIDDEN_LABELS["nhip_x_m"] == "Các gian theo chiều rộng"
    assert editor_form.DOOR_NAMES["buc_ban"].startswith("Cửa bức bàn")
    pc = k["phong_cach"]
    assert pc["khung"]["truyen_thong_bac_bo"] == "go" and pc["khung"]["hien_dai"] == "btct"
    assert all(r in editor_form.MATERIAL_ROLES for r in pc["vai_tro"]["truyen_thong_bac_bo"])


# ── thêm, xoá mục ──


def _villa(tmp_path):
    from backend.server.open_design import read_sample

    s = Session.at(tmp_path / "villa", "Biệt thự")
    n = s.save_version(read_sample("biet-thu"))
    s.data.update(kiem_tra={str(n): {"dem": {"loi": 0, "canh_bao": 0, "goi_y": 0}, "phat_hien": []}},
                  ket_thuc={"ly_do": "mo_ban", "phien_ban": n})
    s.save()
    return s


def test_new_opening_moves_off_a_hidden_column(tmp_path):
    s = _villa(tmp_path)
    w = {"id": "W9", "loai": "cua_so", "mau": "chu_nhat", "phong": "P1-bep", "canh": "phai", "rong_m": 1.2,
         "cao_m": 1.4}
    villa = s.version(1)
    hit = None
    for k in range(7, 40):  # tìm một vị trí mà cửa đè lên đúng một cột khuất trong tường
        w["cach_m"] = k / 10
        found, _ = draft._check(tools.apply_ops(villa, [{"lam": "them", "muc": "cua", "gia_tri": w}]))
        bad = [f["ma"] for f in found if f["muc"] == "loi"]
        if bad == ["cua_trung_cot"]:
            hit = w["cach_m"]
            break
    assert hit is not None
    t = draft.edit_draft(s.dir, [{"lam": "them", "muc": "cua", "gia_tri": w}])
    moved = next(c for c in t["ban_thiet_ke"]["cua"] if c["id"] == "W9")
    assert moved["cach_m"] != hit and t["kiem_tra"]["dem"]["loi"] == 0
    # người dùng tự dời lại vào cột thì không bị sửa sau lưng, chỉ báo lỗi
    t = draft.edit_draft(s.dir, [{"lam": "sua", "muc": "cua", "id": "W9", "gia_tri": {"cach_m": hit}}])
    assert [f["ma"] for f in t["kiem_tra"]["moi"] if f["muc"] == "loi"] == ["cua_trung_cot"]


def test_every_kind_of_item_can_be_added_or_removed_and_is_named_in_the_change_list(tmp_path):
    from backend.server.open_design import SAMPLES, read_sample

    seen = set()
    for ma in SAMPLES:
        d = read_sample(ma)
        for muc in tools.LIST_SECTIONS:
            for it in (d.get(muc) or [])[:1]:
                e = tools.apply_ops(d, [{"lam": "xoa", "muc": muc, "id": it["id"]}])
                assert design_diff.compare_designs(d, e)[-1].startswith("Bỏ ")
                assert design_diff.compare_designs(e, d)[-1].startswith("Thêm ")
                seen.add(muc)
    assert seen == set(tools.LIST_SECTIONS) - {"doc_xe"}  # căn mẫu nào cũng không có dốc xe


def test_only_a_dragged_door_is_moved_off_a_hidden_column():
    """Cửa kéo trên mặt bằng đè lên cột khuất trong tường thì tự né; cửa sửa bằng số thì giữ đúng số người dùng gõ."""
    from backend.agent.tools import apply_ops

    d = json.loads(Path("designs/biet-thu-mau.json").read_text(encoding="utf-8"))
    for c in d["cua"]:
        for cach in [x / 10 for x in range(8, 45, 2)]:
            ops = [{"lam": "sua", "muc": "cua", "id": c["id"], "gia_tri": {"cach_m": cach}}]
            thu = apply_ops(d, ops)
            loi = [f for f in draft._check(thu)[0] if f["muc"] == "loi"]
            if [f["ma"] for f in loi] != ["cua_trung_cot"] or "dời cửa tới" not in loi[0]["noi_dung"]:
                continue
            assert draft._avoid_columns(thu, ops) == thu
            sau = draft._avoid_columns(thu, ops, [c["id"]])
            assert sau != thu and not [f for f in draft._check(sau)[0] if f["muc"] == "loi"]
            return
    raise AssertionError("không tìm được vị trí cửa nào đè cột để thử")


def test_doors_step_off_the_columns_when_an_outer_wall_moves_the_whole_grid():
    """Nới tường sau 0,8 m: lưới cột chia lại, nhiều cửa đứng yên bỗng đè lên cột. Kéo tường thì máy dời các cửa đó."""
    d = json.loads(Path("designs/biet-thu-mau.json").read_text(encoding="utf-8"))
    for muc in ("khoi", "phong", "ban_cong", "mai"):
        for it in d[muc]:
            if abs(it["hcn"]["y"] + it["hcn"]["sau"] - 16) < 1e-6:
                it["hcn"]["sau"] = round(it["hcn"]["sau"] + 0.8, 3)

    def errors(x):
        return [f["ma"] for f in draft._check(x)[0] if f["muc"] == "loi"]

    assert len(errors(d)) >= 5 and set(errors(d)) == {"cua_trung_cot"}
    assert draft._avoid_columns(d, []) == d  # sửa khối nhà bằng số thì không tự dời cửa nào
    moved = draft._avoid_columns(d, [], [c["id"] for c in d["cua"]])
    assert errors(moved) == []
    before = {c["id"]: c for c in d["cua"]}
    shifts = [abs(c["cach_m"] - before[c["id"]]["cach_m"]) for c in moved["cua"]
              if c != before[c["id"]] and before[c["id"]].get("cach_m") is not None]
    assert shifts and max(shifts) <= 1.0
    assert {k: v for k, v in moved.items() if k != "cua"} == {k: v for k, v in d.items() if k != "cua"}
