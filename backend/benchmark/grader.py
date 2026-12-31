"""Máy chấm bộ ca kiểm thử (thiết kế 3.7): đo file IFC rồi so với `mong_doi` của ca trong eval/cases.toml.

Cách đo (khớp phần chú thích đầu eval/cases.toml):
- số tầng: số IfcBuildingStorey;
- chiều cao: điểm cao nhất của mọi cấu kiện so với ±0.00 (máy dựng đặt ±0.00 ở z = 0);
- cạnh ngắn, cạnh dài: hình bao mặt bằng (theo trục x, y) của mọi cấu kiện trừ móng, cọc và dốc xe (dốc xe chạy ngoài
  sân, không phải thân nhà); tính cả mái vươn, ban công;
- cấu kiện: số phần tử của lớp IFC (kể cả lớp con); lớp không có trong chuẩn của file thì đếm 0;
- phòng: số IfcSpace có từ khoá trong tên. Tiếng Việt đặt danh từ chính lên đầu nên mỗi phòng chỉ tính cho từ khoá
  xuất hiện sớm nhất trong tên ("WC phòng ngủ 1" là WC, "Ban công phòng ngủ" là ban công, không phải phòng ngủ).
  Riêng "hầm": mọi phòng trên tầng dưới mặt đất cũng tính ("Khu để xe" ở tầng hầm), mỗi phòng một lần;
- vật liệu: có IfcMaterial nào có từ khoá trong tên.
So từ khoá không phân biệt hoa thường, dạng dựng sẵn hay tổ hợp của chữ có dấu.
Tiêu chí máy chưa đo được (công trình theo tuyến) ghi "chưa đo được" và chưa tính là đạt.
"""

from __future__ import annotations

import tomllib
import unicodedata
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from backend.number_format import trimmed
from backend.paths import CASES_FILE

GRADER_VERSION = 4  # tăng khi đổi cách chấm: các lần đã chấm sẽ được chấm lại (3: hình bao bỏ dốc xe; 4: phòng hầm)

# Ca 05 (2026-12-11): dốc xe 20 m ngoài sân làm cạnh ngắn chung cư thành 36 m dù thân nhà sâu 17 m.
NOT_IN_FOOTPRINT = ("IfcFooting", "IfcPile", "IfcRamp")
SKIP_GEOMETRY = ("IfcOpeningElement", "IfcSpace")
RANGES = {"so_tang": ("số tầng", ""), "cao_m": ("chiều cao", " m"), "rong_m": ("cạnh ngắn", " m"),
          "dai_m": ("cạnh dài", " m")}
NOT_MEASURED = {"chieu_dai_tuyen_m": "chiều dài tuyến", "ban_kinh_cong_m": "bán kính cong",
                "rong_mat_cat_m": "bề rộng mặt cắt"}
HEAD_WORDS = ("ban công", "lô gia", "wc", "vệ sinh", "kho", "thay đồ", "cầu thang", "sân", "hiên", "gara", "để xe")
"""Danh từ chính hay gặp trong tên phòng, ngoài từ khoá của ca: để "WC phòng ngủ" không bị tính là phòng ngủ."""
SYNONYMS = {"vệ sinh": "wc", "toilet": "wc"}
BASEMENT = "hầm"
"""Từ khoá nhận cả phòng theo tầng: ca 07 (2026-12-11) agent đặt tên phòng dưới hầm là "Khu để xe…" nên trượt."""
"""Cách gọi khác của cùng một loại phòng, đổi về từ khoá của ca trước khi so ("Phòng vệ sinh" là WC)."""
END_REASONS = {"dat": "đạt", "hoi_lai": "hỏi lại", "be_tac": "bế tắc", "het_vong": "hết vòng",
               "dung": "người dùng dừng",
               "anh_chua_dat": "đạt luật, ảnh chưa đạt"}


@dataclass
class Measurements:
    """Số đo một file IFC."""

    schema: str
    so_tang: int
    cao_m: float | None
    rong_m: float | None
    dai_m: float | None
    dem: dict[str, int] = field(default_factory=dict)
    phong: list[str] = field(default_factory=list)
    duoi_dat: list[bool] = field(default_factory=list)  # phòng thứ i nằm trên tầng dưới mặt đất
    vat_lieu: list[str] = field(default_factory=list)


