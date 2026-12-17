"""Phạm vi kiểm tra theo loại công trình (luật bước 5): bộ luật đã kiểm theo văn bản nào, phần nào chưa kiểm.

Nhà ở là loại bản đầu cam kết (thiết kế mục 1) nên không mang nhãn. Loại khác mang nhãn `NHAN_CHUA_KIEM` kèm đoạn
"Đã kiểm: …. Chưa kiểm: …." ở màn kết quả, báo cáo và kiem-tra.txt; khung tên bản vẽ chỉ ghi nhãn. Mỗi mục "đã kiểm"
ghi tiền tố khoá nguồn (nguon.json) mà nó nói tới; test đối chiếu với các luật thật sự chạy cho loại đó, để chữ không
lệch khỏi bộ luật.
"""

from __future__ import annotations

from dataclasses import dataclass

from bim_agent.design.schema import BanThietKe


@dataclass(frozen=True)
class Muc:
    chu: str
    nguon: tuple[str, ...]  # tiền tố khoá nguồn của các luật mà mục này nói tới


THOAT_NAN = Muc("số và kích thước lối ra, hành lang, cầu thang thoát nạn, khoảng cách thoát nạn, chiều cao PCCC "
                "(QCVN 06:2022 chương 3 và phụ lục G, H)", ("qcvn06_",))
THOAT_NAN_CHUA = Muc("số và kích thước lối ra, hành lang, cầu thang thoát nạn (QCVN 06:2022 chương 3)", ("qcvn06_",))
KET_CAU = Muc("kết cấu sơ bộ: nhịp dầm, ô sàn, cột không có cột đỡ, cửa cắt qua dầm hay đè lên cột",
              ("so_bo_ket_cau", "nguyen_tac"))
CHUNG = Muc("lối đi tới mọi phòng, ranh đất, mái, diện tích người dùng nêu, mô hình IFC",
            ("nguyen_tac", "yeu_cau_nguoi_dung", "ifc4"))

DA_KIEM_RIENG: dict[str, tuple[Muc, ...]] = {
    "chung_cu": (Muc("nhà chung cư theo QCVN 04:2021: diện tích căn hộ và phòng ngủ, chiều cao thông thủy, cửa sổ "
                     "cứu nạn, lan can 1,4 m, thang máy", ("qcvn04_",)),),
    "nha_xuong": (Muc("nhà sản xuất theo TCVN 4604:2012: chiều cao từ nền tới đáy kèo, chiều dài cửa trời",
                      ("tcvn4604_",)),),
    "tieu_hoc": (Muc("trường tiểu học theo TCVN 8793:2011: số tầng, chiều cao thông thủy, hành lang, cầu thang, phòng "
                     "học ở tầng hầm, bề rộng, diện tích và cửa phòng học", ("tcvn8793_",)),),
    "trung_hoc": (Muc("số tầng trường trung học (TCVN 8794:2011 mục 4.2.4)", ("tcvn8794_",)),),
}

CHUA_KIEM_CHUNG = (
    "QCVN 06:2022 chương 2, 4, 5, 6: bậc chịu lửa, ngăn cháy lan, cấp nước chữa cháy, chữa cháy và cứu nạn",
    "phần còn lại của QCVN 06:2022 chương 3: chiều mở cửa (3.2.10), buồng thang bộ và chống khói, vật liệu (3.5)",
    "mật độ xây dựng và khoảng lùi theo quy hoạch (QCVN 01:2021)",
    "lối tiếp cận cho người khuyết tật",
    "tính toán kết cấu và móng (mới kiểm sơ bộ kích thước), độ đua ban công",
)

CHUA_KIEM_RIENG: dict[str, tuple[str, ...]] = {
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


def _khoa(loai: str, cap_hoc: str | None) -> str:
    """Khoá tra bảng riêng: trường học tách theo cấp học (chưa ghi thì giữ 'truong_hoc')."""
    if loai != "truong_hoc" or cap_hoc is None:
        return loai
    return "tieu_hoc" if cap_hoc == "tieu_hoc" else "trung_hoc"


def da_kiem(loai: str, cap_hoc: str | None = None) -> list[Muc]:
    """Các mục đã kiểm cho một loại khác nhà ở."""
    return [THOAT_NAN_CHUA if loai == "chua" else THOAT_NAN, KET_CAU, CHUNG,
            *DA_KIEM_RIENG.get(_khoa(loai, cap_hoc), ())]


def chua_kiem_ds(loai: str, cap_hoc: str | None = None) -> list[str]:
    """Các mục chưa kiểm: phần chung của mọi loại khác nhà ở, rồi phần riêng của loại."""
    return [*CHUA_KIEM_CHUNG, *CHUA_KIEM_RIENG.get(_khoa(loai, cap_hoc), ())]


def chua_kiem(loai: str, cap_hoc: str | None = None) -> str | None:
    """Đoạn giải thích đi kèm nhãn `NHAN_CHUA_KIEM`, hoặc None với nhà ở."""
    if loai == "nha_o":
        return None
    da = "; ".join(m.chu for m in da_kiem(loai, cap_hoc))
    chua = "; ".join(chua_kiem_ds(loai, cap_hoc))
    return f"Đã kiểm: {da}. Chưa kiểm: {chua}. Cần kiến trúc sư và kỹ sư kiểm phần chưa kiểm."


def chua_kiem_cho(bt: BanThietKe) -> str | None:
    return chua_kiem(bt.loai_cong_trinh, bt.cap_hoc)
