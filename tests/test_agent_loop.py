"""Vòng lặp tự hoàn thiện và 5 điều kiện dừng (thiết kế 3.4), chạy tiếp sau khi hết lượt hoặc máy tắt.

Model giả theo kịch bản, render giả: không gọi Gemini, không chạy Blender.
"""

from __future__ import annotations

import json

import pytest

from bim_agent.agent.loop import run_agent
from bim_agent.agent.session import Session
from bim_agent.agent.tools import Toolbox
from bim_agent.ai import HetLuot, Message, ToolCall
from bim_agent.ai.fake import ScriptedModel
from tests.test_agent_tools import HOUSE, fake_render, score

NO_DOOR = {**HOUSE, "cua": [c for c in HOUSE["cua"] if c["id"] != "D1"]}  # không có cửa ra ngoài: lỗi lối đi


def step(*calls, text=""):
    return {"text": text, "calls": list(calls)}


def setup(tmp_path, script, scores=(8.0,), render=True):
    s = Session.create(tmp_path / "phien", "Nhà một tầng hai phòng, mái dốc.")
    model = ScriptedModel(script, json_replies=[score(x) for x in scores])
    return s, model, Toolbox(s, model, render=fake_render if render else None)


HAPPY = [
    step(("ghi_yeu_cau", {"yeu_cau": ["2 phòng", "mái dốc"]}), ("viet_thiet_ke", {"ban_thiet_ke": HOUSE})),
    step(("dung_va_kiem_tra", {})),
    step(("render_va_cham", {})),
    step(("hoan_tat", {"tom_tat": "Nhà một tầng hai phòng."})),
]


def test_reaches_pass_and_saves_history(tmp_path):
    s, model, box = setup(tmp_path, list(HAPPY))
    r = run_agent(s, model, box)
    assert (r.ly_do, r.phien_ban, r.vong, r.usage.calls) == ("dat", 1, 1, 5)  # 4 lượt trò chuyện + 1 lượt chấm ảnh
    assert "Đạt" in r.thong_diep and "v001" in r.thong_diep
    first = model.requests[0]
    assert "Nhà một tầng hai phòng" in first["history"][0].text and "hoan_tat" in first["tools"]
    # lịch sử lưu ra đĩa, ảnh chỉ giữ ở lượt mới nhất (đỡ token)
    hist = [Message.from_dict(m) for m in Session.open(s.dir).data["lich_su"]]
    assert [m.role for m in hist] == ["user", "model", "tool", "model", "tool", "model", "tool", "model", "tool"]
    assert sum(len(res.images) for m in hist for res in m.results) == 1


def test_ask_back_stops_without_design(tmp_path):
    conflict = {"mau_thuan": [{"van_de": "Hồ bơi 20 m dài hơn lô đất 5 m", "cach_xu_ly": ["bỏ hồ bơi"]}]}
    s, model, box = setup(tmp_path, [step(("hoi_lai", conflict))])
    r = run_agent(s, model, box)
    assert r.ly_do == "hoi_lai" and r.phien_ban is None and "Hồ bơi 20 m" in r.thong_diep


def test_same_error_three_rounds_is_a_dead_end(tmp_path):
    s, model, box = setup(tmp_path, [step(("viet_thiet_ke", {"ban_thiet_ke": NO_DOOR}))]
                          + [step(("dung_va_kiem_tra", {}))] * 5)
    r = run_agent(s, model, box)
    assert r.ly_do == "be_tac" and r.vong == 3 and "loi_di" in r.thong_diep
    assert len(model.script) == 2  # dừng ngay sau vòng thứ ba, không gọi thêm


def test_round_budget(tmp_path):
    fix = step(("sua_thiet_ke", {"thao_tac": [{"lam": "them", "muc": "cua", "gia_tri": HOUSE["cua"][0]}]}))
    s, model, box = setup(tmp_path, [step(("viet_thiet_ke", {"ban_thiet_ke": NO_DOOR})), step(("dung_va_kiem_tra", {})),
                                     fix, step(("dung_va_kiem_tra", {})), step(("render_va_cham", {}))])
    r = run_agent(s, model, box, max_rounds=2)
    assert r.ly_do == "het_vong" and r.vong == 2 and "2 vòng" in r.thong_diep
    assert len(model.script) == 1


