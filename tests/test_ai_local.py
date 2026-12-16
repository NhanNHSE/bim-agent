"""Model chạy local qua llama-server (API kiểu OpenAI): đổi lịch sử, gọi công cụ, JSON theo khuôn, lỗi và thử lại.

Không cần llama-server thật: `post` giả trả lời như máy chủ.
"""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path

import pytest

from bim_agent.ai import LoiAI, Message, ToolCall, ToolResult, ToolSpec, make_model
from bim_agent.ai.config import Settings
from bim_agent.ai.local import IMAGES_NOTE, NUDGE, LlamaServer, LocalModel, classify, local_models, to_messages

SPEC = {"dir": "qwen-thu", "model": "m.gguf", "mmproj": "mm.gguf", "files": {}}
PNG = Path(__file__).resolve().parents[1] / "web" / "e2e" / "phoi-canh-mau.png"


def reply(content: str = "", calls: list[dict] | None = None, finish: str = "stop", usage=(120, 30)) -> dict:
    msg: dict = {"role": "assistant", "content": content}
    if calls:
        msg["tool_calls"] = calls
    return {"choices": [{"message": msg, "finish_reason": finish}],
            "usage": {"prompt_tokens": usage[0], "completion_tokens": usage[1]}}


class Server:
    """Máy chủ giả: ghi lại các yêu cầu, trả lần lượt các câu trả lời (Exception thì ném ra)."""

    def __init__(self, *answers):
        self.answers, self.bodies = list(answers), []

    def __call__(self, path: str, body: dict) -> dict:
        assert path == "/v1/chat/completions"
        self.bodies.append(json.loads(json.dumps(body)))
        a = self.answers.pop(0)
        if isinstance(a, Exception):
            raise a
        return a


def model(server: Server) -> LocalModel:
    return LocalModel(Settings(model="qwen-thu"), spec=SPEC, post=server, sleep=lambda s: None)


def http_error(code: int, body: str) -> urllib.error.HTTPError:
    e = urllib.error.HTTPError("http://127.0.0.1:8090/v1/chat/completions", code, "x", {}, io.BytesIO(b""))
    e.body_text = body  # type: ignore[attr-defined]
    return e


def test_history_becomes_openai_messages_with_tool_calls_and_images():
    hist = [
        Message("user", text="Nhà xưởng 60 × 120 m"),
        Message("model", text="Tôi ghi yêu cầu.", calls=[ToolCall("ghi_yeu_cau", {"yeu_cau": ["xưởng"]}, "c1")]),
        Message("tool", results=[ToolResult("ghi_yeu_cau", {"ok": True}, "c1")]),
        Message("model", calls=[ToolCall("render_va_cham", {}, "c2")]),
        Message("tool", results=[ToolResult("render_va_cham", {"diem": 7}, "c2", images=[str(PNG)])]),
    ]
    msgs = to_messages("LỜI DẶN", hist)
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "tool", "assistant", "tool", "user"]
    assert msgs[0]["content"] == "LỜI DẶN" and msgs[1]["content"] == "Nhà xưởng 60 × 120 m"
    call = msgs[2]["tool_calls"][0]
    assert call["id"] == "c1" and call["function"]["name"] == "ghi_yeu_cau"
    assert json.loads(call["function"]["arguments"]) == {"yeu_cau": ["xưởng"]}
    assert msgs[3] == {"role": "tool", "tool_call_id": "c1", "content": '{"ok": true}'}
    img = msgs[6]["content"]  # tin "tool" không mang ảnh được: ảnh đi trong tin "user" ngay sau
    assert img[0] == {"type": "text", "text": IMAGES_NOTE}
    assert img[1]["image_url"]["url"].startswith("data:image/png;base64,")


