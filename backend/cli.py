"""Các lệnh chạy tay, đều qua `python -m backend <lệnh>`.

    python -m backend kiem <ban-thiet-ke.json>          # kiểm bản thiết kế bằng bộ luật (không ghi file)
    python -m backend dung <ban-thiet-ke.json> [--out]  # dựng IFC vào out/<ten>/model.ifc
    python -m backend render <model.ifc> [--views ...]  # render ảnh + glTF bằng Blender chạy ngầm
    python -m backend xuat <ban-thiet-ke.json> [--out] [--no-render] [--don-gia file.json]
                                                          # trọn bộ: IFC, kiểm tra, chi phí, bản vẽ, ảnh, báo cáo
    python -m backend ai-thu                            # thử key Gemini trong .env (tốn 1 lượt gọi)
    python -m backend thiet-ke "<mô tả>" [--khong-render] [--khong-xuat]
                                                          # agent tự thiết kế, kiểm tra, sửa tới khi đạt rồi xuất
    python -m backend thiet-ke --tiep out/phien/<...>   # chạy tiếp phiên tạm dừng (hết lượt, lỗi mạng)
    python -m backend cham-ca [--ca 02,03] [--lan 3]    # bộ chấm: chạy agent trên các ca eval/cases.toml,
                                                          # chấm IFC, bảng điểm eval/ket-qua/<đợt>/bang-diem.md;
                                                          # chạy lại là làm tiếp (bỏ qua lần đã xong)
    python -m backend web [--cong 8765] [--khong-mo]    # giao diện web, cần build frontend/ trước
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from backend.outputs.render.blender.viewpoints import CORNERS
from backend.paths import BENCHMARK_RESULTS, CASES_FILE, FRONTEND_DIST, OUT, PROJECTS


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="python -m backend")
    sub = ap.add_subparsers(dest="cmd", required=True)
    k = sub.add_parser("kiem", help="kiểm tra bản thiết kế")
    k.add_argument("design")
    d = sub.add_parser("dung", help="dựng IFC từ bản thiết kế")
    d.add_argument("design")
    d.add_argument("--out", help="thư mục kết quả (mặc định out/<ten>)")
    r = sub.add_parser("render", help="render ảnh và xuất glTF từ IFC")
    r.add_argument("ifc")
    r.add_argument("--views", nargs="*", default=None,
                   help="góc nhìn: phoi_canh, tam_mat, ben_trong (đứng trong không gian lớn nhất), cat_1, cat_2… (cắt "
                        "ngang từng tầng, tính từ tầng thấp nhất)")
    r.add_argument("--corner", choices=CORNERS, default=CORNERS[0], help="nhìn từ phía nào của nhà")
    r.add_argument("--size", default="1600x1000")
    r.add_argument("--samples", type=int, default=48)
    r.add_argument("--no-gltf", action="store_true")
    x = sub.add_parser("xuat", help="xuất trọn bộ: IFC, kiểm tra, khối lượng, chi phí, bản vẽ, ảnh, báo cáo")
    x.add_argument("design")
    x.add_argument("--out", help="thư mục kết quả (mặc định out/<ten>)")
    x.add_argument("--no-render", action="store_true", help="bỏ bước render Blender (nhanh hơn)")
    x.add_argument("--don-gia", help="bảng đơn giá JSON (mặc định backend/outputs/cost/prices_tphcm_2026.json)")
    x.add_argument("--samples", type=int, default=48)
    sub.add_parser("ai-thu", help="thử key Gemini trong .env (tốn 1 lượt gọi)")
    t = sub.add_parser("thiet-ke", help="agent tự thiết kế từ lời mô tả, kiểm tra, sửa tới khi đạt rồi xuất")
    t.add_argument("mo_ta", nargs="?", help="lời mô tả công trình (hoặc dùng --file)")
    t.add_argument("--file", help="đọc lời mô tả từ file văn bản")
    t.add_argument("--tiep", help="thư mục phiên làm việc cần chạy tiếp")
    t.add_argument("--out", help="thư mục chứa các phiên (mặc định out/phien)")
    t.add_argument("--khong-render", action="store_true", help="không render và chấm ảnh (nhẹ máy, ít lượt gọi)")
    t.add_argument("--khong-xuat", action="store_true", help="đạt rồi thì dừng, không xuất trọn bộ")
    t.add_argument("--vong", type=int, default=8, help="số vòng tối đa (mặc định 8)")
    c = sub.add_parser("cham-ca", help="bộ chấm: chạy agent trên các ca kiểm thử, chấm IFC, ghi bảng điểm")
    c.add_argument("--ca", help="chỉ chạy các ca này, vd 02,03 (mặc định: tất cả)")
    c.add_argument("--lan", type=int, default=3, help="số lần chạy mỗi ca (mặc định 3)")
    c.add_argument("--ten", help="tên đợt chấm (mặc định: model + dấu vân tay prompt; cùng tên là chạy tiếp)")
    c.add_argument("--khong-render", action="store_true", help="không render và chấm ảnh (nhẹ máy, ít lượt gọi)")
    c.add_argument("--vong", type=int, default=8, help="số vòng tối đa mỗi lần (mặc định 8)")
    c.add_argument("--file", help="file ca kiểm thử (mặc định eval/cases.toml)")
    c.add_argument("--out", help="thư mục chứa các đợt chấm (mặc định eval/ket-qua)")
    w = sub.add_parser("web", help="mở giao diện web trên máy (chỉ nghe ở 127.0.0.1)")
    w.add_argument("--cong", type=int, default=8765, help="cổng (mặc định 8765)")
    w.add_argument("--khong-mo", action="store_true", help="không tự mở trình duyệt")
    w.add_argument("--du-an", help="thư mục chứa các dự án (mặc định du-an/)")
    a = ap.parse_args(argv)

    if a.cmd == "kiem":
        return cmd_check(a.design)
    if a.cmd == "dung":
        return cmd_build(a.design, a.out)
    if a.cmd == "xuat":
        return cmd_export(a.design, a.out, not a.no_render, a.don_gia, a.samples)
    if a.cmd == "ai-thu":
        return cmd_ai_check()
    if a.cmd == "thiet-ke":
        return cmd_design(a)
    if a.cmd == "cham-ca":
        return cmd_bench(a)
    if a.cmd == "web":
        return cmd_web(a)
    return cmd_render(a.ifc, a.views, a.corner, a.size, a.samples, not a.no_gltf)


def cmd_check(path: str) -> int:
    from backend.design.consistency import consistency
    from backend.design.loader import DesignError, load

    try:
        bt = load(path)
    except DesignError as e:
        print(e)
        return 1
    from backend.rules import check, text_report

    findings = [*consistency(bt), *check(bt)]
    print(f"Kiểm tra: {bt.tieu_de}")
    print(text_report(findings))
    return 1 if any(f.muc == "loi" for f in findings) else 0


def cmd_build(path: str, out: str | None) -> int:
    from backend.building.assembly.assembler import assemble
    from backend.building.ifc_writer import write
    from backend.design.consistency import consistency
    from backend.design.loader import DesignError, load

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
    out_dir = Path(out) if out else OUT / bt.ten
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
    from backend.design.loader import DesignError
    from backend.number_format import thousands
    from backend.outputs.export import export
    from backend.outputs.report import fmt_billion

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
        print(f"  Chi phí ước tính: {fmt_billion(r.cost.tong)}, {thousands(r.cost.tren_m2 / 1e6, 2)} triệu đ/m² sàn")
    if r.sheets:
        print(f"  Bản vẽ: {len(r.sheets)} tờ A3 (ban-ve.pdf, ban-ve.dxf)")
    for note in r.notes:
        print(f"  {note}")
    print(f"  Báo cáo: {r.out / 'bao-cao.md'}")
    return 1 if n["loi"] else 0


def cmd_render(ifc: str, views: list[str] | None, corner: str, size: str, samples: int, gltf: bool) -> int:
    from backend.outputs.render.runner import RenderError, render

    w, h = (int(v) for v in size.lower().split("x"))
    try:
        outputs = render(Path(ifc), views=views, width=w, height=h, samples=samples, gltf=gltf,
                         corner=corner)
    except RenderError as e:
        print(f"Render lỗi: {e}")
        return 1
    for p in outputs:
        print(p)
    return 0



def cmd_ai_check() -> int:
    """Gửi một câu hỏi rất ngắn để biết key, model và mạng đều dùng được."""
    from backend.ai import AIError, load_settings, make_model

    s = load_settings()
    print(f"Model: {s.model}; giãn nhịp {s.rpm:g} lượt/phút; key: {'có' if s.api_key else 'chưa có'}")
    try:
        m = make_model(s)
        schema = {"type": "object", "required": ["so_tang", "loi_chao"],
                  "properties": {"so_tang": {"type": "integer"}, "loi_chao": {"type": "string"}}}
        r = m.ask_json("Trả lời ngắn gọn bằng tiếng Việt.",
                       "Ngôi nhà ba tầng có mấy tầng? Kèm một câu chào ngắn.", schema)
    except AIError as e:
        print(f"Chưa gọi được {s.model}: {e}")
        return 1
    print(f"{s.model} trả lời: {r.get('loi_chao', '')} (số tầng: {r.get('so_tang')})")
    print(f"Đã dùng {m.usage.calls} lượt, {m.usage.tokens_in} token vào, {m.usage.tokens_out} token ra.")
    return 0 if r.get("so_tang") == 3 else 1


def cmd_design(a: argparse.Namespace) -> int:
    """Chạy agent. Mã thoát: 0 đạt, 1 dừng chưa đạt, 2 cần người dùng trả lời, 3 tạm dừng (chạy tiếp được)."""
    from backend import ai
    from backend.agent.loop import run_agent
    from backend.agent.session import Session
    from backend.agent.tools import Toolbox, render_preview

    if a.tiep:
        session = Session.open(Path(a.tiep))
    else:
        mo_ta = Path(a.file).read_text(encoding="utf-8") if a.file else (a.mo_ta or "")
        if not mo_ta.strip():
            print("Cần lời mô tả công trình: python -m backend thiet-ke \"<mô tả>\" hoặc --file mo-ta.txt")
            return 1
        session = Session.create(Path(a.out) if a.out else OUT / "phien", mo_ta.strip())
    print(f"Phiên làm việc: {session.dir}")
    try:
        model = ai.make_model()
    except ai.AIError as e:
        print(e)
        return 3
    box = Toolbox(session, model, render=None if a.khong_render else render_preview)
    r = run_agent(session, model, box, max_rounds=a.vong, log=lambda s: print(f"  {s}"))
    print(r.thong_diep)
    print(f"Đã dùng {r.usage.calls} lượt gọi AI ở lần chạy này ({r.usage.tokens_in + r.usage.tokens_out} token).")
    if not r.xong:
        print(f"Chạy tiếp: python -m backend thiet-ke --tiep {session.dir}")
        return 3
    if r.ly_do == "hoi_lai":
        print("Sửa lời mô tả theo một trong các cách trên rồi chạy lại.")
        return 2
    if r.ly_do != "dat":
        if r.phien_ban:
            which = "tốt nhất" if r.ly_do == "anh_chua_dat" else "mới nhất"
            print(f"Xem hoặc xuất bản {which}: python -m backend xuat {session.dir / f'v{r.phien_ban:03d}.json'}")
        return 1
    if not a.khong_xuat:
        from backend.outputs.export import export

        design = session.dir / f"v{r.phien_ban:03d}.json"
        k = export(design, session.dir / "xuat", render=not a.khong_render, log=lambda s: print(f"  {s}"))
        print(f"Đã xuất trọn bộ: {k.out / 'bao-cao.md'}")
    return 0


def cmd_bench(a: argparse.Namespace) -> int:
    """Bộ chấm. Mã thoát: 0 đã chạy xong mọi lần, 1 sai đối số, 3 còn lần dở (hết lượt, lỗi AI): chạy lại để tiếp."""
    from backend import ai
    from backend.agent.tools import render_preview
    from backend.benchmark.grader import load_cases, select_cases
    from backend.benchmark.runner import run_benchmark, run_name

    try:
        cases = select_cases(load_cases(Path(a.file) if a.file else CASES_FILE), a.ca)
    except (ValueError, OSError, KeyError) as e:
        print(f"Không chọn được ca: {e}")
        return 1
    try:
        model = ai.make_model()
    except ai.AIError as e:
        print(e)
        return 3
    render = None if a.khong_render else render_preview
    ten = a.ten or run_name(model.name, render is not None, a.vong)
    out = Path(a.out) if a.out else BENCHMARK_RESULTS
    print(f"Đợt chấm {ten}: {len(cases)} ca × {a.lan} lần, kết quả ở {out / ten}")
    r = run_benchmark(cases, model, out / ten, lan=a.lan, render=render, max_rounds=a.vong, log=print)
    t = r.bang["tong"]
    print(f"Đã chạy xong {t['xong']}/{t['du_kien']} lần, máy chấm đạt {t['dat']}/{t['xong']}, "
          f"{t['luot_goi']} lượt gọi AI. Bảng điểm: {r.out / 'bang-diem.md'}")
    if r.tam_dung:
        print("Hết lượt gọi Gemini trong ngày; trạng thái đã lưu." if r.het_luot
              else "Có lần chạy bị lỗi AI; trạng thái đã lưu.")
        again = [f"--ten {ten}", f"--lan {a.lan}", f"--vong {a.vong}"]
        again += [f"--ca {a.ca}"] if a.ca else []
        again += ["--khong-render"] if a.khong_render else []
        again += [f"--file {a.file}"] if a.file else []
        again += [f"--out {a.out}"] if a.out else []
        print(f"Chạy tiếp: python -m backend cham-ca {' '.join(again)}")
        return 3
    return 0


def cmd_web(a: argparse.Namespace) -> int:
    """Giao diện web. Chỉ nghe ở 127.0.0.1: không mở ra mạng, không đăng nhập (máy một người dùng)."""
    import threading
    import webbrowser

    import uvicorn

    from backend.server.app import create_app

    app = create_app(du_an=Path(a.du_an) if a.du_an else PROJECTS)
    url = f"http://127.0.0.1:{a.cong}"
    if not (FRONTEND_DIST / "index.html").exists():
        print("Chưa build giao diện: cd frontend && npm ci && npm run build")
    print(f"Giao diện: {url}  (Ctrl+C để tắt)")
    if not a.khong_mo:
        threading.Timer(1.5, webbrowser.open, (url,)).start()
    uvicorn.run(app, host="127.0.0.1", port=a.cong, log_level="warning")
    return 0
