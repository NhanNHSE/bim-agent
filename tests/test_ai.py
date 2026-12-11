"""Lớp giao tiếp AI: đọc key, giãn nhịp, thử lại, hết lượt, chuyển tin nhắn sang Gemini và ngược lại.

Không gọi mạng: Gemini được thay bằng một client giả trả lời có sẵn.
Test gọi Gemini thật đánh dấu `gemini`, mặc định bỏ qua (bật bằng BIM_GOI_GEMINI=1).
"""

from __future__ import annotations

import json

import pytest
from google.genai import errors, types

from bim_agent.ai import (
    HetLuot,
    LoiAI,
    Message,
    Settings,
    ToolCall,
    ToolResult,
    ToolSpec,
    load_settings,
)
from bim_agent.ai.base import Failure, Pacer, call_with_retry
from bim_agent.ai.fake import ScriptedModel
from bim_agent.ai.gemini import GeminiModel, classify

# ───────────────────────── cấu hình, key ─────────────────────────


def test_settings_read_dotenv_and_env_wins(tmp_path):
    (tmp_path / ".env").write_text(
        "# key lấy ở AI Studio\nexport GEMINI_API_KEY = \"abc123\"\nBIM_MODEL=gemini-x\nGEMINI_RPM='10'\n\n",
        encoding="utf-8",
    )
    s = load_settings(tmp_path, env={})
    assert (s.api_key, s.model, s.rpm) == ("abc123", "gemini-x", 10.0)
    s = load_settings(tmp_path, env={"GEMINI_API_KEY": "from-env", "GEMINI_RPM": "2"})
    assert (s.api_key, s.rpm) == ("from-env", 2.0)


def test_missing_key_explains_without_leaking(tmp_path):
    s = load_settings(tmp_path, env={})
    assert s.api_key is None and s.model == "gemini-3.8-flash" and s.rpm == 5.0
    with pytest.raises(LoiAI, match=r"\.env"):
        s.require_key()
    assert "abc" not in repr(Settings(api_key="abc"))  # key không lọt ra log qua repr


# ───────────────────────── giãn nhịp, thử lại ─────────────────────────


class Clock:
    def __init__(self):
        self.t = 0.0
        self.slept: list[float] = []

    def now(self) -> float:
        return self.t

    def sleep(self, d: float) -> None:
        self.slept.append(round(d, 3))
        self.t += d


def test_pacer_spaces_calls_by_rpm():
    c = Clock()
    p = Pacer(6, c.now, c.sleep)  # 6 lượt/phút → cách nhau 10 s
    p.wait()
    c.t += 3.0  # lượt trước mất 3 s
    p.wait()
    p.wait()
    assert c.slept == [7.0, 10.0]


def _failing(results: list):
    calls = {"n": 0}

    def fn():
        r = results[calls["n"]]
        calls["n"] += 1
        if isinstance(r, Exception):
            raise r
        return r

    return fn, calls


def _api_error(code: int, details: dict | None = None, message: str = "m") -> errors.APIError:
    body = {"error": {"code": code, "message": message, "status": "S", **({"details": [details]} if details else {})}}
    return (errors.ClientError if code < 500 else errors.ServerError)(code, body)


def test_retry_transient_then_success_with_backoff():
    c = Clock()
    fn, calls = _failing([_api_error(503), _api_error(500), "ok"])
    assert call_with_retry(fn, classify, c.sleep) == "ok"
    assert calls["n"] == 3 and c.slept == [2.0, 4.0]