def test_calls_without_ids_get_ids_in_order():
    """Phiên bắt đầu bằng Gemini có thể có lời gọi không id: đặt id theo thứ tự để ghép đúng kết quả."""
    hist = [Message("model", calls=[ToolCall("a", {}), ToolCall("b", {})]),
            Message("tool", results=[ToolResult("b", {"x": 2}), ToolResult("a", {"x": 1})])]
    msgs = to_messages("s", hist)
    ids = {c["function"]["name"]: c["id"] for c in msgs[1]["tool_calls"]}
    assert len(set(ids.values())) == 2
    assert {m["tool_call_id"]: json.loads(m["content"])["x"] for m in msgs[2:]} == {ids["b"]: 2, ids["a"]: 1}


def test_chat_sends_tools_and_reads_tool_calls_and_usage():
    srv = Server(reply("Viết bản đầu.", [{"id": "k1", "type": "function", "function": {
        "name": "viet_thiet_ke", "arguments": '{"ban_thiet_ke": {"ten": "x"}}'}}]))
    m = model(srv)
    tools = [ToolSpec("viet_thiet_ke", "Viết cả bản thiết kế", {"type": "object", "properties": {}})]
    r = m.chat("LỜI DẶN", [Message("user", text="Xưởng")], tools)
    assert r.text == "Viết bản đầu." and r.calls == [ToolCall("viet_thiet_ke", {"ban_thiet_ke": {"ten": "x"}}, "k1")]
    assert r.message.role == "model" and r.message.calls == r.calls
    body = srv.bodies[0]
    assert body["tools"][0] == {"type": "function", "function": {
        "name": "viet_thiet_ke", "description": "Viết cả bản thiết kế", "parameters": {"type": "object",
                                                                                     "properties": {}}}}
    assert (m.usage.calls, m.usage.tokens_in, m.usage.tokens_out) == (1, 120, 30)


def test_unreadable_arguments_go_to_the_tool_as_text():
    """Model nhỏ hay viết JSON đối số hỏng: không văng lỗi, đưa nguyên văn để công cụ báo lỗi và model tự sửa."""
    srv = Server(reply(calls=[{"id": "k", "type": "function", "function": {"name": "sua_thiet_ke",
                                                                            "arguments": '{"thao_tac": [1,'}}]))
    r = model(srv).chat("s", [Message("user", text="x")], [])
    assert r.calls[0].args == {"_doi_so_khong_doc_duoc": '{"thao_tac": [1,'}


def test_empty_reply_is_retried_then_nudged_then_an_error():
    """Qwen3.5-9B đôi khi kết thúc ngay sau kết quả công cụ (ca 02, 03 ngày 2026-12-12): gọi lại, lần cuối kèm câu
    nhắc chỉ gửi đi chứ không ghi vào lịch sử."""
    hist = [Message("user", text="x")]
    srv = Server(reply(), reply(), reply("Tôi làm tiếp."))
    r = model(srv).chat("s", hist, [])
    assert r.text == "Tôi làm tiếp." and len(srv.bodies) == 3 and len(hist) == 1
    assert srv.bodies[0]["messages"] == srv.bodies[1]["messages"]
    assert srv.bodies[2]["messages"][-1] == {"role": "user", "content": NUDGE}
    assert srv.bodies[2]["messages"][:-1] == srv.bodies[0]["messages"]
    srv = Server(reply(), reply("Xong."))
    assert model(srv).chat("s", hist, []).text == "Xong." and len(srv.bodies) == 2  # lần 2 chưa cần nhắc
    with pytest.raises(LoiAI, match="không trả lời được 3 lần liền.*stop, stop, stop"):
        model(Server(reply(), reply(), reply())).chat("s", hist, [])


