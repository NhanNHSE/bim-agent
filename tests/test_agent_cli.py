"""Lệnh `thiet-ke`: chạy agent từ lời mô tả, in tiến trình bằng lời thường, mã thoát theo kết quả, chạy tiếp được."""

from __future__ import annotations

import pytest

from bim_agent.__main__ import main
from bim_agent.ai import HetLuot
from bim_agent.ai.fake import ScriptedModel
from tests.test_agent_tools import HOUSE

DONE = [
    {"calls": [("ghi_yeu_cau", {"yeu_cau": ["2 phòng"]}), ("viet_thiet_ke", {"ban_thiet_ke": HOUSE})]},
    {"calls": [("dung_va_kiem_tra", {})]},
    {"text": "Đã xong.", "calls": [("hoan_tat", {"tom_tat": "Nhà hai phòng."})]},
]


@pytest.fixture
def fake_ai(monkeypatch):
    models: list[ScriptedModel] = []

    def use(script):
        m = ScriptedModel(script)
        models.append(m)
        monkeypatch.setattr("bim_agent.ai.make_model", lambda settings=None: m)
        return m

    return use


def test_design_command_reaches_pass_and_exports(fake_ai, tmp_path, capsys):
    fake_ai(list(DONE))
    code = main(["thiet-ke", "Nhà một tầng hai phòng.", "--out", str(tmp_path), "--khong-render"])
    out = capsys.readouterr().out
    assert code == 0, out
    assert "viet_thiet_ke" in out and "Đạt" in out
    phien = next((tmp_path).iterdir())
    assert (phien / "v001.json").exists()
    assert (phien / "xuat" / "bao-cao.md").exists() and (phien / "xuat" / "ban-ve.pdf").exists()


def test_design_command_pauses_on_quota_and_resumes(fake_ai, tmp_path, capsys):
    def quota(history):
        raise HetLuot("Hết lượt gọi Gemini trong ngày.")

    fake_ai(DONE[:1] + [quota])
    code = main(["thiet-ke", "Nhà một tầng hai phòng.", "--out", str(tmp_path), "--khong-render", "--khong-xuat"])
    out = capsys.readouterr().out
    assert code == 3 and "Hết lượt" in out and "--tiep" in out
    phien = next((tmp_path).iterdir())
    fake_ai(DONE[1:])
    code = main(["thiet-ke", "--tiep", str(phien), "--khong-render", "--khong-xuat"])
    assert code == 0 and "Đạt" in capsys.readouterr().out


def test_design_command_ask_back_exit_code(fake_ai, tmp_path, capsys):
    fake_ai([{"calls": [("hoi_lai", {"mau_thuan": [{"van_de": "Lô 15 m² quá nhỏ.", "cach_xu_ly": ["bớt phòng"]}]})]}])
    code = main(["thiet-ke", "Nhà 12 tầng trên lô 3 x 5 m.", "--out", str(tmp_path), "--khong-render"])
    out = capsys.readouterr().out
    assert code == 2 and "Lô 15 m² quá nhỏ" in out


def test_design_command_needs_description(capsys):
    assert main(["thiet-ke"]) == 1
    assert "mô tả" in capsys.readouterr().out
