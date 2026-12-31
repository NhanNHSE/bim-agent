// Kéo thả tường ngăn và cửa trên mặt bằng tầng. Hàm thuần: đọc bản thiết kế, trả lô thao tác đúng dạng máy chủ nhận.
//
// Phòng của một tầng lát kín mặt bằng, nên "kéo tường" là dời ranh giới chung: các phòng một bên nở ra đúng bằng phần
// các phòng bên kia co lại. Tường ngoài thuộc khối nhà (kéo theo mái, tầng trên) nên không kéo ở đây.
import { lowerCase } from "../format";
import { CORNER_GAP, DOOR_GAP, freeSpans, isExteriorDoor, spanOnLine } from "./doors";
import {
  blockOnStorey, doorCenter, isHorizontal, pointOnSide, roomOfDoor, roundMm, roundTo5cm, sharedSpan, sideLength,
  sideLine, SIDES, sideStart, storeyIndex, subtract, type Side, type Span,
} from "./geometry";
import { editOp } from "./ops";
import type { BanThietKe, Cua, EditOp, HCN, Khoi, Phong } from "./types";

const EPS = 1e-3;
const MIN_ROOM_WIDTH = 0.9; // không kéo cho phòng hẹp hơn chừng này
const WALL_GAP = 0.15; // tường ngăn cách mép cửa
const SNAP_DISTANCE = 0.15; // gần một hàng tường có sẵn chừng này thì bắt dính vào

/** Ranh giới kéo được giữa hai nhóm phòng. `axis` là trục nó di chuyển: "x" = tường dọc, kéo sang trái phải. */
export type MovableWall = {
  id: string;
  tang: string;
  axis: "x" | "y";
  v: number; // toạ độ hiện tại trên trục di chuyển
  span: Span; // hai đầu, trên trục kia
  low: Phong[]; // các phòng phía toạ độ nhỏ
  high: Phong[];
  min: number;
  max: number;
  minReason: string; // vì sao không kéo quá được
  maxReason: string;
  lockedReason: string | null; // lý do không kéo được
};

const axisRange = (h: HCN, axis: "x" | "y"): Span =>
  (axis === "x" ? [h.x, roundMm(h.x + h.rong)] : [h.y, roundMm(h.y + h.sau)]);
const crossRange = (h: HCN, axis: "x" | "y"): Span => axisRange(h, axis === "x" ? "y" : "x");
const overlapLength = (a: Span, b: Span) => Math.min(a[1], b[1]) - Math.max(a[0], b[0]);
const roomNames = (ds: Phong[]) => ds.map((p) => p.ten).join(", ");
export const wallName = (t: MovableWall) => `Tường giữa ${roomNames(t.low)} và ${roomNames(t.high)}`;

function covers(ds: Phong[], axis: "x" | "y", span: Span): boolean {
  return ds.reduce<Span[]>((rest, p) => subtract(rest, crossRange(p.hcn, axis)), [span]).every(([a, b]) => b - a < EPS);
}

/** Mọi tường ngăn của một tầng, mỗi tường là đoạn ngắn nhất dời được mà tầng vẫn kín. */
export function movableWalls(design: BanThietKe, tang: string): MovableWall[] {
  const phong = design.phong.filter((p) => p.tang === tang);
  const out = new Map<string, MovableWall>();
  for (const axis of ["x", "y"] as const)
    for (const p of phong)
      for (const q of phong) {
        const v = axisRange(p.hcn, axis)[1];
        if (Math.abs(axisRange(q.hcn, axis)[0] - v) > EPS) continue;
        if (overlapLength(crossRange(p.hcn, axis), crossRange(q.hcn, axis)) < EPS) continue;
        // lan sang các phòng cùng chạm đường này tới khi hai bên dài bằng nhau
        const lowSide = phong.filter((x) => Math.abs(axisRange(x.hcn, axis)[1] - v) < EPS);
        const highSide = phong.filter((x) => Math.abs(axisRange(x.hcn, axis)[0] - v) < EPS);
        let span: Span = crossRange(p.hcn, axis);
        let low: Phong[] = [];
        let high: Phong[] = [];
        for (let n = -1; n !== low.length + high.length; ) {
          n = low.length + high.length;
          low = lowSide.filter((x) => overlapLength(crossRange(x.hcn, axis), span) > EPS);
          high = highSide.filter((x) => overlapLength(crossRange(x.hcn, axis), span) > EPS);
          const m = [...low, ...high].map((x) => crossRange(x.hcn, axis));
          span = [Math.min(...m.map((d) => d[0])), Math.max(...m.map((d) => d[1]))];
        }
        const id = `${axis}|${low.map((x) => x.id).join("+")}|${high.map((x) => x.id).join("+")}`;
        if (!out.has(id)) out.set(id, withLimits(design, { id, tang, axis, v, span, low, high }));
      }
  return [...out.values()];
}

