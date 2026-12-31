"""Vòng lặp tự hoàn thiện (thiết kế 3.4): AI gọi công cụ, code giữ luật và quyết định khi nào dừng.

6 điều kiện dừng:
- dat: công cụ hoan_tat xác nhận (code kiểm, không phải AI tự nhận);
- hoi_lai: mô tả mâu thuẫn, agent hỏi lại người dùng;
- be_tac: cùng một lỗi lặp lại 3 vòng liền, hoặc AI 3 lần liền không gọi công cụ;
- het_vong: hết số vòng (mỗi lần dựng và kiểm tra, hoặc mỗi bản sai khuôn mẫu, là một vòng) hoặc hết số lượt gọi AI;
- dung: người dùng dừng (tạo file `dung` trong thư mục phiên);
- anh_chua_dat (quyết định 25): chấm ảnh 3 lần liền mà không vượt điểm mốc ít nhất 0,3, trong khi đã có bản đạt mọi
  luật: dừng, đưa bản đạt luật có điểm ảnh cao nhất (đỡ tốn lượt khi thư viện chưa dựng được thứ ảnh cần).
Hết lượt gọi trong ngày (het_luot) hoặc lỗi AI (loi_ai) thì TẠM DỪNG: trạng thái đã lưu, gọi lại là chạy tiếp.

Gói lịch sử: mỗi lượt gọi phải gửi lại cả lịch sử, kể cả chữ ký suy nghĩ của Gemini 3 (lần chạy thật đầu tiên: ~60
nghìn token mỗi lượt). Hết một vòng (dựng và kiểm tra, hoặc render và chấm) mà lịch sử dài quá `compact_chars` thì
thay cả lịch sử bằng một tin tóm tắt do code viết: lời mô tả, yêu cầu đã ghi, số vòng, bản thiết kế mới nhất, điểm ảnh
các bản, kết quả công cụ vừa chạy và ảnh mới nhất. Tin đó mở một lượt mới nên không cần gửi lại chữ ký cũ.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass

from backend.agent.conversation import (
    ending_message,
    follow_up_message,
    history_size,
    score_text,
    summary_message,
)
from backend.agent.prompts import NUDGE, first_message, system_prompt
from backend.agent.session import Session
from backend.agent.tools import Toolbox
from backend.ai import AIError, Message, Model, QuotaExhausted, ToolResult, Usage

MAX_ROUNDS = 8
MAX_TURNS = 40  # lượt trò chuyện tối đa mỗi lần chạy (giữ lượt gói miễn phí)
STUCK_ROUNDS = 3
MAX_SILENT = 3  # số lần liền AI trả lời mà không gọi công cụ
COMPACT_CHARS = 60_000  # lịch sử dài hơn mức này (ký tự JSON) thì gói lại ở cuối vòng
ROUND_TOOLS = ("dung_va_kiem_tra", "render_va_cham")
STALE_SCORES = 3  # số lần chấm liền không lên điểm thì dừng (tính cả lần đặt mốc)
SCORE_STEP = 0.3  # điểm ảnh phải vượt mốc ít nhất chừng này mới tính là lên điểm


@dataclass
class AgentResult:
    session: Session
    ly_do: str  # dat | hoi_lai | be_tac | het_vong | dung | anh_chua_dat | het_luot | loi_ai
    phien_ban: int | None
    vong: int
    usage: Usage
    thong_diep: str

    @property
    def xong(self) -> bool:
        """Đã kết thúc hẳn (het_luot, loi_ai là tạm dừng, chạy lại được)."""
        return self.ly_do not in ("het_luot", "loi_ai")


def best_scored(session: Session) -> tuple[int, float] | None:
    """Bản không còn lỗi luật có điểm ảnh cao nhất (bằng điểm thì lấy bản sau).

    Sau khi người dùng nhắn sửa (follow_up), chỉ xét các bản làm từ đó trở đi: bản cũ chưa có điều người dùng vừa xin.
    """
    built = session.data.get("kiem_tra", {})
    since = session.data.get("vong_lap", {}).get("tu_ban", 1)
    ok = [(float(v["diem_chung"]), int(k)) for k, v in session.data.get("cham", {}).items()
          if k in built and built[k]["dem"]["loi"] == 0 and int(k) >= since]
    if not ok:
        return None
    score, n = max(ok)
    return n, score


def _signature(f: dict) -> str:
    return f"{f['ma']}|{','.join(f.get('doi_tuong', []))}"


def follow_up(session: Session, text: str) -> None:
    """Người dùng nhắn thêm (sửa bằng lời, trả lời câu hỏi lại): mở lại phiên đã kết thúc để chạy run_agent tiếp.

    Mỗi lời nhắn là một lượt sửa mới: số vòng, lỗi lặp, mốc điểm ảnh tính lại từ đầu; cuộc trò chuyện cũ gói thành một
    tin (follow_up_message). Lời nhắn và kết quả lượt trước lưu ở `lan_sua` để xem lại.
    """
    d = session.data
    before = d.pop("ket_thuc", None)
    d.pop("tam_dung", None)
    log = session.dir / "nhat-ky.jsonl"
    lines = sum(1 for _ in log.open(encoding="utf-8")) if log.exists() else 0
    d.setdefault("lan_sua", []).append({"thoi_gian": time.strftime("%Y-%m-%d %H:%M:%S"), "noi_dung": text.strip(),
                                        "truoc": before, "tu_dong": lines})  # tu_dong: dòng nhật ký đầu của lượt này
    d["vong_lap"] = {"vong": 0, "luot": 0, "im_lang": 0, "lap_loi": {}, "tu_ban": (session.latest or 0) + 1}
    d["lich_su"] = [follow_up_message(session, text, before).to_dict()]
    (session.dir / "dung").unlink(missing_ok=True)
    session.save()


def run_agent(session: Session, model: Model, toolbox: Toolbox, max_rounds: int = MAX_ROUNDS,
              max_turns: int = MAX_TURNS, log: Callable[[str], None] = lambda s: None,
              compact_chars: int = COMPACT_CHARS) -> AgentResult:
    """Chạy (hoặc chạy tiếp) phiên cho tới khi gặp một điều kiện dừng."""
    if toolbox.session is not session:
        raise ValueError("toolbox phải dùng đúng phiên làm việc này")
    return _AgentRun(session, model, toolbox, max_rounds, max_turns, log, compact_chars).run()


@dataclass
class _Stop:
    """Lý do phải dừng, tìm ra sau khi chạy công cụ."""

    ly_do: str
    chi_tiet: str
    phien_ban: int | None = None


class _AgentRun:
    """Một lần chạy: giữ lịch sử trò chuyện và bộ đếm; mọi thay đổi được lưu vào phiên để tắt máy vẫn chạy tiếp được."""

    def __init__(self, session: Session, model: Model, toolbox: Toolbox, max_rounds: int, max_turns: int,
                 log: Callable[[str], None], compact_chars: int):
        self.session, self.model, self.toolbox, self.log = session, model, toolbox, log
        self.max_rounds, self.max_turns, self.compact_chars = max_rounds, max_turns, compact_chars
        self.data = session.data
        self.counters = self.data.setdefault("vong_lap", {"vong": 0, "luot": 0, "im_lang": 0, "lap_loi": {}})
        self.history = [Message.from_dict(m) for m in self.data.get("lich_su", [])] or [
            Message("user", text=first_message(session.mo_ta))]
        self.turns = 0
        self.usage_before = dict(self.data.get("usage", {}))  # cộng dồn qua các lần chạy tiếp
        self.usage_start = (model.usage.calls, model.usage.tokens_in, model.usage.tokens_out)
        self.started = time.monotonic()

    def run(self) -> AgentResult:
        while "ket_thuc" not in self.data:
            last = self.history[-1]
            if last.role == "model" and last.calls:  # vừa được trả lời, hoặc máy tắt trước khi kịp chạy công cụ
                stop = self._run_tools(last)
                if stop and "ket_thuc" not in self.data:
                    return self._finish(stop)
                continue
            if stop := self._limit_reached():
                return self._finish(stop)
            try:
                silent_too_long = self._ask_model()
            except QuotaExhausted as e:
                return self._pause({"ly_do": "het_luot"}, str(e))
            except AIError as e:
                return self._pause({"ly_do": "loi_ai", "chi_tiet": str(e)},
                                   f"Lỗi khi gọi AI: {e}. Trạng thái đã lưu, chạy lại để làm tiếp.")
            if silent_too_long:
                return self._finish(_Stop("be_tac", f"AI {MAX_SILENT} lần liền trả lời mà không gọi công cụ"))
        end = self.data["ket_thuc"]
        return self._result(end["ly_do"], end.get("chi_tiet", ""))

    def _limit_reached(self) -> _Stop | None:
        if (self.session.dir / "dung").exists():
            return _Stop("dung", "người dùng dừng")
        if self.counters["vong"] >= self.max_rounds:
            return _Stop("het_vong", f"đã dùng hết {self.max_rounds} vòng")
        if self.turns >= self.max_turns:
            return _Stop("het_vong", f"đã dùng hết {self.max_turns} lượt gọi AI của lần chạy này")
        return None

    def _ask_model(self) -> bool:
        """Gọi AI một lượt; trả True khi AI đã im lặng (không gọi công cụ) quá số lần cho phép."""
        reply = self.model.chat(system_prompt(), self.history, self.toolbox.specs())
        self.turns += 1
        self.counters["luot"] += 1
        self.history.append(reply.message)
        if reply.text:
            self.log(reply.text.strip()[:300])
        if reply.calls:
            self.counters["im_lang"] = 0
        else:
            self.counters["im_lang"] += 1
            if self.counters["im_lang"] >= MAX_SILENT:
                return True
            self.history.append(Message("user", text=NUDGE))
        self._save()
        return False

    # ── công cụ ──

    def _run_tools(self, reply: Message) -> _Stop | None:
        """Chạy các lời gọi công cụ, cập nhật vòng, đếm lỗi lặp, điểm ảnh; trả lý do nếu phải dừng."""
        results: list[ToolResult] = []
        stop = None
        for call in reply.calls:
            self.log(f"→ {call.name}")
            result = self.toolbox.run(call)
            results.append(result)
            content = result.content
            if call.name in ("viet_thiet_ke", "sua_thiet_ke") and content.get("loi_khuon_mau"):
                self.counters["vong"] += 1
            if call.name == "dung_va_kiem_tra" and content.get("ok"):
                self.counters["vong"] += 1
                stop = self._repeated_error(content.get("phat_hien", [])) or stop
            if call.name == "render_va_cham" and content.get("ok") and "diem_chung" in content:
                stale = self._stale_score(float(content["diem_chung"]))
                stop = stop or stale
        if any(r.images for r in results):  # chỉ giữ ảnh mới nhất trong lịch sử, đỡ token
            for m in self.history:
                for r in m.results:
                    r.images = []
        self.history.append(Message("tool", results=results))
        if any(c.name in ROUND_TOOLS for c in reply.calls) and history_size(self.history) > self.compact_chars:
            self.history = [summary_message(self.session, self.counters["vong"], self.max_rounds, results)]
            self.log("(đã gói lịch sử trò chuyện cho gọn)")
        self._save()
        return stop

    def _repeated_error(self, findings: list[dict]) -> _Stop | None:
        """Cùng một lỗi còn nguyên sau STUCK_ROUNDS lần dựng liền."""
        errors = {_signature(f): f for f in findings if f["muc"] == "loi"}
        self.counters["lap_loi"] = {k: self.counters["lap_loi"].get(k, 0) + 1 for k in errors}
        for key, times in self.counters["lap_loi"].items():
            if times >= STUCK_ROUNDS:
                f = errors[key]
                return _Stop("be_tac", f"lỗi {f['ma']} lặp lại {STUCK_ROUNDS} vòng liền ({f['noi_dung']})")
        return None

    def _stale_score(self, score: float) -> _Stop | None:
        """Chấm ảnh nhiều lần liền không lên điểm, trong khi đã có bản đạt mọi luật."""
        mark = self.counters.setdefault("anh", {"moc": None, "lan": 0})
        if mark["moc"] is None or score >= mark["moc"] + SCORE_STEP - 1e-9:
            mark["moc"], mark["lan"] = score, 1
        else:
            mark["lan"] += 1
        best = best_scored(self.session)
        if mark["lan"] < STALE_SCORES or not best or best[1] >= self.toolbox.score_pass:
            return None
        return _Stop("anh_chua_dat", f"bản v{best[0]:03d} đạt mọi luật nhưng điểm ảnh cao nhất chỉ "
                     f"{score_text(best[1])}/10 (cần {score_text(self.toolbox.score_pass)}), {STALE_SCORES} lần "
                     f"chấm liền không lên điểm; đây là bản tốt nhất", best[0])

    # ── lưu và kết thúc ──

    def _save(self) -> None:
        self.data["lich_su"] = [m.to_dict() for m in self.history]
        usage, before, (calls, tokens_in, tokens_out) = self.model.usage, self.usage_before, self.usage_start
        self.data["usage"] = {  # mọi lượt gọi AI (trò chuyện và chấm ảnh), token, thời gian chạy
            "model": self.model.name,
            "luot_goi": before.get("luot_goi", 0) + usage.calls - calls,
            "token_vao": before.get("token_vao", 0) + usage.tokens_in - tokens_in,
            "token_ra": before.get("token_ra", 0) + usage.tokens_out - tokens_out,
            "thoi_gian_s": round(before.get("thoi_gian_s", 0.0) + time.monotonic() - self.started, 1),
        }
        self.session.save()

    def _pause(self, tam_dung: dict, thong_diep: str) -> AgentResult:
        self.data["tam_dung"] = tam_dung
        self._save()
        return self._result(tam_dung["ly_do"], thong_diep)

    def _finish(self, stop: _Stop) -> AgentResult:
        self.data["ket_thuc"] = {"ly_do": stop.ly_do, "chi_tiet": stop.chi_tiet}
        if stop.phien_ban is not None:
            self.data["ket_thuc"]["phien_ban"] = stop.phien_ban
        self.data.pop("tam_dung", None)
        self._save()
        self.log(f"Dừng ({stop.ly_do}): {stop.chi_tiet}")
        return self._result(stop.ly_do, stop.chi_tiet)

    def _result(self, ly_do: str, chi_tiet: str) -> AgentResult:
        phien_ban = self.data.get("ket_thuc", {}).get("phien_ban") or self.session.latest
        thong_diep = ending_message(self.session, ly_do, self.counters, chi_tiet)
        return AgentResult(self.session, ly_do, phien_ban, self.counters["vong"], self.model.usage, thong_diep)