def test_retry_honours_server_retry_delay():
    c = Clock()
    retry = {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": "37s"}
    fn, _ = _failing([_api_error(429, retry), "ok"])
    assert call_with_retry(fn, classify, c.sleep) == "ok"
    assert c.slept == [37.0]


def test_daily_quota_stops_at_once():
    c = Clock()
    quota = {"@type": "type.googleapis.com/google.rpc.QuotaFailure",
             "violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}
    fn, calls = _failing([_api_error(429, quota), "ok"])
    with pytest.raises(HetLuot, match="chạy tiếp"):
        call_with_retry(fn, classify, c.sleep)
    assert calls["n"] == 1 and c.slept == []


def test_bad_request_and_bad_key_are_not_retried():
    c = Clock()
    fn, calls = _failing([_api_error(400), "ok"])
    with pytest.raises(LoiAI):
        call_with_retry(fn, classify, c.sleep)
    fn, calls2 = _failing([_api_error(403), "ok"])
    with pytest.raises(LoiAI, match="GEMINI_API_KEY"):
        call_with_retry(fn, classify, c.sleep)
    assert calls["n"] == calls2["n"] == 1 and c.slept == []
    # key sai: Google trả 400 kèm lý do API_KEY_INVALID, phải báo rõ là key
    bad_key = {"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "API_KEY_INVALID"}
    fn, _ = _failing([_api_error(400, bad_key)])
    with pytest.raises(LoiAI, match="GEMINI_API_KEY"):
        call_with_retry(fn, classify, c.sleep)


def test_depleted_credits_say_so_plainly_and_are_not_retried():
    c = Clock()
    fn, calls = _failing([_api_error(402, message="Your prepayment credits are depleted."), "ok"])
    with pytest.raises(LoiAI, match="hết tiền trả trước.*chạy lại"):
        call_with_retry(fn, classify, c.sleep)
    assert calls["n"] == 1 and c.slept == []


def test_transient_errors_give_up_after_attempts():
    c = Clock()
    fn, calls = _failing([_api_error(503)] * 10)
    with pytest.raises(LoiAI, match="5 lần"):
        call_with_retry(fn, classify, c.sleep, attempts=5)
    assert calls["n"] == 5 and c.slept == [2.0, 4.0, 8.0, 16.0]


DEADLINE = "Deadline expired before operation could complete."


def test_deadline_is_retried_only_once():
    """Quá giờ (bản thiết kế lớn viết lâu): gửi lại y nguyên 5 lần chỉ phí 50 phút; thử lại đúng một lần rồi báo rõ."""
    c = Clock()
    fn, calls = _failing([_api_error(504, message=DEADLINE), "ok"])
    assert call_with_retry(fn, classify, c.sleep) == "ok"
    assert calls["n"] == 2
    fn, calls = _failing([_api_error(504, message=DEADLINE)] * 5)
    with pytest.raises(LoiAI, match="quá .* phút") as e:
        call_with_retry(fn, classify, c.sleep)
    assert calls["n"] == 2 and "Chạy tiếp" in str(e.value)
    # hết giờ chờ phía mình (httpx) cũng là quá giờ
    assert classify(TimeoutError("read timeout")).kind == "qua_gio"
    assert classify(_api_error(504, message=DEADLINE)).kind == "qua_gio"


def test_request_deadline_is_long_enough_for_large_designs():
    """Gemini viết bản thiết kế 2 tầng ~20 phòng mất hơn 3 phút (2026-12-10); thời hạn mỗi lượt gọi phải đủ dài."""
    from bim_agent.ai import gemini
    assert gemini.TIMEOUT_MS >= 600_000


def test_network_error_is_transient():
    assert classify(ConnectionResetError("reset")) == Failure("tam_thoi", None, "reset")
    assert classify(ValueError("x")) is None  # lỗi lập trình: không nuốt


# ───────────────────────── Gemini (client giả) ─────────────────────────


class FakeModels:
    def __init__(self, responses: list):
        self.responses = responses
        self.requests: list[dict] = []

    def generate_content(self, *, model, contents, config):
        self.requests.append({"model": model, "contents": contents, "config": config})
        r = self.responses.pop(0)
        if isinstance(r, Exception):
            raise r
        return r


class FakeClient:
    def __init__(self, responses: list):
        self.models = FakeModels(responses)


def _response(parts: list[types.Part], tokens=(120, 30)) -> types.GenerateContentResponse:
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=parts), finish_reason="STOP")],
        usage_metadata=types.GenerateContentResponseUsageMetadata(
            prompt_token_count=tokens[0], candidates_token_count=tokens[1]),
    )


def _model(responses: list, rpm: float = 0) -> tuple[GeminiModel, FakeClient, Clock]:
    c = Clock()
    client = FakeClient(responses)
    m = GeminiModel(Settings(api_key="k", model="gemini-test", rpm=rpm), client=client, sleep=c.sleep, clock=c.now)
    return m, client, c


TOOLS = [ToolSpec("kiem_tra", "Kiểm tra bản thiết kế",
                  {"type": "object", "properties": {"phien_ban": {"type": "integer"}}})]


def test_chat_sends_tools_and_parses_calls_keeping_signature():
    sig = b"\x01\x02chu-ky"
    call = types.Part(function_call=types.FunctionCall(name="kiem_tra", args={"phien_ban": 2}, id="c1"),
                      thought_signature=sig)
    m, client, _ = _model([_response([types.Part(text="Tôi kiểm tra bản 2."), call])])
    r = m.chat("hệ thống", [Message("user", text="Nhà cấp 4")], TOOLS)
    assert r.text == "Tôi kiểm tra bản 2."
    assert r.calls == [ToolCall("kiem_tra", {"phien_ban": 2}, "c1")]
    assert (m.usage.calls, m.usage.tokens_in, m.usage.tokens_out) == (1, 120, 30)
    req = client.models.requests[0]
    assert req["model"] == "gemini-test"
    cfg = req["config"]
    assert cfg.system_instruction == "hệ thống"
    assert cfg.automatic_function_calling.disable is True
    decl = cfg.tools[0].function_declarations[0]
    assert decl.name == "kiem_tra" and decl.parameters_json_schema == TOOLS[0].parameters
    # tin nhắn của model lưu được ra JSON (để chạy tiếp) mà vẫn giữ chữ ký suy nghĩ khi gửi lại
    saved = Message.from_dict(json.loads(json.dumps(r.message.to_dict())))
    assert saved == r.message
    content = m.to_content(saved)
    assert content.parts[1].thought_signature == sig


