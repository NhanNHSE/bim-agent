"""Tầng điển hình: tầng ghi `giong_tang` nhận lại phòng, cửa, ban công, cột của tầng mẫu.

Bản thiết kế lưu ở dạng gọn: agent và người dùng chỉ viết, chỉ sửa tầng mẫu. Mọi bước dựng, kiểm tra, vẽ dùng bản
đã nở (`expand`). Bản sao mang id `<id gốc>~<id tầng>`. Id trong bản thiết kế không được chứa `~` (khuôn mẫu cấm),
nên từ cấu kiện, phát hiện hay hình 3D luôn lần ngược được về mục gốc (`origin`).
"""

from __future__ import annotations

from dataclasses import replace

from bim_agent.design.findings import Finding
from bim_agent.design.schema import BanThietKe

SEP = "~"


def is_copy(i: str) -> bool:
    return SEP in i


def origin(i: str) -> str:
    """Id của mục gốc ở tầng mẫu: 'P2-ngu~T5' → 'P2-ngu'."""
    return i.split(SEP, 1)[0]


def copy_id(i: str, storey: str) -> str:
    return f"{i}{SEP}{storey}"


def template_errors(bt: BanThietKe) -> list[Finding]:
    """Lỗi khai báo tầng điển hình. Có lỗi thì không nở được bản thiết kế."""
    from bim_agent.design.check import footprint_rects

    storeys = {t.id: t for t in bt.tang}
    out: list[Finding] = []

    def err(ma: str, msg: str, *ids: str) -> None:
        out.append(Finding("loi", ma, msg, ids))

    for t in bt.tang:
        m = t.giong_tang
        if m is None:
            continue
        if m == t.id:
            err("giong_tang_chuoi", f"tầng {t.id} ghi giong_tang là chính nó", t.id)
            continue
        if m not in storeys:
            err("tham_chieu", f"tầng {t.id}: giong_tang trỏ tới tầng '{m}' không có", t.id)
            continue
        if storeys[m].giong_tang is not None:
            err("giong_tang_chuoi", f"tầng {t.id} giống tầng {m}, nhưng tầng {m} lại giống tầng "
                f"{storeys[m].giong_tang}; ghi thẳng giong_tang = {storeys[m].giong_tang}", t.id)
            continue
        own = [p.id for p in bt.phong if p.tang == t.id]
        own += [x.id for coll in (bt.cot, bt.ban_cong) for x in coll if x.tang == t.id]
        if own:
            more = f" và {len(own) - 5} mục nữa" if len(own) > 5 else ""
            err("tang_giong_co_muc_rieng", f"tầng {t.id} giống tầng {m} nên không được có phòng, cột, ban công "
                f"riêng ({', '.join(own[:5])}{more}); xoá chúng hoặc bỏ giong_tang", t.id, *own[:5])
        if not any(p.tang == m for p in bt.phong):
            err("tang_mau_trong", f"tầng mẫu {m} của tầng {t.id} chưa có phòng nào", t.id, m)
        if sorted(footprint_rects(bt, t.id)) != sorted(footprint_rects(bt, m)):
            err("giong_tang_khac_khoi", f"tầng {t.id} và tầng mẫu {m} có mặt bằng khối nhà khác nhau, không lặp "
                "được; sửa khối nhà cho hai tầng trùng nhau hoặc bỏ giong_tang", t.id, m)
    return out


def expand(bt: BanThietKe) -> BanThietKe:
    """Bản đã nở: chép phòng, cửa, ban công, cột của tầng mẫu sang từng tầng điển hình.

    Không có tầng điển hình thì trả lại đúng bản cũ (dựng ra IFC giống từng byte). Gọi lại trên bản đã nở không đổi gì.
    Khai báo sai (xem `template_errors`) thì bỏ qua tầng đó; kiểm tra nhất quán đã báo lỗi trước khi dựng.
    """
    if not any(t.giong_tang for t in bt.tang):
        return bt
    storeys = {t.id: t for t in bt.tang}
    copies = [(t.id, t.giong_tang) for t in bt.tang
              if t.giong_tang and t.giong_tang != t.id and t.giong_tang in storeys
              and storeys[t.giong_tang].giong_tang is None]
    rooms, doors, cols, balconies = list(bt.phong), list(bt.cua), list(bt.cot), list(bt.ban_cong)
    for s, m in copies:
        src = {p.id for p in bt.phong if p.tang == m}
        rooms += [p.model_copy(update={"id": copy_id(p.id, s), "tang": s,
                                       "mo_thong": [copy_id(o, s) if o in src else o for o in p.mo_thong]})
                  for p in bt.phong if p.tang == m]
        doors += [c.model_copy(update={"id": copy_id(c.id, s), "phong": copy_id(c.phong, s)})
                  for c in bt.cua if c.phong in src]
        cols += [c.model_copy(update={"id": copy_id(c.id, s), "tang": s}) for c in bt.cot if c.tang == m]
        balconies += [b.model_copy(update={"id": copy_id(b.id, s), "tang": s}) for b in bt.ban_cong if b.tang == m]
    tang = [t.model_copy(update={"giong_tang": None}) for t in bt.tang]
    return bt.model_copy(update={"tang": tang, "phong": rooms, "cua": doors, "cot": cols, "ban_cong": balconies})


def storey_of(i: str, storeys: list[str]) -> str:
    """Tầng của một bản sao: 'P2-ngu~T5' → 'T5'; id cấu kiện sinh ra từ bản sao ('BC~T5-san') cũng ra 'T5'."""
    rest = i.split(SEP, 1)[1]
    hits = [s for s in storeys if rest == s or rest.startswith(f"{s}-")]
    return max(hits, key=len) if hits else rest


def merge_copies(found: list[Finding], storeys: list[str] | None = None) -> list[Finding]:
    """Gộp phát hiện lặp lại ở các tầng điển hình về mục gốc, để agent và người dùng chỉ đọc một lần.

    Phát hiện chỉ dính tới bản sao mà tầng mẫu cũng có (cùng mức, cùng mã, cùng mục gốc) thì bỏ. Tầng mẫu không có
    (vd tầng điển hình thấp hơn nên cửa quá cao) thì giữ dòng đầu, ghi thêm các tầng còn lại (`storeys`: id các tầng,
    để đọc đúng tầng từ id cấu kiện sinh ra từ bản sao).
    """
    def key(f: Finding) -> tuple:
        return (f.muc, f.ma, tuple(origin(i) for i in f.doi_tuong))

    def copy_only(f: Finding) -> bool:
        return bool(f.doi_tuong) and all(is_copy(i) for i in f.doi_tuong)

    originals = {key(f) for f in found if not copy_only(f)}
    first: dict[tuple, int] = {}
    more: dict[tuple, list[str]] = {}
    out: list[Finding] = []
    for f in found:
        if not copy_only(f):
            out.append(f)
            continue
        k = key(f)
        if k in originals:
            continue
        if k in first:
            s = storey_of(f.doi_tuong[0], storeys or [])
            if s not in more[k]:
                more[k].append(s)
            continue
        first[k], more[k] = len(out), []
        out.append(f)
    for k, i in first.items():
        if more[k]:
            out[i] = replace(out[i], thong_diep=f"{out[i].thong_diep} (lặp lại ở tầng {', '.join(more[k])})")
    return out
