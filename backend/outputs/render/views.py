"""Các góc ảnh render của một công trình: tên, lời chú, được đứng nhìn từ những phía nào.

Phối cảnh và tầm mắt thì nhà nào cũng có; trong lòng nhà cho xưởng và chùa (một không gian lớn có hàng cột); cắt ngang
thì mỗi tầng một ảnh, các tầng giống hệt nhau chỉ chụp tầng dưới cùng.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from backend.design.schema import BanThietKe, Tang
from backend.design.typical import expand
from backend.outputs.render.blender.viewpoints import CORNERS, CUT_PREFIX
from backend.rules.base import lower_first

CORNER_NAMES = dict(zip(CORNERS, ("Trước, bên trái", "Trước, bên phải", "Sau, bên phải", "Sau, bên trái"), strict=True))
BIG_HALLS = ("nha_xuong", "chua")


@dataclass(frozen=True)
class View:
    key: str  # cũng là tên file ảnh, xem viewpoints.image_name
    title: str
    note: str = ""
    corners: tuple[str, ...] = CORNERS[:1]


COMMON_VIEWS = (View("phoi_canh", "Phối cảnh 3/4", corners=CORNERS), View("tam_mat", "Tầm mắt người đứng trước nhà"))


def views_of(bt: BanThietKe) -> list[View]:
    """Các góc ảnh của `bt`, theo thứ tự hiện trên giao diện."""
    bt = expand(bt)
    out = list(COMMON_VIEWS)
    if bt.loai_cong_trinh in BIG_HALLS:
        out.append(View("ben_trong", "Trong lòng nhà"))
    for storey, same in _distinct_storeys(bt):
        out.append(View(f"{CUT_PREFIX}{bt.storey_index(storey.id) + 1}", f"Cắt ngang {lower_first(storey.ten)}",
                        note=_same_note(bt, same), corners=CORNERS))
    return out


def _same_note(bt: BanThietKe, same: list[Tang]) -> str:
    if not same:
        return ""
    first, rest = same[0].ten, [lower_first(t.ten) for t in same[1:]]
    if len(same) > 2 and bt.storey_index(same[-1].id) - bt.storey_index(same[0].id) == len(same) - 1:
        who = f"{first} đến {rest[-1]}"
    else:
        who = " và ".join([", ".join([first, *rest[:-1]]), *rest[-1:]])
    return f"{who} giống hệt tầng này."


def _distinct_storeys(bt: BanThietKe) -> list[tuple[Tang, list[Tang]]]:
    """(tầng có phòng, các tầng trên giống hệt nó)."""
    groups: list[tuple[tuple, Tang, list[Tang]]] = []
    for t in bt.tang:
        if not any(p.tang == t.id for p in bt.phong):
            continue
        layout = _layout(bt, t)
        like = next((same for known, _, same in groups if known == layout), None)
        if like is None:
            groups.append((layout, t, []))
        else:
            like.append(t)
    return [(first, same) for _, first, same in groups]


def _layout(bt: BanThietKe, t: Tang) -> tuple:
    """Mọi thứ nhìn thấy khi cắt ngang tầng `t`, không kể tên riêng của từng mục."""
    rooms = {p.id: p for p in bt.phong if p.tang == t.id}

    def key(item, skip: set[str], **more) -> str:
        return repr(sorted({**item.model_dump(exclude=skip), **more}.items()))

    def at(ids) -> list[tuple]:
        return sorted(tuple(rooms[i].hcn.model_dump().values()) for i in ids if i in rooms)

    return (t.ham,
            sorted(key(p, {"id", "tang", "dt_yeu_cau_m2"}, ten=_without_storey(p.ten, t), mo_thong=at(p.mo_thong))
                   for p in rooms.values()),
            sorted(key(c, {"id"}, phong=at([c.phong])) for c in bt.cua if c.phong in rooms),
            sorted(key(c, {"id", "tang"}) for c in bt.cot if c.tang == t.id),
            sorted(key(b, {"id", "tang", "ten"}) for b in bt.ban_cong if b.tang == t.id))


def _without_storey(name: str, t: Tang) -> str:
    """Agent hay ghi tầng vào tên phòng: 'Phòng khách căn 1 T2', 'Sảnh tầng 2'. Bỏ đi để so hai tầng với nhau."""
    number = re.search(r"\d+", t.ten) or re.search(r"\d+", t.id)
    return re.sub(rf"\b(tầng|lầu|t)\.? ?{number[0]}\b", "", name, flags=re.IGNORECASE).strip() if number else name
