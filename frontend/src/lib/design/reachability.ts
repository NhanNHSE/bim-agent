// Đi lại trong nhà: từ sân vào được những phòng nào, mỗi cửa đi mở ra đâu. Tính như luật `loi_di` của máy chủ
// (backend/rules/functional.py), để sửa lối đi ngay khi dời khối chứ không đợi tới lúc kiểm.
import { doorCenter, overlaps, pointOnSide, roomOfDoor, storeyIndex, type Side } from "./geometry";
import { groundStoreyId } from "./items";
import type { BanThietKe, Cua, HCN } from "./types";

const PROBE = 0.1; // m: điểm dò ở bên kia cửa
const OUTSIDE = "ngoai";
const OUTWARD: Record<Side, [number, number]> = { truoc: [0, -1], sau: [0, 1], trai: [-1, 0], phai: [1, 0] };

const contains = (h: HCN, [x, y]: [number, number]) => x > h.x && x < h.x + h.rong && y > h.y && y < h.y + h.sau;

/** Cửa đi mở sang đâu: mã phòng, ban công, mái bằng của tầng dưới, "ngoai" (sân); null là mở ra khoảng không. */
export function doorTarget(design: BanThietKe, c: Cua): string | null {
  const p = roomOfDoor(design, c)!;
  const [x, y] = pointOnSide(p.hcn, c.canh, doorCenter(c, p.hcn));
  const [nx, ny] = OUTWARD[c.canh as Side];
  const probe: [number, number] = [x + nx * PROBE, y + ny * PROBE];
  const room = design.phong.find((q) => q.tang === p.tang && contains(q.hcn, probe));
  if (room) return room.id;
  if (p.tang === groundStoreyId(design)) return OUTSIDE;
  const balcony = (design.ban_cong ?? []).find((b) => b.tang === p.tang && contains(b.hcn, probe));
  if (balcony) return balcony.id;
  const below = design.tang[storeyIndex(design, p.tang) - 1]?.id;
  return (design.mai ?? []).find((m) => m.kieu === "bang" && m.tren_tang === below && contains(m.hcn, probe))?.id ?? null;
}

/** Các phòng đi tới được từ sân. */
export function reachableRooms(design: BanThietKe): Set<string> {
  const links = new Map<string, string[]>();
  const link = (a: string, b: string) => {
    links.set(a, [...(links.get(a) ?? []), b]);
    links.set(b, [...(links.get(b) ?? []), a]);
  };
  for (const c of design.cua ?? []) {
    const to = c.loai === "cua_di" && roomOfDoor(design, c) ? doorTarget(design, c) : null;
    if (to) link(c.phong, to);
  }
  const ground = groundStoreyId(design);
  for (const p of design.phong) {
    for (const q of p.mo_thong ?? []) link(p.id, q);
    if (p.ho && p.tang === ground) link(p.id, OUTSIDE); // hiên, hành lang để hở
  }
  // thang chồng nhau nối hai tầng liền kề; tầng điển hình dùng phòng của tầng mẫu
  const shafts = (i: number) => {
    const t = design.tang[i];
    return design.phong.filter((p) => p.tang === (t.giong_tang ?? t.id) && ["thang", "thang_may"].includes(p.loai));
  };
  for (let i = 1; i < design.tang.length; i++)
    for (const p of shafts(i - 1)) for (const q of shafts(i)) if (p.loai === q.loai && overlaps(p.hcn, q.hcn)) link(p.id, q.id);

  const seen = new Set([OUTSIDE]);
  for (const at of seen) for (const next of links.get(at) ?? []) seen.add(next);
  return new Set(design.phong.map((p) => p.id).filter((id) => seen.has(id)));
}
