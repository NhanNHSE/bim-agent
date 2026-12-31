"""Kiểm nhanh khi bản thiết kế còn lỗi dữ liệu: vẫn chạy bộ luật, phần không chạy được phải nói rõ.

Lý do: trước đây còn một lỗi dữ liệu thì bộ luật bị bỏ qua trong im lặng; agent thấy "còn 1 lỗi", sửa xong hiện ra vài
chục lỗi nên viết lại cả bản (ca 03 với Qwen4, 2026-12-17).
"""

from __future__ import annotations

import copy

import pytest
from test_agent_tools import HOUSE

from bim_agent import rules
from bim_agent.agent.session import Session
from bim_agent.agent.tools import Toolbox
from bim_agent.ai import ToolCall
from bim_agent.ai.fake import ScriptedModel
from bim_agent.design.schema import BanThietKe
from bim_agent.rules import base
from bim_agent.web.chuyen_sau import _kiem


def house(**patch) -> dict:
    return {**copy.deepcopy(HOUSE), **patch}


def overlapping_and_unreachable() -> dict:
    """Hai cửa sổ chồng nhau (lỗi dữ liệu) và phòng ngủ mất cửa đi (lỗi luật)."""
    d = house()
    d["cua"] = [c for c in d["cua"] if c["id"] != "D2"]
    d["cua"].append({**next(c for c in d["cua"] if c["id"] == "W1"), "id": "W9"})
    return d


def write(tmp_path, d: dict) -> dict:
    box = Toolbox(Session.create(tmp_path / "p", "x"), ScriptedModel([]), render=None)
    return box.run(ToolCall("viet_thiet_ke", {"ban_thiet_ke": d}, "c")).content


def test_agent_sees_rule_errors_next_to_data_errors(tmp_path):
    r = write(tmp_path, overlapping_and_unreachable())
    codes = [f["ma"] for f in r["phat_hien"]]
    assert codes[0] == "cua_chong_nhau"  # lỗi dữ liệu đứng đầu
    assert "loi_di" in codes
    assert r["luu_y"].startswith("1 lỗi đầu danh sách là lỗi dữ liệu") and "CHƯA kiểm" not in r["luu_y"]


def test_item_with_a_data_error_is_reported_once(tmp_path):
    d = house()
    next(c for c in d["cua"] if c["id"] == "W1")["rong_m"] = 5.0  # rộng hơn cả cạnh phòng
    r = write(tmp_path, d)
    assert [f["ma"] for f in r["phat_hien"] if f["doi_tuong"] == ["W1"]] == ["cua_ra_ngoai_canh"]


def test_clean_design_has_no_note(tmp_path):
    assert "luu_y" not in write(tmp_path, house())


def test_says_so_when_the_model_cannot_be_assembled(tmp_path):
    d = house(phong_cach={"goi": "tan_co_dien", "vat_lieu": {"tuong_ngoai": "vang_khoi"}})
    r = write(tmp_path, d)
    assert any(f["ma"] == "chua_kiem_luat" for f in r["phat_hien"])
    assert "CHƯA kiểm được" in r["luu_y"]


def test_rule_that_breaks_on_bad_data_is_skipped_and_named(monkeypatch):
    def boom(ctx):
        raise KeyError("P9")

    r = base.RULES["loi_di"]
    monkeypatch.setitem(base.RULES, "loi_di", base.Rule(r.ma, r.nhom, r.ten, r.nguon, boom))
    _, found = rules.quick_check(BanThietKe.model_validate(overlapping_and_unreachable()))
    assert found[0].ma == "chua_kiem_luat" and r.ten in found[0].thong_diep
    with pytest.raises(KeyError):  # dữ liệu sạch mà luật hỏng là lỗi của mã, không được nuốt
        rules.quick_check(BanThietKe.model_validate(house()))


def test_expert_mode_uses_the_same_check():
    found, data_err = _kiem(overlapping_and_unreachable())
    assert data_err and {"cua_chong_nhau", "loi_di"} <= {f["ma"] for f in found}
