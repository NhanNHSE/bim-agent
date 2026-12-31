"""Model chạy trên máy qua llama-server (llama.cpp), API kiểu OpenAI: không giới hạn lượt, dữ liệu không ra khỏi máy.

- Model và file nhìn ảnh khai trong tools.json (mục "models"), nằm ở models/<dir>/; cài bằng
  `python scripts/setup_tools.py --ai-local`. Chọn bằng `BIM_MODEL=<khoá trong tools.json>` (vd qwen3.5-9b).
- llama-server tự bật ở lượt gọi đầu nếu cổng `BIM_LOCAL_PORT` (mặc định 8090) chưa có máy chủ nào trả lời, và tắt
  khi tiến trình Python kết thúc. Nhật ký ở out/llama-server.log.
- Lịch sử chung (Message) đổi sang tin nhắn OpenAI: lời gọi công cụ thành `tool_calls`, kết quả thành tin "tool";
  ảnh đi kèm kết quả công cụ gửi trong một tin "user" ngay sau (tin "tool" không mang ảnh được).
- Thông số chạy của từng model cũng ở tools.json: `sampling` (gửi kèm mỗi yêu cầu), `max_tokens` (độ dài tối đa một
  câu trả lời, gồm cả phần suy nghĩ), `reasoning_budget` (độ dài tối đa phần suy nghĩ), `kv_cache` (kiểu bộ nhớ đệm KV),
  `extra_args` (tham số llama-server riêng của model, thêm vào cuối lệnh).
- Câu trả lời rỗng hoặc bị cắt vì quá dài thì gọi lại, kèm một câu nhắc chỉ gửi đi, không ghi vào lịch sử.
- Chỉ dùng thư viện chuẩn (urllib), không thêm gói mới.
"""

from __future__ import annotations

import atexit
import base64
import json
import socket
import subprocess
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

from backend.ai.base import AIError, Failure, Message, Reply, ToolCall, ToolSpec, Usage, call_with_retry
from backend.ai.config import ROOT, Settings

TIMEOUT_S = 1800  # model nhỏ trên card 8 GB viết bản thiết kế lớn mất nhiều phút
START_TIMEOUT_S = 300
MIME = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp"}
IMAGES_NOTE = "Ảnh kèm theo kết quả công cụ ở trên."
DEFAULT_MAX_TOKENS = 8192
# Model nhỏ đôi khi kết thúc ngay ở token đầu sau kết quả công cụ (2026-12-12, Qwen3.5-9B: cả ca 02 và 03 dừng vì vậy).
# Gọi lại; lần cuối kèm một câu nhắc. Câu trả lời bị cắt vì quá dài (một lần Qwen viết 18.700 token trong 30 phút) thì
# nhắc ngay ở lần gọi sau.
EMPTY_RETRIES = 2
NUDGE = ("(Nhắc từ hệ thống) Lượt trước bạn không trả lời gì. Hãy làm tiếp: gọi công cụ cần dùng, hoặc trả lời bằng "
         "chữ nếu đã xong.")
NUDGE_LONG = ("(Nhắc từ hệ thống) Lượt trước bạn viết quá dài, bị cắt ở {n} token nên không dùng được. Hãy nghĩ ngắn "
              "hơn và gọi ngay công cụ cần dùng. Bản thiết kế lớn thì viết phần chính bằng viet_thiet_ke trước, thêm "
              "phần còn lại bằng sua_thiet_ke ở lượt sau.")


def local_models(root: Path = ROOT) -> dict[str, dict[str, Any]]:
    """Các model local khai trong tools.json (khoá → mô tả)."""
    path = root / "tools.json"
    if not path.is_file():
        return {}
    cfg = json.loads(path.read_text(encoding="utf-8"))
    return {k: v for k, v in cfg.get("models", {}).items() if not k.startswith("_")}


def classify(e: Exception) -> Failure | None:
    if isinstance(e, urllib.error.HTTPError):
        body = getattr(e, "body_text", "")
        if e.code == 400 and "context" in body.lower():
            return Failure("loi", None, "Cuộc trò chuyện dài quá ngữ cảnh của model local; tăng BIM_LOCAL_CTX (tốn "
                                        f"thêm bộ nhớ card) hoặc rút gọn mô tả. Chi tiết: {body[:200]}")
        if e.code in (500, 502, 503):
            return Failure("tam_thoi", None, f"llama-server lỗi {e.code}: {body[:200]}")
        return Failure("loi", None, f"llama-server từ chối yêu cầu ({e.code}): {body[:300]}")
    if isinstance(e, TimeoutError | socket.timeout):
        return Failure("qua_gio", None, str(e))
    if isinstance(e, urllib.error.URLError | ConnectionError):
        return Failure("tam_thoi", None, f"không nối được llama-server: {e}")
    return None