def test_invalid_design_counts_as_a_round(tmp_path):
    bad = {**HOUSE, "tang": [{"id": "T1", "ten": "Tầng 1", "cao_m": 13}]}
    s, model, box = setup(tmp_path, [step(("viet_thiet_ke", {"ban_thiet_ke": bad}))] * 3)
    r = run_agent(s, model, box, max_rounds=2)
    assert r.ly_do == "het_vong" and r.vong == 2 and s.latest is None


def test_turn_budget_protects_quota(tmp_path):
    s, model, box = setup(tmp_path, [step(("xem_thiet_ke", {}))] * 10)
    r = run_agent(s, model, box, max_turns=3)
    assert r.ly_do == "het_vong" and r.usage.calls == 3 and "lượt" in r.thong_diep


def test_text_only_replies_are_nudged_then_stopped(tmp_path):
    s, model, box = setup(tmp_path, [step(text="Tôi sẽ thiết kế nhà...")] + list(HAPPY))
    r = run_agent(s, model, box)
    assert r.ly_do == "dat"
    nudge = model.requests[1]["history"][-1]
    assert nudge.role == "user" and "công cụ" in nudge.text

    s, model, box = setup(tmp_path, [step(text="...")] * 5)
    r = run_agent(s, model, box)
    assert r.ly_do == "be_tac" and r.usage.calls == 3


def test_quota_out_then_resume_without_repeating_work(tmp_path):
    def out_of_quota(history):
        raise HetLuot("hết lượt")

    s, model, box = setup(tmp_path, HAPPY[:2] + [out_of_quota])
    r = run_agent(s, model, box)
    assert r.ly_do == "het_luot" and "ket_thuc" not in s.data and s.latest == 1
    # ngày hôm sau: mở lại phiên, model mới (lượt mới), làm tiếp từ chỗ dừng
    again = Session.open(s.dir)
    model2 = ScriptedModel(HAPPY[2:], json_replies=[score(8.0)])
    r2 = run_agent(again, model2, Toolbox(again, model2, render=fake_render))
    assert r2.ly_do == "dat" and again.latest == 1 and r2.vong == 1
    assert model2.requests[0]["history"][-1].role == "tool"  # gửi lại đúng kết quả công cụ cuối


def test_usage_and_time_add_up_across_resumes(tmp_path):
    def out_of_quota(history):
        raise HetLuot("hết lượt")

    s, model, box = setup(tmp_path, HAPPY[:3] + [out_of_quota])
    run_agent(s, model, box)
    first = dict(s.data["usage"])
    assert first["luot_goi"] == 4 and first["model"] == "gia"  # 3 lượt trò chuyện + 1 lượt chấm ảnh
    again = Session.open(s.dir)
    model2 = ScriptedModel(HAPPY[3:])
    run_agent(again, model2, Toolbox(again, model2, render=fake_render))
    total = again.data["usage"]
    assert total["luot_goi"] == 5 and total["thoi_gian_s"] >= first["thoi_gian_s"] >= 0


def edit(title):
    return ("sua_thiet_ke", {"thao_tac": [{"lam": "thay", "muc": "tieu_de", "gia_tri": title}]})


def rounds(n):
    """n vòng sửa → dựng → render (vòng đầu viết cả bản)."""
    out = []
    for k in range(n):
        out += [step(edit(f"Nhà thử {k}") if k else ("viet_thiet_ke", {"ban_thiet_ke": HOUSE})),
                step(("dung_va_kiem_tra", {})), step(("render_va_cham", {}))]
    return out


