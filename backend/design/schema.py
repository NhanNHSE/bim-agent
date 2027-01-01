"""Khuôn mẫu bản thiết kế, phiên bản 1.

Bản thiết kế ghi **ý đồ**, không ghi hình học: phòng là hình chữ nhật trên mặt bằng, cửa gắn vào một cạnh
của phòng, mái gắn lên đỉnh một tầng. Tường, sàn, lỗ mở và hình học cấu kiện do `backend.building` suy ra.

Quy ước (xem ARCHITECTURE.md mục 5): đơn vị mét; x dọc mặt tiền, y từ mép đất giáp đường vào trong, z lên;
±0.00 là mặt sàn tầng 1. Khoá JSON viết tiếng Việt không dấu vì người dùng đọc được ở chế độ chuyên sâu.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

KHUON = "ban-thiet-ke/1"

Id = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]*$", max_length=40)]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=60)]
Canh = Literal["truoc", "sau", "trai", "phai"]
LoaiCongTrinh = Literal["nha_o", "truong_hoc", "chung_cu", "van_phong", "chua", "nha_xuong"]
BUILDING_TYPE_NAMES: dict[str, str] = {
    "nha_o": "nhà ở", "truong_hoc": "trường học", "chung_cu": "chung cư", "van_phong": "văn phòng", "chua": "chùa",
    "nha_xuong": "nhà xưởng",
}
# nhãn gắn trên kết quả của loại khác nhà ở (thiết kế mục 1); phần đã và chưa kiểm: rules/coverage.py
UNCHECKED_LABEL = "Chưa kiểm đủ quy chuẩn"
LoaiPhong = Literal[
    "khach", "an", "bep", "ngu", "wc", "thang", "sanh", "hanh_lang", "tho", "giat", "sinh_hoat",
    "lam_viec", "kho", "hoc", "can_ho", "thuong_mai", "thang_may", "de_xe", "van_phong", "ky_thuat", "xuong", "khac",
]
LanCan = Literal["con_tien", "song_thep", "tuong_lung", "kinh", "khong"]
RAILING_NAMES: dict[str, str] = {"con_tien": "con tiện", "song_thep": "song thép", "tuong_lung": "tường lửng",
                                 "kinh": "kính"}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class HCN(_Model):
    """Hình chữ nhật theo trục trên mặt bằng, đo bằng mét."""

    x: float = Field(description="x của cạnh trái")
    y: float = Field(description="y của cạnh trước (phía đường)")
    rong: float = Field(gt=0, description="kích thước theo trục x")
    sau: float = Field(gt=0, description="kích thước theo trục y")

    @property
    def x2(self) -> float:
        return self.x + self.rong

    @property
    def y2(self) -> float:
        return self.y + self.sau

    @property
    def area(self) -> float:
        return self.rong * self.sau

    @property
    def centre(self) -> tuple[float, float]:
        return (self.x + self.rong / 2, self.y + self.sau / 2)

    def contains(self, p: tuple[float, float]) -> bool:
        """Điểm nằm trong hình hoặc trên mép."""
        return self.x - 1e-6 <= p[0] <= self.x2 + 1e-6 and self.y - 1e-6 <= p[1] <= self.y2 + 1e-6


class KhuDat(_Model):
    rong_m: float = Field(gt=0, description="cạnh giáp đường (trục x)")
    dai_m: float = Field(gt=0, description="chiều sâu lô đất (trục y)")
    cot_san_m: float = Field(default=-0.45, le=0, ge=-1.5, description="cao độ mặt sân so với ±0.00")


class Tang(_Model):
    id: Id
    ten: str
    cao_m: float = Field(ge=2.6, le=12.0, description=(
        "chiều cao tầng, từ mặt sàn tới mặt sàn tầng trên; quá 6 m chỉ cho nhà xưởng"))
    giong_tang: Id | None = Field(
        default=None,
        description="tầng điển hình: ghi id của tầng mẫu thì tầng này nhận lại y nguyên phòng, cửa, ban công, cột "
                    "của tầng mẫu (id bản sao có dạng <id gốc>~<id tầng này>); khi đó KHÔNG viết phòng, cửa, ban "
                    "công, cột riêng cho tầng này. Tầng mẫu phải là tầng có phòng riêng và cùng khối nhà",
    )
    ham: bool = Field(
        default=False,
        description="tầng hầm (dưới ±0.00). Các tầng hầm đứng đầu danh sách tầng; ±0.00 là sàn tầng đầu tiên không "
                    "phải hầm. Tường bao tầng hầm là tường bê tông",
    )
    vat_lieu_tuong: str | None = Field(
        default=None,
        description="vật liệu riêng cho tường ngoài của tầng này (khoá trong bảng vật liệu, vd 'da_granite' cho tầng "
                    "1 thương mại ốp đá); bỏ trống là theo gói phong cách",
    )


class Khoi(_Model):
    """Khối nhà: một hình chữ nhật kéo thẳng đứng từ tầng `tu_tang` tới hết tầng `den_tang`.

    Khối thông tầng (`thong_tang`, vd lòng nhà xưởng): một không gian cao suốt từ tu_tang tới hết den_tang, không sàn
    và không dầm ở giữa; tường bao dựng liền một mạch. Phòng lát kín ở tầng tu_tang; các tầng trên của khối chỉ có
    phòng ở chỗ có sàn lửng, tức chỗ có một khối thường (không thông tầng) chồng lên trong lòng nó (vd khối văn phòng
    hai tầng trong góc xưởng).
    """

    id: Id
    hcn: HCN
    tu_tang: Id
    den_tang: Id
    luoi_cot_m: float | None = Field(
        default=None, ge=4.0, le=12.0,
        description="lưới cột đều cả hai phương (vd 8,4): khung đặt cột ở mọi giao điểm lưới, kể cả giữa sàn, dầm chạy "
                    "theo mọi đường lưới; khối chia đều sao cho nhịp không quá giá trị này. Bỏ trống: cột chỉ ở cạnh "
                    "khối, nhịp tối đa 4,5 m (nhà ở)",
    )
    nhip_x_m: list[Annotated[float, Field(ge=1.0, le=36.0)]] | None = Field(
        default=None, min_length=1,
        description="các nhịp cột theo trục x, từ cạnh trái sang (vd chùa 5 gian [3.3, 3.6, 3.9, 3.6, 3.3]; nhà xưởng "
                    "hai nhịp 30 m [30, 30]); tổng bằng bề rộng khối. Khung đặt cột ở mọi giao điểm với nhip_y_m, dầm "
                    "theo mọi đường. Nhịp quá 12 m chỉ dựng được với khung thép (gói cong_nghiep). Không dùng cùng "
                    "luoi_cot_m",
    )
    nhip_y_m: list[Annotated[float, Field(ge=1.0, le=36.0)]] | None = Field(
        default=None, min_length=1,
        description="các nhịp cột theo trục y, từ cạnh trước vào (vd hiên 2 m rồi lòng nhà [2.0, 3.2, 3.2, 2.0]; nhà "
                    "xưởng bước cột 8 m [8, 8, …]); tổng bằng chiều sâu khối",
    )
    thong_tang: bool = Field(
        default=False,
        description="khối thông tầng (lòng nhà xưởng, sảnh cao): một không gian cao suốt từ tu_tang tới hết den_tang, "
                    "không sàn, không dầm ở giữa. Phòng lát kín ở tu_tang; ở các tầng trên chỉ đặt phòng trong khối "
                    "thường chồng lên trong lòng nó (sàn lửng, vd văn phòng 2 tầng trong góc xưởng)",
    )
    cao_m: float | None = Field(
        default=None, ge=2.4, le=6.0,
        description="chiều cao riêng của khối một tầng đứng rời mọi khối khác (nhà bảo vệ, nhà để xe), từ mặt sàn tới "
                    "mặt sàn mái, thấp hơn chiều cao tầng; bỏ trống: cao bằng tầng",
    )
    nen_m: float | None = Field(
        default=None, ge=-1.5, le=0.0,
        description="cao độ mặt nền riêng so với ±0.00 của khối một tầng đứng rời mọi khối khác, vd nhà để xe có nền "
                    "gần mặt sân cho xe vào; bỏ trống: ±0.00",
    )

    @property
    def outbuilding(self) -> bool:
        """Nhà phụ đứng rời: có chiều cao hay cốt nền riêng."""
        return self.cao_m is not None or self.nen_m is not None


class Phong(_Model):
    """Phòng của một tầng. Các phòng lát kín mặt bằng tầng, đo tới mặt ngoài tường bao.

    Ranh giới giữa hai phòng thành tường ngăn, trừ khi hai phòng ghi nhau trong `mo_thong`.
    Phòng hở (`ho`, vd hành lang hở, hiên): các cạnh giáp ngoài trời không có tường bao.
    """

    id: Id
    ten: str
    tang: Id
    loai: LoaiPhong
    hcn: HCN
    mo_thong: list[Id] = Field(default_factory=list, description="các phòng thông với phòng này, không có tường")
    dt_yeu_cau_m2: float | None = Field(
        default=None, gt=0, le=1000,
        description="diện tích người dùng nêu cho phòng này (m², lọt lòng); chép đúng số trong mô tả, "
                    "không nêu thì bỏ trống",
    )
    ho: LanCan | None = Field(
        default=None,
        description="phòng hở (hành lang hở, hiên): các cạnh giáp ngoài trời KHÔNG xây tường, không đặt cửa; lộ ra "
                    "hàng cột khung. Giá trị là kiểu lan can ở các cạnh đó từ tầng 2 trở lên (tầng 1 đi thẳng ra "
                    "sân); 'khong' là không lan can. Bỏ trống là phòng kín",
    )


class Cua(_Model):
    """Cửa đi hoặc cửa sổ trên một cạnh của phòng. Cạnh đó phải có tường."""

    id: Id
    loai: Literal["cua_so", "cua_di"]
    mau: str = Field(description="mẫu trong thư viện cấu kiện, vd 'vom', 'chu_nhat'")
    phong: Id
    canh: Canh = Field(description="BẮT BUỘC với mọi cửa: cạnh nào của phòng `phong` chứa cửa (truoc: phía đường)")
    cach_m: float | None = Field(
        default=None, description="từ đầu cạnh (x nhỏ hoặc y nhỏ) tới tâm cửa; bỏ trống là giữa cạnh"
    )
    rong_m: float = Field(gt=0.3, le=8.0, description="cửa cuốn tới 8 m, mẫu khác tới 6 m")
    cao_m: float = Field(gt=0.3, le=7.0, description=(
        "tổng chiều cao, kể cả phần vòm; cửa cuốn tới 7 m, mẫu khác tới 5 m"))
    be_cua_m: float | None = Field(
        default=None, ge=0, description="cao bệ; bỏ trống: cửa sổ 0,9 m (mặt kính 'mat_kinh' 0), cửa đi 0"
    )

    @property
    def sill(self) -> float:
        if self.be_cua_m is not None:
            return self.be_cua_m
        return 0.9 if self.loai == "cua_so" and self.mau != "mat_kinh" else 0.0


class Cot(_Model):
    """Cột đứng trên sàn tầng `tang`, cao tới mặt dưới sàn tầng trên."""

    id: Id
    mau: Literal["tron_tan_co_dien", "vuong", "go"] = Field(
        default="tron_tan_co_dien", description="go: cột gỗ tròn kê chân tảng đá (chùa, đình)")
    x: float
    y: float
    tang: Id
    duong_kinh_m: float = Field(default=0.32, ge=0.15, le=1.0, description="đường kính cột tròn, hoặc cạnh cột vuông")


class BanCong(_Model):
    """Ban công, hiên, sảnh hoặc sân thượng: sàn ngoài trời ở cao độ sàn tầng `tang`.

    `co_san = False` khi đã có sàn bên dưới (vd sân thượng trên mái bằng của khối thấp hơn).
    `canh_lan_can` bỏ trống: lan can chạy theo mọi cạnh không giáp nhà.
    """

    id: Id
    ten: str
    tang: Id
    hcn: HCN
    lan_can: LanCan = "con_tien"
    canh_lan_can: list[Canh] | None = None
    co_san: bool = True


class Mai(_Model):
    """Mái đặt lên đỉnh tầng `tren_tang`. `hcn` là mép ngoài tường đỡ mái (mái chóp, mái cong: chưa tính vươn).

    Mái cong (`kieu = "cong"`, chùa, đình): bốn mái võng nhẹ, bốn góc cong vút có đầu đao, bờ nóc và bờ dải nổi.
    Góc mái nằm dưới một mái khác (chỗ hai toà nối nhau) thì không cong, không có đầu đao. `chong_diem`: mái hai
    tầng — tầng mái dưới bao quanh, cổ diêm gỗ cao `co_diem_m` trên hình chữ nhật lùi vào `lui_m` từ mép tường,
    tầng mái trên phủ hình chữ nhật đó.

    Mái tôn (`kieu = "ton"`, nhà xưởng): hai mái dốc thấp (3–15°, dốc 10 % ≈ 5,7°), nóc chạy dọc cạnh dài của `hcn`,
    tam giác đầu hồi ốp tôn; tôn sóng trên xà gồ thép cách nhau `xa_go_m`, kèo thép chữ I trên mỗi hàng cột ngang.
    `cua_troi`: mái trời nâng cao dọc nóc, hai bên là lá chớp thông gió, rộng `cua_troi_rong_m`.

    Mái bằng (`kieu = "bang"`): lớp chống thấm trên sàn mái và tường chắn mái (hay lan can kính) chạy theo mép ngoài;
    không chạy dọc chỗ tựa vào khối cao hơn (vd tum thang) hay giữa hai mái bằng liền nhau. `vuon`: thảm cỏ giữa mái,
    lối đi lát quanh mép và quanh khối đứng trên mái, bồn cây bụi dọc mép thảm cỏ.
    """

    id: Id
    kieu: Literal["chop", "bang", "cong", "ton"] = "chop"
    hcn: HCN
    tren_tang: Id
    doc_deg: float = Field(default=30.0, ge=3.0, le=50.0, description=(
        "độ dốc (độ): mái chóp, mái cong 15–50; mái tôn 3–15 (dốc 10 % ≈ 5,7°)"))
    vuon_m: float = Field(default=0.8, ge=0.0, le=2.0, description="độ vươn mái chóp, mái cong, mái tôn")
    tuong_chan_m: float = Field(default=1.1, ge=0.0, le=1.5, description=(
        "mái bằng: cao tường chắn mái; 0 là không có. Mái có vườn của chung cư: từ 1,4 m"))
    vuon: bool = Field(default=False, description="mái bằng: sân vườn trên mái (thảm cỏ, bồn cây, lối đi quanh mép)")
    lan_can: Literal["tuong", "kinh"] = Field(default="tuong", description=(
        "mái bằng: mép mái là tường chắn mái (tuong) hay lan can kính (kinh, cao 1,1 m; chung cư 1,4 m)"))
    chong_diem: bool = Field(default=False, description="mái cong: mái hai tầng (chồng diêm)")
    lui_m: float = Field(default=2.0, ge=1.0, le=5.0,
                         description="mái chồng diêm: cổ diêm lùi vào từ mép tường bao nhiêu mét, mọi phía")
    co_diem_m: float = Field(default=1.0, ge=0.5, le=2.5, description=(
        "mái chồng diêm: chiều cao cổ diêm lộ ra, từ đỉnh tầng mái dưới tới mép tầng mái trên"))
    cua_troi: bool = Field(default=False, description="mái tôn: cửa trời (mái trời nâng cao, lá chớp) dọc nóc")
    cua_troi_rong_m: float = Field(default=3.0, ge=1.5, le=6.0, description="mái tôn: bề rộng cửa trời")
    xa_go_m: float = Field(default=1.5, ge=1.0, le=2.0, description="mái tôn: khoảng cách xà gồ theo mặt dốc")


class Bac(_Model):
    """Bậc tam cấp từ sân lên ±0.00. `huong_xuong`: phía bậc đi xuống."""

    id: Id
    hcn: HCN
    huong_xuong: Canh


class DocXe(_Model):
    """Dốc xe thẳng xuống tầng hầm `tang`, nằm ngoài nhà: đầu cao ở cốt sân, đầu thấp (phía `huong_xuong`) chạm
    tường bao của tầng hầm, ở đó khoét cửa cho xe vào."""

    id: Id
    hcn: HCN
    huong_xuong: Canh = Field(description="phía đầu thấp của dốc, chạm tường hầm")
    tang: Id = Field(description="tầng hầm mà dốc đi xuống")


class VachKinh(_Model):
    """Vách kính treo trên mặt `canh` của khối `khoi`, từ tầng `tu_tang` tới hết tầng `den_tang`: thay tường bao ở mặt
    đó bằng khung nhôm (đố dọc cách nhau `o_rong_m`, đố ngang ở mỗi tầng) và tấm kính; đầu sàn mỗi tầng che bằng băng
    kính mờ. Cửa đi trên mặt này lắp thẳng vào vách; không đặt cửa sổ ở mặt có vách kính."""

    id: Id
    khoi: Id
    canh: Canh
    tu_tang: Id | None = Field(default=None, description="bỏ trống: từ tầng thấp nhất (không phải hầm) của khối")
    den_tang: Id | None = Field(default=None, description="bỏ trống: tới tầng cao nhất của khối")
    o_rong_m: float = Field(default=1.5, ge=0.8, le=3.0, description="khoảng cách giữa hai đố dọc")


class Lam(_Model):
    """Lam che nắng dọc bằng nhôm trên mặt `canh` của khối `khoi`, chạy suốt từ chân tầng `tu_tang` tới đỉnh tầng
    `den_tang`, nhô ra ngoài mặt nhà `sau_m`."""

    id: Id
    khoi: Id
    canh: Canh
    tu_tang: Id | None = Field(default=None, description="bỏ trống: từ tầng thấp nhất (không phải hầm) của khối")
    den_tang: Id | None = Field(default=None, description="bỏ trống: tới tầng cao nhất của khối")
    buoc_m: float = Field(default=0.6, ge=0.3, le=2.0, description="khoảng cách giữa hai lam")
    sau_m: float = Field(default=0.35, ge=0.1, le=0.8, description="bề sâu lam, nhô ra khỏi mặt nhà")


class CauTruc(_Model):
    """Cầu trục chạy dọc một nhịp của khối nhà xưởng: hai dầm ray thép chữ I trên vai cột dọc hai hàng cột của nhịp,
    cầu trục dầm hộp có palăng đặt giữa xưởng."""

    id: Id
    khoi: Id
    nhip: int = Field(default=1, ge=1, description=(
        "số thứ tự nhịp theo cạnh ngắn của khối, đếm từ 1 ở cạnh trái (khối dài theo y) hoặc cạnh trước (khối dài "
        "theo x)"))
    tai_trong_t: float = Field(default=5.0, ge=1.0, le=50.0, description="sức nâng (tấn)")
    cao_ray_m: float = Field(default=7.0, ge=3.0, le=15.0, description="cao độ mặt ray so với ±0.00")


class PhongCach(_Model):
    goi: str = Field(default="tan_co_dien", description="tên gói phong cách trong thư viện")
    vat_lieu: dict[str, str] = Field(
        default_factory=dict, description="đổi vật liệu theo vai trò, vd {'mai': 'ngoi_nau_do'}"
    )


class BanThietKe(_Model):
    khuon: Literal["ban-thiet-ke/1"] = KHUON
    ten: Slug = Field(description="tên ngắn, dùng làm tên thư mục kết quả")
    tieu_de: str
    loai_cong_trinh: LoaiCongTrinh = Field(
        default="nha_o",
        description="loại công trình, quyết định bộ luật kiểm tra: nhà ở theo TCVN 13967; loại khác theo QCVN 06 "
                    "(lối ra, thoát nạn), kết cấu sơ bộ và quy chuẩn riêng (chung cư QCVN 04, trường tiểu học TCVN "
                    "8793, nhà xưởng TCVN 4604); loại khác nhà ở thì kết quả ghi 'chưa kiểm đủ quy chuẩn' kèm phần "
                    "chưa kiểm",
    )
    cap_hoc: Literal["tieu_hoc", "thcs", "thpt"] | None = Field(
        default=None,
        description="trường học: cấp học (tieu_hoc: tiểu học, thcs: trung học cơ sở, thpt: trung học phổ thông); "
                    "loại công trình khác bỏ trống",
    )
    so_cong_nhan: int | None = Field(
        default=None, ge=1, le=100000,
        description="nhà xưởng: số công nhân đông nhất trong một ca, chép đúng số trong mô tả; không nêu thì bỏ trống",
    )
    mo_ta: str = Field(default="", description="lời mô tả gốc của người dùng")
    khu_dat: KhuDat
    phong_cach: PhongCach = Field(default_factory=PhongCach)
    tang: list[Tang] = Field(min_length=1, description="từ dưới lên")
    khoi: list[Khoi] = Field(min_length=1)
    phong: list[Phong] = Field(min_length=1)
    cua: list[Cua] = Field(default_factory=list)
    cot: list[Cot] = Field(default_factory=list)
    ban_cong: list[BanCong] = Field(default_factory=list)
    mai: list[Mai] = Field(default_factory=list)
    bac: list[Bac] = Field(default_factory=list)
    doc_xe: list[DocXe] = Field(default_factory=list)
    vach_kinh: list[VachKinh] = Field(default_factory=list)
    lam: list[Lam] = Field(default_factory=list)
    cau_truc: list[CauTruc] = Field(default_factory=list)
    gia_dinh: list[str] = Field(default_factory=list, description="những điều tự quyết vì mô tả không nói tới")

    def storey_index(self, tang_id: str) -> int:
        return [t.id for t in self.tang].index(tang_id)

    def face_storeys(self, item: VachKinh | Lam) -> list[str]:
        """Các tầng mà vách kính / lam chạy qua (bỏ trống tu_tang, den_tang thì theo khối, trừ tầng hầm)."""
        order = [t.id for t in self.tang]
        k = next((k for k in self.khoi if k.id == item.khoi), None)
        refs = [k.tu_tang, k.den_tang] if k else []
        refs += [x for x in (item.tu_tang, item.den_tang) if x is not None]
        if k is None or any(x not in order for x in refs):
            return []
        lo, hi = order.index(k.tu_tang), order.index(k.den_tang)
        lo = max(lo, self.ground_index) if item.tu_tang is None else order.index(item.tu_tang)
        hi = hi if item.den_tang is None else order.index(item.den_tang)
        return order[lo:hi + 1]

    @property
    def ground_index(self) -> int:
        """Chỉ số của tầng 1 (tầng đầu tiên không phải hầm; sàn ở ±0.00)."""
        return next((i for i, t in enumerate(self.tang) if not t.ham), 0)

    @property
    def tang_1(self) -> str:
        """Id của tầng 1."""
        return self.tang[self.ground_index].id

    def _below_zero(self) -> float:
        return sum(t.cao_m for t in self.tang[: self.ground_index])

    def low_block(self, tang_id: str, at: tuple[float, float] | None) -> Khoi | None:
        """Khối đứng rời có chiều cao hay cốt nền riêng, ở chỗ `at` trên mặt bằng tầng đó."""
        if at is None:
            return None
        return next((k for k in self.khoi if k.outbuilding and k.tu_tang == tang_id and k.hcn.contains(at)), None)

    def elevation(self, tang_id: str, at: tuple[float, float] | None = None) -> float:
        """Cao độ mặt sàn của tầng (tầng hầm âm). `at`: một điểm trên mặt bằng; nằm trong khối có cốt nền riêng thì là
        nền của khối đó."""
        low = self.low_block(tang_id, at)
        if low is not None and low.nen_m is not None:
            return low.nen_m
        i = self.storey_index(tang_id)
        return round(sum(t.cao_m for t in self.tang[:i]) - self._below_zero(), 6)

    def top(self, tang_id: str, at: tuple[float, float] | None = None) -> float:
        """Cao độ mặt sàn tầng trên (đỉnh tầng này). `at`: một điểm trên mặt bằng; nằm trong khối có chiều cao riêng
        thì là đỉnh của khối đó."""
        low = self.low_block(tang_id, at)
        if low is not None and low.cao_m is not None:
            return round(self.elevation(tang_id, at) + low.cao_m, 6)
        i = self.storey_index(tang_id)
        return round(sum(t.cao_m for t in self.tang[: i + 1]) - self._below_zero(), 6)
