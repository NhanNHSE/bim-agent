"""Kiểm tra file ca kiểm thử eval/cases.toml: đủ trường, đúng kiểu, khoảng [min, max] hợp lệ, tên lớp IFC có thật.

    python scripts/check_cases.py [đường dẫn file]   # mặc định eval/cases.toml

Tên lớp IFC được kiểm theo đúng schema của từng ca (IFC4 hoặc IFC4X3_ADD2), dùng ifcopenshell.
Nếu Python đang chạy không có ifcopenshell, script tự chạy lại bằng Python của Blender trong .tools/
(cài bằng scripts/setup_tools.py). Trả mã 0 nếu hợp lệ, 1 nếu có lỗi.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "eval" / "cases.toml"

REQUIRED = {
    "id": str, "ten": str, "loai": str, "do_kho": int, "schema": str, "mo_ta": str, "kiem_tra": list,
    "mong_doi": dict,
}
OPTIONAL_LISTS = ("tu_quyet", "dac_diem", "nhin_bang_mat")
SCHEMAS = {"IFC4", "IFC4X3_ADD2"}
RANGES = ("so_tang", "cao_m", "rong_m", "dai_m", "chieu_dai_tuyen_m", "ban_kinh_cong_m", "rong_mat_cat_m")
EXPECT_KEYS = {"ket_qua", "cau_kien", "phong", "vat_lieu", "xung_dot_toi_thieu", *RANGES}
ID_RE = re.compile(r"^\d{2}-[a-z0-9]+(-[a-z0-9]+)*$")


def _maybe_reexec_in_blender() -> None:
    """Không có ifcopenshell thì chạy lại bằng Python của Blender, có thêm site-packages của Bonsai."""
    try:
        import ifcopenshell  # noqa: F401
        return
    except ImportError:
        pass
    if os.environ.get("CHECK_CASES_REEXEC"):
        return
    cfg = json.loads((ROOT / "tools.json").read_text(encoding="utf-8"))
    bdir = ROOT / ".tools" / cfg["blender"]["dir"]
    major_minor = ".".join(cfg["blender"]["version"].split(".")[:2])
    py = bdir / major_minor / "python" / "bin" / "python.exe"
    site = next((bdir / "portable" / "extensions" / ".local" / "lib").glob("python3*/site-packages"), None)
    if not py.exists() or site is None:
        print("CẢNH BÁO: không có ifcopenshell và chưa cài .tools/ nên bỏ qua kiểm tên lớp IFC")
        return
    env = dict(os.environ, PYTHONPATH=str(site), CHECK_CASES_REEXEC="1", PYTHONIOENCODING="utf-8")
    sys.exit(subprocess.run([str(py), *sys.argv], env=env).returncode)


def _ifc_classes(schema: str) -> set[str] | None:
    try:
        import ifcopenshell.ifcopenshell_wrapper as w
    except ImportError:
        return None
    return {d.name() for d in w.schema_by_name(schema).declarations()}


def check(path: Path) -> list[str]:
    errors: list[str] = []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    cases = data.get("ca")
    if not isinstance(cases, list) or not cases:
        return ["không có ca nào ([[ca]])"]
    seen: set[str] = set()
    for i, ca in enumerate(cases, 1):
        cid = ca.get("id", f"#{i}")

        def err(msg: str, cid: str = cid) -> None:
            errors.append(f"{cid}: {msg}")

        for key, typ in REQUIRED.items():
            if not isinstance(ca.get(key), typ):
                err(f"thiếu hoặc sai kiểu trường '{key}' (cần {typ.__name__})")
        for key in OPTIONAL_LISTS:
            if key in ca and not (isinstance(ca[key], list) and all(isinstance(x, str) for x in ca[key])):
                err(f"'{key}' phải là danh sách chuỗi")
        if not ID_RE.match(str(cid)):
            err("id phải có dạng 01-chu-thuong-gach-noi")
        if cid in seen:
            err("id bị trùng")
        seen.add(cid)
        if ca.get("do_kho") not in (1, 2, 3):
            err("do_kho phải là 1, 2 hoặc 3")
        schema = ca.get("schema")
        if schema not in SCHEMAS:
            err(f"schema phải thuộc {sorted(SCHEMAS)}")
        if not str(ca.get("mo_ta", "")).strip():
            err("mo_ta rỗng")

        md = ca.get("mong_doi", {})
        if not isinstance(md, dict):
            continue
        for key in md.keys() - EXPECT_KEYS:
            err(f"mong_doi có trường lạ '{key}' (gõ sai?)")
        for key in RANGES:
            if key in md:
                r = md[key]
                is_num = all(isinstance(x, (int, float)) for x in r) if isinstance(r, list) else False
                if not (isinstance(r, list) and len(r) == 2 and is_num and 0 <= r[0] <= r[1]):
                    err(f"mong_doi.{key} phải là [min, max] với 0 ≤ min ≤ max")
        kq = md.get("ket_qua")
        if kq == "dung_mo_hinh":
            ck = md.get("cau_kien")
            if not isinstance(ck, dict) or not ck:
                err("ca dựng mô hình phải có mong_doi.cau_kien")
            else:
                classes = _ifc_classes(schema) if schema in SCHEMAS else None
                for name, n in ck.items():
                    if not (isinstance(n, int) and n >= 1):
                        err(f"cau_kien.{name} phải là số nguyên ≥ 1")
                    if classes is not None and name not in classes:
                        err(f"'{name}' không phải lớp IFC trong {schema}")
            for name, n in md.get("phong", {}).items():
                if not (isinstance(n, int) and n >= 1):
                    err(f"phong.'{name}' phải là số nguyên ≥ 1")
            if "xung_dot_toi_thieu" in md:
                err("xung_dot_toi_thieu chỉ dùng cho ca hoi_lai")
        elif kq == "hoi_lai":
            if not (isinstance(md.get("xung_dot_toi_thieu"), int) and md["xung_dot_toi_thieu"] >= 1):
                err("ca hoi_lai phải có xung_dot_toi_thieu ≥ 1")
            if "cau_kien" in md:
                err("ca hoi_lai không được có cau_kien")
        else:
            err("mong_doi.ket_qua phải là 'dung_mo_hinh' hoặc 'hoi_lai'")
    return errors


def main() -> int:
    _maybe_reexec_in_blender()
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT
    errors = check(path)
    cases = tomllib.loads(path.read_text(encoding="utf-8")).get("ca", [])
    for ca in cases:
        n = sum(ca.get("mong_doi", {}).get("cau_kien", {}).values())
        print(f"{ca.get('id', '?'):28} {ca.get('schema', '?'):12} khó {ca.get('do_kho', '?')}  "
              f"{ca.get('loai', '?'):22} {n:5} cấu kiện tối thiểu")
    if errors:
        print(f"\n{len(errors)} LỖI:")
        for e in errors:
            print("  -", e)
        return 1
    print(f"\nOK: {len(cases)} ca hợp lệ ({path.relative_to(ROOT) if path.is_relative_to(ROOT) else path})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
