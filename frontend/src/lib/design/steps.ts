// Bậc tam cấp ở tầng 1: thêm trước cửa ra ngoài, nhân bản dọc mặt nhà.
import { canPlace, shiftToFit } from "./balconies";
import {
  blockOnStorey, doorCenter, insideLot, isHorizontal, OPPOSITE, overlaps, roomOfDoor, roundMm, sharedSpan,
  sideLength, sideLine, sideStart, storeyIndex, type Side,
} from "./geometry";
import { groundStoreyId } from "./items";
import { addOp, idGenerator, type ActionResult } from "./ops";
import type { Bac, BanThietKe, Cua, HCN } from "./types";

/** Bậc tam cấp trước một cửa đi ra ngoài ở tầng 1; cửa ra sảnh thì bậc đặt ở mép ngoài sảnh. */
export function addSteps(design: BanThietKe, c: Cua): ActionResult {
  const p = roomOfDoor(design, c)!;
  const canh = c.canh as Side;
  const center = sideStart(p.hcn, canh) + doorCenter(c, p.hcn);
  const width = roundMm(Math.max(1.2, c.rong_m + 0.6));
  let line = sideLine(p.hcn, canh);
  const outward = canh === "truoc" || canh === "trai" ? -1 : 1;
  for (const b of (design.ban_cong ?? []).filter((x) => x.tang === p.tang)) {
    const start = sideStart(b.hcn, canh);
    const inFront = start <= center && center <= start + sideLength(b.hcn, canh);
    if (inFront && Math.abs(sideLine(b.hcn, OPPOSITE[canh]) - line) < 1e-3) line = sideLine(b.hcn, canh);
  }
  const depth = 0.9;
  const start = roundMm(center - width / 2);
  const against = roundMm(outward < 0 ? line - depth : line);
  const hcn: HCN = isHorizontal(canh)
    ? { x: start, y: against, rong: width, sau: depth }
    : { x: against, y: start, rong: depth, sau: width };
  if ((design.bac ?? []).some((b) => overlaps(b.hcn, hcn))) return { error: "Trước cửa này đã có bậc tam cấp." };
  if (!insideLot(hcn, design)) return { error: "Trước cửa này không đủ đất trong lô để làm bậc." };
  const id = idGenerator(design)((design.bac ?? [])[0]?.id ?? "BAC0");
  return { ops: [addOp("bac", { id, hcn, huong_xuong: canh })], select: id };
}

export function copySteps(design: BanThietKe, b: Bac): ActionResult {
  const ground = groundStoreyId(design)!;
  const i = storeyIndex(design, ground);
  const houseSide = OPPOSITE[b.huong_xuong as Side];
  // cả bề rộng bậc phải áp vào nhà hoặc sảnh
  const flushWith = (h: HCN, o: HCN) => {
    const d = sharedSpan(h, houseSide, o);
    return d !== null && d[1] - d[0] > sideLength(h, houseSide) - 0.01;
  };
  const supported = (h: HCN) =>
    design.khoi.some((k) => blockOnStorey(k, i, design) && flushWith(h, k.hcn)) ||
    (design.ban_cong ?? []).some((k) => k.tang === ground && flushWith(h, k.hcn));
  const h = shiftToFit(
    b.hcn,
    isHorizontal(b.huong_xuong),
    (x) => supported(x) && canPlace(design, x, ground, design.bac ?? []),
  );
  if (!h) return { error: "Mặt nhà này không còn chỗ cho một bậc nữa cùng cỡ." };
  const id = idGenerator(design)(b.id);
  return { ops: [addOp("bac", { ...b, id, hcn: h })], select: id };
}