def _image_part(path: str) -> dict[str, Any]:
    p = Path(path)
    data = base64.b64encode(p.read_bytes()).decode("ascii")
    return {"type": "image_url", "image_url": {"url": f"data:{MIME.get(p.suffix.lower(), 'image/png')};base64,{data}"}}


def _user(text: str, images: list[str]) -> dict[str, Any]:
    if not images:
        return {"role": "user", "content": text}
    return {"role": "user", "content": ([{"type": "text", "text": text}] if text else []) +
            [_image_part(p) for p in images]}


def to_messages(system: str, history: list[Message]) -> list[dict[str, Any]]:
    """Lịch sử chung → tin nhắn OpenAI. Lời gọi không có id (vd phiên bắt đầu bằng Gemini) được đặt id theo thứ tự để
    kết quả công cụ ghép đúng lời gọi."""
    out: list[dict[str, Any]] = [{"role": "system", "content": system}]
    pending: list[tuple[str, str]] = []  # (tên công cụ, id) của lượt gọi gần nhất
    n = 0
    for m in history:
        if m.role == "model":
            calls = []
            for c in m.calls:
                n += 1
                cid = c.id or f"call_{n}"
                calls.append({"id": cid, "type": "function",
                              "function": {"name": c.name, "arguments": json.dumps(c.args, ensure_ascii=False)}})
            pending = [(c["function"]["name"], c["id"]) for c in calls]
            msg: dict[str, Any] = {"role": "assistant", "content": m.text or ""}
            if calls:
                msg["tool_calls"] = calls
            out.append(msg)
        elif m.role == "tool":
            for r in m.results:
                cid = r.id or next((i for name, i in pending if name == r.name), r.name)
                pending = [(name, i) for name, i in pending if i != cid]
                out.append({"role": "tool", "tool_call_id": cid,
                            "content": json.dumps(r.content, ensure_ascii=False)})
            images = [p for r in m.results for p in r.images]
            if images:
                out.append(_user(IMAGES_NOTE, images))
        else:
            out.append(_user(m.text, m.images))
    return out


def _parse_args(raw: Any) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    try:
        v = json.loads(raw or "{}")
    except json.JSONDecodeError:  # đưa nguyên văn cho công cụ báo lỗi đối số, model tự sửa ở lượt sau
        return {"_doi_so_khong_doc_duoc": str(raw)[:2000]}
    return v if isinstance(v, dict) else {"_doi_so_khong_doc_duoc": str(raw)[:2000]}


class LlamaServer:
    """Bật llama-server khi cần, chờ nạp xong model, tắt khi thoát."""

    def __init__(self, key: str, spec: dict[str, Any], port: int, ctx: int, root: Path = ROOT):
        self.key, self.spec, self.port, self.ctx, self.root = key, spec, port, ctx, root
        self.proc: subprocess.Popen | None = None

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    def healthy(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.url}/health", timeout=3) as r:
                return r.status == 200
        except (urllib.error.URLError, OSError):
            return False

    def command(self) -> list[str]:
        cfg = json.loads((self.root / "tools.json").read_text(encoding="utf-8"))
        exe = self.root / ".tools" / cfg["llama_cpp"]["dir"] / "llama-server.exe"
        folder = self.root / "models" / self.spec["dir"]
        model, mmproj = folder / self.spec["model"], folder / self.spec["mmproj"]
        missing = [p for p in (exe, model, mmproj) if not p.exists()]
        if missing:
            raise AIError(f"Chưa cài model local {self.key} (thiếu {missing[0].name}); chạy: "
                          "python scripts/setup_tools.py --ai-local")
        # Không đặt -ngl: --fit (mặc định bật) tự chia số lớp lên card cho vừa bộ nhớ với ngữ cảnh -c đã chọn.
        # Phần nhìn ảnh để trên CPU: ít ảnh, nhường bộ nhớ card cho model.
        cmd = [str(exe), "-m", str(model), "--mmproj", str(mmproj), "--no-mmproj-offload", "--jinja",
               "-c", str(self.ctx), "-np", "1", "--no-webui", "--host", "127.0.0.1", "--port", str(self.port)]
        if self.spec.get("kv_cache"):
            cmd += ["-ctk", self.spec["kv_cache"], "-ctv", self.spec["kv_cache"]]
        if self.spec.get("reasoning_budget") is not None:
            cmd += ["--reasoning-budget", str(self.spec["reasoning_budget"])]
        return cmd + [str(a) for a in self.spec.get("extra_args", [])]

    def ensure(self) -> None:
        if self.healthy():
            return
        cmd = self.command()
        log = self.root / "out" / "llama-server.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("ab") as f:
            self.proc = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT,
                                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        atexit.register(self.stop)
        t0 = time.monotonic()
        while time.monotonic() - t0 < START_TIMEOUT_S:
            if self.proc.poll() is not None:
                raise AIError(f"llama-server dừng ngay khi bật (mã {self.proc.returncode}); xem {log}")
            if self.healthy():
                return
            time.sleep(1)
        self.stop()
        raise AIError(f"llama-server không nạp xong model trong {START_TIMEOUT_S} giây; xem {log}")

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc = None


