// Lối xe chạy trên sân: xe rộng chừng này từ đường vào được những chỗ nào. Đường nằm ở cạnh trước của khu đất (y = 0).
import { grow, OPPOSITE, TOLERANCE, type Side } from "./geometry";
import { groundStoreyId } from "./items";
import { isHome } from "./site";
import type { BanThietKe, HCN } from "./types";
import { ahead, standingOnYard } from "./yard";

/** Trả hàm hỏi "xe có vào được vùng này không". Dò trên lưới các vị trí của tâm xe, loang dần từ mép đường; xe rẽ được
 * ở mọi chỗ đủ rộng, không tính bán kính quay. `added`: vật sắp đặt thêm lên sân. */
export function driveways(design: BanThietKe, width: number, added: HCN[] = []): (zone: HCN) => boolean {
  const { rong_m, dai_m } = design.khu_dat;
  const cell = Math.max(rong_m, dai_m) > 60 ? 0.5 : 0.25;
  const [columns, rows] = [Math.floor(rong_m / cell) + 1, Math.floor(dai_m / cell) + 1];
  const half = width / 2;
  const blocked = new Uint8Array(columns * rows);
  /** Các ô có tâm nằm hẳn trong hình `h`. */
  const cellsIn = (h: HCN, visit: (at: number) => void) => {
    const first = (v: number) => Math.max(0, Math.floor((v + TOLERANCE) / cell) + 1);
    const last = (v: number, count: number) => Math.min(count - 1, Math.ceil((v - TOLERANCE) / cell) - 1);
    for (let j = first(h.y); j <= last(h.y + h.sau, rows); j++)
      for (let i = first(h.x); i <= last(h.x + h.rong, columns); i++) visit(j * columns + i);
  };
  const block = (h: HCN) => cellsIn(h, (at) => void (blocked[at] = 1));
  for (const h of [...standingOnYard(design), ...added]) block(grow(h, half));
  const far = 2 * (rong_m + dai_m); // ngoài ba ranh đất còn lại: hàng xóm
  block({ x: -far, y: -far, rong: far + half, sau: 3 * far });
  block({ x: rong_m - half, y: -far, rong: far, sau: 3 * far });
  block({ x: -far, y: dai_m - half, rong: 3 * far, sau: far });

  const reached = new Uint8Array(columns * rows);
  const queue: number[] = [];
  const enter = (at: number) => {
    if (blocked[at] || reached[at]) return;
    reached[at] = 1;
    queue.push(at);
  };
  for (let i = 0; i < columns; i++) enter(i);
  for (const at of queue) { // hàng đợi dài thêm trong lúc duyệt
    const i = at % columns;
    if (i > 0) enter(at - 1);
    if (i < columns - 1) enter(at + 1);
    if (at >= columns) enter(at - columns);
    if (at < columns * (rows - 1)) enter(at + columns);
  }
  return (zone) => {
    let found = zone.y < TOLERANCE; // vùng này giáp thẳng mặt đường
    cellsIn(zone, (at) => void (found ||= reached[at] === 1));
    return found;
  };
}

/** Hàm hỏi: đặt thêm hình này thì xe còn vào được các nhà xe và dốc xe đang có không (chỗ nào vốn không vào được thì bỏ). */
export function accessKeeper(design: BanThietKe): (added: HCN) => boolean {
  const lane = isHome(design) ? 2 : 2.5;
  const ground = groundStoreyId(design)!;
  const targets = [
    ...design.phong.filter((p) => p.tang === ground && p.loai === "de_xe").map((p) => grow(p.hcn, lane / 2 + 0.5)),
    ...(design.doc_xe ?? []).map((d) => ahead(d.hcn, OPPOSITE[d.huong_xuong as Side], lane)),
  ];
  const now = targets.length ? driveways(design, lane) : null;
  const inUse = targets.filter((zone) => now!(zone));
  return (added) => {
    if (!inUse.length) return true;
    const after = driveways(design, lane, [added]);
    return inUse.every((zone) => after(zone));
  };
}
