"""Khung chung của bộ luật kiểm tra.

Mỗi luật là một hàm đăng ký bằng `@rule(...)`: có mã, nhóm, tên và mã nguồn điều khoản (khoá trong sources.json).
Hàm nhận `Context` (bản thiết kế + mô hình đã lắp + khung kết cấu, và file IFC nếu có) và trả các `Hit`
(mức, lời nhắn, các id liên quan). Mức nằm trong từng hit vì một luật có thể có ngưỡng cảnh báo và ngưỡng lỗi.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Literal

from backend.building.assembly.assembler import Assembly
from backend.building.assembly.records import WallRef
from backend.building.frame import Frame
from backend.building.geometry.mesh import V3
from backend.building.geometry.plan import Pt, Rect
from backend.building.library.styles import Style
from backend.building.model import Element, Extrusion, MeshItem, Model
from backend.design.findings import SEVERITY_ORDER, Finding, Severity
from backend.design.houses import houses
from backend.design.queries import floor_area, footprint_rects, rect
from backend.design.schema import BanThietKe, Phong

Group = Literal["cong_nang", "quy_chuan", "ket_cau", "mo_hinh"]
GROUP_NAMES: dict[str, str] = {
    "cong_nang": "Công năng",
    "quy_chuan": "Quy chuẩn",
    "ket_cau": "Kết cấu sơ bộ",
    "mo_hinh": "Mô hình 3D",
}
SOURCES_FILE = Path(__file__).with_name("sources.json")

Hit = tuple[Severity, str, tuple[str, ...]]


def error(msg: str, *ids: str) -> Hit:
    return ("loi", msg, ids)


def warning(msg: str, *ids: str) -> Hit:
    return ("canh_bao", msg, ids)


def hint(msg: str, *ids: str) -> Hit:
    return ("goi_y", msg, ids)


def lower_first(ten: str) -> str:
    """Tên để đặt giữa câu: viết thường chữ đầu, giữ nguyên phần còn lại và chữ viết tắt ở đầu.
    'Phòng học A2' → 'phòng học A2', 'WC nam' giữ nguyên, 'Tầng 1' → 'tầng 1'."""
    first = ten.split(" ", 1)[0]
    if len(first) > 1 and first.isupper():
        return ten
    return ten[:1].lower() + ten[1:]


def _short_list(ids: list[str]) -> str:
    return ", ".join(ids) if len(ids) <= 3 else f"{ids[0]} và {len(ids) - 1} khối nữa"


@dataclass(frozen=True)
class Source:
    id: str
    van_ban: str
    dieu: str
    trich: str
    url: str
    xac_nhan: bool
    ghi_chu: str = ""

    @property
    def label(self) -> str:
        """Nhãn ngắn để in cạnh phát hiện, vd 'TCVN 13967:2024 mục 5.10, Bảng 1'."""
        head = self.van_ban.split(" ")
        short = " ".join(head[:2]) if head and head[0] in ("TCVN", "QCVN") else self.van_ban
        return f"{short} mục {self.dieu}" if self.dieu else short


def load_sources() -> dict[str, Source]:
    raw = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    return {k: Source(id=k, **v) for k, v in raw.items()}


@dataclass(frozen=True)
class Rule:
    ma: str
    nhom: Group
    ten: str
    nguon: str
    check: Callable[[Context], Iterable[Hit]]
    can_ifc: bool = False  # cần file IFC đã ghi; bỏ qua khi kiểm nhanh không có IFC
    loai: frozenset[str] | None = None  # các loại công trình điều khoản viết cho; None là mọi loại
    tung_nha: bool = False  # khu đất có nhiều nhà đứng riêng thì kiểm từng nhà


RULES: dict[str, Rule] = {}
NHA_O = frozenset({"nha_o"})  # điều khoản chỉ viết cho nhà ở riêng lẻ (hoặc khung BTCT nhà thấp tầng)


def rule(ma: str, nhom: Group, ten: str, nguon: str, can_ifc: bool = False, loai: Iterable[str] | None = None,
         ca_khu: bool = False):
    """Đăng ký một luật. Quy chuẩn viết cho một ngôi nhà nên kiểm từng nhà; điều khoản tính trên cả khu đất thì ghi
    `ca_khu`."""
    def deco(fn: Callable[[Context], Iterable[Hit]]):
        if ma in RULES:
            raise ValueError(f"mã luật '{ma}' đăng ký hai lần")
        RULES[ma] = Rule(ma, nhom, ten, nguon, fn, can_ifc, frozenset(loai) if loai is not None else None,
                         tung_nha=nhom == "quy_chuan" and not ca_khu)
        return fn

    return deco


def applies(r: Rule, bt: BanThietKe) -> bool:
    """Luật có áp dụng cho loại công trình này không (luật nhà ở không chạy cho trường học, chung cư…)."""
    return r.loai is None or bt.loai_cong_trinh in r.loai


class Context:
    """Những gì luật cần đọc. Lắp mô hình một lần, các luật dùng chung."""

    def __init__(self, bt: BanThietKe, asm: Assembly | None = None, ifc_path: str | Path | None = None):
        self.asm = asm if asm is not None else Assembly(bt).run()
        self.bt = self.asm.bt  # bản đã nở tầng điển hình, khớp với mô hình đã lắp
        self.ifc_path = Path(ifc_path) if ifc_path is not None else None

    @property
    def model(self) -> Model:
        return self.asm.model

    @property
    def frame(self) -> Frame:
        return self.asm.frame

    @property
    def style(self) -> Style:
        return self.asm.st

    @cached_property
    def elements(self) -> dict[str, Element]:
        return {e.id: e for e in self.model.elements}

    @cached_property
    def wall_refs(self) -> dict[str, WallRef]:
        """Tường theo id, kể cả id từng lớp của tường nhiều lớp (cửa tầng trên khoét vào lớp tôn ốp của tường cao
        suốt nhà xưởng ghi lớp đó làm tường chủ)."""
        refs = {}
        for ws in self.asm.walls.values():
            for w in ws:
                refs[w.element.id] = w
                for part, _, _ in w.parts:
                    refs.setdefault(part.id, w)
        return refs

    @cached_property
    def houses(self) -> list[tuple[str, Context]]:
        """(lời dẫn, dữ liệu) của từng ngôi nhà đứng riêng. Chỉ có một nhà thì chính là bản này, không lời dẫn."""
        each = houses(self.bt)
        if len(each) == 1:
            return [("", self)]
        return [(f"nhà gồm khối {_short_list([k.id for k in h.khoi])}: ", Context(h)) for h in each]

    def storey_height(self, s: str) -> float:
        return next(t.cao_m for t in self.bt.tang if t.id == s)

    def clear_height(self, s: str) -> float:
        """Chiều cao thông thủy: từ mặt sàn tới đáy sàn tầng trên."""
        return round(self.storey_height(s) - self.style.t_slab, 6)

    def clear_rect(self, p: Phong) -> Rect:
        return self.asm.clear_rect(p)

    def clear_area(self, p: Phong) -> float:
        x0, y0, x1, y1 = self.clear_rect(p)
        return round((x1 - x0) * (y1 - y0), 4)

    def footprint(self, s: str) -> list[Rect]:
        return footprint_rects(self.bt, s)

    def footprint_area(self, s: str) -> float:
        return floor_area(self.bt, s)

    def room_at(self, s: str, p: Pt) -> Phong | None:
        for room in self.bt.phong:
            x0, y0, x1, y1 = rect(room.hcn)
            if room.tang == s and x0 < p[0] < x1 and y0 < p[1] < y1:
                return room
        return None


def element_points(e: Element) -> Iterator[V3]:
    """Các đỉnh của cấu kiện trong toạ độ thế giới (đủ để lấy khung bao, kiểm vị trí)."""
    for it in e.items:
        if isinstance(it, MeshItem):
            for v in it.mesh.verts:
                yield e.to_world(v)
        elif isinstance(it, Extrusion):
            for u, v in it.profile:
                yield e.to_world(it.frame.at(u, v))
                yield e.to_world(it.frame.at(u, v, it.depth))


def seg_distance(p: Pt, a: Pt, b: Pt) -> tuple[float, float]:
    """(khoảng cách từ p tới đường thẳng ab, vị trí chiếu của p dọc ab tính từ a)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length = math.hypot(dx, dy)
    ux, uy = dx / length, dy / length
    px, py = p[0] - a[0], p[1] - a[1]
    return abs(px * uy - py * ux), px * ux + py * uy