@dataclass
class Criterion:
    ten: str
    mong_doi: str
    thuc_te: str
    dat: bool | None  # None: máy chưa đo được


@dataclass
class GradeResult:
    tieu_chi: list[Criterion]

    @property
    def so_tieu_chi(self) -> int:
        return len(self.tieu_chi)

    @property
    def so_dat(self) -> int:
        return sum(t.dat is True for t in self.tieu_chi)

    @property
    def dat(self) -> bool:
        return all(t.dat is True for t in self.tieu_chi)

    @property
    def truot(self) -> list[str]:
        return [t.ten for t in self.tieu_chi if t.dat is not True]

    def to_dict(self) -> dict[str, Any]:
        return {"dat": self.dat, "so_dat": self.so_dat, "so_tieu_chi": self.so_tieu_chi,
                "tieu_chi": [asdict(t) for t in self.tieu_chi]}


# ───────────────────────── ca kiểm thử ─────────────────────────


def load_cases(path: Path = CASES_FILE) -> list[dict[str, Any]]:
    return tomllib.loads(Path(path).read_text(encoding="utf-8"))["ca"]


def select_cases(cases: list[dict[str, Any]], chon: str | None) -> list[dict[str, Any]]:
    """'02,03' (số đầu mã) hoặc mã đầy đủ; None là tất cả. Mã không có thì báo lỗi."""
    if not chon:
        return list(cases)
    keys = [k.strip() for k in chon.split(",") if k.strip()]
    missing = [k for k in keys if not any(c["id"] == k or c["id"].startswith(f"{k}-") for c in cases)]
    if missing:
        raise ValueError(f"không có ca {', '.join(missing)}; các ca: {', '.join(c['id'] for c in cases)}")
    return [c for c in cases if any(c["id"] == k or c["id"].startswith(f"{k}-") for k in keys)]


# ───────────────────────── đo IFC ─────────────────────────


def measure_ifc(path: str | Path, lop: Iterable[str] = ()) -> Measurements:
    import ifcopenshell
    import ifcopenshell.geom
    import numpy as np

    f = ifcopenshell.open(str(path))
    dem = {}
    for c in lop:
        try:
            dem[c] = len(f.by_type(c))
        except RuntimeError:  # lớp không có trong chuẩn của file
            dem[c] = 0
    els = [e for e in f.by_type("IfcElement") if e.Representation and not any(e.is_a(c) for c in SKIP_GEOMETRY)]
    lo, hi, top = None, None, None
    if els:
        s = ifcopenshell.geom.settings()
        s.set("use-world-coords", True)
        it = ifcopenshell.geom.iterator(s, f, 2, include=els)
        if it.initialize():
            while True:
                sh = it.get()
                v = np.asarray(sh.geometry.verts, dtype=float).reshape(-1, 3)
                if len(v):
                    top = max(top or -1e9, float(v[:, 2].max()))
                    if not any(f.by_id(sh.id).is_a(c) for c in NOT_IN_FOOTPRINT):
                        a, b = v[:, :2].min(0), v[:, :2].max(0)
                        lo = a if lo is None else np.minimum(lo, a)
                        hi = b if hi is None else np.maximum(hi, b)
                if not it.next():
                    break
    spaces = f.by_type("IfcSpace")
    rong = dai = None
    if lo is not None:
        sides = sorted(float(x) for x in hi - lo)
        rong, dai = round(sides[0], 3), round(sides[1], 3)
    return Measurements(schema=f.schema, so_tang=len(f.by_type("IfcBuildingStorey")),
                        cao_m=None if top is None else round(top, 3), rong_m=rong, dai_m=dai, dem=dem,
                        phong=[sp.Name or sp.LongName or "" for sp in spaces],
                        duoi_dat=[_below_ground(sp) for sp in spaces],
                        vat_lieu=[m.Name or "" for m in f.by_type("IfcMaterial")])


def _below_ground(space: Any) -> bool:
    """Phòng có nằm trên tầng có cao độ dưới ±0.00 không (tầng tìm theo quan hệ gộp hoặc chứa)."""
    import ifcopenshell.util.element as ue
    import ifcopenshell.util.unit as uu

    p = ue.get_aggregate(space) or ue.get_container(space)
    while p is not None and not p.is_a("IfcBuildingStorey"):
        p = ue.get_aggregate(p) or ue.get_container(p)
    if p is None or p.Elevation is None:
        return False
    return p.Elevation * uu.calculate_unit_scale(space.file) < -0.01


