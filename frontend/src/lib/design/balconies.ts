// Ban công, sảnh và cột đỡ: tìm chỗ quanh mặt nhà.
import {
  blockOnStorey, EPS, insideLot, isHorizontal, OPPOSITE, overlaps, roundMm, sharedSpan, sideLength, sideLine, SIDES,
  sideStart, storeyIndex,
} from "./geometry";
import { groundStoreyId } from "./items";
import { addOp, idGenerator, uniqueName, type ActionResult } from "./ops";
import type { BanCong, BanThietKe, Cot, HCN } from "./types";

export function canPlace(design: BanThietKe, h: HCN, tang: string, avoid: { hcn: HCN }[]): boolean {
  const i = storeyIndex(design, tang);
  return (
    insideLot(h, design) &&
    !avoid.some((x) => overlaps(x.hcn, h)) &&
    !design.khoi.some((k) => blockOnStorey(k, i, design) && overlaps(k.hcn, h))
  );
}

export function addBalcony(design: BanThietKe, tang: string): ActionResult {
  const i = storeyIndex(design, tang);
  if (design.tang[i].ham) return { error: "Tầng hầm nằm dưới đất nên không có ban công." };
  const existing = (design.ban_cong ?? []).filter((b) => b.tang === tang);
  const depth = 1.2;
  for (const width of [3, 2, 1.5])
    for (const c of SIDES)
      for (const k of design.khoi.filter((x) => blockOnStorey(x, i, design))) {
        const [start, length] = [sideStart(k.hcn, c), sideLength(k.hcn, c)];
        const steps = Math.max(0, Math.floor((length - width) / 0.1 + EPS));
        // thử từ giữa mặt nhà ra hai bên
        const fromMiddle = Array.from({ length: steps + 1 }, (_, j) => j).sort(
          (p, q) => Math.abs(p - steps / 2) - Math.abs(q - steps / 2),
        );
        for (const n of fromMiddle) {
          const u = roundMm(start + n * 0.1);
          const v = roundMm(c === "truoc" || c === "trai" ? sideLine(k.hcn, c) - depth : sideLine(k.hcn, c));
          const h: HCN = isHorizontal(c)
            ? { x: u, y: v, rong: width, sau: depth }
            : { x: v, y: u, rong: depth, sau: width };
          if (length < width || !canPlace(design, h, tang, existing)) continue;
          const sample = (design.ban_cong ?? [])[0];
          const id = idGenerator(design)(sample?.id ?? "BC0");
          const name = tang === groundStoreyId(design) ? "Sảnh" : "Ban công";
          const balconyNames = (design.ban_cong ?? []).map((b) => b.ten);
          return {
            ops: [
              addOp("ban_cong", {
                id,
                ten: balconyNames.includes(name) ? uniqueName(name, balconyNames) : name,
                tang,
                hcn: h,
                lan_can: sample?.lan_can ?? "kinh",
              }),
            ],
            select: id,
          };
        }
      }
  return { error: "Quanh tầng này không còn chỗ trống trong lô đất để đặt ban công." };
}

/** Dời một hình dọc mặt nhà tới chỗ trống gần nhất (thử cả hai phía). */
export function shiftToFit(h: HCN, alongX: boolean, ok: (h: HCN) => boolean): HCN | null {
  const w = alongX ? h.rong : h.sau;
  for (let n = 0; n <= 1000; n++)
    for (const s of [w + 0.3 + n * 0.1, -(w + 0.3 + n * 0.1)]) {
      const x = alongX ? { ...h, x: roundMm(h.x + s) } : { ...h, y: roundMm(h.y + s) };
      if (ok(x)) return x;
    }
  return null;
}

/** Cạnh của hình h áp vào nhà (khối cùng tầng). */
const houseSide = (design: BanThietKe, h: HCN, i: number) =>
  SIDES.find((c) => design.khoi.some((k) => blockOnStorey(k, i, design) && sharedSpan(h, c, k.hcn)));