def test_cut_off_reply_is_dropped_and_the_model_is_asked_to_be_shorter():
    """Câu trả lời chạm max_tokens (lời gọi công cụ dở dang) không dùng được: bỏ, nhắc ngay lần sau là nghĩ ngắn hơn và
    chia bản thiết kế lớn; câu nhắc không vào lịch sử."""
    hist = [Message("user", text="x")]
    half = [{"id": "k", "type": "function", "function": {"name": "viet_thiet_ke", "arguments": '{"ban_thiet_ke": {'}}]
    srv = Server(reply("Tôi viết", half, finish="length"), reply("Viết phần chính.", [
        {"id": "k2", "type": "function", "function": {"name": "viet_thiet_ke", "arguments": "{}"}}]))
    r = model(srv).chat("s", hist, [])
    assert r.text == "Viết phần chính." and r.calls[0].id == "k2" and len(hist) == 1
    nudge = srv.bodies[1]["messages"][-1]
    assert nudge["role"] == "user" and "bị cắt ở 8192 token" in nudge["content"] and "sua_thiet_ke" in nudge["content"]
    assert srv.bodies[1]["messages"][:-1] == srv.bodies[0]["messages"]
    with pytest.raises(LoiAI, match="3 lần liền.*length, length, length; length = quá 8192 token"):
        model(Server(*[reply("dở", finish="length")] * 3)).chat("s", hist, [])


def test_sampling_and_length_limit_from_tools_json_go_with_every_request():
    spec = {**SPEC, "sampling": {"temperature": 1.0, "top_k": 20, "presence_penalty": 1.5}, "max_tokens": 12288}
    srv = Server(reply("ok"), reply('{"diem": 1}'))
    m = LocalModel(Settings(model="qwen-thu"), spec=spec, post=srv, sleep=lambda s: None)
    m.chat("s", [Message("user", text="x")], [])
    m.ask_json("s", "p", {"type": "object"})
    for body in srv.bodies:
        assert (body["temperature"], body["top_k"], body["presence_penalty"]) == (1.0, 20, 1.5)
        assert body["max_tokens"] == 12288
    assert model(Server()).max_tokens == 8192  # model không khai thì dùng mặc định


def test_ask_json_cut_off_is_an_error():
    with pytest.raises(LoiAI, match="quá 8192 token, bị cắt"):
        model(Server(reply('{"diem": ', finish="length"))).ask_json("s", "p", {"type": "object"})


def test_qwen_settings_follow_the_model_card():
    """Qwen3.5 chế độ suy nghĩ: temperature 1.0, top_p 0.95, top_k 20, presence_penalty 1.5 (chống lặp chữ); phần suy
    nghĩ phải ngắn hơn giới hạn cả câu để còn chỗ viết bản thiết kế (ca 03: 4.600 token viết gọn, 7.800 token nếu
    thụt lề)."""
    q = local_models()["qwen3.5-9b"]
    assert q["sampling"] == {"temperature": 1.0, "top_p": 0.95, "top_k": 20, "min_p": 0.0, "presence_penalty": 1.5}
    assert q["max_tokens"] - q["reasoning_budget"] >= 8192
    assert q["kv_cache"] == "q8_0"


def test_ask_json_uses_json_schema_and_sends_images():
    srv = Server(reply('{"diem": 7.5}'))
    schema = {"type": "object", "properties": {"diem": {"type": "number"}}}
    assert model(srv).ask_json("Chấm ảnh", "Ảnh này mấy điểm?", schema, images=[str(PNG)]) == {"diem": 7.5}
    body = srv.bodies[0]
    assert body["response_format"] == {"type": "json_schema", "json_schema": {"name": "tra_loi", "schema": schema}}
    user = body["messages"][1]["content"]
    assert user[0]["text"] == "Ảnh này mấy điểm?" and user[1]["type"] == "image_url"


def test_ask_json_rejects_non_json():
    with pytest.raises(LoiAI, match="không phải JSON"):
        model(Server(reply("bảy điểm"))).ask_json("s", "p", {"type": "object"})


def test_server_errors_are_retried_and_context_overflow_is_explained():
    srv = Server(http_error(503, "Loading model"), urllib.error.URLError("refused"), reply("ok"))
    assert model(srv).chat("s", [Message("user", text="x")], []).text == "ok"
    assert len(srv.bodies) == 3
    f = classify(http_error(400, "the request exceeds the available context size"))
    assert f is not None and f.kind == "loi" and "BIM_LOCAL_CTX" in f.message
    with pytest.raises(LoiAI, match="Model local qwen-thu lỗi tạm thời 5 lần"):
        model(Server(*[http_error(500, "boom")] * 5)).chat("s", [Message("user", text="x")], [])


