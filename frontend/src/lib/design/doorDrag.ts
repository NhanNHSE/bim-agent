// Kéo cửa trên mặt bằng tầng: tìm những chỗ đặt được, chỗ gần con trỏ nhất, và dời cửa. Hàm thuần, trả lô thao tác đúng
// dạng máy chủ nhận.
import { CORNER_GAP, DOOR_GAP, freeSpans, isExteriorDoor } from "./doors";
import {
  doorCenter, isHorizontal, pointOnSide, roomOfDoor, roundMm, roundTo5cm, sharedSpan, sideLength, sideLine, SIDES,
  sideStart, storeyIndex, TOLERANCE, type Side,
} from "./geometry";
import { editOp } from "./ops";
import type { BanThietKe, Cua, EditOp } from "./types";

/** Một đoạn tường đặt được cửa đang kéo: tâm cửa cách đầu cạnh từ `min` tới `max`. */
export type DoorSlot = { phong: string; canh: Side; min: number; max: number };

export type DoorPlace = { phong: string; canh: Side; offset: number };

/** Những chỗ cửa c dời tới được trên cùng tầng. Cửa ra ngoài chỉ sang tường ngoài, cửa trong nhà chỉ sang tường ngăn;
 * cửa thang máy chỉ trượt trên cạnh của nó. Luôn có chỗ hiện tại. */
export function doorSlots(design: BanThietKe, c: Cua): DoorSlot[] {
  const home = roomOfDoor(design, c);
  if (!home) return [];
  const withoutDoor: BanThietKe = { ...design, cua: (design.cua ?? []).filter((x) => x.id !== c.id) };
  const exterior = isExteriorDoor(design, c);
  const gap = exterior ? CORNER_GAP : DOOR_GAP;
  const center = doorCenter(c, home.hcn);
  const out: DoorSlot[] = [{ phong: home.id, canh: c.canh as Side, min: center, max: center }];
  for (const p of design.phong.filter((x) => x.tang === home.tang))
    for (const side of SIDES) {
      if (c.mau === "thang_may" && (p.id !== home.id || side !== c.canh)) continue;
      for (const [a, b] of freeSpans(withoutDoor, p, side, c.loai, exterior)) {
        const min = roundMm(Math.ceil((a - sideStart(p.hcn, side) + gap + c.rong_m / 2 - 1e-6) * 20) / 20);
        const max = roundMm(Math.floor((b - sideStart(p.hcn, side) - gap - c.rong_m / 2 + 1e-6) * 20) / 20);
        if (max >= min - 1e-9) out.push({ phong: p.id, canh: side, min, max });
      }
    }
  return out;
}

/** Chỗ gần con trỏ nhất. Tường hiện tại được ưu tiên một chút để cửa không nhảy qua lại ở góc phòng. */
export function nearestPlace(design: BanThietKe, c: Cua, slots: DoorSlot[], x: number, y: number): DoorPlace {
  let best: (DoorPlace & { d: number }) | null = null;
  for (const s of slots) {
    const h = design.phong.find((p) => p.id === s.phong)!.hcn;
    const along = (isHorizontal(s.canh) ? x : y) - sideStart(h, s.canh);
    let offset = s.max > s.min ? Math.min(s.max, Math.max(s.min, roundTo5cm(along))) : s.min;
    const middle = sideLength(h, s.canh) / 2; // bắt dính vào giữa cạnh phòng
    if (Math.abs(offset - middle) < 0.1 && middle >= s.min - 1e-9 && middle <= s.max + 1e-9) offset = roundMm(middle);
    const [px, py] = pointOnSide(h, s.canh, offset);
    const sameRoom = s.phong === c.phong;
    const d = Math.hypot(px - x, py - y) + (sameRoom ? 0 : 0.05) + (sameRoom && s.canh === c.canh ? 0 : 0.2);
    if (!best || d < best.d - 1e-9) best = { phong: s.phong, canh: s.canh, offset, d };
  }
  const { d: _, ...r } = best!;
  return r;
}

/** Dời cửa tới vị trí mới; bậc tam cấp đặt đúng giữa trước cửa thì đi theo khi cửa trượt trên cùng một tường. */
export function moveDoor(design: BanThietKe, c: Cua, v: DoorPlace): EditOp[] {
  const p = roomOfDoor(design, c)!;
  const q = design.phong.find((x) => x.id === v.phong)!;
  const oldOffset = doorCenter(c, p.hcn);
  if (v.phong === c.phong && v.canh === c.canh && Math.abs(v.offset - oldOffset) < TOLERANCE) return [];
  const changes: Record<string, unknown> = { cach_m: v.offset };
  if (v.phong !== c.phong) changes.phong = v.phong;
  if (v.canh !== c.canh) changes.canh = v.canh;
  const ops: EditOp[] = [editOp("cua", c.id, changes)];
  const line = sideLine(p.hcn, c.canh);
  const sameWall = v.canh === c.canh && Math.abs(sideLine(q.hcn, v.canh) - line) <= TOLERANCE;
  if (!sameWall || storeyIndex(design, p.tang) !== design.tang.findIndex((t) => !t.ham)) return ops;
  const center = sideStart(p.hcn, c.canh) + oldOffset;
  const shift = sideStart(q.hcn, v.canh) + v.offset - center;
  for (const b of design.bac ?? []) {
    const horizontal = isHorizontal(c.canh);
    const [a, z] = horizontal ? [b.hcn.x, b.hcn.rong] : [b.hcn.y, b.hcn.sau];
    if (sharedSpan(p.hcn, c.canh as Side, b.hcn) && Math.abs(a + z / 2 - center) < 0.06)
      ops.push(editOp("bac", b.id, { hcn: { ...b.hcn, [horizontal ? "x" : "y"]: roundMm(a + shift) } }));
  }
  return ops;
}

/** Các cửa máy chủ đã dời thêm so với bản gửi đi: mã của những cửa có chỗ khác nhau giữa hai bản. */
export function shiftedDoors(sent: BanThietKe, saved: BanThietKe): string[] {
  const offsets = new Map((sent.cua ?? []).map((c) => [c.id, c.cach_m]));
  return (saved.cua ?? []).filter((c) => offsets.has(c.id) && offsets.get(c.id) !== c.cach_m).map((c) => c.id);
}

/** Câu báo các cửa máy chủ đã dời; rỗng nếu không dời cửa nào. */
export const movedDoorsText = (ids: string[]): string =>
  ids.length ? `Đã dời ${ids.length > 4 ? `${ids.length} cửa` : ids.join(", ")} để né cột trong tường.` : "";