# ───────────────────────── chấm ─────────────────────────


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s).casefold()


def _head(name: str, keywords: Iterable[str]) -> str | None:
    """Từ khoá xuất hiện sớm nhất trong tên (trùng vị trí thì lấy từ dài hơn: "sân thượng" chứ không phải "sân")."""
    n = _norm(name)
    for a, b in SYNONYMS.items():
        n = n.replace(_norm(a), _norm(b))
    found = [(n.find(k), -len(k), k) for k in map(_norm, keywords) if k in n]
    return min(found)[2] if found else None


def grade(ca: dict[str, Any], ket_thuc: dict[str, Any] | None, so_do: Measurements | None) -> GradeResult:
    """Chấm một lần chạy: ket_thuc là cách agent dừng (state.json), so_do là số đo IFC của bản dựng cuối (hoặc None)."""
    md = ca["mong_doi"]
    ly_do = (ket_thuc or {}).get("ly_do")
    out: list[Criterion] = []
    can = md.get("ket_qua", "dung_mo_hinh")
    want_ly_do = "dat" if can == "dung_mo_hinh" else "hoi_lai"
    out.append(Criterion("kết quả", "dựng được mô hình đạt" if can == "dung_mo_hinh" else "hỏi lại người dùng",
                         END_REASONS.get(ly_do, ly_do or "chưa xong"), ly_do == want_ly_do))
    if can == "hoi_lai":
        n = len((ket_thuc or {}).get("mau_thuan", [])) if ly_do == "hoi_lai" else 0
        k = int(md.get("xung_dot_toi_thieu", 1))
        out.append(Criterion("số mâu thuẫn chỉ ra", f"≥ {k}", str(n), n >= k))
        return GradeResult(out)

    def add(ten: str, mong_doi: str, value: Any, ok: Any) -> None:
        if so_do is None:
            out.append(Criterion(ten, mong_doi, "không có mô hình", False))
        else:
            out.append(Criterion(ten, mong_doi, value(), bool(ok())))

    schema = ca.get("schema", "IFC4")
    add("chuẩn IFC", schema, lambda: so_do.schema, lambda: so_do.schema == schema)
    for key, (ten, unit) in RANGES.items():
        if key not in md:
            continue
        a, b = md[key]

        def val(key=key, unit=unit):
            x = getattr(so_do, key)
            return "không đo được" if x is None else f"{trimmed(x)}{unit}"

        def ok(key=key, a=a, b=b):
            x = getattr(so_do, key)
            return x is not None and a - 1e-6 <= x <= b + 1e-6

        add(ten, f"{trimmed(a)}–{trimmed(b)}{unit}", val, ok)
    for key, ten in NOT_MEASURED.items():
        if key in md:
            a, b = md[key]
            out.append(Criterion(ten, f"{trimmed(a)}–{trimmed(b)} m", "máy chấm chưa đo được", None))
    for cls, k in md.get("cau_kien", {}).items():
        add(cls, f"≥ {k}", lambda cls=cls: str(so_do.dem.get(cls, 0)), lambda cls=cls, k=k: so_do.dem.get(cls, 0) >= k)
    words = [*md.get("phong", {}), *HEAD_WORDS]
    for kw, k in md.get("phong", {}).items():

        def count(kw=kw):
            below = so_do.duoi_dat if _norm(kw) == _norm(BASEMENT) else []
            return sum(_head(p, words) == _norm(kw) or (i < len(below) and below[i])
                       for i, p in enumerate(so_do.phong))

        add(f"phòng '{kw}'", f"≥ {k}", lambda count=count: str(count()), lambda count=count, k=k: count() >= k)
    for kw in md.get("vat_lieu", []):

        def has(kw=kw):
            return any(_norm(kw) in _norm(m) for m in so_do.vat_lieu)

        add(f"vật liệu '{kw}'", "có", lambda has=has: "có" if has() else "không có", has)
    return GradeResult(out)


def ifc_classes(cases: Iterable[dict[str, Any]]) -> list[str]:
    """Mọi lớp IFC mà các ca cần đếm."""
    return sorted({c for ca in cases for c in ca.get("mong_doi", {}).get("cau_kien", {})})
