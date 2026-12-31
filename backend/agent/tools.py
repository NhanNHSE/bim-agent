"""Bộ công cụ của agent (thiết kế 3.2). Code giữ luật: AI đề xuất, code kiểm và quyết định đạt hay không.

Mọi công cụ trả về dict ngắn (tiết kiệm token của gói miễn phí) và không bao giờ ném lỗi ra ngoài: lỗi thành câu
ngắn cho agent đọc, chi tiết kỹ thuật vào nhật ký phiên.
"""

from __future__ import annotations

import copy
import inspect
import time
import traceback
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from backend.agent.image_review import reference_image_for, review_image
from backend.agent.session import Session
from backend.ai import Model, ToolCall, ToolResult, ToolSpec
from backend.building.assembly.assembler import Assembly
from backend.building.ifc_writer import write as write_ifc
from backend.design.consistency import consistency
from backend.design.findings import SEVERITY_ORDER, Finding
from backend.design.schema import BanThietKe

Renderer = Callable[[Path, Path], Path]  # (file IFC, thư mục ảnh) → ảnh phối cảnh

LIST_SECTIONS = ("tang", "khoi", "phong", "cua", "cot", "ban_cong", "mai", "bac", "doc_xe", "vach_kinh", "lam",
                 "cau_truc")
VALUE_SECTIONS = ("ten", "tieu_de", "loai_cong_trinh", "cap_hoc", "so_cong_nhan", "mo_ta", "khu_dat", "phong_cach",
                  "gia_dinh")
SCORE_PASS = 7.0  # điểm ảnh tối thiểu (thang 10) để được hoàn tất
SHOW = {"loi": 30, "canh_bao": 10, "goi_y": 5}  # số phát hiện tối đa gửi cho agent mỗi mức
CONFLICT_KINDS = {"khong_du_cho": "Không đủ chỗ", "nguoc_nhau": "Hai yêu cầu ngược nhau",
                  "khong_an_toan": "Không an toàn"}


class EditError(Exception):
    pass


def render_preview(ifc: Path, out_dir: Path) -> Path:
    """Ảnh xem trước nhẹ (nhỏ, ít mẫu) để không làm nặng máy trong vòng lặp (thiết kế 3.4, quyết định 13)."""
    from backend.outputs.render.runner import render

    outs = render(ifc, views=["phoi_canh"], width=960, height=600, samples=16, gltf=False, out_dir=out_dir)
    return next(p for p in outs if p.suffix == ".png")


# ───────────────────────── sửa bản thiết kế ─────────────────────────


def deep_merge(base: dict[str, Any], patch: dict[str, Any]) -> dict[str, Any]:
    """Gộp `patch` vào `base`: dict gộp tiếp vào trong, giá trị null thì xoá khoá (trả về mặc định)."""
    out = dict(base)
    for k, v in patch.items():
        if v is None:
            out.pop(k, None)
        elif isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def apply_ops(design: dict[str, Any], ops: list[dict[str, Any]]) -> dict[str, Any]:
    """Áp cả lô thao tác lên một bản sao; một thao tác sai thì bỏ cả lô (EditError nói rõ thao tác nào)."""
    d = copy.deepcopy(design)
    for i, op in enumerate(ops, start=1):
        lam, muc, oid, val = op.get("lam"), op.get("muc"), op.get("id"), op.get("gia_tri")
        where = f"thao tác {i} ({lam} {muc}{' ' + str(oid) if oid else ''})"
        if lam not in ("them", "sua", "xoa", "thay"):
            raise EditError(f"{where}: 'lam' phải là them, sua, xoa hoặc thay, không phải '{lam}'")
        if muc in LIST_SECTIONS:
            items: list[dict[str, Any]] = d.setdefault(muc, [])
            if lam == "them":
                if not isinstance(val, dict) or not val.get("id"):
                    raise EditError(f"{where}: gia_tri phải là một mục đầy đủ, có id")
                if any(it.get("id") == val["id"] for it in items):
                    raise EditError(f"{where}: id '{val['id']}' đã có trong {muc}; dùng 'sua' để sửa")
                items.append(val)
                continue
            if lam == "thay" and oid is None:
                if not isinstance(val, list):
                    raise EditError(f"{where}: thay cả mục {muc} cần gia_tri là danh sách")
                d[muc] = val
                continue
            idx = next((k for k, it in enumerate(items) if it.get("id") == oid), None)
            if idx is None:
                raise EditError(f"{where}: không có {muc} id '{oid}'; các id đang có: "
                                f"{', '.join(str(it.get('id')) for it in items) or '(trống)'}")
            if lam == "xoa":
                del items[idx]
            elif not isinstance(val, dict):
                raise EditError(f"{where}: gia_tri phải là object")
            elif lam == "sua":
                items[idx] = deep_merge(items[idx], val)
            else:
                items[idx] = {**val, "id": oid}
        elif muc in VALUE_SECTIONS:
            if lam == "xoa":
                d.pop(muc, None)
            elif lam == "sua" and isinstance(val, dict) and isinstance(d.get(muc), dict):
                d[muc] = deep_merge(d[muc], val)
            elif lam == "them" and muc == "gia_dinh":
                d.setdefault("gia_dinh", []).extend(val if isinstance(val, list) else [val])
            else:
                d[muc] = val
        else:
            raise EditError(f"{where}: không có mục '{muc}'; các mục: {', '.join(LIST_SECTIONS + VALUE_SECTIONS)}")
    return d


