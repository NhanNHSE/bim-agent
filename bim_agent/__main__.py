"""Dòng lệnh bim-agent.

    python -m bim_agent kiem <ban-thiet-ke.json>          # kiểm bản thiết kế bằng bộ luật (không ghi file)
    python -m bim_agent dung <ban-thiet-ke.json> [--out]  # dựng IFC vào out/<ten>/model.ifc
    python -m bim_agent render <model.ifc> [--views ...]  # render ảnh + glTF bằng Blender chạy ngầm
    python -m bim_agent xuat <ban-thiet-ke.json> [--out] [--no-render] [--don-gia file.json]
                                                          # trọn bộ: IFC, kiểm tra, chi phí, bản vẽ, ảnh, báo cáo
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="python -m bim_agent")
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("kiem", help="kiểm tra bản thiết kế")
    k.add_argument("design")
    d = sub.add_parser("dung", help="dựng IFC từ bản thiết kế")
    d.add_argument("design")
    d.add_argument("--out", help="thư mục kết quả (mặc định out/<ten>)")
    r = sub.add_parser("render", help="render ảnh và xuất glTF từ IFC")
    r.add_argument("ifc")
    r.add_argument("--views", nargs="*", default=None, help="góc nhìn: phoi_canh, tam_mat, cat_ngang")
    r.add_argument("--size", default="1600x1000")
    r.add_argument("--samples", type=int, default=48)
    r.add_argument("--no-gltf", action="store_true")
    x = sub.add_parser("xuat", help="xuất trọn bộ: IFC, kiểm tra, khối lượng, chi phí, bản vẽ, ảnh, báo cáo")
    x.add_argument("design")
    x.add_argument("--out", help="thư mục kết quả (mặc định out/<ten>)")
    x.add_argument("--no-render", action="store_true", help="bỏ bước render Blender (nhanh hơn)")
    x.add_argument("--don-gia", help="bảng đơn giá JSON (mặc định bim_agent/cost/don_gia_tphcm_2026.json)")
    x.add_argument("--samples", type=int, default=48)
    a = ap.parse_args(argv)

    if a.cmd == "kiem":
        return cmd_check(a.design)
    if a.cmd == "dung":
        return cmd_build(a.design, a.out)
    if a.cmd == "xuat":
        return cmd_export(a.design, a.out, not a.no_render, a.don_gia, a.samples)
    return cmd_render(a.ifc, a.views, a.size, a.samples, not a.no_gltf)


def cmd_check(path: str) -> int:
    from bim_agent.design.check import DesignError, consistency, load

    try:
        bt = load(path)
    except DesignError as e:
        print(e)
        return 1
    from bim_agent.rules import check, text_report

    findings = [*consistency(bt), *check(bt)]
    print(f"Kiểm tra: {bt.tieu_de}")
    print(text_report(findings))
    return 1 if any(f.muc == "loi" for f in findings) else 0


def cmd_build(path: str, out: str | None) -> int:
    from bim_agent.build.assemble import assemble
    from bim_agent.build.ifc_writer import write
    from bim_agent.design.check import DesignError, consistency, load

    t0 = time.perf_counter()
    try:
        bt = load(path)
    except DesignError as e:
        print(e)
        return 1
    model = assemble(bt)
    findings = [*consistency(bt), *model.findings]
    for f in findings:
        print(f)
    if model.errors():
        return 1
    out_dir = Path(out) if out else ROOT / "out" / bt.ten
    ifc = write(model, out_dir / "model.ifc")
    counts: dict[str, int] = {}
    for e in model.elements:
        counts[e.ifc_class] = counts.get(e.ifc_class, 0) + 1
    report = {
        "ten": bt.ten,
        "ifc": str(ifc),
        "so_cau_kien": counts,
        "so_phong": len(model.spaces),
        "phat_hien": [str(f) for f in findings],
        "giay": round(time.perf_counter() - t0, 2),
    }
    (out_dir / "build.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Đã dựng {ifc} ({ifc.stat().st_size // 1024} KB) trong {report['giay']} s")
    print("  " + ", ".join(f"{k} {v}" for k, v in sorted(counts.items())))
    return 0


def cmd_export(path: str, out: str | None, render: bool, prices: str | None, samples: int) -> int:
    from bim_agent.design.check import DesignError
    from bim_agent.export import _num, export, ty

    t0 = time.perf_counter()
    try:
        r = export(path, out, render=render, prices=prices, samples=samples)
    except DesignError as e:
        print(e)
        return 1
    n = r.counts
    print(f"Xuất {r.bt.tieu_de} vào {r.out} trong {time.perf_counter() - t0:.0f} s")
    print(f"  Kiểm tra: {n['loi']} lỗi, {n['canh_bao']} cảnh báo, {n['goi_y']} gợi ý (xem kiem-tra.txt)")
    if r.cost is not None:
        print(f"  Chi phí ước tính: {ty(r.cost.tong)}, {_num(r.cost.tren_m2 / 1e6, 2)} triệu đ/m² sàn")
    if r.sheets:
        print(f"  Bản vẽ: {len(r.sheets)} tờ A3 (ban-ve.pdf, ban-ve.dxf)")
    for note in r.notes:
        print(f"  {note}")
    print(f"  Báo cáo: {r.out / 'bao-cao.md'}")
    return 1 if n["loi"] else 0


def cmd_render(ifc: str, views: list[str] | None, size: str, samples: int, gltf: bool) -> int:
    from bim_agent.render.runner import RenderError, render

    w, h = (int(v) for v in size.lower().split("x"))
    try:
        outputs = render(Path(ifc), views=views, width=w, height=h, samples=samples, gltf=gltf)
    except RenderError as e:
        print(f"Render lỗi: {e}")
        return 1
    for p in outputs:
        print(p)
    return 0


if __name__ == "__main__":
    sys.exit(main())
