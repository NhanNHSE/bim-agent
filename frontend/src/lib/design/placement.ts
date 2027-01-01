// Cách đặt bản sao của một nhóm vật: dời dọc một trục, hoặc soi gương qua một đường vuông góc với trục đó.
import { columnLines } from "./columnLines";
import { axisRange, isHorizontal, OPPOSITE, roundMm, shiftRect, type Axis, type Side } from "./geometry";
import type { BanThietKe, CauTruc, Cua, HCN, Khoi } from "./types";

/** Toạ độ v dọc trục `axis` thành `sign · v + offset`; `sign` = −1 là soi gương. */
export type Placement = { axis: Axis; sign: 1 | -1; offset: number };

export const placeValue = (v: number, { sign, offset }: Placement) => roundMm(sign * v + offset);

export function placeRect(h: HCN, at: Placement): HCN {
  const [a, b] = axisRange(h, at.axis);
  return shiftRect(h, at.axis, placeValue(at.sign > 0 ? a : b, at) - a);
}

/** Cạnh nằm dọc theo trục đặt: soi gương thì vẫn là cạnh đó, nhưng đầu cạnh thành cuối cạnh. */
const isAlong = (side: string, at: Placement) => isHorizontal(side) === (at.axis === "x");

/** Soi gương thì cạnh trái thành cạnh phải. */
export const placeSide = (side: string, at: Placement): string =>
  at.sign > 0 || isAlong(side, at) ? side : OPPOSITE[side as Side];

/** Cạnh và vị trí của cửa trên phòng `room` sau khi đặt. */
export function placeDoor(c: Cua, room: HCN, at: Placement): Pick<Cua, "canh" | "cach_m"> {
  const reversed = at.sign < 0 && isAlong(c.canh, at) && c.cach_m != null;
  const length = at.axis === "x" ? room.rong : room.sau;
  return { canh: placeSide(c.canh, at), cach_m: reversed ? roundMm(length - c.cach_m!) : c.cach_m };
}

/** Soi gương thì các gian xếp ngược lại. */
export function placeBays(k: Khoi, at: Placement): Partial<Khoi> {
  const key = at.axis === "x" ? "nhip_x_m" : "nhip_y_m";
  return at.sign < 0 && k[key] ? { [key]: [...k[key]].reverse() } : {};
}

/** Nhịp của cầu trục, đếm lại từ đầu kia khi soi gương qua cạnh ngắn của xưởng. */
export function placeCrane(design: BanThietKe, c: CauTruc, at: Placement): number | undefined {
  const k = design.khoi.find((x) => x.id === c.khoi)!;
  const spanAxis: Axis = k.hcn.rong <= k.hcn.sau ? "x" : "y";
  return at.sign > 0 || at.axis !== spanAxis ? c.nhip : columnLines(design, k, spanAxis).length - (c.nhip ?? 1);
}
