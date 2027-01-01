"""Chạy bộ chấm (thiết kế 3.7): mỗi ca chạy agent `lan` lần, chấm IFC, ghi bảng điểm.

    eval/ket-qua/<đợt chấm>/
        <mã ca>/lan-1/ ...   mỗi lần là một phiên agent (bản thiết kế, IFC, ảnh, nhật ký) + cham-ca.json
        bang-diem.json       bảng điểm cho máy đọc
        bang-diem.md         bảng điểm cho người đọc
        anh.md               ảnh phối cảnh bản bàn giao của từng lần, để duyệt bằng mắt (chỉ trên máy: ảnh gitignored)

- Tên đợt chấm mặc định = tên model + dấu vân tay của lời dặn, bộ công cụ, tiêu chí chấm ảnh, số vòng: đổi prompt hay
  model là sang đợt mới (để so sánh), giữ nguyên thì chạy lại là làm tiếp.
- Thứ tự: lần 1 của mọi ca, rồi lần 2, lần 3 (gói miễn phí ít lượt thì vẫn phủ được nhiều ca trước).
- Hết lượt gọi trong ngày: dừng cả bộ, trạng thái đã lưu. Lỗi AI ở một lần: lần đó tạm dừng, chuyển sang lần kế.
  Chạy lại thì bỏ qua lần đã xong, làm tiếp lần còn dở.
- Kết quả chấm lưu kèm khoá (mong_doi, chuẩn IFC, phiên bản máy chấm); khoá đổi thì tự chấm lại, không gọi AI.
- Bảng điểm luôn dựng lại từ các thư mục lần chạy, nên chạy bao nhiêu lần cũng ra cùng kết quả.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from collections import Counter
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from backend.agent import image_review
from backend.agent.loop import MAX_ROUNDS, run_agent
from backend.agent.prompts import system_prompt
from backend.agent.session import Session
from backend.agent.tools import SCORE_PASS, Renderer, Toolbox, render_preview, tool_specs
from backend.ai import Model
from backend.benchmark.grader import GRADER_VERSION, Criterion, GradeResult, grade, ifc_classes, measure_ifc
from backend.number_format import trimmed


@dataclass
class BenchmarkResult:
    out: Path
    chay: int  # số lần chạy xong ở lần gọi này
    tam_dung: bool  # còn lần chạy dở (hết lượt hoặc lỗi AI): chạy lại để làm tiếp
    het_luot: bool
    bang: dict[str, Any]


def run_name(model_name: str, render: bool, max_rounds: int = MAX_ROUNDS) -> str:
    h = hashlib.sha256()
    specs = json.dumps([asdict(t) for t in tool_specs(render)], ensure_ascii=False, sort_keys=True)
    for part in (system_prompt(), specs, image_review.SYSTEM, json.dumps(image_review.CRITERIA, ensure_ascii=False),
                 f"{max_rounds}|{SCORE_PASS}"):
        h.update(part.encode("utf-8") + b"\0")
    return f"{re.sub(r'[^A-Za-z0-9._-]+', '-', model_name)}-{h.hexdigest()[:6]}"


def _run_dir(out: Path, ca: dict[str, Any], k: int) -> Path:
    return out / ca["id"] / f"lan-{k}"


def _finished(d: Path) -> bool:
    return (d / "state.json").exists() and "ket_thuc" in Session(d).data


def run_benchmark(cases: list[dict[str, Any]], model: Model, out: Path, lan: int = 3,
                  render: Renderer | None = render_preview, max_rounds: int = MAX_ROUNDS,
                  log: Callable[[str], None] = lambda s: None) -> BenchmarkResult:
    out.mkdir(parents=True, exist_ok=True)
    done, paused, quota = 0, False, False
    for k in range(1, lan + 1):
        for ca in cases:
            d = _run_dir(out, ca, k)
            if _finished(d):
                continue
            s = Session.at(d, ca["mo_ta"].strip())
            log(f"{ca['id']}, lần {k}:")
            r = run_agent(s, model, Toolbox(s, model, render=render), max_rounds=max_rounds,
                          log=lambda m: log(f"  {m}"))
            log("  " + r.thong_diep.replace("\n", "\n  "))
            if r.xong:
                done += 1
            else:
                paused = True
                quota = r.ly_do == "het_luot"
            write_score_table(cases, out, lan, model.name, render is not None)
            if quota:
                break
        if quota:
            break
    bang = write_score_table(cases, out, lan, model.name, render is not None)
    return BenchmarkResult(out, done, paused, quota, bang)


# ───────────────────────── chấm từng lần ─────────────────────────


def _final_ifc(s: Session) -> tuple[int | None, Path | None]:
    """Bản được chấm: bản agent bàn giao (hoàn tất, hoặc bản tốt nhất khi ảnh không lên điểm), nếu không thì bản đã
    dựng mới nhất."""
    end = s.data.get("ket_thuc", {})
    built = s.data.get("kiem_tra", {})
    n = end.get("phien_ban") or (max(map(int, built)) if built else None)
    if n is None:
        return None, None
    p = s.dir / "ifc" / f"v{n:03d}.ifc"
    return n, (p if p.exists() else None)


def grade_run(ca: dict[str, Any], s: Session) -> dict[str, Any]:
    """Chấm một lần chạy đã xong; dùng lại kết quả cũ nếu khoá không đổi."""
    path = s.dir / "cham-ca.json"
    n, ifc = _final_ifc(s)
    khoa = hashlib.sha256(json.dumps({"mong_doi": ca["mong_doi"], "schema": ca.get("schema"),
                                      "may_cham": GRADER_VERSION,
                                      "ban": n}, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.get("khoa") == khoa:
            return old
    so_do, loi_do = None, None
    if ifc is not None and ca["mong_doi"].get("ket_qua", "dung_mo_hinh") == "dung_mo_hinh":
        try:
            so_do = measure_ifc(ifc, ifc_classes([ca]))
        except Exception as e:  # file hỏng không được làm sập cả bộ chấm
            loi_do = f"không đọc được {ifc.name}: {e}"
    kq: GradeResult = grade(ca, s.data.get("ket_thuc"), so_do)
    if loi_do:
        kq.tieu_chi.append(Criterion("đọc IFC", "đọc được", loi_do, False))
    row = {"khoa": khoa, "phien_ban": n, **kq.to_dict(), "truot": kq.truot}
    path.write_text(json.dumps(row, ensure_ascii=False, indent=1), encoding="utf-8")
    return row


# ───────────────────────── bảng điểm ─────────────────────────


def _row(out: Path, ca: dict[str, Any], k: int) -> dict[str, Any]:
    d = _run_dir(out, ca, k)
    row: dict[str, Any] = {"ca": ca["id"], "lan": k, "thu_muc": d.relative_to(out).as_posix()}
    if not (d / "state.json").exists():
        return {**row, "trang_thai": "chua_chay"}
    s = Session(d)
    u, st = s.data.get("usage", {}), s.data.get("vong_lap", {})
    row.update(vong=st.get("vong", 0), luot_goi=u.get("luot_goi", 0), token=u.get("token_vao", 0) + u.get(
        "token_ra", 0), thoi_gian_s=u.get("thoi_gian_s", 0.0),
        chua_dung_duoc=s.data.get("yeu_cau", {}).get("chua_dung_duoc", []))
    if "ket_thuc" not in s.data:
        return {**row, "trang_thai": "dang_do", "tam_dung": s.data.get("tam_dung", {}).get("ly_do")}
    g = grade_run(ca, s)
    n = g["phien_ban"]
    scores = {int(k): v["diem_chung"] for k, v in s.data.get("cham", {}).items()}
    diem = scores.get(n) if n else None
    top = max(scores.values()) if scores else None
    return {**row, "trang_thai": "xong", "ly_do": s.data["ket_thuc"]["ly_do"], "phien_ban": n, "diem_anh": diem,
            "diem_anh_cao_nhat": top,
            "dat": g["dat"], "so_dat": g["so_dat"], "so_tieu_chi": g["so_tieu_chi"], "truot": g["truot"]}


def _mean(xs: list[float]) -> float | None:
    return round(sum(xs) / len(xs), 1) if xs else None


def score_table(cases: list[dict[str, Any]], out: Path, lan: int, model_name: str, render: bool) -> dict[str, Any]:
    rows = [_row(out, ca, k) for k in range(1, lan + 1) for ca in cases]
    per_ca: dict[str, Any] = {}
    for ca in cases:
        mine = [r for r in rows if r["ca"] == ca["id"]]
        xong = [r for r in mine if r["trang_thai"] == "xong"]
        notes = list(dict.fromkeys(x for r in mine for x in r.get("chua_dung_duoc", [])))
        per_ca[ca["id"]] = {
            "ten": ca.get("ten", ""), "du_kien": lan, "xong": len(xong), "dat": sum(r["dat"] for r in xong),
            "agent_dat": sum(r["ly_do"] == "dat" for r in xong),
            "dung_vi": dict(Counter(r["ly_do"] for r in xong).most_common()),
            "tieu_chi_dat": _mean([r["so_dat"] / r["so_tieu_chi"] for r in xong if r["so_tieu_chi"]]),
            "vong_tb": _mean([r["vong"] for r in xong]), "luot_goi_tb": _mean([r["luot_goi"] for r in xong]),
            "thoi_gian_tb_s": _mean([r["thoi_gian_s"] for r in xong]),
            "truot": dict(Counter(t for r in xong for t in r["truot"]).most_common()), "chua_dung_duoc": notes,
        }
    xong = [r for r in rows if r["trang_thai"] == "xong"]
    tong = {"du_kien": len(rows), "xong": len(xong), "dang_do": sum(r["trang_thai"] == "dang_do" for r in rows),
            "dat": sum(r["dat"] for r in xong), "luot_goi": sum(r.get("luot_goi", 0) for r in rows),
            "thoi_gian_s": round(sum(r.get("thoi_gian_s", 0.0) for r in rows), 1)}
    return {"dot": out.name, "model": model_name, "render": render, "cap_nhat": time.strftime("%Y-%m-%d %H:%M"),
            "tong": tong, "ca": per_ca, "lan_chay": rows}


def write_score_table(cases: list[dict[str, Any]], out: Path, lan: int, model_name: str, render: bool) -> dict[str,
                                                                                                               Any]:
    b = score_table(cases, out, lan, model_name, render)
    (out / "bang-diem.json").write_text(json.dumps(b, ensure_ascii=False, indent=1), encoding="utf-8")
    (out / "bang-diem.md").write_text(markdown(b), encoding="utf-8")
    (out / "anh.md").write_text(image_page(b, out), encoding="utf-8")
    return b


def _number(x: float | None, d: int = 1) -> str:
    return "–" if x is None else trimmed(x, d)


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{round(100 * x)} %"


def _minutes(s: float | None) -> str:
    return "–" if s is None else f"{_number(s / 60)} phút"


STATUS_NAMES = {"chua_chay": "chưa chạy", "dang_do": "đang dở", "xong": "xong"}
END_REASONS = {"dat": "đạt", "hoi_lai": "hỏi lại", "be_tac": "bế tắc", "het_vong": "hết vòng", "dung": "dừng",
               "anh_chua_dat": "ảnh không lên điểm"}


def markdown(b: dict[str, Any]) -> str:
    t = b["tong"]
    lines = [
        f"# Bảng điểm bộ chấm: {b['dot']}", "",
        f"Model {b['model']} · render {'có' if b['render'] else 'không'} · cập nhật {b['cap_nhat']}", "",
        f"Đã chạy xong **{t['xong']}/{t['du_kien']}** lần ({t['dang_do']} lần đang dở) · máy chấm đạt "
        f"**{t['dat']}/{t['xong']}** · {t['luot_goi']} lượt gọi AI · {_minutes(t['thoi_gian_s'])}", "",
        "Đạt = mọi tiêu chí trong `mong_doi` của ca đều đạt (eval/cases.toml). Agent dừng vì \"đạt\" = code xác nhận "
        "không còn lỗi và điểm ảnh đạt ngưỡng.", "",
        "| Ca | Xong | Đạt | Agent dừng vì | Tiêu chí đạt (TB) | Vòng (TB) | Lượt gọi AI (TB) | Thời gian (TB) "
        "| Tiêu chí hay trượt |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for cid, c in b["ca"].items():
        stops = ", ".join(f"{END_REASONS.get(k, k)} {v}" for k, v in c["dung_vi"].items())
        miss = ", ".join(f"{k} ({v})" for k, v in list(c["truot"].items())[:6])
        lines.append(f"| {cid} | {c['xong']}/{c['du_kien']} | {c['dat']}/{c['xong']} | {stops} | "
                     f"{_pct(c['tieu_chi_dat'])} | {_number(c['vong_tb'])} | {_number(c['luot_goi_tb'])} | "
                     f"{_minutes(c['thoi_gian_tb_s'])} | {miss} |")
    notes = [(cid, c["chua_dung_duoc"]) for cid, c in b["ca"].items() if c["chua_dung_duoc"]]
    if notes:
        lines += ["", "## Chưa dựng được (agent tự ghi)", ""]
        lines += [f"- {cid}: {'; '.join(xs)}" for cid, xs in notes]
    lines += ["", "## Từng lần chạy", "",
              "| Ca | Lần | Trạng thái | Agent dừng vì | Bản | Điểm ảnh (cao nhất) | Tiêu chí đạt | Trượt | Thư mục |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in b["lan_chay"]:
        if r["trang_thai"] != "xong":
            lines.append(f"| {r['ca']} | {r['lan']} | {STATUS_NAMES[r['trang_thai']]} | | | | | | {r['thu_muc']} |")
            continue
        ban = f"v{r['phien_ban']:03d}" if r["phien_ban"] else "–"
        anh = f"{_number(r['diem_anh'])} ({_number(r.get('diem_anh_cao_nhat'))})"
        lines.append(f"| {r['ca']} | {r['lan']} | {'đạt' if r['dat'] else 'chưa đạt'} | "
                     f"{END_REASONS.get(r['ly_do'], r['ly_do'])} | {ban} | {anh} | "
                     f"{r['so_dat']}/{r['so_tieu_chi']} | {', '.join(r['truot'])} | {r['thu_muc']} |")
    return "\n".join(lines) + "\n"


def _image(out: Path, r: dict[str, Any]) -> tuple[str, int] | None:
    """Ảnh phối cảnh của bản bàn giao; bản đó chưa render (vd hết vòng) thì lấy bản đã render gần nhất trước nó."""
    n = r.get("phien_ban")
    for v in range(n or 0, 0, -1):
        p = out / r["thu_muc"] / "xem" / f"v{v:03d}" / "phoi_canh.png"
        if p.exists():
            return p.relative_to(out).as_posix(), v
    return None


def image_page(b: dict[str, Any], out: Path) -> str:
    """Trang ảnh để người dùng duyệt bằng mắt: mỗi ca một mục, mỗi lần chạy xong một ảnh kèm điểm."""
    lines = [f"# Ảnh các lần chạy: {b['dot']}", "",
             "Ảnh phối cảnh của bản agent bàn giao. Mở bằng xem trước markdown (VS Code: Ctrl+Shift+V). "
             "Điểm ảnh tính so với ảnh mốc là căn biệt thự mẫu = 7/10.", ""]
    for cid, c in b["ca"].items():
        mine = [r for r in b["lan_chay"] if r["ca"] == cid and r["trang_thai"] == "xong"]
        if not mine:
            continue
        lines += [f"## {cid}: {c.get('ten', '')}".rstrip(": "), ""]
        for r in mine:
            ly_do = END_REASONS.get(r["ly_do"], r["ly_do"])
            found = _image(out, r)
            if found is None:
                lines += [f"- Lần {r['lan']}: không có ảnh (agent dừng vì {ly_do})", ""]
                continue
            path, v = found
            note = "" if v == r["phien_ban"] else f" (ảnh của v{v:03d}, bản bàn giao chưa render)"
            lines += [f"**Lần {r['lan']}** · bản v{r['phien_ban']:03d}{note} · điểm ảnh {_number(r.get('diem_anh'))} · "
                      f"tiêu chí {r['so_dat']}/{r['so_tieu_chi']} · agent dừng vì {ly_do}", "",
                      f"![{cid} lần {r['lan']}]({path})", ""]
    return "\n".join(lines) + "\n"
