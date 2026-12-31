"""Chạy agent với model giả đọc kịch bản: các kịch bản mẫu và phiên đã chạy xong để test màn hình."""

from __future__ import annotations

from pathlib import Path

from backend.agent.loop import follow_up, run_agent
from backend.agent.session import Session
from backend.agent.tools import Toolbox
from backend.ai.fake import ScriptedModel
from tests.helpers.designs import HOUSE, NO_DOOR


def fake_render(ifc: Path, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / "phoi_canh.png"
    p.write_bytes(b"\x89PNG anh gia " + ifc.name.encode())
    return p


def score(diem: float):
    return {"tieu_chi": [{"ten": "hình khối", "diem": diem, "nhan_xet": "ổn"}], "diem_chung": diem,
            "can_sua": [] if diem >= 7 else ["mái quá phẳng"]}


def step(*calls, text=""):
    return {"text": text, "calls": list(calls)}


ADD_DOOR = {"thao_tac": [{"lam": "them", "muc": "cua", "gia_tri": HOUSE["cua"][0]}]}
FIX_ROUND = [
    step(("ghi_yeu_cau", {"yeu_cau": ["2 phòng", "mái dốc"], "tu_quyet": ["cao tầng 3,3 m"]}),
         ("viet_thiet_ke", {"ban_thiet_ke": NO_DOOR})),
    step(("dung_va_kiem_tra", {})),
    step(("sua_thiet_ke", ADD_DOOR)),
    step(("dung_va_kiem_tra", {})),
    step(("render_va_cham", {})),
    step(("hoan_tat", {"tom_tat": "Nhà hai phòng."})),
]


def run(tmp_path, script, scores=(8.0,)):
    s = Session.create(tmp_path / "phien", "Nhà một tầng hai phòng, mái dốc.")
    model = ScriptedModel(list(script), json_replies=[score(x) for x in scores])
    run_agent(s, model, Toolbox(s, model, render=fake_render))
    return Session.open(s.dir)


ROOF = {"thao_tac": [{"lam": "sua", "muc": "mai", "id": "M1", "gia_tri": {"doc_deg": 35}}]}
RENAME = {"thao_tac": [{"lam": "sua", "muc": "phong", "id": "P2", "gia_tri": {"ten": "Phòng làm việc"}}]}
THREE_ROUNDS = FIX_ROUND[:4] + [step(("render_va_cham", {})), step(("sua_thiet_ke", ROOF)),
                                step(("dung_va_kiem_tra", {})), step(("render_va_cham", {})),
                                step(("hoan_tat", {"tom_tat": "Nhà hai phòng, mái dốc 35°."}))]


def three_rounds(tmp_path):
    return run(tmp_path, THREE_ROUNDS, scores=(6.0, 8.0))


def with_follow_up(tmp_path, text="Đổi phòng ngủ thành phòng làm việc."):
    s = three_rounds(tmp_path)
    follow_up(s, text)
    s = Session.open(s.dir)
    model = ScriptedModel([step(("sua_thiet_ke", RENAME)), step(("dung_va_kiem_tra", {})),
                           step(("hoan_tat", {"tom_tat": "Đã đổi thành phòng làm việc."}))])
    run_agent(s, model, Toolbox(s, model, render=None))
    return Session.open(s.dir)
