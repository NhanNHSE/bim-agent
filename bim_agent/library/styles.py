"""Gói phong cách và bảng vật liệu (dữ liệu JSON trong thư mục library)."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import cache
from pathlib import Path

HERE = Path(__file__).resolve().parent


@dataclass
class MaterialDef:
    key: str
    ten: str
    mau: str
    nham: float = 0.8
    trong_suot: float = 0.0
    van: str | None = None
    co_van_m: float = 1.0
    nhuom: float = 0.0  # 1 = nhân màu `mau` vào ảnh vân (vữa trắng → sơn màu); 0 = giữ màu ảnh
    anh_xa: str = "hop"  # cách trải ảnh: 'hop' (chiếu hộp) hoặc 'mai' (dọc theo dốc mái)
    loi: float = 0.0  # độ nổi khối của vân (bump)


@dataclass(frozen=True)
class Style:
    key: str
    ten: str
    t_ext: float
    t_int: float
    t_slab: float
    t_roof: float
    railing_h: float
    roles: dict[str, str]  # vai trò → khoá vật liệu
    profiles: dict[str, list[tuple[float, float]]]
    frame: str = "btct"  # khung tự sinh: "btct" (bê tông cốt thép) hoặc "go" (cột gỗ tròn kê chân tảng, xà gỗ)
    wood_d: float = 0.32  # đường kính cột gỗ của khung gỗ

    def mat(self, role: str) -> str:
        return self.roles[role]


def available_styles() -> list[str]:
    return sorted(p.stem for p in (HERE / "styles").glob("*.json"))


def load_style(key: str, overrides: dict[str, str] | None = None) -> Style:
    path = HERE / "styles" / f"{key}.json"
    if not path.exists():
        raise KeyError(f"không có gói phong cách '{key}'; có: {', '.join(available_styles())}")
    d = json.loads(path.read_text(encoding="utf-8"))
    roles = dict(d["vat_lieu"])
    for role, mat in (overrides or {}).items():
        if role not in roles:
            raise KeyError(f"vai trò vật liệu '{role}' không có trong gói '{key}'; "
                           f"các vai trò: {', '.join(sorted(roles))}")
        roles[role] = mat
    mats = load_materials()
    for role, mat in roles.items():
        if mat not in mats:
            raise KeyError(f"vật liệu '{mat}' (vai trò '{role}') không có; các vật liệu: {', '.join(mats)}")
    return Style(
        key=key,
        ten=d["ten"],
        t_ext=d["day_tuong_ngoai_m"],
        t_int=d["day_tuong_trong_m"],
        t_slab=d["day_san_m"],
        t_roof=d["day_mai_m"],
        railing_h=d["lan_can_cao_m"],
        roles=roles,
        profiles={k: [tuple(p) for p in v] for k, v in d["phao_chi"].items()},
        frame=d.get("khung", "btct"),
        wood_d=d.get("cot_go_m", 0.32),
    )


@cache
def load_materials() -> dict[str, MaterialDef]:
    d = json.loads((HERE / "materials.json").read_text(encoding="utf-8"))
    return {k: MaterialDef(key=k, **v) for k, v in d.items() if not k.startswith("_")}
