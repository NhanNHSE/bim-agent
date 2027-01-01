// Kéo cột khai riêng (cột hiên, cột sảnh) trên mặt bằng tầng. Cột của khung nhà do máy tự đặt theo khối nhà, không kéo ở
// đây. Hàm thuần, trả lô thao tác đúng dạng máy chủ nhận.
import { formatNumber, lowerCase } from "../format";
import { roundMm, roundTo5cm, storeyIndex, TOLERANCE } from "./geometry";
import { editOp } from "./ops";
import type { BanCong, BanThietKe, Cot, EditOp } from "./types";

const SNAP_DISTANCE = 0.08; // gần thẳng hàng hay gần đối xứng chừng này thì bắt dính
const COLUMN_GAP = 0.05; // khe tối thiểu giữa hai thân cột

const radius = (c: Cot) => (c.duong_kinh_m ?? 0.32) / 2;

export type MovableColumn = {
  column: Cot;
  stack: Cot[]; // các cột chồng thẳng nhau ở các tầng: dời cùng lúc
  porch: BanCong | null; // sảnh, ban công mà cột đứng trên hoặc đỡ: cột không ra khỏi đó
  min: [number, number]; // giới hạn tâm cột
  max: [number, number];
};
export type ColumnPlace = { x: number; y: number; note: string };

export function movableColumn(design: BanThietKe, column: Cot): MovableColumn {
  const stack = (design.cot ?? []).filter(
    (c) => Math.abs(c.x - column.x) < TOLERANCE && Math.abs(c.y - column.y) < TOLERANCE);
  const i = storeyIndex(design, column.tang);
  const min: [number, number] = [0, 0];
  const max: [number, number] = [design.khu_dat.rong_m, design.khu_dat.dai_m];
  let porch: BanCong | null = null;
  for (const b of design.ban_cong ?? []) {
    const j = storeyIndex(design, b.tang);
    const from = [b.hcn.x, b.hcn.y];
    const to = [b.hcn.x + b.hcn.rong, b.hcn.y + b.hcn.sau];
    const at = [column.x, column.y];
    if ((j !== i && j !== i + 1) || at.some((v, k) => v < from[k] - TOLERANCE || v > to[k] + TOLERANCE)) continue;
    porch ??= b;
    for (const k of [0, 1]) {
      // cả thân cột nằm trong sảnh; cột đang đứng sát mép hơn thế thì giữ mức hiện có
      min[k] = Math.max(min[k], from[k] + Math.min(radius(column), Math.max(0, at[k] - from[k])));
      max[k] = Math.min(max[k], to[k] - Math.min(radius(column), Math.max(0, to[k] - at[k])));
    }
  }
  return { column, stack, porch, min, max };
}

const others = (design: BanThietKe, m: MovableColumn) =>
  (design.cot ?? []).filter((c) => c.tang === m.column.tang && !m.stack.includes(c));

/** Chỗ đặt cột khi con trỏ ở (x, y): bước 5 cm, thẳng hàng hoặc đối xứng với cột khác, trong phạm vi sảnh. */
export function snapColumn(design: BanThietKe, m: MovableColumn, x: number, y: number): ColumnPlace {
  const rest = others(design, m);
  const notes: string[] = [];
  const along = (k: 0 | 1, at: number) => {
    const [name, size] = k === 0 ? (["x", "rong"] as const) : (["y", "sau"] as const);
    if (at < m.min[k] || at > m.max[k]) {
      if (m.porch) notes.push(`Cột chỉ dời trong phạm vi ${lowerCase(m.porch.ten)}.`);
      return roundMm(Math.min(m.max[k], Math.max(m.min[k], at)));
    }
    const middle = m.porch ? m.porch.hcn[name] + m.porch.hcn[size] / 2 : null;
    const targets = [
      ...rest.map((c) => ({ v: c[name], note: `Thẳng hàng với cột ${c.id}.` })),
      ...(middle === null ? [] : rest.map((c) => ({ v: 2 * middle - c[name], note: `Đối xứng với cột ${c.id}.` }))),
    ].filter(({ v }) => Math.abs(v - at) < SNAP_DISTANCE && v >= m.min[k] - TOLERANCE && v <= m.max[k] + TOLERANCE);
    const best = targets.sort((p, q) => Math.abs(p.v - at) - Math.abs(q.v - at))[0];
    if (!best) return Math.min(m.max[k], Math.max(m.min[k], roundTo5cm(at)));
    if (Math.abs(best.v - m.column[name]) > TOLERANCE) notes.push(best.note);
    return roundMm(best.v);
  };
  const place = { x: along(0, x), y: along(1, y) };
  const hit = rest.find((c) => Math.hypot(c.x - place.x, c.y - place.y) < radius(c) + radius(m.column) + COLUMN_GAP);
  if (hit) return { x: m.column.x, y: m.column.y, note: `Vướng cột ${hit.id}, chưa đặt được ở đó.` };
  return { ...place, note: [...new Set(notes)].join(" ") };
}

export function moveColumn(m: MovableColumn, { x, y }: { x: number; y: number }): EditOp[] {
  if (Math.abs(x - m.column.x) < TOLERANCE && Math.abs(y - m.column.y) < TOLERANCE) return [];
  return m.stack.map((c) => editOp("cot", c.id, { x, y }));
}

/** Lời tả lúc kéo: cách cột gần nhất bao xa. */
export function describeColumn(design: BanThietKe, m: MovableColumn, place: ColumnPlace): string {
  const nearest = others(design, m)
    .map((c) => ({ c, d: Math.hypot(c.x - place.x, c.y - place.y) }))
    .sort((p, q) => p.d - q.d)[0];
  const distance = nearest ? `, tim cách cột ${nearest.c.id} ${formatNumber(nearest.d, 2)} m` : "";
  const count = m.stack.length > 1 ? ` Dời cả ${m.stack.length} cột chồng thẳng nhau.` : "";
  return `Cột ${m.column.id}${distance}.${count}${place.note ? ` ${place.note}` : ""}`;
}