def schema_errors(design: Any) -> list[str]:
    try:
        BanThietKe.model_validate(design)
    except ValidationError as e:
        return [f"{'.'.join(str(p) for p in err['loc']) or '(gốc)'}: {err['msg']}" for err in e.errors()][:30]
    return []


def findings_view(found: list[Finding]) -> dict[str, Any]:
    found = sorted(found, key=lambda f: SEVERITY_ORDER[f.muc])
    dem = {m: sum(f.muc == m for f in found) for m in ("loi", "canh_bao", "goi_y")}
    shown = []
    for m, limit in SHOW.items():
        shown += [{"muc": f.muc, "ma": f.ma, "noi_dung": f.thong_diep, "doi_tuong": list(f.doi_tuong)}
                  for f in found if f.muc == m][:limit]
    return {"dem": dem, "phat_hien": shown}


# ───────────────────────── bộ công cụ ─────────────────────────

_ANY = {"description": "giá trị JSON bất kỳ: object, danh sách, chuỗi hoặc số"}
_STRINGS = {"type": "array", "items": {"type": "string"}}
_EMPTY = {"type": "object", "properties": {}}


def tool_specs(render: bool = True) -> list[ToolSpec]:
    """Khai báo công cụ gửi cho AI (không có render_va_cham khi tắt render)."""
    specs = [
        ToolSpec("ghi_yeu_cau", "Bước đầu tiên: ghi lại yêu cầu tách từ lời mô tả, những điều phải tự quyết, và "
                 "những thứ người dùng muốn mà thư viện chưa dựng được.",
                 {"type": "object", "properties": {"yeu_cau": _STRINGS, "tu_quyet": _STRINGS,
                                                   "chua_dung_duoc": _STRINGS}, "required": ["yeu_cau"]}),
        ToolSpec("viet_thiet_ke", "Viết cả bản thiết kế (đúng khuôn mẫu ban-thiet-ke/1). Lưu thành phiên bản mới "
                 "và trả kết quả kiểm tra nhanh trên bản thiết kế.",
                 {"type": "object", "properties": {"ban_thiet_ke": {"type": "object"}},
                  "required": ["ban_thiet_ke"]}),
        ToolSpec("sua_thiet_ke", "Sửa bản thiết kế mới nhất bằng một lô thao tác theo id. lam: them (thêm mục), "
                 "sua (gộp các trường trong gia_tri vào mục; trường null là xoá về mặc định), xoa, thay (thay cả "
                 "mục). muc: tên mục như phong, cua, khu_dat, gia_dinh. gia_tri là chính nội dung mục, không bọc "
                 "lam/muc bên trong. Ví dụ: {\"lam\": \"them\", \"muc\": \"phong\", \"gia_tri\": {<cả phòng mới, có "
                 "id>}}; {\"lam\": \"sua\", \"muc\": \"cua\", \"id\": \"D1\", \"gia_tri\": {\"cach_m\": 2.0}}; "
                 "{\"lam\": \"xoa\", \"muc\": \"cua\", \"id\": \"W3\"}. Một thao tác sai thì cả lô bị bỏ. Lưu "
                 "thành phiên bản mới và trả kết quả kiểm tra nhanh.",
                 {"type": "object", "properties": {"thao_tac": {"type": "array", "items": {
                     "type": "object", "properties": {
                         "lam": {"type": "string", "enum": ["them", "sua", "xoa", "thay"]},
                         "muc": {"type": "string"}, "id": {"type": "string"}, "gia_tri": _ANY},
                     "required": ["lam", "muc"]}}}, "required": ["thao_tac"]}),
        ToolSpec("xem_thiet_ke", "Xem bản thiết kế mới nhất, cả bản hoặc một mục (muc).",
                 {"type": "object", "properties": {"muc": {"type": "string"}}}),
        ToolSpec("dung_va_kiem_tra", "Dựng mô hình IFC từ bản thiết kế mới nhất và chạy toàn bộ bộ luật, kể "
                 "cả kiểm tra trên hình 3D (va chạm, cửa cắt dầm...).", _EMPTY),
        ToolSpec("render_va_cham", "Render ảnh phối cảnh xem trước của bản đã dựng, rồi chấm ảnh theo tiêu chí "
                 "hình ảnh (thang 10). Trả điểm, nhận xét và ảnh để bạn xem.", _EMPTY),
        ToolSpec("hoi_lai", "Dừng lại hỏi người dùng khi lời mô tả mâu thuẫn hoặc làm theo sẽ không an toàn. "
                 "Mỗi mâu thuẫn kèm 2-3 cách xử lý để người dùng chọn, mỗi cách viết 'tên ngắn — được gì, mất gì' "
                 "(vd 'Chỉ đỗ 1 ô tô — giữ phòng khách ở tầng 1 như mô tả'); loai là kiểu mâu thuẫn; khuyen_dung là "
                 "số thứ tự (từ 0) của cách bạn khuyên. Không dùng khi chỉ thiếu thông tin.",
                 {"type": "object", "properties": {"mau_thuan": {"type": "array", "items": {
                     "type": "object", "properties": {
                         "van_de": {"type": "string"}, "cach_xu_ly": _STRINGS,
                         "loai": {"type": "string", "enum": list(CONFLICT_KINDS)},
                         "khuyen_dung": {"type": "integer"}},
                     "required": ["van_de", "cach_xu_ly"]}}}, "required": ["mau_thuan"]}),
        ToolSpec("hoan_tat", "Báo đã xong. Code kiểm lại: bản mới nhất đã dựng và kiểm tra, không còn lỗi, "
                 "điểm ảnh đạt ngưỡng. Chưa đạt thì trả lý do để làm tiếp.",
                 {"type": "object", "properties": {"tom_tat": {"type": "string"}}, "required": ["tom_tat"]}),
    ]
    return [s for s in specs if render or s.name != "render_va_cham"]



