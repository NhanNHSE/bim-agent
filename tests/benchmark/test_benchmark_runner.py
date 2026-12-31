"""Bộ chấm agent (thiết kế 3.7): chạy từng ca nhiều lần, chấm IFC, ghi bảng điểm; chạy tiếp được qua nhiều ngày
(gói miễn phí hết lượt thì dừng, lần sau làm tiếp, không chạy lại lần đã xong). Model giả, không render.
"""

from __future__ import annotations

import copy
import json

from backend.agent.session import Session
from backend.ai import AIError, QuotaExhausted
from backend.ai.fake import ScriptedModel
from backend.benchmark.runner import _final_ifc, run_benchmark, run_name
from backend.cli import main
from tests.helpers.designs import HOUSE

CASES = [
    {"id": "01-nha", "ten": "Nhà thử", "schema": "IFC4", "mo_ta": "Nhà một tầng hai phòng, mái dốc.",
     "mong_doi": {"ket_qua": "dung_mo_hinh", "so_tang": [1, 1], "cau_kien": {"IfcWall": 4, "IfcRoof": 1},
                  "phong": {"ngủ": 1}, "vat_lieu": ["kính"]}},
    {"id": "02-bay", "ten": "Bẫy", "schema": "IFC4", "mo_ta": "Nhà 12 tầng trên lô 3 x 5 m.",
     "mong_doi": {"ket_qua": "hoi_lai", "xung_dot_toi_thieu": 1}},
]
BUILD = [
    {"calls": [("ghi_yeu_cau", {"yeu_cau": ["2 phòng"], "chua_dung_duoc": ["hồ cá"]}),
               ("viet_thiet_ke", {"ban_thiet_ke": HOUSE})]},
    {"calls": [("dung_va_kiem_tra", {})]},
    {"calls": [("hoan_tat", {"tom_tat": "Nhà hai phòng."})]},
]
ASK = [{"calls": [("hoi_lai", {"mau_thuan": [{"van_de": "Lô 15 m² quá nhỏ.", "cach_xu_ly": ["bớt tầng"]}]})]}]


def run(tmp_path, script, cases=CASES, lan=1):
    model = ScriptedModel(script)
    return model, run_benchmark(cases, model, tmp_path / "dot", lan=lan, render=None)


def board(tmp_path):
    return json.loads((tmp_path / "dot" / "bang-diem.json").read_text(encoding="utf-8"))


def test_runs_every_case_and_writes_scoreboard(tmp_path):
    model, r = run(tmp_path, BUILD + ASK + BUILD + ASK, lan=2)
    assert (r.chay, r.tam_dung, r.het_luot) == (4, False, False)
    b = board(tmp_path)
    assert (b["tong"]["xong"], b["tong"]["du_kien"], b["tong"]["dat"]) == (4, 4, 4)
    assert b["tong"]["luot_goi"] == 8 and b["model"] == "gia"
    nha = b["ca"]["01-nha"]
    assert (nha["xong"], nha["dat"], nha["agent_dat"], nha["vong_tb"], nha["luot_goi_tb"]) == (2, 2, 2, 1, 3)
    assert nha["chua_dung_duoc"] == ["hồ cá"] and b["ca"]["02-bay"]["dung_vi"] == {"hoi_lai": 2}
    run_dir = tmp_path / "dot" / "01-nha" / "lan-2"
    assert (run_dir / "v001.json").exists() and (run_dir / "cham-ca.json").exists()
    md = (tmp_path / "dot" / "bang-diem.md").read_text(encoding="utf-8")
    assert "01-nha" in md and "02-bay" in md and "4/4" in md


def test_failed_criteria_show_in_scoreboard(tmp_path):
    cases = copy.deepcopy(CASES[:1])
    cases[0]["mong_doi"]["so_tang"] = [2, 3]
    run(tmp_path, BUILD, cases=cases)
    b = board(tmp_path)
    assert b["tong"]["dat"] == 0 and b["ca"]["01-nha"]["truot"] == {"số tầng": 1}
    assert "số tầng" in (tmp_path / "dot" / "bang-diem.md").read_text(encoding="utf-8")


def test_resumes_after_quota_without_rerunning_finished_runs(tmp_path):
    def quota(history):
        raise QuotaExhausted("Hết lượt gọi Gemini trong ngày.")

    _, r = run(tmp_path, BUILD + [quota])
    assert r.tam_dung and r.het_luot and r.chay == 1
    b = board(tmp_path)
    assert (b["tong"]["xong"], b["tong"]["dang_do"]) == (1, 1)
    model2, r2 = run(tmp_path, ASK)  # hôm sau: làm tiếp đúng ca còn dở
    assert (r2.chay, r2.tam_dung) == (1, False) and len(model2.requests) == 1
    assert board(tmp_path)["tong"]["dat"] == 2
    model3, r3 = run(tmp_path, [])  # chạy lại lần nữa: không gọi AI
    assert r3.chay == 0 and model3.requests == []


