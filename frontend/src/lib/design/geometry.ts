// Hình học mặt bằng: hình chữ nhật của phòng, khối; cạnh của nó và các đoạn trên cạnh.
import type { BanThietKe, Cua, HCN, Khoi } from "./types";

export type Side = "truoc" | "sau" | "trai" | "phai";
export type Span = [number, number];
export const SIDES: Side[] = ["truoc", "sau", "trai", "phai"];
export const OPPOSITE: Record<Side, Side> = { truoc: "sau", sau: "truoc", trai: "phai", phai: "trai" };
export const EPS = 1e-6;
export const TOLERANCE = 1e-3; // m: hai toạ độ lệch ít hơn là trùng nhau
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

/** Nới hình ra mọi phía. */
export const grow = (h: HCN, by: number): HCN => ({
  x: h.x - by, y: h.y - by, rong: h.rong + 2 * by, sau: h.sau + 2 * by,
});

export const isInside = (a: HCN, b: HCN) =>
  a.x >= b.x - EPS && a.y >= b.y - EPS && a.x + a.rong <= b.x + b.rong + EPS && a.y + a.sau <= b.y + b.sau + EPS;

/** Phần chung (theo toạ độ dọc cạnh) giữa một cạnh của hình h và cạnh đối của hình o; null nếu không giáp nhau. */
export function sharedSpan(h: HCN, c: Side, o: HCN): Span | null {
  if (Math.abs(sideLine(h, c) - sideLine(o, OPPOSITE[c])) > 1e-3) return null;
  const a = Math.max(sideStart(h, c), sideStart(o, c));
  const b = Math.min(sideStart(h, c) + sideLength(h, c), sideStart(o, c) + sideLength(o, c));
  return b - a > 1e-3 ? [a, b] : null;
}

/** Trục mà một tường di chuyển: "x" = tường dọc, dời sang trái phải; "y" = tường ngang, dời ra trước sau. */
export type Axis = "x" | "y";
/** Hình nằm phía nào của một đường thẳng mà nó chạm: phía toạ độ nhỏ hay phía toạ độ lớn. */
export type LineSide = "low" | "high";

export const axisRange = (h: HCN, axis: Axis): Span =>
  axis === "x" ? [h.x, roundMm(h.x + h.rong)] : [h.y, roundMm(h.y + h.sau)];
export const crossRange = (h: HCN, axis: Axis): Span => axisRange(h, axis === "x" ? "y" : "x");
export const overlapLength = (a: Span, b: Span) => Math.min(a[1], b[1]) - Math.max(a[0], b[0]);

/** Dời cạnh chạm đường thẳng tới toạ độ v; cạnh đối đứng yên. */
export function moveEdge(h: HCN, axis: Axis, side: LineSide, v: number): HCN {
  const range = axisRange(h, axis);
  const [a, b] = side === "low" ? [range[0], v] : [v, range[1]];
  return axis === "x" ? { ...h, x: a, rong: roundMm(b - a) } : { ...h, y: a, sau: roundMm(b - a) };
}

/** Dời cả hình đi d mét theo trục. */
export const shiftRect = (h: HCN, axis: Axis, d: number): HCN =>
  axis === "x" ? { ...h, x: roundMm(h.x + d) } : { ...h, y: roundMm(h.y + d) };

/** Gộp các đoạn chồng hoặc nối liền nhau. */
export function mergeSpans(spans: Span[]): Span[] {
  const out: Span[] = [];
  for (const [a, b] of [...spans].sort((p, q) => p[0] - q[0])) {
    const last = out.at(-1);
    if (last && a <= last[1] + TOLERANCE) last[1] = Math.max(last[1], b);
    else out.push([a, b]);
  }
  return out;
}

export function subtract(spans: Span[], [a, b]: Span): Span[] {
  return spans.flatMap(([x, y]) => [[x, Math.min(y, a)], [Math.max(x, b), y]] as Span[]).filter(([x, y]) =>
    y - x > EPS);
}

export const storeyIndex = (design: BanThietKe, id: string) => design.tang.findIndex((t) => t.id === id);
/** Số thứ tự tầng dưới cùng và trên cùng của khối. */
export const blockStoreys = (design: BanThietKe, k: Khoi): Span => [
  storeyIndex(design, k.tu_tang), storeyIndex(design, k.den_tang),
];
export const blockOnStorey = (k: Khoi, i: number, design: BanThietKe) => {
  const [from, to] = blockStoreys(design, k);
  return from <= i && i <= to;
};
export const roomOfDoor = (design: BanThietKe, c: Cua) => design.phong.find((p) => p.id === c.phong);