def test_history_with_tool_results_and_images(tmp_path):
    img = tmp_path / "xem.png"
    img.write_bytes(b"\x89PNG fake")
    m, client, _ = _model([_response([types.Part(text="xong")])])
    history = [
        Message("user", text="mô tả", images=[str(img)]),
        Message("model", calls=[ToolCall("kiem_tra", {"phien_ban": 1}, "c1")]),
        Message("tool", results=[ToolResult("kiem_tra", {"loi": 2}, "c1")]),
    ]
    m.chat("s", history, TOOLS)
    contents = client.models.requests[0]["contents"]
    assert [c.role for c in contents] == ["user", "model", "user"]
    assert contents[0].parts[1].inline_data.data == b"\x89PNG fake"
    assert contents[0].parts[1].inline_data.mime_type == "image/png"
    assert contents[1].parts[0].function_call.name == "kiem_tra"
    fr = contents[2].parts[0].function_response
    assert (fr.name, fr.response, fr.id) == ("kiem_tra", {"loi": 2}, "c1")


def test_ask_json_uses_schema_and_rejects_bad_json(tmp_path):
    schema = {"type": "object", "properties": {"diem": {"type": "integer"}}, "required": ["diem"]}
    m, client, _ = _model([_response([types.Part(text='{"diem": 7}')]),
                           _response([types.Part(text="không phải JSON")])])
    assert m.ask_json("chấm ảnh", "Chấm", schema) == {"diem": 7}
    cfg = client.models.requests[0]["config"]
    assert cfg.response_mime_type == "application/json" and cfg.response_json_schema == schema
    with pytest.raises(LoiAI, match="JSON"):
        m.ask_json("chấm ảnh", "Chấm", schema)


def test_empty_candidate_is_reported():
    blocked = types.GenerateContentResponse(candidates=[types.Candidate(finish_reason="SAFETY")])
    m, _, _ = _model([blocked])
    with pytest.raises(LoiAI, match="SAFETY"):
        m.chat("s", [Message("user", text="x")], [])


def _cut_off(tokens: int = 65_536) -> types.GenerateContentResponse:
    """Gemini thỉnh thoảng nghĩ/viết lặp tới hết giới hạn token ra và trả về câu trả lời rỗng (2026-12-11)."""
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[]), finish_reason="MAX_TOKENS")],
        usage_metadata=types.GenerateContentResponseUsageMetadata(prompt_token_count=500,
                                                                  thoughts_token_count=tokens))


def test_cut_off_reply_is_asked_again_once():
    m, client, _ = _model([_cut_off(), _response([types.Part(text="xong")])])
    r = m.chat("s", [Message("user", text="x")], [])
    assert r.text == "xong" and len(client.models.requests) == 2
    assert m.usage.tokens_out == 65_536 + 30  # lần bị cắt vẫn tính vào hạn mức


def test_cut_off_twice_stops_with_a_plain_message():
    m, client, _ = _model([_cut_off(), _cut_off()])
    with pytest.raises(LoiAI, match="quá dài.*MAX_TOKENS"):
        m.chat("s", [Message("user", text="x")], [])
    assert len(client.models.requests) == 2


def test_gemini_paces_and_counts_only_successful_calls():
    m, client, c = _model([_api_error(503), _response([types.Part(text="a")]), _response([types.Part(text="b")])],
                          rpm=6)
    m.chat("s", [Message("user", text="x")], [])
    m.chat("s", [Message("user", text="y")], [])
    assert m.usage.calls == 2 and len(client.models.requests) == 3
    assert c.slept == [2.0, 8.0, 10.0]  # chờ thử lại 2 s, rồi giãn nhịp tới đủ 10 s giữa hai lượt gửi


# ───────────────────────── model giả theo kịch bản ─────────────────────────


def test_scripted_model_replays_and_records():
    m = ScriptedModel([
        {"text": "bắt đầu", "calls": [("kiem_tra", {"phien_ban": 1})]},
        lambda history: {"text": f"đã đọc {len(history)} tin"},
    ], json_replies=[{"diem": 8}])
    r1 = m.chat("s", [Message("user", text="a")], TOOLS)
    assert r1.calls[0].name == "kiem_tra" and r1.calls[0].id
    r2 = m.chat("s", [Message("user", text="a"), r1.message], TOOLS)
    assert r2.text == "đã đọc 2 tin"
    assert m.ask_json("s", "p", {}) == {"diem": 8}
    assert m.usage.calls == 3 and len(m.requests) == 3
    with pytest.raises(LoiAI, match="kịch bản"):
        m.chat("s", [], TOOLS)


