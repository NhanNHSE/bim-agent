// Dời khối nhà, phần 1: những gì dời cùng nhau. Dời cả nhà là mang theo mọi thứ của nhà đó, kể cả tầng hầm. Dời một mình
// khối đang áp vào khối khác thì khối chỉ trượt dọc theo mặt tường chung.
import { carriedWith, carrierOf, houseOf } from "./blockGroups";
import { groupOf, type Group } from "./copyPlacement";
import {
  axisRange, blockOnStorey, blockStoreys, isHorizontal, isInside, overlapLength, overlaps, sharedSpan, SIDES, storeyIndex, TOLERANCE,
  type Axis,
} from "./geometry";
import { groundStoreyId } from "./items";
import type { BanThietKe, Bac, DocXe, HCN, Khoi } from "./types";

/** Nhóm vật dời cùng nhau. `contacts`: chỗ đang áp vào khối khác, rỗng khi dời cả nhà. */
export type MoveUnit = {
  block: Khoi; // khối đang chọn
  whole: boolean;
  items: Group & { doc_xe: DocXe[] };
  axes: Axis[]; // các trục dời được
  contacts: { mine: Khoi; host: Khoi }[];
};

const gap = (a: HCN, b: HCN) =>
  Math.max(a.x - b.x - b.rong, b.x - a.x - a.rong, a.y - b.y - b.sau, b.y - a.y - a.sau);

/** Cả ngôi nhà chứa khối `k`. Khu đất có nhiều nhà thì mục ngoài trời thuộc về nhà gần nó nhất; bậc, cột gắn với sảnh hay
 * ban công thì theo sảnh, dù nhà bảo vệ đứng gần hơn. Máy chủ chia cùng cách (backend/design/houses.py). */
export function wholeHouse(design: BanThietKe, k: Khoi): MoveUnit {
  const khoi = houseOf(design, k, true);
  const nearest = (h: HCN) =>
    design.khoi.reduce((best, x) => (gap(h, x.hcn) < gap(h, best.hcn) - TOLERANCE ? x : best), design.khoi[0]);
  const porch = (h: HCN) => (design.ban_cong ?? []).find((b) => gap(b.hcn, h) < TOLERANCE)?.hcn ?? h;
  const mine = (h: HCN) => khoi.includes(nearest(porch(h)));
  const own = <T extends { hcn: HCN }>(items: T[] = []) => items.filter((x) => mine(x.hcn));
  const phong = own(design.phong);
  return {
    block: k, whole: true, axes: ["x", "y"], contacts: [],
    items: {
      khoi, phong,
      cua: (design.cua ?? []).filter((c) => phong.some((p) => p.id === c.phong)),
      mai: own(design.mai), ban_cong: own(design.ban_cong), bac: own(design.bac), doc_xe: own(design.doc_xe),
      cot: (design.cot ?? []).filter((c) => mine({ x: c.x, y: c.y, rong: 0, sau: 0 })),
    },
  };
}

/** Nhà gồm nhiều khối xây liền, nên dời một khối khác với dời cả nhà. */
export const isJoined = (design: BanThietKe, k: Khoi) =>
  houseOf(design, k, true).length > carriedWith(design, k).length;

/** Chỉ riêng khối `k` cùng các khối đứng trên nó hay nằm trong nó; hoặc lý do khối này không dời riêng được. */
export function singleBlock(design: BanThietKe, k: Khoi): MoveUnit | { error: string } {
  const carrier = carrierOf(design, k);
  if (carrier) return { error: `Khối ${k.id} nằm trên hoặc nằm trong khối ${carrier.id} nên dời cùng khối đó.` };
  const khoi = carriedWith(design, k);
  const others = design.khoi.filter((o) => !khoi.includes(o));
  if (storeyIndex(design, k.tu_tang) < storeyIndex(design, groundStoreyId(design)!))
    return { error: `Khối ${k.id} có phần nằm dưới đất nên phải dời cả nhà.` };
  const touching = khoi.flatMap((mine) => others.filter((host) => shareStorey(design, mine, host)).flatMap((host) =>
    SIDES.filter((side) => sharedSpan(mine.hcn, side, host.hcn)).map((side) => ({ mine, host, side }))));
  const axes = (["x", "y"] as const).filter((axis) => touching.every((t) => isHorizontal(t.side) === (axis === "x")));
  const names = [...new Set(touching.map((t) => t.host.id))].join(", ");
  if (!axes.length) return { error: `Khối ${k.id} áp vào khối ${names} ở cả mặt trước sau lẫn mặt bên nên phải dời cả nhà.` };
  const g = ownItems(design, khoi, others);
  const shared = sharedWithOthers(design, g, others);
  if (shared) return { error: `Khối ${k.id} ${shared} nên phải dời cả nhà.` };
  return { block: k, whole: false, items: { ...g, doc_xe: [] }, axes, contacts: touching };
}

