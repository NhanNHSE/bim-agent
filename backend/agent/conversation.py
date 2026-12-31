"""Các tin nhắn do code viết trong cuộc trò chuyện với AI: gói lịch sử, mở lượt sửa mới, câu báo kết quả."""

from __future__ import annotations

import json

from backend.agent.session import Session
from backend.ai import Message, ToolResult


def score_text(x: float) -> str:
    return f"{x:g}".replace(".", ",")


def ending_message(session: Session, ly_do: str, state: dict, extra: str = "") -> str:
    end = session.data.get("ket_thuc", {})
    n = session.latest
    if ly_do == "dat":
        scored = session.data.get("cham", {}).get(str(end.get("phien_ban")), {})
        tail = f", điểm ảnh {score_text(scored['diem_chung'])}/10" if scored else ""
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


def history_size(history: list[Message]) -> int:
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
