"""Màn "đang làm" (đợt 4, bước 3): nhật ký công cụ của agent đổi thành các bước người thường đọc được, và danh sách vấn
đề tìm thấy ở từng vòng kèm "đã sửa ở vòng nào".

Chạy agent thật với model giả và render giả rồi đọc lại thư mục phiên: đúng như giao diện đọc file.
"""

from __future__ import annotations

import json

from bim_agent.agent.loop import follow_up, run_agent
from bim_agent.agent.session import Session
from bim_agent.agent.tools import Toolbox
from bim_agent.ai.fake import ScriptedModel
from bim_agent.web.tien_trinh import _noi_cau, _thao_tac, cac_buoc, doc_nhat_ky, van_de
from tests.test_agent_loop import NO_DOOR, step
from tests.test_agent_tools import HOUSE, fake_render, score

ADD_DOOR = {"thao_tac": [{"lam": "them", "muc": "cua", "gia_tri": HOUSE["cua"][0]}]}
FIX_ROUND = [
    step(("ghi_yeu_cau", {"yeu_cau": ["2 phòng", "mái dốc"], "tu_quyet": ["cao tầng 3,3 m"]}),
         ("viet_thiet_ke", {"ban_thiet_ke": NO_DOOR})),
    step(("dung_va_kiem_tra", {})),
    step(("sua_thiet_ke", ADD_DOOR)),
    step(("dung_va_kiem_tra", {})),
    step(("render_va_cham", {})),
    step(("hoan_tat", {"tom_tat": "Nhà hai phòng."})),
]
AGENT_RUNNING = [{"so": 1, "loai": "thiet_ke", "trang_thai": "dang_chay"}]


def run(tmp_path, script, scores=(8.0,)):
    s = Session.create(tmp_path / "phien", "Nhà một tầng hai phòng, mái dốc.")
    model = ScriptedModel(list(script), json_replies=[score(x) for x in scores])
    run_agent(s, model, Toolbox(s, model, render=fake_render))
    return Session.open(s.dir)


def titles(steps):
    return [b["tieu_de"] for b in steps]


def test_steps_read_like_plain_language(tmp_path):
    s = run(tmp_path, FIX_ROUND)
    steps = cac_buoc(s.dir, s, [])
    assert titles(steps) == ["Hiểu mô tả", "Phác khối và mặt bằng", "Dựng mô hình 3D và kiểm tra (vòng 1)", "Tự sửa",
                             "Dựng mô hình 3D và kiểm tra (vòng 2)", "Render xem trước và tự chấm", "Hoàn tất"]
    by = {b["tieu_de"]: b for b in steps}
    assert by["Hiểu mô tả"]["chi_tiet"] == "2 yêu cầu rõ ràng, 1 điều phải tự quyết"
    assert by["Phác khối và mặt bằng"]["chi_tiet"] == "Bản v001: 1 tầng, 2 phòng · kiểm nhanh: 1 lỗi"
    assert by["Dựng mô hình 3D và kiểm tra (vòng 1)"]["chi_tiet"] == "1 lỗi"
    assert by["Tự sửa"]["chi_tiet"] == "thêm 1 cửa (D1) → bản v002"
    assert by["Dựng mô hình 3D và kiểm tra (vòng 2)"]["chi_tiet"] == "Không còn lỗi"
    assert by["Render xem trước và tự chấm"]["chi_tiet"] == "Ảnh tự chấm 8/10 (cần 7)"
    assert by["Render xem trước và tự chấm"]["anh"] == f"/api/du-an/{s.dir.name}/file/xem/v002/phoi_canh.png"
    assert by["Hoàn tất"]["chi_tiet"] == "Bản v002 đạt mọi luật"
    assert {b["trang_thai"] for b in steps} == {"xong"}
    assert [b["vong"] for b in steps] == [0, 0, 1, 1, 2, 2, 2]
    assert all(len(b["luc"]) == 8 for b in steps)  # HH:MM:SS