const shareStorey = (design: BanThietKe, a: Khoi, b: Khoi) => {
  const [[a0, a1], [b0, b1]] = [blockStoreys(design, a), blockStoreys(design, b)];
  return a0 <= b1 && b0 <= a1;
};

/** Mọi thứ của nhóm khối; ban công, bậc gắn vào khối kia nhiều hơn thì ở lại với khối kia. */
function ownItems(design: BanThietKe, khoi: Khoi[], others: Khoi[]): Group {
  const g = groupOf(design, khoi);
  const contact = (h: HCN, blocks: Khoi[]) =>
    Math.max(0, ...blocks.flatMap((k) => SIDES.map((side) => sharedSpan(h, side, k.hcn))).map((d) => (d ? d[1] - d[0] : 0)));
  const mine = (h: HCN) =>
    khoi.some((k) => overlaps(h, k.hcn)) || contact(h, khoi) >= contact(h, others) - TOLERANCE;
  const ban_cong = g.ban_cong.filter((b) => mine(b.hcn));
  const left = g.ban_cong.filter((b) => !ban_cong.includes(b));
  const on = (h: HCN, x: number, y: number) => x >= h.x && x <= h.x + h.rong && y >= h.y && y <= h.y + h.sau;
  return {
    ...g, ban_cong,
    bac: g.bac.filter((b: Bac) => mine(b.hcn)),
    cot: g.cot.filter((c) => !left.some((b) => on(b.hcn, c.x, c.y))),
  };
}

/** Khối dùng chung thứ gì với các khối ở lại mà tách ra thì hỏng. */
function sharedWithOthers(design: BanThietKe, g: Group, others: Khoi[]): string {
  const crossing = design.phong.find((p) => !g.phong.includes(p) && g.khoi.some((k) =>
    overlaps(p.hcn, k.hcn) && blockOnStorey(k, storeyIndex(design, p.tang), design)));
  if (crossing) return `có phòng ${crossing.ten} nằm vắt sang khối bên cạnh`;
  const roof = (design.mai ?? []).find((m) =>
    g.mai.includes(m)
      ? others.some((o) => o.den_tang === m.tren_tang && overlaps(m.hcn, o.hcn) && !hasOwnRoof(design, o, g))
      : g.khoi.some((k) => k.den_tang === m.tren_tang && overlaps(m.hcn, k.hcn) && !coversByOwn(g, k)));
  if (roof) return `chung mái ${roof.id} với khối bên cạnh`;
  const ground = storeyIndex(design, groundStoreyId(design)!);
  const shafts = (i: number) => design.phong.filter((p) =>
    ["thang", "thang_may"].includes(p.loai) && storeyIndex(design, p.tang) === i);
  const basement = ground > 0 ? shafts(ground - 1) : [];
  const stair = shafts(ground).find((p) => g.phong.includes(p) && basement.some((q) => overlaps(p.hcn, q.hcn)));
  return stair ? `có ${stair.ten} đi xuống tầng hầm` : "";
}
const coversByOwn = (g: Group, k: Khoi) => g.mai.some((m) => m.tren_tang === k.den_tang && isInside(k.hcn, m.hcn));
const hasOwnRoof = (design: BanThietKe, o: Khoi, g: Group) =>
  (design.mai ?? []).some((m) => !g.mai.includes(m) && m.tren_tang === o.den_tang && isInside(o.hcn, m.hcn));

/** Đoạn hai khối đang áp vào nhau, dọc theo trục trượt. */
export const contactLength = (a: HCN, b: HCN, axis: Axis) => overlapLength(axisRange(a, axis), axisRange(b, axis));
