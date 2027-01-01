"""Màn kết quả: bảng "agent đã sửa gì qua từng vòng", báo cáo kiểm tra, hội thoại, ảnh, file tải về và
hoàn tác. Chạy agent thật với model giả và render giả, đọc lại thư mục phiên như giao diện.
"""

from __future__ import annotations

import json

from backend.agent.session import Session
from backend.server.progress import rounds
from backend.server.results import result_view
from tests.helpers.agent_runs import FIX_ROUND, run, step, three_rounds, with_follow_up

MO_TA = "Nhà một tầng hai phòng, mái dốc."


def test_rounds_table_tells_what_was_found_and_fixed(tmp_path):
    s = three_rounds(tmp_path)
    (first,) = rounds(s.dir, s)
    assert first["tieu_de"] == "Thiết kế ban đầu"
    assert first["vong"] == [
        {"vong": 1, "tim_thay": "1 lỗi: nhà không có cửa đi nào ra ngoài ở tầng 1", "da_sua": "thêm 1 cửa (D1)"},
        {"vong": 2, "tim_thay": "Đạt kiểm tra. Ảnh tự chấm 6/10: mái quá phẳng", "da_sua": "sửa 1 mái (M1)"},
        {"vong": 3, "tim_thay": "Đạt kiểm tra. Ảnh tự chấm 8/10", "da_sua": "Dừng: đạt mọi luật và ngưỡng ảnh"},
    ]


def test_each_follow_up_message_gets_its_own_rounds(tmp_path):
    s = with_follow_up(tmp_path)
    runs = rounds(s.dir, s)
    assert [r["tieu_de"] for r in runs] == ["Thiết kế ban đầu", "Bạn nhắn: Đổi phòng ngủ thành phòng làm việc."]
    assert runs[1]["vong"] == [{"vong": 0, "tim_thay": "Lời nhắn của bạn", "da_sua": "sửa 1 phòng (P2)"},
                               {"vong": 1, "tim_thay": "Đạt kiểm tra", "da_sua": "Dừng: đạt mọi luật và ngưỡng ảnh"}]


def test_result_summary_for_the_handed_over_version(tmp_path):
    s = three_rounds(tmp_path)
    k = result_view(s.dir, s, [])
    base = f"/api/du-an/{s.dir.name}"
    assert k["phien_ban"] == 3 and k["dem"]["loi"] == 0 and k["so_vong"] == 3 and k["ly_do"] == "dat"
    assert k["anh"]["diem"] == 8.0 and k["anh"]["tieu_chi"][0]["ten"] == "hình khối"
    assert [g["ten"] for g in k["nhom"]] == ["Yêu cầu trong mô tả", "Công năng", "Quy chuẩn", "Kết cấu sơ bộ",
                                             "Mô hình 3D", "Hình ảnh tự chấm"]
    assert {g["muc"] for g in k["nhom"]} <= {"dat", "canh_bao", "loi"}
    # chỉ điểm từng tiêu chí; lời nhận xét nằm ở k["anh"]["tieu_chi"] (giao diện cho mở xem)
    assert k["nhom"][-1] == {"ten": "Hình ảnh tự chấm", "chi_tiet": "8/10 (cần 7): hình khối 8", "muc": "dat"}
    assert k["mo_hinh_3d"] == f"{base}/mo-hinh/3"
    assert k["anh_render"] == [{"goc": "phoi_canh", "ten": "Phối cảnh 3/4", "ghi_chu": "",
                                "nhe": f"{base}/file/xem/v003/phoi_canh.png", "huong": []}]
    assert [(f["ten"], f["url"]) for f in k["tai_ve"]] == [("Mô hình BIM", f"{base}/file/ifc/v003.ifc"),
                                                          ("Mô hình 3D", f"{base}/mo-hinh/3"),
                                                          ("Bản thiết kế", f"{base}/ban-thiet-ke/ban-v003.json")]
    assert k["dang_xuat"] is False and k["hoan_tac"] is None and k["goi_y"] == [] and k["loi"] == []
    assert k["hoi_thoai"] == [
        {"ai": "nguoi", "noi_dung": MO_TA},
        {"ai": "agent", "noi_dung": "Nhà hai phòng, mái dốc 35°.", "phien_ban": 3, "so_vong": 3, "ly_do": "dat"},
    ]