def run_rules(ctx: Context, groups: Iterable[str] | None = None, hong: list[str] | None = None) -> list[Finding]:
    """Chạy mọi luật đã đăng ký (lọc theo nhóm nếu có). Luật cần IFC bị bỏ qua khi ctx không có IFC.

    Bình thường luật gặp lỗi thì ném ra ngoài. Truyền `hong` (bản thiết kế còn lỗi dữ liệu) thì luật nào không chạy
    được trên dữ liệu sai bị bỏ qua, tên luật ghi vào danh sách đó."""
    wanted = set(groups) if groups is not None else None
    out: list[Finding] = []
    for r in RULES.values():
        if wanted is not None and r.nhom not in wanted:
            continue
        if r.can_ifc and ctx.ifc_path is None:
            continue
        if not applies(r, ctx.bt):
            continue
        try:
            parts = ctx.houses if r.tung_nha else [("", ctx)]
            hits = [(muc, intro + msg, ids) for intro, part in parts for muc, msg, ids in r.check(part)]
        except Exception:
            if hong is None:
                raise
            hong.append(r.ten)
            continue
        for muc, msg, ids in hits:
            out.append(Finding(muc, r.ma, msg, tuple(ids), r.nhom, r.nguon))
    order = list(GROUP_NAMES)
    return sorted(out, key=lambda f: (SEVERITY_ORDER[f.muc], order.index(f.nhom)))