function withLimits(
  design: BanThietKe,
  t: Pick<MovableWall, "id" | "tang" | "axis" | "v" | "span" | "low" | "high">,
): MovableWall {
  const { axis, v, span, low, high } = t;
  let min = -Infinity;
  let max = Infinity;
  let minReason = "";
  let maxReason = "";
  const limitMin = (x: number, reason: string) => {
    if (x > min) [min, minReason] = [x, reason];
  };
  const limitMax = (x: number, reason: string) => {
    if (x < max) [max, maxReason] = [x, reason];
  };
  for (const p of low) limitMin(axisRange(p.hcn, axis)[0] + MIN_ROOM_WIDTH, `${p.ten} sẽ hẹp dưới 0,9 m`);
  for (const p of high) limitMax(axisRange(p.hcn, axis)[1] - MIN_ROOM_WIDTH, `${p.ten} sẽ hẹp dưới 0,9 m`);
  // cửa trên các tường vuông góc mà đầu tường này trượt dọc theo (kể cả cửa khai ở phòng bên): không cắt, không vượt
  const crossEdges = new Set([...low, ...high].flatMap((p) => crossRange(p.hcn, axis)));
  for (const line of crossEdges)
    for (const c of design.cua ?? []) {
      const d = spanOnLine(design, c, t.tang, axis === "x", line);
      if (!d) continue;
      const reason = `vướng ${c.loai === "cua_so" ? "cửa sổ" : "cửa đi"} ${c.id}`;
      if ((d[0] + d[1]) / 2 < v) limitMin(d[1] + WALL_GAP, reason);
      else limitMax(d[0] - WALL_GAP, reason);
    }
  min = Math.min(v, roundMm(Math.ceil((min - 1e-6) * 20) / 20));
  max = Math.max(v, roundMm(Math.floor((max + 1e-6) * 20) / 20));

  const i = storeyIndex(design, t.tang);
  const shaft = [...low, ...high].find((p) => p.loai === "thang" || p.loai === "thang_may");
  const blocks = design.khoi.filter((k) => blockOnStorey(k, i, design));
  const onEdge = (k: Khoi) =>
    axisRange(k.hcn, axis).some((x) => Math.abs(x - v) < EPS) && overlapLength(crossRange(k.hcn, axis), span) > EPS;
  const atBlockEdge = blocks.some((k) => k.thong_tang) && blocks.some(onEdge);
  let lockedReason: string | null = null;
  if (!covers(low, axis, span) || !covers(high, axis, span))
    lockedReason =
      "Tường này nối liền một đoạn tường ngoài nên không kéo riêng được. Muốn đổi thì sửa kích thước khối nhà.";
  else if (shaft)
    lockedReason =
      `${shaft.ten} phải thẳng hàng giữa các tầng nên không kéo được. Cần đổi thì sửa bằng số ở từng tầng.`;
  else if (atBlockEdge)
    lockedReason = "Tường này nằm đúng mép khối nhà nên không kéo được. Muốn đổi thì sửa kích thước khối nhà.";
  else if (max - min < EPS)
    lockedReason = `Tường này không còn chỗ dời: ${[minReason, maxReason].filter(Boolean).join("; ")}.`;
  return { ...t, min, max, minReason, maxReason, lockedReason };
}

