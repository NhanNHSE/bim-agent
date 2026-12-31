// Hình học mặt bằng: hình chữ nhật của phòng, khối; cạnh của nó và các đoạn trên cạnh.
import type { BanThietKe, Cua, HCN, Khoi } from "./types";

export type Side = "truoc" | "sau" | "trai" | "phai";
export type Span = [number, number];
export const SIDES: Side[] = ["truoc", "sau", "trai", "phai"];
export const OPPOSITE: Record<Side, Side> = { truoc: "sau", sau: "truoc", trai: "phai", phai: "trai" };
export const EPS = 1e-6;
export const roundMm = (x: number) => Math.round(x * 1000) / 1000;
export const roundTo5cm = (x: number) => roundMm(Math.round(x * 20) / 20);
export const isHorizontal = (c: string) => c === "truoc" || c === "sau";
export const sideLength = (h: HCN, c: string) => (isHorizontal(c) ? h.rong : h.sau);

/** Toạ độ đường thẳng chứa cạnh, và đầu nhỏ của cạnh trên trục dọc theo nó. */
export const sideLine = (h: HCN, c: string) =>
  c === "truoc" ? h.y : c === "sau" ? h.y + h.sau : c === "trai" ? h.x : h.x + h.rong;

export const sideStart = (h: HCN, c: string) => (isHorizontal(c) ? h.x : h.y);
export const doorCenter = (c: Cua, h: HCN) => c.cach_m ?? sideLength(h, c.canh) / 2;

/** Mép cửa trên mặt bằng: đoạn thẳng trên cạnh của phòng. */
export function doorSegment(h: HCN, c: Cua): [number, number, number, number] {
  const center = doorCenter(c, h);
  return [...pointOnSide(h, c.canh, center - c.rong_m / 2), ...pointOnSide(h, c.canh, center + c.rong_m / 2)];
}

/** Điểm trên mặt bằng cách đầu nhỏ `offset` mét dọc một cạnh của phòng. */
export function pointOnSide(h: HCN, c: string, offset: number): [number, number] {
  return isHorizontal(c) ? [sideStart(h, c) + offset, sideLine(h, c)] : [sideLine(h, c), sideStart(h, c) + offset];
}

export const overlaps = (a: HCN, b: HCN) =>
  a.x < b.x + b.rong - EPS && b.x < a.x + a.rong - EPS && a.y < b.y + b.sau - EPS && b.y < a.y + a.sau - EPS;

export const insideLot = (h: HCN, design: BanThietKe) =>
  h.x >= -EPS &&
    h.y >= -EPS &&
    h.x + h.rong <= design.khu_dat.rong_m + EPS &&
    h.y + h.sau <= design.khu_dat.dai_m + EPS;

export const isInside = (a: HCN, b: HCN) =>
  a.x >= b.x - EPS && a.y >= b.y - EPS && a.x + a.rong <= b.x + b.rong + EPS && a.y + a.sau <= b.y + b.sau + EPS;

/** Phần chung (theo toạ độ dọc cạnh) giữa một cạnh của hình h và cạnh đối của hình o; null nếu không giáp nhau. */
export function sharedSpan(h: HCN, c: Side, o: HCN): Span | null {
  if (Math.abs(sideLine(h, c) - sideLine(o, OPPOSITE[c])) > 1e-3) return null;
  const a = Math.max(sideStart(h, c), sideStart(o, c));
  const b = Math.min(sideStart(h, c) + sideLength(h, c), sideStart(o, c) + sideLength(o, c));
  return b - a > 1e-3 ? [a, b] : null;
}

export function subtract(spans: Span[], [a, b]: Span): Span[] {
  return spans.flatMap(([x, y]) => [[x, Math.min(y, a)], [Math.max(x, b), y]] as Span[]).filter(([x, y]) =>
    y - x > EPS);
}

export const storeyIndex = (design: BanThietKe, id: string) => design.tang.findIndex((t) => t.id === id);
export const blockOnStorey = (k: Khoi, i: number, design: BanThietKe) =>
  storeyIndex(design, k.tu_tang) <= i && i <= storeyIndex(design, k.den_tang);
export const roomOfDoor = (design: BanThietKe, c: Cua) => design.phong.find((p) => p.id === c.phong);