export function copyBalcony(design: BanThietKe, b: BanCong): ActionResult {
  const i = storeyIndex(design, b.tang);
  const attached = houseSide(design, b.hcn, i);
  const neighbours = (design.ban_cong ?? []).filter((o) => o.tang === b.tang);
  const h = shiftToFit(
    b.hcn,
    !attached || isHorizontal(attached),
    (x) => canPlace(design, x, b.tang, neighbours) && (!attached || houseSide(design, x, i) === attached),
  );
  if (!h) return { error: "Mặt nhà này không còn chỗ cho một ban công nữa cùng cỡ." };
  const copy = {
    ...b,
    id: idGenerator(design)(b.id),
    ten: uniqueName(b.ten, (design.ban_cong ?? []).map((x) => x.ten)),
    hcn: h,
  };
  return { ops: [addOp("ban_cong", copy)], select: copy.id };
}

/** Đã có cột đứng gần (dưới 0,6 m) điểm này chưa. */
const columnNear = (design: BanThietKe, tang: string, x: number, y: number) =>
  (design.cot ?? []).some((c) => c.tang === tang && Math.hypot(c.x - x, c.y - y) < 0.6);

/** Cột đỡ ở góc ngoài của ban công (đứng ở tầng dưới) hoặc của sảnh tầng 1; mỗi lần thêm một góc còn trống. */
export function addSupportColumn(design: BanThietKe, b: BanCong): ActionResult {
  const i = storeyIndex(design, b.tang);
  const groundIndex = storeyIndex(design, groundStoreyId(design)!);
  const tang = i === groundIndex ? b.tang : design.tang[i - 1].id;
  const outerSide = OPPOSITE[houseSide(design, b.hcn, i) ?? "sau"];
  const sample = (design.cot ?? [])[0];
  const r = (sample ? (sample.duong_kinh_m ?? 0.32) : 0.3) / 2 + 0.05;
  const h = b.hcn;
  const xs = [h.x + r, h.x + h.rong - r];
  const ys = [h.y + r, h.y + h.sau - r];
  const corners = isHorizontal(outerSide)
    ? xs.map((x) => [x, outerSide === "truoc" ? ys[0] : ys[1]])
    : ys.map((y) => [outerSide === "trai" ? xs[0] : xs[1], y]);
  const free = corners.find(([x, y]) => !columnNear(design, tang, x, y));
  if (!free) return { error: "Hai góc ngoài đã có cột đỡ. Muốn thêm nữa thì chọn một cột rồi nhân bản." };
  const [x, y] = [roundMm(free[0]), roundMm(free[1])];
  const footprint = { x: x - 0.01, y: y - 0.01, rong: 0.02, sau: 0.02 };
  const newId = idGenerator(design);
  const ops: ReturnType<typeof addOp>[] = [];
  // cột phải có chỗ đứng: nối từng tầng xuống tới đất, hoặc tới tầng có nhà ngay bên dưới
  for (let j = Math.max(i - 1, groundIndex); j >= groundIndex; j--) {
    const t = design.tang[j];
    if (design.khoi.some((k) => blockOnStorey(k, j, design) && overlaps(k.hcn, footprint))) break;
    if (columnNear(design, t.id, x, y)) break;
    if (t.giong_tang) return { error: `${t.ten} lấy cột theo tầng mẫu nên chưa thêm cột riêng ở đây được.` };
    ops.push(addOp("cot", {
      ...(sample ? { mau: sample.mau, duong_kinh_m: sample.duong_kinh_m } : { mau: "vuong", duong_kinh_m: 0.3 }),
      id: newId(sample?.id ?? "C0"),
      x,
      y,
      tang: t.id,
    }));
  }
  if (!ops.length) return { error: "Dưới ban công này là nhà nên không cần cột đỡ." };
  return { ops, select: String(ops[0].gia_tri.id) };
}

/** Nhân bản cột dọc hàng cột, cách từ 1 m trở lên, thử cả hai phía. */
export function copyColumn(design: BanThietKe, c: Cot): ActionResult {
  for (let n = 0; n < 1000; n++)
    for (const s of [1 + n * 0.1, -1 - n * 0.1]) {
      const x = roundMm(c.x + s);
      if (x < 0 || x > design.khu_dat.rong_m || columnNear(design, c.tang, x, c.y)) continue;
      const id = idGenerator(design)(c.id);
      return { ops: [addOp("cot", { ...c, id, x })], select: id };
    }
  return { error: "Hàng cột này không còn chỗ." };
}
