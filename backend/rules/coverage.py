"""Phạm vi kiểm tra theo loại công trình: bộ luật đã kiểm theo văn bản nào, phần nào chưa kiểm.

Nhà ở là loại bản đầu cam kết (thiết kế mục 1) nên không mang nhãn. Loại khác mang nhãn `UNCHECKED_LABEL` kèm đoạn
"Đã kiểm: …. Chưa kiểm: …." ở màn kết quả, báo cáo và kiem-tra.txt; khung tên bản vẽ chỉ ghi nhãn. Mỗi mục "đã kiểm"
ghi tiền tố khoá nguồn (sources.json) mà nó nói tới; test đối chiếu với các luật thật sự chạy cho loại đó, để chữ không
lệch khỏi bộ luật.
"""

from __future__ import annotations

from dataclasses import dataclass

from backend.design.schema import BanThietKe


@dataclass(frozen=True)
class Topic:
    chu: str
    nguon: tuple[str, ...]  # tiền tố khoá nguồn của các luật mà mục này nói tới


EGRESS = Topic("số và kích thước lối ra, hành lang, cầu thang thoát nạn (vế, chiếu thang, cánh cửa mở vào buồng thang, "
               "khoảng trống trên đầu), khoảng cách thoát nạn, chiều cao PCCC (QCVN 06:2022 chương 3 và phụ lục G, H)",
               ("qcvn06_",))
EGRESS_PAGODA = Topic("số và kích thước lối ra, hành lang, cầu thang thoát nạn (QCVN 06:2022 chương 3)", ("qcvn06_",))
SPACING = Topic("khoảng cách chống cháy lan giữa các nhà trên cùng khu đất (QCVN 06:2022 phụ lục E)", ("qcvn06_e",))
STRUCTURE = Topic("kết cấu sơ bộ: nhịp dầm, ô sàn, cột không có cột đỡ, cửa cắt qua dầm hay đè lên cột",
                  ("so_bo_ket_cau", "nguyen_tac"))
COMMON = Topic("lối đi tới mọi phòng, cửa vào buồng thang, ranh đất, mái, diện tích người dùng nêu, mô hình IFC",
               ("nguyen_tac", "yeu_cau_nguoi_dung", "ifc4"))

CHECKED_BY_TYPE: dict[str, tuple[Topic, ...]] = {
    "chung_cu": (Topic("nhà chung cư theo QCVN 04:2021: diện tích căn hộ và phòng ngủ, chiều cao thông thủy, cửa sổ "
                       "cứu nạn, lan can 1,4 m, thang máy", ("qcvn04_",)),),
    "nha_xuong": (Topic("nhà sản xuất theo TCVN 4604:2012: chiều cao từ nền tới đáy kèo, chiều dài cửa trời",
                        ("tcvn4604_",)),),
    "tieu_hoc": (Topic("trường tiểu học theo TCVN 8793:2011: số tầng, chiều cao thông thủy, hành lang, cầu thang, "
                       "phòng học ở tầng hầm, bề rộng, diện tích và cửa phòng học", ("tcvn8793_",)),),
    "trung_hoc": (Topic("số tầng trường trung học (TCVN 8794:2011 mục 4.2.4)", ("tcvn8794_",)),),
}

UNCHECKED_COMMON = (
    "QCVN 06:2022 chương 2, 4, 5, 6: bậc chịu lửa, ngăn cháy lan trong nhà và tới khu đất bên cạnh, cấp nước "
    "chữa cháy, chữa cháy và cứu nạn",
    "phần còn lại của QCVN 06:2022 chương 3: chiều mở cửa (3.2.10), buồng thang bộ và chống khói, vật liệu (3.5)",
    "mật độ xây dựng và khoảng lùi theo quy hoạch (QCVN 01:2021)",
    "lối tiếp cận cho người khuyết tật",
    "tính toán kết cấu và móng (mới kiểm sơ bộ kích thước), độ đua ban công",
)

UNCHECKED_BY_TYPE: dict[str, tuple[str, ...]] = {
    "chung_cu": ("lan can chắn cửa sổ có bậu thấp hơn 1,4 m",
                 "các phòng bên trong căn hộ (mỗi căn dựng thành một không gian)", "thang máy chở băng ca"),
    "van_phong": ("yêu cầu thiết kế riêng của nhà văn phòng (bộ luật chưa có tiêu chuẩn cho loại này)",),
    "nha_xuong": ("hạng nguy hiểm cháy: khi tính thoát nạn giả định hạng C",
                  "giới hạn chiều cao PCCC của nhà sản xuất (QCVN 06 phụ lục H.3)",
                  "kèo mái thép, cầu trục, bước cột và các yêu cầu còn lại của TCVN 4604:2012"),
    "chua": ("khoảng cách thoát nạn và chiều cao PCCC: chùa chưa xếp được nhóm nguy hiểm cháy theo công năng",),
    "truong_hoc": ("chưa ghi cấp học (cap_hoc) nên chưa kiểm TCVN 8793:2011 (tiểu học), TCVN 8794:2011 (trung học)",),
    "tieu_hoc": ("lan can cầu thang, số cánh và chiều mở cửa phòng học, phòng học lớp 1 ở tầng trên cùng, phòng phục "
                 "vụ học tập (TCVN 8793:2011)",),
    "trung_hoc": ("TCVN 8794:2011 mục 5: phòng học, hành lang, cầu thang",),
}


def _type_key(loai: str, cap_hoc: str | None) -> str:
    """Khoá tra bảng riêng: trường học tách theo cấp học (chưa ghi thì giữ 'truong_hoc')."""
    if loai != "truong_hoc" or cap_hoc is None:
        return loai
    return "tieu_hoc" if cap_hoc == "tieu_hoc" else "trung_hoc"


def checked_topics(loai: str, cap_hoc: str | None = None) -> list[Topic]:
    """Các mục đã kiểm cho một loại khác nhà ở."""
    return [EGRESS_PAGODA if loai == "chua" else EGRESS, SPACING, STRUCTURE, COMMON,
            *CHECKED_BY_TYPE.get(_type_key(loai, cap_hoc), ())]


def unchecked_topics(loai: str, cap_hoc: str | None = None) -> list[str]:
    """Các mục chưa kiểm: phần chung của mọi loại khác nhà ở, rồi phần riêng của loại."""
    return [*UNCHECKED_COMMON, *UNCHECKED_BY_TYPE.get(_type_key(loai, cap_hoc), ())]


def unchecked_note(loai: str, cap_hoc: str | None = None) -> str | None:
    """Đoạn giải thích đi kèm nhãn `UNCHECKED_LABEL`, hoặc None với nhà ở."""
    if loai == "nha_o":
        return None
    da = "; ".join(m.chu for m in checked_topics(loai, cap_hoc))
    chua = "; ".join(unchecked_topics(loai, cap_hoc))
    return f"Đã kiểm: {da}. Chưa kiểm: {chua}. Cần kiến trúc sư và kỹ sư kiểm phần chưa kiểm."


def unchecked_note_for(bt: BanThietKe) -> str | None:
    return unchecked_note(bt.loai_cong_trinh, bt.cap_hoc)
