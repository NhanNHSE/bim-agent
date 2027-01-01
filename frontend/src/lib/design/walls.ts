// Phần chung của kéo tường ngăn (innerWalls.ts) và kéo tường ngoài (outerWalls.ts): giới hạn kéo, bắt dính, đổi cỡ phòng
// hai bên; và nét tường để vẽ mặt bằng.
import { lowerCase } from "../format";
import { spanOnLine } from "./doors";
import {
  axisRange, crossRange, doorCenter, isHorizontal, moveEdge, roundMm, roundTo5cm, sharedSpan, sideLength, sideLine,
  SIDES, sideStart, storeyIndex, subtract, TOLERANCE, type Axis, type Span,
} from "./geometry";
import { editOp } from "./ops";
import type { BanThietKe, EditOp, Phong } from "./types";

export const MIN_ROOM_WIDTH = 0.9; // không kéo cho phòng hẹp hơn chừng này
const WALL_GAP = 0.15; // tường ngăn cách mép cửa của tường vuông góc
const SNAP_DISTANCE = 0.15; // gần một hàng tường có sẵn chừng này thì bắt dính vào

/** Một tường kéo được. Kéo tường là dời một đường thẳng: các phòng một bên nở ra, các phòng bên kia co lại. */
export type Wall = {
  id: string;
  name: string;
  tang: string; // tầng đang xem
  axis: Axis;
  v: number; // toạ độ hiện tại trên trục di chuyển
  spans: Span[]; // các đoạn tường ở tầng đang xem, trên trục kia
  low: Phong[]; // các phòng phía toạ độ nhỏ
  high: Phong[];
  min: number;
  max: number;
  minReason: string; // vì sao không kéo quá được
  maxReason: string;
  lockedReason: string | null; // lý do không kéo được
};
type WallLimits = Pick<Wall, "min" | "max" | "minReason" | "maxReason">;

/** Gom các giới hạn của một tường đang ở toạ độ v; giữ giới hạn chặt nhất mỗi phía cùng lý do của nó. */
export class LimitFinder {
  readonly v: number;
  private found: WallLimits = { min: -Infinity, max: Infinity, minReason: "", maxReason: "" };

  constructor(v: number) {
    this.v = v;
  }
  atLeast(x: number, reason: string) {
    if (x > this.found.min) this.found = { ...this.found, min: x, minReason: reason };
  }
  atMost(x: number, reason: string) {
    if (x < this.found.max) this.found = { ...this.found, max: x, maxReason: reason };
  }
  /** Làm tròn vào phía trong theo bước 5 cm; chỗ tường đang đứng luôn nằm trong giới hạn. */
  result(): WallLimits & { lockedReason: string | null } {
    const min = Math.min(this.v, roundMm(Math.ceil((this.found.min - 1e-6) * 20) / 20) + 0); // + 0: bỏ dấu của −0
    const max = Math.max(this.v, roundMm(Math.floor((this.found.max + 1e-6) * 20) / 20));
    const reasons = [this.found.minReason, this.found.maxReason].filter(Boolean).join("; ");
    const lockedReason = max - min < TOLERANCE ? `Tường này không còn chỗ dời: ${reasons}.` : null;
    return { ...this.found, min, max, lockedReason };
  }
}

/** Giới hạn do phòng hai bên của tầng `tang`: phòng không quá hẹp, tường không đi qua cửa của tường vuông góc.
 * `where` là phần thêm sau tên phòng, cửa khi chúng không ở tầng đang xem; `gap` là khoảng cách tới mép cửa. */
export function limitByRooms(
  limits: LimitFinder, design: BanThietKe, { tang, axis, low, high }: Pick<Wall, "tang" | "axis" | "low" | "high">,
  where = "", gap = WALL_GAP,
) {
  const tooNarrow = (p: Phong) => `${p.ten}${where} sẽ hẹp dưới 0,9 m`;
  for (const p of low) limits.atLeast(axisRange(p.hcn, axis)[0] + MIN_ROOM_WIDTH, tooNarrow(p));
  for (const p of high) limits.atMost(axisRange(p.hcn, axis)[1] - MIN_ROOM_WIDTH, tooNarrow(p));
  // cửa trên các tường vuông góc mà đầu tường này trượt dọc theo (kể cả cửa khai ở phòng bên): không cắt, không vượt
  const crossEdges = new Set([...low, ...high].flatMap((p) => crossRange(p.hcn, axis)));
  for (const line of crossEdges)
    for (const c of design.cua ?? []) {
      const d = spanOnLine(design, c, tang, axis === "x", line);
      if (!d) continue;
      const reason = `vướng ${c.loai === "cua_so" ? "cửa sổ" : "cửa đi"} ${c.id}${where}`;
      if ((d[0] + d[1]) / 2 < limits.v) limits.atLeast(d[1] + gap, reason);
      else limits.atMost(d[0] - gap, reason);
    }
}

/** Toạ độ đặt tường khi con trỏ ở `x`: trong giới hạn, bước 5 cm, bắt dính vào hàng tường khác. */
export function snapWall(design: BanThietKe, t: Wall, x: number): { v: number; note: string } {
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
      const isItself = ownRooms.has(p.id) && Math.abs(v - t.v) < TOLERANCE;
      if (isItself || d > SNAP_DISTANCE || v < t.min - TOLERANCE || v > t.max + TOLERANCE) continue;
      const wall = i === j ? "tường khác cùng tầng" : `tường ${lowerCase(design.tang[j].ten)}`;
      // cùng khoảng cách thì ưu tiên tường cùng tầng
      if (!best || d < best.d - 1e-9 || (d < best.d + 1e-9 && i === j))
        best = { v, d, note: `Thẳng hàng với ${wall}.` };
    }
  }
  if (best) return { v: best.v, note: best.note };
  return { v: Math.min(t.max, Math.max(t.min, roundTo5cm(x))), note: "" };
}

/** Đổi cỡ các phòng chạm tường. Cửa trên chính tường đó đi theo tường; cửa ở các tường khác đứng yên tại chỗ. */
export function resizeRooms(
  design: BanThietKe, { axis, low, high }: Pick<Wall, "axis" | "low" | "high">, v: number,
): EditOp[] {
  const ops: EditOp[] = [];
  for (const [rooms, side] of [[low, "low"], [high, "high"]] as const)
    for (const p of rooms) {
      const hcn = moveEdge(p.hcn, axis, side, v);
      ops.push(editOp("phong", p.id, { hcn }));
      const shift = axisRange(p.hcn, axis)[0] - axisRange(hcn, axis)[0];
      for (const c of (design.cua ?? []).filter((x) => x.phong === p.id && isHorizontal(x.canh) === (axis === "x"))) {
        const offset = roundMm(doorCenter(c, p.hcn) + shift);
        if (offset !== c.cach_m) ops.push(editOp("cua", c.id, { cach_m: offset }));
      }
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
        if (b - a > TOLERANCE) out.push({ kind: p.ho ? "exposed" : "outer", a: pointAt(a), b: pointAt(b) });
    }
  return out;
}