def test_image_score_stuck_three_times_stops_with_best_version(tmp_path):
    # quyết định 25: chấm 3 lần liền mà không vượt điểm mốc ít nhất 0,3 thì dừng, đưa bản tốt nhất (đạt luật)
    s, model, box = setup(tmp_path, rounds(3) + [step(("xem_thiet_ke", {}))], scores=(5.0, 5.2, 5.1))
    r = run_agent(s, model, box)
    assert (r.ly_do, r.phien_ban, r.xong) == ("anh_chua_dat", 2, True)
    assert "v002" in r.thong_diep and "5,2" in r.thong_diep
    assert len(model.script) == 1  # dừng ngay sau lần chấm thứ ba
    assert s.data["ket_thuc"]["phien_ban"] == 2


def test_rising_image_score_keeps_going(tmp_path):
    s, model, box = setup(tmp_path, rounds(4) + [step(("hoan_tat", {"tom_tat": "xong"}))],
                          scores=(5.0, 5.4, 5.8, 7.5))
    r = run_agent(s, model, box)
    assert r.ly_do == "dat" and r.phien_ban == 4


def test_long_history_is_packed_into_one_summary_after_each_round(tmp_path):
    # chạy thật ca 02: lịch sử (nhất là chữ ký suy nghĩ của Gemini 3) phình tới ~60 nghìn token mỗi lượt gọi
    s, model, box = setup(tmp_path, list(HAPPY))
    r = run_agent(s, model, box, compact_chars=1)  # ngưỡng 1 ký tự: gói lại sau mỗi vòng
    assert r.ly_do == "dat"
    chats = [q for q in model.requests if q["kind"] == "chat"]
    first = chats[1]["history"]  # chưa dựng: chưa hết vòng nào, chưa gói
    assert len(first) == 3
    after_build = chats[2]["history"]
    assert len(after_build) == 1 and after_build[0].role == "user"
    text = after_build[0].text
    assert "Nhà một tầng hai phòng" in text and "2 phòng" in text  # lời mô tả, yêu cầu đã ghi
    assert "v001" in text and '"P1"' in text and "1/8 vòng" in text  # bản mới nhất đầy đủ, số vòng
    assert "dung_va_kiem_tra" in text  # kết quả công cụ vừa chạy
    after_render = chats[3]["history"]
    assert len(after_render) == 1 and after_render[0].images  # giữ ảnh mới nhất
    assert "v001: 8" in after_render[0].text  # điểm ảnh các bản đã chấm


def test_short_history_is_not_packed(tmp_path):
    s, model, box = setup(tmp_path, list(HAPPY))
    run_agent(s, model, box)
    chats = [q for q in model.requests if q["kind"] == "chat"]
    assert len(chats[3]["history"]) == 7


def test_resume_runs_tool_calls_left_unanswered(tmp_path):
    s, model, box = setup(tmp_path, HAPPY[1:])
    pending = Message("model", calls=[ToolCall("viet_thiet_ke", {"ban_thiet_ke": HOUSE}, "c0")])
    s.data["lich_su"] = [Message("user", text="mô tả").to_dict(), pending.to_dict()]  # máy tắt ngay sau khi AI trả lời
    s.save()
    r = run_agent(s, model, box)
    assert r.ly_do == "dat" and s.latest == 1
    assert model.requests[0]["history"][-1].results[0].name == "viet_thiet_ke"


def test_user_stop_file(tmp_path):
    s, model, box = setup(tmp_path, list(HAPPY))
    (s.dir / "dung").write_text("", encoding="utf-8")
    r = run_agent(s, model, box)
    assert r.ly_do == "dung" and model.requests == []


def test_finished_session_does_not_run_again(tmp_path):
    s, model, box = setup(tmp_path, list(HAPPY))
    run_agent(s, model, box)
    model2 = ScriptedModel([])
    again = Session.open(s.dir)
    r = run_agent(again, model2, Toolbox(again, model2, render=fake_render))
    assert r.ly_do == "dat" and model2.requests == []


