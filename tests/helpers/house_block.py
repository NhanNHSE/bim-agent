"""Nhà ở thử một khối cho test luật kết cấu và công năng."""

from __future__ import annotations


def H(x, y, w, d):
    return {"x": x, "y": y, "rong": w, "sau": d}


def room(i, ten, tang, loai, x, y, w, d, **kw):
    return {"id": i, "ten": ten, "tang": tang, "loai": loai, "hcn": H(x, y, w, d), **kw}


def block(khoi: dict, tang=(("T1", 3.6), ("T2", 3.3)), rong=30, dai=30) -> dict:
    """Bản thiết kế đơn giản: mỗi khối một phòng 'khác' ở tầng đầu của nó, không cửa."""
    return {
        "khuon": "ban-thiet-ke/1", "ten": "khoi", "tieu_de": "Khối", "khu_dat": {"rong_m": rong, "dai_m": dai},
        "tang": [{"id": i, "ten": i, "cao_m": h} for i, h in tang],
        "khoi": [{"id": k, "hcn": H(x, y, w, d), "tu_tang": a, "den_tang": b}
                 for k, (x, y, w, d, a, b) in khoi.items()],
        "phong": [room(f"P-{k}", k, a, "khac", x, y, w, d) for k, (x, y, w, d, a, _) in khoi.items()],
    }
