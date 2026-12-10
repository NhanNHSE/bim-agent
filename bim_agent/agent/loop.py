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

import json
import time
from collections.abc import Callable
from dataclasses import dataclass

from bim_agent.agent.prompts import NUDGE, first_message, system_prompt
from bim_agent.agent.session import Session
from bim_agent.agent.tools import Toolbox
from bim_agent.ai import HetLuot, LoiAI, Message, Model, ToolResult, Usage

MAX_ROUNDS = 8
MAX_TURNS = 40  # lượt trò chuyện tối đa mỗi lần chạy (giữ lượt gói miễn phí)
STUCK_ROUNDS = 3
MAX_SILENT = 3  # số lần liền AI trả lời mà không gọi công cụ
COMPACT_CHARS = 60_000  # lịch sử dài hơn mức này (ký tự JSON) thì gói lại ở cuối vòng
ROUND_TOOLS = ("dung_va_kiem_tra", "render_va_cham")
STALE_SCORES = 3  # số lần chấm liền không lên điểm thì dừng (tính cả lần đặt mốc)
SCORE_STEP = 0.3  # điểm ảnh phải vượt mốc ít nhất chừng này mới tính là lên điểm


@dataclass
class KetQuaAgent:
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


def _diem(x: float) -> str:
    return f"{x:g}".replace(".", ",")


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


def _message(session: Session, ly_do: str, state: dict, extra: str = "") -> str:
    end = session.data.get("ket_thuc", {})
    n = session.latest
    if ly_do == "dat":
        scored = session.data.get("cham", {}).get(str(end.get("phien_ban")), {})
        tail = f", điểm ảnh {_diem(scored['diem_chung'])}/10" if scored else ""
        return f"Đạt sau {state['vong']} vòng: bản v{end['phien_ban']:03d}, không còn lỗi{tail}."
    if ly_do == "hoi_lai":
        lines = ["Lời mô tả có chỗ mâu thuẫn, cần bạn chọn cách xử lý:"]
        for m in end.get("mau_thuan", []):
            lines.append(f"- {m.get('van_de', '')} Cách xử lý: {'; '.join(m.get('cach_xu_ly', []))}.")
        return "\n".join(lines)
    latest = f" Bản mới nhất: v{n:03d}." if n else ""
    if ly_do == "be_tac":
        return f"Dừng vì bế tắc: {extra}.{latest}"
    if ly_do == "het_vong":
        return f"Dừng vì hết ngân sách: {extra}.{latest}"
    if ly_do == "dung":
        return f"Đã dừng theo yêu cầu của người dùng.{latest}"
    if ly_do == "anh_chua_dat":
        return f"Dừng: {extra}."
    return extra


def _size(history: list[Message]) -> int:
    return sum(len(json.dumps(m.to_dict(), ensure_ascii=False)) for m in history)


def summary_message(session: Session, vong: int, max_rounds: int, results: list[ToolResult]) -> Message:
    """Tin tóm tắt thay cho cả lịch sử: đủ để làm tiếp mà không cần nhớ cuộc trò chuyện trước."""
    d = session.data
    lines = [f"Lời mô tả của người dùng:\n{session.mo_ta.strip()}", ""]
    if d.get("yeu_cau"):
        lines += ["Yêu cầu đã ghi (không cần gọi lại ghi_yeu_cau):", json.dumps(d["yeu_cau"], ensure_ascii=False), ""]
    lines.append(f"Đã dùng {vong}/{max_rounds} vòng.")
    n = session.latest
    if n:
        built = d.get("kiem_tra", {}).get(str(n))
        state = (f"đã dựng: {built['dem']['loi']} lỗi, {built['dem']['canh_bao']} cảnh báo, {built['dem']['goi_y']} "
                 "gợi ý") if built else "chưa dựng và kiểm tra"
        lines += [f"Bản thiết kế mới nhất v{n:03d} ({state}); sửa tiếp trên bản này:",
                  json.dumps(session.version(n), ensure_ascii=False, separators=(",", ":"))]
    scores = d.get("cham", {})
    if scores:
        lines.append("Điểm ảnh các bản đã chấm: " + "; ".join(
            f"v{int(k):03d}: {v['diem_chung']:g}" for k, v in sorted(scores.items(), key=lambda kv: int(kv[0]))))
    lines += ["", "Kết quả các công cụ vừa chạy:",
              json.dumps([{"cong_cu": r.name, "ket_qua": r.content} for r in results], ensure_ascii=False), "",
              "Cuộc trò chuyện trước đã được gói lại cho gọn. Làm tiếp từ đây bằng cách gọi công cụ."]
    images = [p for r in results for p in r.images][-1:]
    return Message("user", text="\n".join(lines), images=images)


