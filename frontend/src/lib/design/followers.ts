// Những thứ gắn vào đường tường ngoài và phải đi theo khi kéo: mái, sân thượng đổi cỡ; ban công, bậc, dốc xe, cột hiên
// dời nguyên cả mục.
import { onStorey, openSpans, type BuildingLine } from "./buildingLines";
import {
  axisRange, blockOnStorey, crossRange, isHorizontal, moveEdge, overlapLength, roundMm, sharedSpan, shiftRect, SIDES,
  storeyIndex, TOLERANCE, type Axis, type LineSide, type Span,
} from "./geometry";
import { groundStoreyId } from "./items";
import { editOp } from "./ops";
import type { BanThietKe, Cot, EditOp, HCN } from "./types";

/** Mục đi theo. `side`: mục nằm phía nào của tường. Đổi cỡ thì chỉ cạnh chạm tường dời, dời thì cả hình dời. */
export type Follower = {
  muc: "mai" | "ban_cong" | "bac" | "doc_xe" | "cot";
  id: string;
  name: string;
  how: "resize" | "shift";
  side: LineSide;
  hcn: HCN; // chỗ mục chiếm trên mặt bằng; cột là ô vuông ôm thân cột
  storey: number;
};

export const columnRect = (c: Cot): HCN => {
  const d = c.duong_kinh_m ?? 0.32;
  return { x: c.x - d / 2, y: c.y - d / 2, rong: d, sau: d };
};
const contains = (h: HCN, c: Cot) =>
  c.x > h.x - TOLERANCE && c.x < h.x + h.rong + TOLERANCE && c.y > h.y - TOLERANCE && c.y < h.y + h.sau + TOLERANCE;
const touches = (a: HCN, b: HCN) => SIDES.some((c) => sharedSpan(a, c, b) !== null);