class Toolbox:
    def __init__(self, session: Session, model: Model, render: Renderer | None = render_preview,
                 score_pass: float = SCORE_PASS):
        self.session, self.model, self.render, self.score_pass = session, model, render, score_pass
        for key in ("kiem_tra", "cham"):
            session.data.setdefault(key, {})
        self._tools: dict[str, Callable[..., dict[str, Any] | ToolResult]] = {
            "ghi_yeu_cau": self.ghi_yeu_cau, "viet_thiet_ke": self.viet_thiet_ke,
            "sua_thiet_ke": self.sua_thiet_ke, "xem_thiet_ke": self.xem_thiet_ke,
            "dung_va_kiem_tra": self.dung_va_kiem_tra, "render_va_cham": self.render_va_cham,
            "hoi_lai": self.hoi_lai, "hoan_tat": self.hoan_tat,
        }
        if render is None:
            del self._tools["render_va_cham"]

    def specs(self) -> list[ToolSpec]:
        return tool_specs(self.render is not None)

    def run(self, call: ToolCall) -> ToolResult:
        fn = self._tools.get(call.name)
        detail = None
        if fn is None:
            out: dict[str, Any] | ToolResult = {"ok": False, "loi": f"không có công cụ '{call.name}'; các công cụ: "
                                                                    f"{', '.join(self._tools)}"}
        else:
            try:
                inspect.signature(fn).bind(**call.args)
            except TypeError as e:
                out = {"ok": False, "loi": f"đối số sai cho {call.name}: {e}"}
            else:
                # giao diện web hiện bước đang chạy
                self.session.data["dang_goi"] = {"cong_cu": call.name, "tu": time.time()}
                self.session.save()
                try:
                    out = fn(**call.args)
                except Exception as e:  # công cụ không được làm sập vòng lặp
                    detail = traceback.format_exc()
                    out = {"ok": False, "loi": f"{call.name} gặp lỗi: {e}"}
        result = out if isinstance(out, ToolResult) else ToolResult(call.name, out)
        result.name, result.id = call.name, call.id
        self.session.data.pop("dang_goi", None)
        self.session.log(call.name, call.args, result.content, detail)
        self.session.save()
        return result

    # ── từng công cụ ──

    def ghi_yeu_cau(self, yeu_cau: list[str], tu_quyet: list[str] | None = None,
                    chua_dung_duoc: list[str] | None = None) -> dict[str, Any]:
        self.session.data["yeu_cau"] = {"yeu_cau": list(yeu_cau), "tu_quyet": list(tu_quyet or []),
                                        "chua_dung_duoc": list(chua_dung_duoc or [])}
        return {"ok": True}

    def _save_and_check(self, design: dict[str, Any]) -> dict[str, Any]:
        errs = schema_errors(design)
        if errs:
            return {"ok": False, "loi": "Sai khuôn mẫu, chưa lưu. Sửa các chỗ sau rồi gửi lại.", "loi_khuon_mau": errs}
        n = self.session.save_version(design)
        return {"ok": True, "phien_ban": n, **self._quick_check(BanThietKe.model_validate(design))}

    def _quick_check(self, bt: BanThietKe) -> dict[str, Any]:
        """Kiểm trên bản thiết kế: nhất quán và bộ luật (chưa ghi IFC). Còn lỗi dữ liệu thì vẫn báo cả lỗi luật."""
        from backend import rules

        data, found = rules.quick_check(bt)
        view = findings_view([*data, *found])
        n = sum(f.muc == "loi" for f in data)
        if n:
            view["luu_y"] = (f"{n} lỗi đầu danh sách là lỗi dữ liệu, phải hết mới dựng được. Các lỗi còn lại tính trên "
                             "bản đang sai nên có thể đổi sau khi sửa. Sửa từng chỗ bằng sua_thiet_ke, đừng viết "
                             "lại cả bản.")
            if any(f.ma == "chua_kiem_luat" for f in found):
                view["luu_y"] += " Có luật CHƯA kiểm được: số lỗi có thể tăng ở lần kiểm sau, đó là bình thường."
        return view

    def viet_thiet_ke(self, ban_thiet_ke: dict[str, Any]) -> dict[str, Any]:
        return self._save_and_check(ban_thiet_ke)

    def sua_thiet_ke(self, thao_tac: list[dict[str, Any]]) -> dict[str, Any]:
        n = self.session.latest
        if n is None:
            return {"ok": False, "loi": "Chưa có bản thiết kế nào; gọi viet_thiet_ke trước."}
        try:
            design = apply_ops(self.session.version(n), thao_tac)
        except EditError as e:
            return {"ok": False, "loi": f"Không sửa gì (cả lô bị bỏ). {e}"}
        return self._save_and_check(design)

    def xem_thiet_ke(self, muc: str | None = None) -> dict[str, Any]:
        n = self.session.latest
        if n is None:
            return {"ok": False, "loi": "Chưa có bản thiết kế nào."}
        design = self.session.version(n)
        if muc:
            return {"ok": True, "phien_ban": n, muc: design.get(muc)}
        return {"ok": True, "phien_ban": n, "ban_thiet_ke": design}

    def dung_va_kiem_tra(self) -> dict[str, Any]:
        from backend import rules

        n = self.session.latest
        if n is None:
            return {"ok": False, "loi": "Chưa có bản thiết kế nào; gọi viet_thiet_ke trước."}
        bt = BanThietKe.model_validate(self.session.version(n))
        cons = consistency(bt)
        if any(f.muc == "loi" for f in cons):
            return {"ok": False, "loi": f"Bản v{n:03d} còn lỗi dữ liệu, chưa dựng được.", **findings_view(cons)}
        asm = Assembly(bt).run()
        ifc = write_ifc(asm.model, self.session.dir / "ifc" / f"v{n:03d}.ifc")
        found = [*cons, *rules.check(bt, asm, ifc)]
        view = findings_view(found)
        shown = [{"muc": f.muc, "ma": f.ma, "noi_dung": f.thong_diep, "doi_tuong": list(f.doi_tuong), "nhom": f.nhom,
                  "nguon": f.nguon} for f in sorted(found, key=lambda f: SEVERITY_ORDER[f.muc]) if f.muc != "goi_y"]
        self.session.data["kiem_tra"][str(n)] = {"dem": view["dem"], "ifc": str(ifc), "phat_hien": shown[:50]}
        return {"ok": True, "phien_ban": n, **view}

    def render_va_cham(self) -> dict[str, Any] | ToolResult:
        assert self.render is not None
        n = self.session.latest
        built = self.session.data["kiem_tra"].get(str(n)) if n else None
        if not built:
            return {"ok": False, "loi": "Bản mới nhất chưa dựng; gọi dung_va_kiem_tra trước."}
        png = self.render(Path(built["ifc"]), self.session.dir / "xem" / f"v{n:03d}")
        loai = self.session.version(n).get("loai_cong_trinh") or "nha_o"
        moc, rieng = reference_image_for(loai)
        result = review_image(self.model, png, self.session.mo_ta, self.session.data.get("yeu_cau"), anh_moc=moc)
        self.session.data["cham"][str(n)] = {**result, "anh": str(png), "anh_moc": moc.name,
                                             **({} if rieng else {"ghi_chu": f"chưa có ảnh mốc cho loại {loai}"})}
        return ToolResult("render_va_cham", {"ok": True, "phien_ban": n, **result, "nguong_dat": self.score_pass},
                          images=[str(png)])

    def hoi_lai(self, mau_thuan: list[dict[str, Any]]) -> dict[str, Any]:
        self.session.data["ket_thuc"] = {"ly_do": "hoi_lai", "mau_thuan": mau_thuan}
        return {"ok": True, "da_dung": True}

    def hoan_tat(self, tom_tat: str) -> dict[str, Any]:
        n = self.session.latest
        reasons: list[str] = []
        if n is None:
            reasons.append("chưa có bản thiết kế nào")
        else:
            built = self.session.data["kiem_tra"].get(str(n))
            if not built:
                reasons.append(f"bản mới nhất v{n:03d} chưa dựng và kiểm tra: gọi dung_va_kiem_tra")
            elif built["dem"]["loi"]:
                reasons.append(f"bản v{n:03d} còn {built['dem']['loi']} lỗi phải sửa")
            if self.render is not None:
                scored = self.session.data["cham"].get(str(n))
                if not scored:
                    reasons.append(f"bản v{n:03d} chưa render và chấm ảnh: gọi render_va_cham")
                elif scored["diem_chung"] < self.score_pass:
                    reasons.append(f"điểm ảnh bản v{n:03d} là {scored['diem_chung']:g}/10, cần ít nhất "
                                   f"{self.score_pass:g}; sửa theo can_sua")
        if reasons:
            return {"dat": False, "ly_do": reasons}
        self.session.data["ket_thuc"] = {"ly_do": "dat", "phien_ban": n, "tom_tat": tom_tat}
        return {"dat": True, "phien_ban": n}
