"""Tự chấm ảnh xem trước: một lượt gọi AI riêng, bối cảnh mới (không thấy cuộc trò chuyện của agent) để đỡ thiên vị.

AI chỉ cho điểm từng tiêu chí; điểm chung do code tính (trung bình), và code quyết định đạt hay không (thiết kế 3.4).

Ảnh mốc (quyết định 24): chấm "tuyệt đối" thì Gemini cho căn biệt thự mẫu người dùng đã duyệt 5,2/10, nên ngưỡng 7
không bao giờ đạt. Mỗi lần chấm gửi kèm ảnh xem trước của căn mẫu đó và nói rõ nó là mức đạt 7 điểm, để thang điểm theo
đúng mắt người dùng. Ảnh mốc tạo lại bằng `python scripts/make_reference_images.py`.

Mỗi loại công trình có ảnh mốc riêng (`reference_images/<loai>.jpg`): so nhà xưởng với biệt thự thì điểm không có nghĩa.
Loại chưa có ảnh mốc riêng thì tạm dùng ảnh mốc nhà ở, và nhật ký ghi rõ điều đó.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from backend.ai import AIError, Model

REFERENCE_DIR = Path(__file__).resolve().parent / "reference_images"
DEFAULT_REFERENCE = REFERENCE_DIR / "biet-thu-mau.jpg"
REFERENCE_SCORE = 7.0


def reference_image_for(loai: str, folder: Path | None = None) -> tuple[Path, bool]:
    """(ảnh mốc dùng để chấm loại công trình này, có phải ảnh mốc riêng của loại đó không)."""
    folder = folder or REFERENCE_DIR
    if loai == "nha_o":
        return folder / DEFAULT_REFERENCE.name, True
    own = folder / f"{loai}.jpg"
    return (own, True) if own.exists() else (folder / DEFAULT_REFERENCE.name, False)

CRITERIA = [
    "hình khối và tỉ lệ: nhà có nhiều lớp khối, tỉ lệ cao rộng hợp lý, không phải hộp đơn điệu",
    "mái: đúng kiểu được mô tả, có độ vươn, đường diềm rõ",
    "mặt đứng: cửa có khung và đố, nhịp cửa đều, tầng phân biệt rõ qua gờ sàn hoặc phào",
    "vật liệu và màu: đúng màu được mô tả, có vân, không phải mặt phẳng trơn",
    "khớp với mô tả: những gì người dùng nói đều nhìn thấy được",
]

# Gemini đếm tầng trong ảnh hay sai (ca 05, 2026-12-11: chấm "mới 8 tầng thay vì 9" khi bản thiết kế đủ 9 tầng nổi,
# agent tin và thêm tầng 10). Số lượng do luật kiểm từ bản thiết kế; máy chấm ảnh chỉ chấm vẻ ngoài.
COUNTS_CHECKED = ("Số tầng, số căn, số phòng đã được máy kiểm đúng theo bản thiết kế: đừng đếm chúng trong ảnh, đừng "
                  "nhận xét hay đòi thêm, bớt tầng, căn, phòng. Chấm những gì mô tả đòi về vẻ ngoài (kiểu mái, màu, "
                  "ban công, mặt kính...).")

SYSTEM = (
    "Bạn là kiến trúc sư nhiều kinh nghiệm, chấm ảnh phối cảnh của một mô hình nhà do máy dựng tự động. "
    "Bạn nhận hai ảnh. Ảnh thứ nhất là ẢNH MỐC: một căn nhà khác cũng do máy này dựng, chủ dự án đã duyệt là đạt; "
    f"nó được {REFERENCE_SCORE:g}/10 ở bốn tiêu chí hình ảnh. Ảnh thứ hai là ảnh cần chấm. Chấm ảnh thứ hai SO VỚI ẢNH "
    f"MỐC: ngang mốc là {REFERENCE_SCORE:g}, đẹp hơn mốc thì trên {REFERENCE_SCORE:g} (10 là đẹp như ảnh phối cảnh của "
    f"văn phòng kiến trúc), kém hơn mốc thì dưới {REFERENCE_SCORE:g} (4 trở xuống là trông như hộp đơn giản). Không "
    "chấm ảnh mốc. Hai nhà có thể khác loại, khác cỡ: so độ chăm chút về hình khối, mái, mặt đứng, vật liệu, không so "
    "công năng. Chỉ chấm những gì thấy trong ảnh. Ghi nhận xét và việc cần sửa bằng tiếng Việt, ngắn, cụ thể (bộ phận "
    "nào, sửa thế nào)."
)

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "tieu_chi": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"ten": {"type": "string"}, "diem": {"type": "number"}, "nhan_xet": {"type": "string"}},
                "required": ["ten", "diem", "nhan_xet"],
            },
        },
        "can_sua": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["tieu_chi", "can_sua"],
}


def prompt(mo_ta: str, yeu_cau: dict[str, Any] | None) -> str:
    lines = ["Lời mô tả của người dùng:", mo_ta.strip(), ""]
    if yeu_cau and yeu_cau.get("chua_dung_duoc"):
        lines += ["Những thứ hệ thống CHƯA dựng được (không trừ điểm vì thiếu chúng):",
                  *(f"- {x}" for x in yeu_cau["chua_dung_duoc"]), ""]
    lines += [f"Chấm ẢNH THỨ HAI theo từng tiêu chí, thang 0–10 (được dùng số lẻ), ảnh mốc = {REFERENCE_SCORE:g} điểm. "
              f"Riêng tiêu chí khớp với mô tả: {REFERENCE_SCORE:g} là thấy đủ những gì mô tả đòi mà hệ thống dựng "
              "được.",
              *(f"- {c}" for c in CRITERIA),
              "", COUNTS_CHECKED,
              "", "Liệt kê trong can_sua các việc cụ thể nhất để ảnh đẹp hơn, việc quan trọng nhất trước."]
    return "\n".join(lines)


def review_image(model: Model, image: Path, mo_ta: str, yeu_cau: dict[str, Any] | None = None,
                 anh_moc: Path = DEFAULT_REFERENCE) -> dict[str, Any]:
    if not anh_moc.exists():
        raise AIError(f"Thiếu ảnh mốc {anh_moc}; tạo bằng: python scripts/make_reference_images.py")
    r = model.ask_json(SYSTEM, prompt(mo_ta, yeu_cau), SCHEMA, images=[str(anh_moc), str(image)])
    try:
        scores = [{"ten": str(t["ten"]), "diem": max(0.0, min(10.0, float(t["diem"]))),
                   "nhan_xet": str(t.get("nhan_xet", ""))} for t in r["tieu_chi"]]
    except (KeyError, TypeError, ValueError) as e:
        raise AIError(f"Trả lời chấm ảnh sai khuôn: {r}") from e
    if not scores:
        raise AIError("Trả lời chấm ảnh không có tiêu chí nào.")
    mean = round(sum(t["diem"] for t in scores) / len(scores), 2)
    return {"diem_chung": mean, "tieu_chi": scores, "can_sua": [str(x) for x in r.get("can_sua", [])][:8]}