def test_result_uses_the_exported_files_once_ready(tmp_path):
    s = three_rounds(tmp_path)
    out = s.dir / "xuat" / "v003"
    (out / "render").mkdir(parents=True)
    for name in ("model.ifc", "model.glb", "ban-ve.pdf", "ban-ve.dxf", "chi-phi.xlsx", "render/phoi_canh.png",
                 "render/tam_mat.png"):
        (out / name).write_bytes(b"x")
    findings = [{"muc": "canh_bao", "ma": "hanh_lang", "nhom": "cong_nang", "thong_diep": "hành lang hẹp 1,1 m",
                 "doi_tuong": ["P1"], "nguon": ""},
                {"muc": "goi_y", "ma": "dien_tich_phong", "nhom": "cong_nang", "thong_diep": "phòng ngủ nên rộng hơn",
                 "doi_tuong": ["P2"], "nguon": ""}]
    (out / "kiem-tra.json").write_text(json.dumps(findings, ensure_ascii=False), encoding="utf-8")
    summary = {"kiem_tra": {"loi": 0, "canh_bao": 1, "goi_y": 1}, "ban_ve": [{"so": f"KT-0{i}"} for i in range(1, 10)],
               "chi_phi": {"tong": 2.0e9, "tren_m2": 7.3e6, "dien_tich_san": 281.7}}
    (out / "xuat.json").write_text(json.dumps(summary), encoding="utf-8")
    k = result_view(s.dir, s, [])
    base = f"/api/du-an/{s.dir.name}/file/xuat/v003"
    assert [(f["ten"], f["dinh_dang"]) for f in k["tai_ve"]] == [
        ("Mô hình BIM", ".ifc · mở bằng Revit, ArchiCAD"), ("Mô hình 3D", ".glb"), ("Bản vẽ", ".pdf · 9 tờ"),
        ("Bản vẽ CAD", ".dxf"), ("Khối lượng, chi phí", ".xlsx"), ("Ảnh phối cảnh", ".png"), ("Ảnh tầm mắt", ".png"),
        ("Bản thiết kế", ".json · mở lại ở trang đầu, sửa tiếp được")]
    assert k["tai_ve"][0]["url"] == f"{base}/model.ifc" and k["tai_ve"][-2]["url"] == f"{base}/render/tam_mat.png"
    assert k["dem"] == {"loi": 0, "canh_bao": 1, "goi_y": 1} and k["chi_phi"]["tong"] == 2.0e9
    assert k["canh_bao"] == [{"nhom_ten": "Công năng", "noi_dung": "hành lang hẹp 1,1 m", "doi_tuong": ["P1"]}]
    assert k["goi_y"] == ["phòng ngủ nên rộng hơn"]
    assert [(a["goc"], a["ten"], a["nhe"]) for a in k["anh_render"]] == [
        ("phoi_canh", "Phối cảnh 3/4", None), ("tam_mat", "Tầm mắt người đứng trước nhà", None),
        ("cat_1", "Cắt ngang tầng 1", None)]
    cong_nang = next(g for g in k["nhom"] if g["ten"] == "Công năng")
    assert cong_nang["muc"] == "canh_bao" and "hành lang hẹp" in cong_nang["chi_tiet"]


def test_export_in_progress_is_flagged(tmp_path):
    s = three_rounds(tmp_path)
    k = result_view(s.dir, s, [{"so": 2, "loai": "xuat", "trang_thai": "dang_chay", "tham_so": {"phien_ban": 3}}])
    assert k["dang_xuat"] is True


def test_no_result_before_a_built_version_or_while_asking_back(tmp_path):
    s = run(tmp_path, FIX_ROUND[:1])  # mới viết bản thiết kế, chưa dựng
    assert result_view(s.dir, s, []) is None
    conflict = {"mau_thuan": [{"van_de": "Lô quá nhỏ.", "cach_xu_ly": ["Bớt tầng"]}]}
    s2 = run(tmp_path / "b", [step(("hoi_lai", conflict))])
    assert result_view(s2.dir, s2, []) is None


def test_conversation_and_undo_after_a_follow_up(tmp_path):
    s = with_follow_up(tmp_path)
    k = result_view(s.dir, s, [])
    assert k["phien_ban"] == 4 and k["so_vong"] == 1
    assert [m["ai"] for m in k["hoi_thoai"]] == ["nguoi", "agent", "nguoi", "agent"]
    assert k["hoi_thoai"][1]["phien_ban"] == 3 and k["hoi_thoai"][1]["so_vong"] == 3
    assert k["hoi_thoai"][2]["noi_dung"] == "Đổi phòng ngủ thành phòng làm việc."
    assert k["hoi_thoai"][3] == {"ai": "agent", "noi_dung": "Đã đổi thành phòng làm việc.", "phien_ban": 4,
                                 "so_vong": 1, "ly_do": "dat"}
    assert k["hoan_tac"] == {"ve_ban": 3}