def test_model_key_in_tools_json_selects_the_local_model():
    """BIM_MODEL trùng một model khai trong tools.json thì chạy local; tạo model chưa bật llama-server."""
    assert "qwen3.5-9b" in local_models()
    m = make_model(Settings(model="qwen3.5-9b"))
    assert isinstance(m, LocalModel) and m.server.proc is None and m.server.port == 8090


def test_missing_install_says_how_to_install(tmp_path):
    (tmp_path / "tools.json").write_text(json.dumps({"llama_cpp": {"dir": "llama"}}), encoding="utf-8")
    with pytest.raises(LoiAI, match="setup_tools.py --ai-local"):
        LlamaServer("qwen-thu", SPEC, 8099, 4096, root=tmp_path).command()


def test_server_command_loads_model_and_vision_file(tmp_path):
    (tmp_path / "tools.json").write_text(json.dumps({"llama_cpp": {"dir": "llama"}}), encoding="utf-8")
    for p in (".tools/llama/llama-server.exe", "models/qwen-thu/m.gguf", "models/qwen-thu/mm.gguf"):
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_bytes(b"")
    cmd = LlamaServer("qwen-thu", SPEC, 8099, 4096, root=tmp_path).command()
    assert cmd[0].endswith("llama-server.exe") and "--jinja" in cmd
    assert cmd[cmd.index("-m") + 1].endswith("m.gguf") and cmd[cmd.index("--mmproj") + 1].endswith("mm.gguf")
    assert cmd[cmd.index("-c") + 1] == "4096" and cmd[cmd.index("--host") + 1] == "127.0.0.1"
    assert "-ctk" not in cmd and "--reasoning-budget" not in cmd
    cmd = LlamaServer("qwen-thu", {**SPEC, "kv_cache": "q8_0", "reasoning_budget": 4096}, 8099, 4096,
                      root=tmp_path).command()
    assert cmd[cmd.index("-ctk") + 1] == cmd[cmd.index("-ctv") + 1] == "q8_0"
    assert cmd[cmd.index("--reasoning-budget") + 1] == "4096"


def test_server_command_appends_extra_args_from_tools_json(tmp_path):
    """Tham số riêng của từng model (vd MoE để chuyên gia ở RAM: --no-op-offload cho CPU tự tính khi đọc lời nhắc)."""
    (tmp_path / "tools.json").write_text(json.dumps({"llama_cpp": {"dir": "llama"}}), encoding="utf-8")
    for p in (".tools/llama/llama-server.exe", "models/qwen-thu/m.gguf", "models/qwen-thu/mm.gguf"):
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_bytes(b"")
    cmd = LlamaServer("qwen-thu", {**SPEC, "extra_args": ["--no-op-offload"]}, 8099, 4096, root=tmp_path).command()
    assert cmd[-1] == "--no-op-offload"
    assert "--no-op-offload" not in LlamaServer("qwen-thu", SPEC, 8099, 4096, root=tmp_path).command()


def test_tools_json_local_models_have_needed_keys():
    """Mọi model local trong tools.json khai đủ khoá mà LlamaServer, LocalModel đọc; file model nằm trong `files`."""
    cfg = json.loads((Path(__file__).resolve().parents[1] / "tools.json").read_text(encoding="utf-8"))
    models = {k: v for k, v in cfg["models"].items() if not k.startswith("_")}
    assert "qwen4-35b-a3b" in models
    for key, m in models.items():
        assert {"repo", "revision", "dir", "model", "mmproj", "files", "sampling"} <= set(m), key
        assert m["model"] in m["files"] and m["mmproj"] in m["files"], key
        assert all(len(h) == 64 for h in m["files"].values()), key
        assert isinstance(m.get("extra_args", []), list), key