def test_message_roundtrip_is_plain_json():
    msg = Message("tool", results=[ToolResult("render_xem_truoc", {"anh": "v1.png"}, "c9", images=["a.png"])])
    data = json.dumps(msg.to_dict())
    assert Message.from_dict(json.loads(data)) == msg  # tin nhắn chỉ giữ đường dẫn ảnh, không giữ bytes


# ───────────────────────── gọi thật (tốn lượt) ─────────────────────────


@pytest.mark.gemini
def test_live_gemini_answers():
    s = load_settings()
    if not s.api_key:
        pytest.skip("chưa có GEMINI_API_KEY trong .env")
    m = GeminiModel(s)
    schema = {"type": "object", "properties": {"ket_qua": {"type": "integer"}}, "required": ["ket_qua"]}
    r = m.ask_json("Trả lời ngắn.", "2 + 3 bằng mấy?", schema)
    assert r["ket_qua"] == 5


# ── model giả đọc kịch bản từ file (đợt 4: thử giao diện không tốn lượt Gemini) ──


def test_scripted_model_from_rules_file_picks_by_job_and_description(tmp_path):
    import json
    import time

    from bim_agent.ai.fake import from_rules

    rules = [
        {"khi": {"loai": "thiet_ke", "mo_ta_chua": "12 tầng"}, "chat": [{"calls": [["hoi_lai", {"mau_thuan": []}]]}]},
        {"khi": {"loai": "thiet_ke"}, "chat": [{"ngu": 0.2, "text": "ok", "calls": [["xem_thiet_ke", {}]]}],
         "json": [{"diem_chung": 8}]},
    ]
    f = tmp_path / "kich-ban.json"
    f.write_text(json.dumps(rules, ensure_ascii=False), encoding="utf-8")
    ask = from_rules(f, "thiet_ke", "Nhà 12 tầng trên lô 3 x 5 m")
    assert ask.chat("", [], []).calls[0].name == "hoi_lai"
    m = from_rules(f, "thiet_ke", "Nhà cấp 4")
    t0 = time.monotonic()
    r = m.chat("", [], [])
    # có chờ "ngu" giây; chừa sai số vì đồng hồ Windows nhảy từng ~16 ms
    assert r.calls[0].name == "xem_thiet_ke" and r.text == "ok" and time.monotonic() - t0 >= 0.15
    assert m.ask_json("", "", {}) == {"diem_chung": 8}
    import pytest

    from bim_agent.ai import LoiAI

    with pytest.raises(LoiAI):
        from_rules(f, "xuat", "Nhà cấp 4")


def test_model_probe_reports_tools_and_images_and_explains_a_locked_project():
    """scripts/do_model.py: chọn BIM_MODEL khi đổi key hoặc hết tiền; lỗi 402 cả dự án thì chỉ cách lấy key miễn phí."""
    import importlib.util
    import sys
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "scripts" / "do_model.py"
    spec = importlib.util.spec_from_file_location("do_model", path)
    dm = importlib.util.module_from_spec(spec)
    sys.modules["do_model"] = dm  # dataclass cần module có trong sys.modules
    spec.loader.exec_module(dm)

    def reply(call: bool):
        part = types.Part(function_call=types.FunctionCall(name="cong", args={"a": 17, "b": 25})) if call \
            else types.Part(text="đỏ")
        return types.GenerateContentResponse(candidates=[types.Candidate(content=types.Content(role="model",
                                                                                                parts=[part]))])

    class Models:
        def __init__(self):
            self.sent = []

        def generate_content(self, model, contents, config=None):
            self.sent.append(model)
            if model == "het-tien":
                raise _api_error(402)
            if model == "han-muc" and config is None:
                raise _api_error(429)
            return reply(config is not None and model != "khong-cong-cu")

    class Client:
        models = Models()

    rows = dm.do(Client(), ["tot", "khong-cong-cu", "han-muc", "het-tien"])
    assert [(r.cong_cu, r.anh) for r in rows] == [("được", "được"), ("không gọi", "được"),
                                                   ("được", "429 hết hạn mức"), ("402 hết tiền trả trước",) * 2]
    assert Client.models.sent.count("het-tien") == 1  # khoá cả model thì không gửi yêu cầu ảnh
    text = dm.bang(rows)
    assert "Dùng được cho agent: tot" in text
    locked = dm.bang([r for r in rows if r.model == "het-tien"])
    assert "Không model nào" in locked and "aistudio.google.com/apikey" in locked and "GEMINI_API_KEY" in locked