def test_requirement_row_lists_what_the_library_cannot_build_briefly(tmp_path):
    s = three_rounds(tmp_path)
    s.data["yeu_cau"] = {"yeu_cau": ["a", "b"], "chua_dung_duoc": [
        "Mái Thái kiểu đầu hồi chữ A (thư viện hiện chỉ hỗ trợ mái kieu='chop')", "Cổng và tường rào khu đất"]}
    s.save()
    row = result_view(s.dir, s, [])["nhom"][0]
    assert row == {"ten": "Yêu cầu trong mô tả", "muc": "canh_bao", "chi_tiet": "Agent ghi 2 yêu cầu từ mô tả; "
                   "thư viện chưa dựng được: Mái Thái kiểu đầu hồi chữ A; Cổng và tường rào khu đất"}


def test_exported_drawings_are_listed_sheet_by_sheet(tmp_path):
    s = three_rounds(tmp_path)
    base = f"/api/du-an/{s.dir.name}/file/xuat/v003"
    assert result_view(s.dir, s, [])["ban_ve"] is None  # chưa xuất thì chưa có bản vẽ
    out = s.dir / "xuat" / "v003"
    (out / "ban-ve").mkdir(parents=True)
    for name in ("ban-ve.pdf", "ban-ve.dxf", "ban-ve/KT-01.png", "ban-ve/KT-01.pdf", "ban-ve/KT-01.dxf",
                 "ban-ve/KT-02.png"):
        (out / name).write_bytes(b"x")
    manifest = {"ngay": "04/12/2026", "kiem_tra": {"loi": 0, "canh_bao": 0, "goi_y": 0}, "chi_phi": None,
                "ban_ve": [{"so": "KT-01", "ten": "Mặt bằng tầng 1", "ti_le": 100},
                           {"so": "KT-02", "ten": "Mặt đứng trước và sau", "ti_le": 100}]}
    (out / "xuat.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
    bv = result_view(s.dir, s, [])["ban_ve"]
    assert bv == {
        "ngay": "04/12/2026", "kho": "A3 ngang", "pdf": f"{base}/ban-ve.pdf", "dxf": f"{base}/ban-ve.dxf",
        "to": [{"so": "KT-01", "ten": "Mặt bằng tầng 1", "ti_le": 100, "anh": f"{base}/ban-ve/KT-01.png",
                "pdf": f"{base}/ban-ve/KT-01.pdf", "dxf": f"{base}/ban-ve/KT-01.dxf"},
               # bản xuất cũ chưa có file từng tờ: chỉ có ảnh, giao diện ẩn nút tải tờ
               {"so": "KT-02", "ten": "Mặt đứng trước và sau", "ti_le": 100, "anh": f"{base}/ban-ve/KT-02.png",
                "pdf": None, "dxf": None}]}


def test_other_building_types_are_labelled_unchecked(tmp_path):
    """Công trình không phải nhà ở: nhãn "chưa kiểm đủ quy chuẩn" ở đầu báo cáo kèm phần đã và chưa kiểm theo loại và
    cấp học (backend/rules/coverage.py). Nhóm quy chuẩn, kết cấu đã có luật cho mọi loại nên ghi như nhà ở."""
    s = three_rounds(tmp_path)
    assert result_view(s.dir, s, [])["chua_kiem"] is None
    f = s.dir / "v003.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    f.write_text(json.dumps({**data, "loai_cong_trinh": "truong_hoc"}, ensure_ascii=False), encoding="utf-8")
    k = result_view(s.dir, Session.open(s.dir), [])
    assert k["chua_kiem"]["nhan"] == "Chưa kiểm đủ quy chuẩn"
    assert "chưa ghi cấp học" in k["chua_kiem"]["chi_tiet"]
    rows = {g["ten"]: g for g in k["nhom"]}
    assert rows["Quy chuẩn"] == {"ten": "Quy chuẩn", "muc": "dat", "chi_tiet": "Không thấy vấn đề"}
    assert rows["Kết cấu sơ bộ"]["muc"] == "dat" and rows["Công năng"]["muc"] == "dat"
    f.write_text(json.dumps({**data, "loai_cong_trinh": "truong_hoc", "cap_hoc": "tieu_hoc"}, ensure_ascii=False),
                 encoding="utf-8")
    detail = result_view(s.dir, Session.open(s.dir), [])["chua_kiem"]["chi_tiet"]
    assert "trường tiểu học theo TCVN 8793:2011" in detail and "chưa ghi cấp học" not in detail
