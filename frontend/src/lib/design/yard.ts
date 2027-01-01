// Sân quanh nhà: những gì đang đứng trên sân, và những chỗ phải để trống cho người và xe ra vào.
import { isExteriorDoor } from "./doors";
import {
  blockOnStorey, doorCenter, isHorizontal, OPPOSITE, overlaps, pointOnSide, roomOfDoor, roundMm, sideLine, storeyIndex,
  type Side,
} from "./geometry";
import { groundStoreyId } from "./items";
import { isHome, outdoorItems } from "./site";
import type { BanThietKe, HCN } from "./types";

const RAMP_MOUTH = 5; // m: khoảng trống trước miệng dốc xe

/** Mọi thứ đứng trên mặt sân: khối nhà ở tầng 1, bậc, sảnh, cột, dốc xe. */
export function standingOnYard(design: BanThietKe): HCN[] {
  const ground = storeyIndex(design, groundStoreyId(design)!);
  return [
    ...design.khoi.filter((k) => blockOnStorey(k, ground, design)),
    ...outdoorItems(design).filter((x) => x.storey === ground),
  ].map((x) => x.hcn);
}

/** Hình chữ nhật nằm ngay trước mặt `side` của hình `h`, sâu `depth`. */
export function ahead(h: HCN, side: Side, depth: number): HCN {
  const line = sideLine(h, side);
  const start = roundMm(side === "truoc" || side === "trai" ? line - depth : line);
  return isHorizontal(side) ? { x: h.x, y: start, rong: h.rong, sau: depth } : { x: start, y: h.y, rong: depth, sau: h.sau };
}

/** Chỗ phải để trống: trước bậc, trước cửa ra sân, trước miệng dốc xe; lối từ bậc chính, cửa cuốn, dốc xe thẳng ra đường. */
export function keepClear(design: BanThietKe): HCN[] {
  const [walk, truck] = isHome(design) ? [1.2, 5] : [3, 12];
  const ground = groundStoreyId(design)!;
  const doors = (design.cua ?? []).flatMap((c) => {
    const p = roomOfDoor(design, c);
    if (c.loai !== "cua_di" || p?.tang !== ground || !isExteriorDoor(design, c)) return [];
    const [x, y] = pointOnSide(p.hcn, c.canh, doorCenter(c, p.hcn) - c.rong_m / 2);
    const along = isHorizontal(c.canh);
    const h: HCN = { x, y, rong: along ? c.rong_m : 0, sau: along ? 0 : c.rong_m };
    return [{ h, side: c.canh as Side, depth: c.mau === "cuon" ? truck : walk, toStreet: c.mau === "cuon" }];
  });
  const exits = [
    ...doors,
    ...(design.bac ?? []).map((b) => ({ h: b.hcn, side: b.huong_xuong as Side, depth: walk, toStreet: true })),
    ...(design.doc_xe ?? []).map((d) =>
      ({ h: d.hcn, side: OPPOSITE[d.huong_xuong as Side], depth: RAMP_MOUTH, toStreet: true })),
  ];
  const blocks = design.khoi.filter((k) => blockOnStorey(k, storeyIndex(design, ground), design));
  return exits.flatMap(({ h, side, depth, toStreet }) => {
    const near = ahead(h, side, depth);
    if (side !== "truoc" || !toStreet) return [near];
    const street = ahead(h, side, h.y);
    return blocks.some((k) => overlaps(k.hcn, street)) ? [near] : [near, street];
  });
}