@pytest.mark.parametrize("reason, script, kwargs", [
    ("het_vong", [step(("xem_thiet_ke", {}))] * 4, {"max_turns": 2}),
    ("be_tac", [step(text="x")] * 4, {}),
    ("dung", [step(("xem_thiet_ke", {}))] * 4, {}),
])
def test_terminal_reasons_are_saved(tmp_path, reason, script, kwargs):
    s, model, box = setup(tmp_path, script)
    if reason == "dung":
        (s.dir / "dung").write_text("", encoding="utf-8")
    run_agent(s, model, box, **kwargs)
    saved = json.loads((s.dir / "state.json").read_text(encoding="utf-8"))
    assert saved["ket_thuc"]["ly_do"] == reason


# ── người dùng nhắn thêm sau khi agent đã xong (đợt 4: sửa bằng lời, trả lời câu hỏi lại) ──


def test_follow_up_message_reopens_finished_session_with_fresh_budget(tmp_path):
    from bim_agent.agent.loop import follow_up

    s, model, box = setup(tmp_path, list(HAPPY))
    assert run_agent(s, model, box).ly_do == "dat"
    (s.dir / "dung").write_text("", encoding="utf-8")  # cờ dừng cũ không được chặn lượt sửa mới
    follow_up(s, "Cửa sổ to hơn chút.")
    assert "ket_thuc" not in s.data and s.data["vong_lap"]["vong"] == 0 and not (s.dir / "dung").exists()
    assert s.data["lan_sua"][0]["noi_dung"] == "Cửa sổ to hơn chút." and s.data["lan_sua"][0]["truoc"]["ly_do"] == "dat"
    model2 = ScriptedModel([step(edit("Nhà thử sửa")), step(("dung_va_kiem_tra", {})), step(("render_va_cham", {})),
                            step(("hoan_tat", {"tom_tat": "Đã nới cửa sổ."}))], json_replies=[score(8.0)])
    r = run_agent(s, model2, Toolbox(s, model2, render=fake_render))
    assert (r.ly_do, r.phien_ban) == ("dat", 2)
    first = model2.requests[0]["history"]
    assert len(first) == 1 and first[0].role == "user"  # cuộc trò chuyện cũ gói thành một tin, đỡ token
    assert "Cửa sổ to hơn chút." in first[0].text and "v001" in first[0].text and "Nhà một tầng" in first[0].text


def test_answer_to_ask_back_continues_from_description(tmp_path):
    from bim_agent.agent.loop import follow_up

    conflict = {"mau_thuan": [{"van_de": "Hồ bơi 20 m dài hơn lô đất 5 m", "cach_xu_ly": ["bỏ hồ bơi"]}]}
    s, model, box = setup(tmp_path, [step(("hoi_lai", conflict))])
    assert run_agent(s, model, box).ly_do == "hoi_lai"
    follow_up(s, "Bỏ hồ bơi.")
    model2 = ScriptedModel(list(HAPPY), json_replies=[score(8.0)])
    r = run_agent(s, model2, Toolbox(s, model2, render=fake_render))
    assert r.ly_do == "dat"
    text = model2.requests[0]["history"][0].text
    assert "Bỏ hồ bơi." in text and "Hồ bơi 20 m" in text  # agent biết đã hỏi gì và người dùng chọn gì


def test_session_read_waits_while_windows_replaces_the_state_file(tmp_path, monkeypatch):
    """Giao diện web đọc state.json đúng lúc agent thay file: Windows tạm báo PermissionError, phải đợi rồi đọc lại."""
    from pathlib import Path

    from bim_agent.agent.session import Session

    s = Session.create(tmp_path, "Nhà thử.")
    s.data["x"] = 1
    s.save()
    real = Path.read_text
    fails = {"n": 2}

    def flaky(self, *a, **k):
        if self.name == "state.json" and fails["n"] > 0:
            fails["n"] -= 1
            raise PermissionError(13, "file đang được thay")
        return real(self, *a, **k)

    monkeypatch.setattr(Path, "read_text", flaky)
    assert Session(s.dir).data["x"] == 1 and fails["n"] == 0