def follow_up_message(session: Session, text: str, before: dict | None) -> Message:
    """Tin mở lượt mới khi người dùng nhắn thêm: đủ bối cảnh mà không gửi lại cả cuộc trò chuyện cũ."""
    d = session.data
    lines = [f"Lời mô tả của người dùng:\n{session.mo_ta.strip()}", ""]
    if d.get("yeu_cau"):
        lines += ["Yêu cầu đã ghi:", json.dumps(d["yeu_cau"], ensure_ascii=False), ""]
    if before and before.get("ly_do") == "hoi_lai":
        lines += ["Bạn đã hỏi lại người dùng vì lời mô tả có chỗ mâu thuẫn:",
                  json.dumps(before.get("mau_thuan", []), ensure_ascii=False), ""]
    n = session.latest
    if n:
        lines += [f"Bản thiết kế hiện tại v{n:03d}; sửa trên bản này:",
                  json.dumps(session.version(n), ensure_ascii=False, separators=(",", ":")), ""]
    lines += [f"Người dùng vừa nhắn: {text.strip()}", ""]
    if n:
        lines.append("Làm theo lời nhắn bằng cách gọi công cụ: sửa bản thiết kế, dựng và kiểm tra lại, rồi hoan_tat. "
                     "Phần lời nhắn không nói tới thì giữ nguyên.")
    else:
        lines.append("Thiết kế theo lời mô tả và lựa chọn của người dùng bằng cách gọi công cụ, rồi hoan_tat.")
    return Message("user", text="\n".join(lines))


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
              compact_chars: int = COMPACT_CHARS) -> KetQuaAgent:
    if toolbox.session is not session:
        raise ValueError("toolbox phải dùng đúng phiên làm việc này")
    data = session.data
    state = data.setdefault("vong_lap", {"vong": 0, "luot": 0, "im_lang": 0, "lap_loi": {}})
    history = [Message.from_dict(m) for m in data.get("lich_su", [])] or [Message("user", text=first_message(
        session.mo_ta))]
    turns_now = 0
    before = dict(data.get("usage", {}))  # cộng dồn qua các lần chạy tiếp
    u0 = (model.usage.calls, model.usage.tokens_in, model.usage.tokens_out)
    t0 = time.monotonic()

    def persist() -> None:
        data["lich_su"] = [m.to_dict() for m in history]
        u = model.usage
        data["usage"] = {  # mọi lượt gọi AI (trò chuyện và chấm ảnh), token, thời gian chạy
            "model": model.name,
            "luot_goi": before.get("luot_goi", 0) + u.calls - u0[0],
            "token_vao": before.get("token_vao", 0) + u.tokens_in - u0[1],
            "token_ra": before.get("token_ra", 0) + u.tokens_out - u0[2],
            "thoi_gian_s": round(before.get("thoi_gian_s", 0.0) + time.monotonic() - t0, 1),
        }
        session.save()

    def result(ly_do: str, extra: str = "") -> KetQuaAgent:
        end = data.get("ket_thuc", {})
        n = end.get("phien_ban") or session.latest
        msg = _message(session, ly_do, state, extra)
        return KetQuaAgent(session, ly_do, n, state["vong"], model.usage, msg)

    def finish(ly_do: str, extra: str, phien_ban: int | None = None) -> KetQuaAgent:
        data["ket_thuc"] = {"ly_do": ly_do, "chi_tiet": extra}
        if phien_ban is not None:
            data["ket_thuc"]["phien_ban"] = phien_ban
        data.pop("tam_dung", None)
        persist()
        log(f"Dừng ({ly_do}): {extra}")
        return result(ly_do, extra)

    def run_calls(reply_msg: Message) -> tuple[str, str, int | None] | None:
        """Chạy các lời gọi công cụ, cập nhật vòng, đếm lỗi lặp, điểm ảnh; trả (lý do, chi tiết, bản) nếu phải dừng."""
        results: list[ToolResult] = []
        stop = None
        for call in reply_msg.calls:
            log(f"→ {call.name}")
            res = toolbox.run(call)
            results.append(res)
            c = res.content
            if call.name in ("viet_thiet_ke", "sua_thiet_ke") and c.get("loi_khuon_mau"):
                state["vong"] += 1
            if call.name == "dung_va_kiem_tra" and c.get("ok"):
                state["vong"] += 1
                errs = {_signature(f): f for f in c.get("phat_hien", []) if f["muc"] == "loi"}
                state["lap_loi"] = {k: state["lap_loi"].get(k, 0) + 1 for k in errs}
                worst = [errs[k] for k, v in state["lap_loi"].items() if v >= STUCK_ROUNDS]
                if worst:
                    stop = ("be_tac", f"lỗi {worst[0]['ma']} lặp lại {STUCK_ROUNDS} vòng liền "
                                      f"({worst[0]['noi_dung']})", None)
            if call.name == "render_va_cham" and c.get("ok") and "diem_chung" in c:
                a = state.setdefault("anh", {"moc": None, "lan": 0})
                x = float(c["diem_chung"])
                if a["moc"] is None or x >= a["moc"] + SCORE_STEP - 1e-9:
                    a["moc"], a["lan"] = x, 1
                else:
                    a["lan"] += 1
                best = best_scored(session)
                if a["lan"] >= STALE_SCORES and best and best[1] < toolbox.score_pass and not stop:
                    stop = ("anh_chua_dat", f"bản v{best[0]:03d} đạt mọi luật nhưng điểm ảnh cao nhất chỉ "
                            f"{_diem(best[1])}/10 (cần {_diem(toolbox.score_pass)}), {STALE_SCORES} lần chấm liền "
                            f"không lên điểm; đây là bản tốt nhất", best[0])
        if any(r.images for r in results):  # chỉ giữ ảnh mới nhất trong lịch sử, đỡ token
            for m in history:
                for r in m.results:
                    r.images = []
        history.append(Message("tool", results=results))
        if any(c.name in ROUND_TOOLS for c in reply_msg.calls) and _size(history) > compact_chars:
            history[:] = [summary_message(session, state["vong"], max_rounds, results)]
            log("(đã gói lịch sử trò chuyện cho gọn)")
        persist()
        return stop

    while True:
        if "ket_thuc" in data:
            return result(data["ket_thuc"]["ly_do"], data["ket_thuc"].get("chi_tiet", ""))
        last = history[-1]
        if last.role == "model" and last.calls:  # máy tắt sau khi AI trả lời mà chưa chạy công cụ
            stop = run_calls(last)
            if "ket_thuc" in data:
                continue
            if stop:
                return finish(*stop)
            continue
        if (session.dir / "dung").exists():
            return finish("dung", "người dùng dừng")
        if state["vong"] >= max_rounds:
            return finish("het_vong", f"đã dùng hết {max_rounds} vòng")
        if turns_now >= max_turns:
            return finish("het_vong", f"đã dùng hết {max_turns} lượt gọi AI của lần chạy này")
        try:
            reply = model.chat(system_prompt(), history, toolbox.specs())
        except HetLuot as e:
            data["tam_dung"] = {"ly_do": "het_luot"}
            persist()
            return result("het_luot", str(e))
        except LoiAI as e:
            data["tam_dung"] = {"ly_do": "loi_ai", "chi_tiet": str(e)}
            persist()
            return result("loi_ai", f"Lỗi khi gọi AI: {e}. Trạng thái đã lưu, chạy lại để làm tiếp.")
        turns_now += 1
        state["luot"] += 1
        history.append(reply.message)
        if reply.text:
            log(reply.text.strip()[:300])
        if not reply.calls:
            state["im_lang"] += 1
            if state["im_lang"] >= MAX_SILENT:
                return finish("be_tac", f"AI {MAX_SILENT} lần liền trả lời mà không gọi công cụ")
            history.append(Message("user", text=NUDGE))
            persist()
            continue
        state["im_lang"] = 0
        persist()
        stop = run_calls(reply.message)
        if "ket_thuc" in data:
            continue
        if stop:
            return finish(*stop)