class LocalModel:
    def __init__(self, settings: Settings, spec: dict[str, Any] | None = None,
                 post: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        self.name = settings.model
        self.usage = Usage()
        spec = spec or local_models().get(settings.model)
        if spec is None:
            raise AIError(f"Không có model local {settings.model} trong tools.json.")
        self.server = LlamaServer(settings.model, spec, settings.local_port, settings.local_ctx)
        self.sampling: dict[str, Any] = dict(spec.get("sampling") or {})
        self.max_tokens = int(spec.get("max_tokens") or DEFAULT_MAX_TOKENS)
        self._post = post or self._http_post
        self._sleep = sleep

    def _body(self, messages: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
        return {"model": self.name, **self.sampling, "max_tokens": self.max_tokens, "messages": messages, **extra}

    def _http_post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        self.server.ensure()
        req = urllib.request.Request(f"{self.server.url}{path}", data=json.dumps(body).encode("utf-8"),
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT_S) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            e.body_text = e.read().decode("utf-8", "replace")  # type: ignore[attr-defined]
            raise

    def _complete(self, body: dict[str, Any]) -> dict[str, Any]:
        r = call_with_retry(lambda: self._post("/v1/chat/completions", body), classify, self._sleep,
                            deadline_min=TIMEOUT_S // 60, who=f"Model local {self.name}")
        u = r.get("usage") or {}
        self.usage.add(int(u.get("prompt_tokens") or 0), int(u.get("completion_tokens") or 0))
        if not r.get("choices"):
            raise AIError(f"Model local {self.name} không trả lời.")
        return r["choices"][0]

    def chat(self, system: str, history: list[Message], tools: list[ToolSpec]) -> Reply:
        messages = to_messages(system, history)
        extra: dict[str, Any] = {}
        if tools:
            extra["tools"] = [{"type": "function", "function": {"name": t.name, "description": t.description,
                                                                "parameters": t.parameters}} for t in tools]
        nudge, reasons = "", []
        for lan in range(EMPTY_RETRIES + 1):
            sent = messages + ([{"role": "user", "content": nudge}] if nudge else [])
            choice = self._complete(self._body(sent, **extra))
            reasons.append(str(choice.get("finish_reason")))
            if choice.get("finish_reason") == "length":  # bị cắt giữa chừng: lời gọi công cụ dở dang, bỏ cả câu
                nudge = NUDGE_LONG.format(n=self.max_tokens)
                continue
            msg = choice.get("message") or {}
            text = msg.get("content") or ""
            calls = [ToolCall((c.get("function") or {}).get("name", ""),
                              _parse_args((c.get("function") or {}).get("arguments")), c.get("id"))
                     for c in msg.get("tool_calls") or []]
            if text or calls:
                return Reply(text, calls, Message("model", text=text, calls=calls))
            if lan + 1 == EMPTY_RETRIES:
                nudge = NUDGE
        raise AIError(f"Model local {self.name} không trả lời được {EMPTY_RETRIES + 1} lần liền (lý do: "
                      f"{', '.join(reasons)}; length = quá {self.max_tokens} token).")

    def ask_json(self, system: str, prompt: str, schema: dict[str, Any], images: list[str] | None = None) -> dict:
        body = self._body([{"role": "system", "content": system}, _user(prompt, images or [])],
                          response_format={"type": "json_schema", "json_schema": {"name": "tra_loi", "schema": schema}})
        choice = self._complete(body)
        if choice.get("finish_reason") == "length":
            raise AIError(f"Model local {self.name} trả lời quá {self.max_tokens} token, bị cắt.")
        text = (choice.get("message") or {}).get("content") or ""
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise AIError(f"Model local {self.name} trả lời không phải JSON hợp lệ: {text[:200]}") from e