def test_running_step_and_what_comes_next(tmp_path):
    s = run(tmp_path, FIX_ROUND[:3])  # đã sửa xong, model giả hết kịch bản → coi như agent đang nghĩ tiếp
    s.data.pop("ket_thuc", None)
    steps = cac_buoc(s.dir, s, AGENT_RUNNING)
    assert titles(steps)[-5:] == ["Tự sửa", "Agent đang nghĩ bước tiếp theo", "Dựng mô hình 3D và kiểm tra",
                                  "Render xem trước và tự chấm", "Xuất bản vẽ, khối lượng và chi phí"]
    assert [b["trang_thai"] for b in steps[-4:]] == ["chay", "cho", "cho", "cho"]
    assert steps[-1]["chi_tiet"] == "" and "anh" not in steps[-1]

    s.data["dang_goi"] = {"cong_cu": "dung_va_kiem_tra", "tu": 0}
    steps = cac_buoc(s.dir, s, AGENT_RUNNING)
    assert titles(steps)[-4:] == ["Tự sửa", "Đang dựng mô hình 3D và kiểm tra", "Render xem trước và tự chấm",
                                  "Xuất bản vẽ, khối lượng và chi phí"]

    no_render = cac_buoc(s.dir, s, AGENT_RUNNING, render=False)
    assert titles(no_render)[-2:] == ["Đang dựng mô hình 3D và kiểm tra", "Xuất bản vẽ, khối lượng và chi phí"]


def test_fresh_start_forecasts_the_whole_pipeline(tmp_path):
    s = Session.create(tmp_path / "phien", "Nhà một tầng.")
    steps = cac_buoc(s.dir, s, AGENT_RUNNING)
    assert titles(steps) == ["Agent đang nghĩ bước tiếp theo", "Hiểu mô tả", "Phác khối và mặt bằng",
                             "Dựng mô hình 3D và kiểm tra", "Render xem trước và tự chấm",
                             "Xuất bản vẽ, khối lượng và chi phí"]
    waiting = cac_buoc(s.dir, s, [{"so": 1, "loai": "thiet_ke", "trang_thai": "cho"}])
    assert titles(waiting) == ["Đang chờ tới lượt chạy"]


def test_after_render_only_export_is_left(tmp_path):
    s = run(tmp_path, FIX_ROUND[:5])
    s.data.pop("ket_thuc", None)
    assert titles(cac_buoc(s.dir, s, AGENT_RUNNING))[-3:] == [
        "Render xem trước và tự chấm", "Agent đang nghĩ bước tiếp theo", "Xuất bản vẽ, khối lượng và chi phí"]


def test_export_job_shows_as_running_step(tmp_path):
    s = run(tmp_path, FIX_ROUND)
    steps = cac_buoc(s.dir, s, [{"so": 1, "loai": "thiet_ke", "trang_thai": "xong"},
                                {"so": 2, "loai": "xuat", "trang_thai": "dang_chay"}])
    assert steps[-1] == {**steps[-1], "tieu_de": "Đang xuất bản vẽ, khối lượng và chi phí", "trang_thai": "chay"}
    waiting = cac_buoc(s.dir, s, [{"so": 2, "loai": "xuat", "trang_thai": "cho"}])
    assert waiting[-1]["tieu_de"] == "Xuất bản vẽ, khối lượng và chi phí" and waiting[-1]["trang_thai"] == "cho"


def test_issues_show_which_round_fixed_them(tmp_path):
    s = run(tmp_path, FIX_ROUND)
    rounds = van_de(s.dir, s)
    assert [(r["vong"], r["phien_ban"], r["dem"]["loi"]) for r in rounds] == [(1, 1, 1), (2, 2, 0)]
    (f,) = rounds[0]["phat_hien"]
    assert (f["muc"], f["ma"], f["nhom_ten"]) == ("loi", "loi_di", "Công năng")
    assert f["noi_dung"] == "nhà không có cửa đi nào ra ngoài ở tầng 1"
    assert f["da_sua"] == {"vong": 2, "phien_ban": 2}
    assert rounds[1]["phat_hien"] == []


def test_issue_still_open_in_latest_round(tmp_path):
    s = run(tmp_path, FIX_ROUND[:2])
    (r,) = van_de(s.dir, s)
    assert r["phat_hien"][0]["da_sua"] is None


def test_issue_source_clause_is_shown(tmp_path):
    s = run(tmp_path, FIX_ROUND)
    built = s.data["kiem_tra"]["1"]["phat_hien"]  # bộ công cụ lưu đủ nhóm và nguồn điều khoản cho giao diện
    assert built[0]["nhom"] == "cong_nang" and "nguon" in built[0]
    f = van_de(s.dir, s)[0]["phat_hien"][0]
    assert "nguon" in f  # nhãn điều khoản (rỗng nếu luật không gắn điều khoản)