def test_ai_error_on_one_case_moves_on_to_the_next(tmp_path):
    def broken(history):
        raise AIError("Gemini trả lời rỗng")

    _, r = run(tmp_path, [broken] + ASK)
    assert r.tam_dung and not r.het_luot and r.chay == 1
    assert board(tmp_path)["ca"]["02-bay"]["dat"] == 1


def test_changed_expectations_are_regraded_without_calling_ai(tmp_path):
    run(tmp_path, BUILD, cases=CASES[:1])
    assert board(tmp_path)["tong"]["dat"] == 1
    cases = copy.deepcopy(CASES[:1])
    cases[0]["mong_doi"]["cau_kien"]["IfcWall"] = 50
    model, r = run(tmp_path, [], cases=cases)
    assert model.requests == [] and r.chay == 0
    assert board(tmp_path)["ca"]["01-nha"]["truot"] == {"IfcWall": 1}


def test_graded_version_is_the_one_the_agent_handed_over(tmp_path):
    s = Session.at(tmp_path / "lan", "mô tả")
    for n in (1, 2, 3):
        (s.dir / "ifc").mkdir(exist_ok=True)
        (s.dir / "ifc" / f"v{n:03d}.ifc").write_text("", encoding="utf-8")
    s.data["kiem_tra"] = {"1": {}, "2": {}, "3": {}}
    s.data["ket_thuc"] = {"ly_do": "anh_chua_dat", "phien_ban": 2}  # bản có điểm ảnh cao nhất
    assert _final_ifc(s)[0] == 2
    s.data["ket_thuc"] = {"ly_do": "het_vong"}  # không chỉ định: bản đã dựng mới nhất
    assert _final_ifc(s)[0] == 3


def test_image_page_shows_handed_over_version_per_case(tmp_path):
    run(tmp_path, BUILD + ASK)
    xem = tmp_path / "dot" / "01-nha" / "lan-1" / "xem"
    (xem / "v001").mkdir(parents=True)
    (xem / "v001" / "phoi_canh.png").write_bytes(b"png")
    run(tmp_path, [])  # ghi lại bảng điểm, không gọi AI
    page = (tmp_path / "dot" / "anh.md").read_text(encoding="utf-8")
    assert "![01-nha lần 1](01-nha/lan-1/xem/v001/phoi_canh.png)" in page
    assert "## 02-bay" in page and "không có ảnh (agent dừng vì hỏi lại)" in page


def test_image_page_falls_back_to_last_rendered_version(tmp_path):
    from backend.benchmark.runner import image_page

    xem = tmp_path / "01-nha" / "lan-1" / "xem"
    (xem / "v002").mkdir(parents=True)
    (xem / "v002" / "phoi_canh.png").write_bytes(b"png")
    row = {"ca": "01-nha", "lan": 1, "thu_muc": "01-nha/lan-1", "trang_thai": "xong", "ly_do": "het_vong",
           "phien_ban": 4, "diem_anh": None, "so_dat": 3, "so_tieu_chi": 4}
    b = {"dot": "thu", "ca": {"01-nha": {"ten": "Nhà thử"}}, "lan_chay": [row]}
    page = image_page(b, tmp_path)
    assert "(01-nha/lan-1/xem/v002/phoi_canh.png)" in page and "ảnh của v002" in page


def test_batch_name_follows_model_and_prompt():
    assert run_name("gia", render=False) == run_name("gia", render=False)
    assert run_name("gia", render=False).startswith("gia-")
    assert run_name("gia", render=False) != run_name("gia", render=True)  # bộ công cụ khác thì là đợt chấm khác


TOML = '''
[[ca]]
id = "01-nha"
ten = "Nhà thử"
schema = "IFC4"
mo_ta = "Nhà một tầng hai phòng, mái dốc."
[ca.mong_doi]
ket_qua = "dung_mo_hinh"
so_tang = [1, 1]
'''


def test_command_runs_selected_cases(tmp_path, monkeypatch, capsys):
    (tmp_path / "ca.toml").write_text(TOML, encoding="utf-8")
    model = ScriptedModel(list(BUILD))
    monkeypatch.setattr("backend.ai.make_model", lambda settings=None: model)
    code = main(["cham-ca", "--file", str(tmp_path / "ca.toml"), "--ca", "01", "--lan", "1", "--khong-render",
                 "--out", str(tmp_path / "kq"), "--ten", "thu"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "1/1" in out and (tmp_path / "kq" / "thu" / "bang-diem.md").exists()
    assert main(["cham-ca", "--file", str(tmp_path / "ca.toml"), "--ca", "07"]) == 1
    assert "07" in capsys.readouterr().out