/** Toạ độ đặt tường khi con trỏ ở `x`: trong giới hạn, bước 5 cm, bắt dính vào hàng tường khác. */
export function snapWall(design: BanThietKe, t: MovableWall, x: number): { v: number; note: string } {
  if (x <= t.min) return { v: t.min, note: t.minReason ? `Không kéo thêm được: ${t.minReason}.` : "" };
  if (x >= t.max) return { v: t.max, note: t.maxReason ? `Không kéo thêm được: ${t.maxReason}.` : "" };
  const i = storeyIndex(design, t.tang);
  const ownRooms = new Set([...t.low, ...t.high].map((p) => p.id));
  let best: { v: number; note: string; d: number } | null = null;
  for (const p of design.phong) {
    const j = storeyIndex(design, p.tang);
    if (Math.abs(j - i) > 1) continue;
    for (const v of axisRange(p.hcn, t.axis)) {
      const d = Math.abs(v - x);
      const isItself = i === j && ownRooms.has(p.id) && Math.abs(v - t.v) < EPS;
      if (isItself || d > SNAP_DISTANCE || v < t.min - EPS || v > t.max + EPS) continue;
      const wall = i === j ? "tường khác cùng tầng" : `tường ${lowerCase(design.tang[j].ten)}`;
      // cùng khoảng cách thì ưu tiên tường cùng tầng
      if (!best || d < best.d - 1e-9 || (d < best.d + 1e-9 && i === j))
        best = { v, d, note: `Thẳng hàng với ${wall}.` };
    }
  }
  if (best) return { v: best.v, note: best.note };
  return { v: Math.min(t.max, Math.max(t.min, roundTo5cm(x))), note: "" };
}

/** Dời tường tới toạ độ v. Cửa trên chính tường đó đi theo tường; cửa ở các tường khác đứng yên tại chỗ. */
export function moveWall(design: BanThietKe, t: MovableWall, v: number): EditOp[] {
  if (t.lockedReason || Math.abs(v - t.v) < EPS) return [];
  const ops: EditOp[] = [];
  for (const [rooms, isHighSide] of [[t.low, false], [t.high, true]] as const)
    for (const p of rooms) {
      const [a, b] = axisRange(p.hcn, t.axis);
      const [a2, b2] = isHighSide ? [v, b] : [a, v];
      const hcn: HCN = t.axis === "x"
        ? { ...p.hcn, x: a2, rong: roundMm(b2 - a2) }
        : { ...p.hcn, y: a2, sau: roundMm(b2 - a2) };
      ops.push(editOp("phong", p.id, { hcn }));
      for (const c of (design.cua ?? []).filter((x) => x.phong === p.id && isHorizontal(x.canh) === (t.axis === "x"))) {
        const offset = roundMm(a + doorCenter(c, p.hcn) - a2);
        if (offset !== c.cach_m) ops.push(editOp("cua", c.id, { cach_m: offset }));
      }
    }
  return ops;
}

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
  if (v.phong === c.phong && v.canh === c.canh && Math.abs(v.offset - oldOffset) < EPS) return [];
  const changes: Record<string, unknown> = { cach_m: v.offset };
  if (v.phong !== c.phong) changes.phong = v.phong;
  if (v.canh !== c.canh) changes.canh = v.canh;
  const ops: EditOp[] = [editOp("cua", c.id, changes)];
  const line = sideLine(p.hcn, c.canh);
  const sameWall = v.canh === c.canh && Math.abs(sideLine(q.hcn, v.canh) - line) <= EPS;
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

export type WallLine = { kind: "outer" | "inner" | "open" | "exposed"; a: [number, number]; b: [number, number] };

/** Nét tường của một tầng: tường ngoài, tường ngăn, ranh giới mở thông (không có tường), cạnh hở ra ngoài trời. */
export function wallLines(design: BanThietKe, tang: string): WallLine[] {
  const phong = design.phong.filter((p) => p.tang === tang);
  const out: WallLine[] = [];
  for (const p of phong)
    for (const c of SIDES) {
      const pointAt = (x: number): [number, number] =>
        (isHorizontal(c) ? [x, sideLine(p.hcn, c)] : [sideLine(p.hcn, c), x]);
      let outer: Span[] = [[sideStart(p.hcn, c), sideStart(p.hcn, c) + sideLength(p.hcn, c)]];
      for (const q of phong) {
        const d = q.id === p.id ? null : sharedSpan(p.hcn, c, q.hcn);
        if (!d) continue;
        outer = subtract(outer, d);
        if (c === "truoc" || c === "trai") continue; // mỗi ranh giới vẽ một lần
        const isOpen = (p.mo_thong ?? []).includes(q.id) || (q.mo_thong ?? []).includes(p.id);
        out.push({ kind: isOpen ? "open" : "inner", a: pointAt(d[0]), b: pointAt(d[1]) });
      }
      for (const [a, b] of outer)
        if (b - a > EPS) out.push({ kind: p.ho ? "exposed" : "outer", a: pointAt(a), b: pointAt(b) });
    }
  return out;
}