def test_follow_up_starts_a_new_list_with_the_users_message(tmp_path):
    s = run(tmp_path, FIX_ROUND)
    follow_up(s, "Thêm một phòng làm việc.")
    s = Session.open(s.dir)
    rename = {"thao_tac": [{"lam": "sua", "muc": "phong", "id": "P2", "gia_tri": {"ten": "Phòng làm việc"}}]}
    model = ScriptedModel([step(("sua_thiet_ke", rename))])
    run_agent(s, model, Toolbox(s, model, render=None))
    steps = cac_buoc(s.dir, Session.open(s.dir), [])
    assert titles(steps) == ["Bạn nhắn", "Tự sửa"]
    assert steps[0]["chi_tiet"] == "Thêm một phòng làm việc." and steps[0]["vong"] == 0
    assert steps[1]["chi_tiet"] == "sửa 1 phòng (P2) → bản v003"
    assert van_de(s.dir, Session.open(s.dir)) == []  # chưa dựng bản nào trong lượt sửa này


def test_answer_to_ask_back_is_labelled_as_answer(tmp_path):
    conflict = {"mau_thuan": [{"van_de": "Lô quá nhỏ.", "cach_xu_ly": ["Bớt tầng", "Lô lớn hơn"]}]}
    s = run(tmp_path, [step(("ghi_yeu_cau", {"yeu_cau": ["12 tầng"]}), ("hoi_lai", conflict))])
    steps = cac_buoc(s.dir, s, [])
    assert titles(steps) == ["Hiểu mô tả", "Dừng lại hỏi bạn"]
    assert steps[-1]["chi_tiet"] == "1 chỗ mâu thuẫn trong mô tả"
    follow_up(s, "Chọn: Bớt tầng.")
    assert titles(cac_buoc(s.dir, Session.open(s.dir), [])) == ["Bạn trả lời"]


def test_failures_are_marked_and_explained(tmp_path):
    bad = {**HOUSE, "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 12}]}
    s = run(tmp_path, [step(("viet_thiet_ke", {"ban_thiet_ke": bad})), step(("dung_va_kiem_tra", {})),
                       step(("hoan_tat", {"tom_tat": "x"})), step(("khong_co", {}))], scores=())
    steps = cac_buoc(s.dir, s, [])
    assert titles(steps) == ["Bản thiết kế sai khuôn mẫu", "Chưa dựng được mô hình", "Kiểm lại trước khi xong",
                             "Công cụ không có: khong_co"]
    assert {b["trang_thai"] for b in steps} == {"loi"}
    assert steps[0]["chi_tiet"].endswith("chỗ sai, agent viết lại")
    assert steps[2]["chi_tiet"] == "Chưa đạt: chưa có bản thiết kế nào"


def test_clipped_or_broken_log_rows_do_not_break_the_list(tmp_path):
    s = run(tmp_path, FIX_ROUND)
    rows = doc_nhat_ky(s.dir)
    log = s.dir / "nhat-ky.jsonl"
    with log.open("a", encoding="utf-8") as fh:
        fh.write("{không phải json\n")
        fh.write(json.dumps({"thoi_gian": "2026-12-10 10:00:00", "cong_cu": "sua_thiet_ke",
                             "doi_so": '{"thao_tac": [{"lam": …', "ket_qua": '{"ok": true, "phien_ban": 3, …'},
                            ensure_ascii=False) + "\n")
    assert len(doc_nhat_ky(s.dir)) == len(rows) + 1
    last = cac_buoc(s.dir, s, [])[-1]
    assert last["tieu_de"] == "Tự sửa" and last["chi_tiet"] == "" and last["trang_thai"] == "xong"


def test_edit_summary_names_the_rest_instead_of_a_bare_ellipsis():
    ops = [{"lam": "bo", "muc": "khoi", "id": "K1"}, {"lam": "them", "muc": "khoi", "gia_tri": {"id": "K1a"}},
           {"lam": "them", "muc": "khoi", "gia_tri": {"id": "K1b"}}, {"lam": "sua", "muc": "mai", "id": "M1"},
           {"lam": "sua", "muc": "cua", "id": "W1"}, {"lam": "sua", "muc": "phong", "id": "P1"}]
    text = _thao_tac(ops)
    assert text.endswith(" và 2 việc khác") and "…" not in text and text.count(";") == 2


def test_sentences_join_without_double_punctuation():
    assert _noi_cau(["Thêm diềm mái.", " Cửa sổ to hơn. ", "Sơn tường"], 2) == "Thêm diềm mái; Cửa sổ to hơn"