export function findFollowers(design: BanThietKe, { axis, v, faces }: BuildingLine): Follower[] {
  const out: Follower[] = [];
  const meets = (h: HCN, span: Span) => overlapLength(crossRange(h, axis), span) > TOLERANCE;
  /** Hình `h` xếp chồng lên các khối của tầng i và có cạnh trùng đường tường: cạnh đó dời theo. */
  const sideOver = (h: HCN, i: number): LineSide | null =>
    (["low", "high"] as const).find(
      (side) =>
        Math.abs(axisRange(h, axis)[side === "low" ? 1 : 0] - v) < TOLERANCE &&
        faces.some((f) => f.side === side && onStorey(f, i) && meets(h, f.span)),
    ) ?? null;
  /** Hình `h` ở ngoài trời áp vào tường ở tầng i. Tường của khối "high" có ngoài trời ở phía toạ độ nhỏ, và ngược lại.
   * Hình nằm ở góc trong, chạm hai tường, thì gắn với tường nó áp vào dài hơn. */
  const sideOutside = (h: HCN, i: number): LineSide | null => {
    const contact = (side: LineSide) =>
      Math.abs(axisRange(h, axis)[side === "low" ? 1 : 0] - v) > TOLERANCE ? 0 : faces
        .filter((f) => f.side !== side)
        .flatMap((f) => openSpans(design, axis, v, f, i))
        .reduce((sum, d) => sum + Math.max(0, overlapLength(crossRange(h, axis), d)), 0);
    const side = (["low", "high"] as const).find((x) => contact(x) > TOLERANCE);
    return side && contact(side) >= otherContact(design, h, axis, i) - TOLERANCE ? side : null;
  };

  for (const m of design.mai ?? []) {
    const storey = storeyIndex(design, m.tren_tang);
    const side = sideOver(m.hcn, storey);
    if (side) out.push({ muc: "mai", id: m.id, name: "mái", how: "resize", side, hcn: m.hcn, storey });
  }
  for (const b of design.ban_cong ?? []) {
    const storey = storeyIndex(design, b.tang);
    const item = { muc: "ban_cong" as const, id: b.id, name: b.ten.toLowerCase(), hcn: b.hcn, storey };
    const over = b.co_san === false ? sideOver(b.hcn, storey - 1) : null; // sân thượng trên mái khối thấp hơn
    const outside = sideOutside(b.hcn, storey);
    if (over) out.push({ ...item, how: "resize", side: over });
    else if (outside) {
      const terrace = b.co_san === false && reachesLowerEdge(design, b.hcn, axis, outside, storey);
      out.push({ ...item, how: terrace ? "resize" : "shift", side: outside });
    }
  }
  const ground = storeyIndex(design, groundStoreyId(design)!);
  const porches = out.filter((x) => x.muc === "ban_cong" && x.how === "shift");
  for (const b of design.bac ?? []) {
    const side = sideOutside(b.hcn, ground) ?? porches.find((x) => x.storey === ground && touches(x.hcn, b.hcn))?.side;
    if (side) out.push({ muc: "bac", id: b.id, name: "bậc", how: "shift", side, hcn: b.hcn, storey: ground });
  }
  for (const d of design.doc_xe ?? []) {
    const storey = storeyIndex(design, d.tang);
    const side = sideOutside(d.hcn, storey);
    if (side) out.push({ muc: "doc_xe", id: d.id, name: "dốc xe", how: "shift", side, hcn: d.hcn, storey });
  }
  for (const c of design.cot ?? []) {
    const storey = storeyIndex(design, c.tang);
    const hcn = columnRect(c);
    // cột đứng trên sàn ban công, hoặc đỡ ban công tầng trên
    const porch = porches.find((x) => (x.storey === storey || x.storey === storey + 1) && contains(x.hcn, c));
    const atWall = Math.abs((axis === "x" ? c.x : c.y) - v) < hcn.rong / 2 + TOLERANCE;
    const wall = atWall && faces.find((f) => openSpans(design, axis, v, f, storey).some((d) => meets(hcn, d)));
    const side = porch?.side ?? (wall ? (wall.side === "low" ? "high" : "low") : null);
    if (side) out.push({ muc: "cot", id: c.id, name: "cột", how: "shift", side, hcn, storey });
  }
  return out;
}

/** Hình `h` áp vào các tường vuông góc với đường đang xét dài nhất bao nhiêu mét, ở tầng i. */
function otherContact(design: BanThietKe, h: HCN, axis: Axis, i: number): number {
  const spans = design.khoi
    .filter((k) => blockOnStorey(k, i, design))
    .flatMap((k) => SIDES.filter((c) => isHorizontal(c) === (axis === "x")).map((c) => sharedSpan(h, c, k.hcn)));
  return Math.max(0, ...spans.map((d) => (d ? d[1] - d[0] : 0)));
}

/** Sân thượng trải tới mép mái khối thấp hơn thì đổi cỡ, không dời: dời là thò ra khỏi mái. */
function reachesLowerEdge(design: BanThietKe, h: HCN, axis: Axis, side: LineSide, storey: number): boolean {
  const far = axisRange(h, axis)[side === "low" ? 0 : 1];
  return design.khoi.some(
    (k) =>
      storeyIndex(design, k.den_tang) === storey - 1 &&
      axisRange(k.hcn, axis).some((x) => Math.abs(x - far) < TOLERANCE),
  );
}

/** Thao tác đưa mục đi theo khi tường dời từ v tới v2. */
export function moveFollower(design: BanThietKe, f: Follower, axis: Axis, v: number, v2: number): EditOp {
  if (f.muc === "cot") {
    const c = design.cot!.find((x) => x.id === f.id)!;
    return editOp("cot", f.id, { [axis]: roundMm(c[axis] + v2 - v) });
  }
  return editOp(f.muc, f.id, {
    hcn: f.how === "resize" ? moveEdge(f.hcn, axis, f.side, v2) : shiftRect(f.hcn, axis, v2 - v),
  });
}
