// Nhân bản khối nhà, phần 1: gom những thứ thuộc về một nhóm khối và tìm chỗ đặt bản sao trên khu đất.
import { contains, touches } from "./followers";
import {
  axisRange, blockOnStorey, blockStoreys, EPS, grow, isHorizontal, isInside, overlapLength, overlaps, roundMm,
  sharedSpan, storeyIndex, TOLERANCE, type Axis, type Side, type Span,
} from "./geometry";
import { fireKeeper, OPEN_GAP, riskyRooms, storeysOf, useOf } from "./fireSpacing";
import { groundStoreyId } from "./items";
import { blockEnvelope, columnRect, occupied, roofReach, TRIM } from "./site";
import { placeRect, type Placement } from "./placement";
import type { Bac, BanCong, BanThietKe, Cot, Cua, HCN, Khoi, Mai, Phong } from "./types";
import { formatNumber } from "../format";

/** Khoảng cách theo bảng của QCVN 06 phụ lục E (m): hai nhà xưởng hạng C cách nhau 9 m, hai nhà khác 6 m. */
export const wideGap = (design: BanThietKe, g: Group) => (useOf(design, g.phong) === "san_xuat" ? 9 : 6);
const MIN_GAP = 3; // m: gần hơn thì hai nhà che hết cửa sổ của nhau
const STEP = 0.1;

/** Mọi thứ phải chép của một nhóm khối. Phần dưới tầng 1 không chép. */
export type Group = {
  khoi: Khoi[]; phong: Phong[]; cua: Cua[]; mai: Mai[]; ban_cong: BanCong[]; cot: Cot[]; bac: Bac[];
};

export function groupOf(design: BanThietKe, khoi: Khoi[]): Group {
  const ground = storeyIndex(design, groundStoreyId(design)!);
  const on = (i: number) => khoi.filter((k) => i >= ground && blockOnStorey(k, i, design));
  const phong = design.phong.filter((p) => on(storeyIndex(design, p.tang)).some((k) => isInside(p.hcn, k.hcn)));
  const ban_cong = (design.ban_cong ?? []).filter((b) => {
    const i = storeyIndex(design, b.tang);
    const onRoof = b.co_san === false ? on(i - 1) : []; // sân thượng trên mái bằng
    return [...on(i), ...onRoof].some((k) => touches(b.hcn, k.hcn) || overlaps(b.hcn, k.hcn));
  });
  const porches = (i: number) => ban_cong.filter((b) => [i, i + 1].includes(storeyIndex(design, b.tang)));
  return {
    khoi,
    phong,
    cua: (design.cua ?? []).filter((c) => phong.some((p) => p.id === c.phong)),
    mai: (design.mai ?? []).filter((m) => coversMostly(design, m, khoi)),
    ban_cong,
    cot: (design.cot ?? []).filter((c) => {
      const i = storeyIndex(design, c.tang);
      return porches(i).some((b) => contains(b.hcn, c)) || on(i).some((k) => overlaps(columnRect(c), k.hcn));
    }),
    bac: (design.bac ?? []).filter((b) => [...on(ground), ...porches(ground)].some((x) => touches(b.hcn, x.hcn))),
  };
}

const overlapArea = (a: HCN, b: HCN) =>
  Math.max(0, overlapLength(axisRange(a, "x"), axisRange(b, "x"))) *
  Math.max(0, overlapLength(axisRange(a, "y"), axisRange(b, "y")));

/** Mái thuộc về nhóm khối khi quá nửa mái phủ lên nhóm đó: mái một khối có khi kéo sang cả khối bên cạnh. */
function coversMostly(design: BanThietKe, m: Mai, khoi: Khoi[]): boolean {
  const under = khoi.filter((k) => storeyIndex(design, k.den_tang) === storeyIndex(design, m.tren_tang));
  return under.reduce((sum, k) => sum + overlapArea(m.hcn, k.hcn), 0) > 0.5 * m.hcn.rong * m.hcn.sau;
}

/** Bản sao có nằm trong đất và không đè lên gì không. `gap`: khoảng hở phải giữ tới các khối khác; bản sao áp tường vào
 * khối khác thì không có `gap`, và mái được chồng lên mái nhà đó. */
function fits(design: BanThietKe, g: Group, at: Placement, gap?: number): boolean {
  const { rong_m, dai_m } = design.khu_dat;
  const lot: HCN = { x: 0, y: 0, rong: rong_m, sau: dai_m };
  const moved = (x: { hcn: HCN }) => placeRect(x.hcn, at);
  const storeys = g.khoi.flatMap((k) => blockStoreys(design, k));
  const others = occupied(design, Math.min(...storeys), Math.max(...storeys));
  const clear = (h: HCN) => !others.some((o) => overlaps(o, h));

  const blocksFit = g.khoi.every((k) => isInside(placeRect(blockEnvelope(design, k), at), lot)) &&
    g.khoi.map(moved).every((h) => clear(h) &&
    (gap === undefined || !design.khoi.some((k) => overlaps(grow(h, gap - TOLERANCE), k.hcn))));
  const outdoor = [...g.ban_cong.map(moved), ...g.bac.map(moved), ...g.cot.map((c) => placeRect(columnRect(c), at))];
  const roofsFit = g.mai.every((m) => {
    const eaves = grow(moved(m), roofReach(m));
    const sameLevel = (design.mai ?? []).filter((o) => o.tren_tang === m.tren_tang);
    return isInside(eaves, lot) &&
      (gap === undefined || !sameLevel.some((o) => overlaps(eaves, grow(o.hcn, roofReach(o)))));
  });
  return blocksFit && roofsFit && outdoor.every((h) => isInside(h, lot) && clear(h));
}

const extent = (khoi: Khoi[], axis: Axis): Span => {
  const ranges = khoi.map((k) => axisRange(k.hcn, axis));
  return [Math.min(...ranges.map((r) => r[0])), Math.max(...ranges.map((r) => r[1]))];
};
const lotSize = (design: BanThietKe, axis: Axis) => (axis === "x" ? design.khu_dat.rong_m : design.khu_dat.dai_m);

/** Dời đoạn a–b đi `d` mét, `mirrored`: soi gương luôn nội dung trong đoạn đó. */
const place = (axis: Axis, [a, b]: Span, d: number, mirrored: boolean): Placement =>
  mirrored ? { axis, sign: -1, offset: roundMm(a + b + d) } : { axis, sign: 1, offset: roundMm(d) };

/** Bản sao đặt ở đó có đủ xa các nhà khác để lửa không lan sang không. */
function farFromFire(design: BanThietKe, g: Group, joined?: Khoi): (at: Placement) => boolean {
  const keeps = fireKeeper(design, joined);
  const [use, storeys, risky] = [useOf(design, g.phong), storeysOf(design, g.khoi), riskyRooms(design, g.phong)];
  const placed = (hs: HCN[], at: Placement) => hs.map((h) => placeRect(h, at));
  return (at) => keeps({ blocks: placed(g.khoi.map((k) => k.hcn), at), risky: placed(risky, at), use, storeys });
}

/** Chỗ đặt tách rời về phía `sign`: cách đủ theo bảng của quy chuẩn nếu đất đủ, không thì cách xa nhất có thể, ít nhất
 * 3 m. Trả chỗ đặt và khoảng cách tới nhà cũ. */
export function detachedSpot(
  design: BanThietKe, g: Group, axis: Axis, sign: 1 | -1, mirrored: boolean,
): { at: Placement; gap: number } | null {
  const [a, b] = extent(g.khoi, axis);
  const gaps: number[] = [];
  const wide = wideGap(design, g);
  const farEnough = farFromFire(design, g);
  for (let gap = wide; b - a + gap <= lotSize(design, axis); gap += STEP) gaps.push(gap);
  for (let gap = wide - STEP; gap > MIN_GAP - EPS; gap -= STEP) gaps.push(gap);
  for (const gap of gaps) {
    const at = place(axis, [a, b], sign * (b - a + gap), mirrored);
    if (fits(design, g, at, Math.min(gap, wide)) && farEnough(at)) return { at, gap };
  }
  return null;
}

/** Chỗ trượt dọc theo khối `host` mà khối `base` đang áp mặt `side` vào: đối xứng qua giữa khối đó (nhà chữ L thành chữ
 * U), không được thì gần bản gốc nhất. Xưởng xây liền được với xưởng; nhà khác cách ra lấy sáng. */
export function slidingSpot(
  design: BanThietKe, g: Group, base: Khoi, { host, side }: { host: Khoi; side: Side }, mirrored: boolean,
): Placement | null {
  const axis: Axis = isHorizontal(side) ? "x" : "y";
  const [a, b] = axisRange(base.hcn, axis);
  const [c, e] = axisRange(host.hcn, axis);
  const nearest = b - a + (base.thong_tang ? 0 : MIN_GAP);
  const contact = (h: HCN) => {
    const shared = sharedSpan(h, side, host.hcn);
    return shared ? shared[1] - shared[0] : 0;
  };
  const farEnough = farFromFire(design, g, host);
  const attached = (at: Placement) => contact(placeRect(base.hcn, at)) > contact(base.hcn) - TOLERANCE;
  const distances = [c + e - a - b];
  for (let d = nearest; d <= e - c; d += STEP) distances.push(d, -d);
  return distances.filter((d) => Math.abs(d) > nearest - TOLERANCE)
    .map((d) => place(axis, [a, b], d, mirrored))
    .find((at) => attached(at) && fits(design, g, at) && farEnough(at)) ?? null;
}

/** Vì sao không đặt được bản sao tách rời: đất thiếu mấy mét, hay còn vướng vật khác. */
export function whyNoRoom(design: BanThietKe, g: Group): string {
  const farEnough = farFromFire(design, g);
  let far = false;
  const [width, depth] = (["x", "y"] as const).map((axis) => {
    const [a, b] = extent(g.khoi, axis);
    const available = Math.max(lotSize(design, axis) - a, b);
    const near = farEnough(place(axis, [a, b], b - a + MIN_GAP, false));
    far ||= !near;
    return 2 * (b - a) + (near ? MIN_GAP : OPEN_GAP) + TRIM - available;
  });
  if (width <= 0 || depth <= 0)
    return "Chỗ đất trống quanh nhà vướng mái vươn, bậc, ban công hay khối khác nên không đặt được bản sao.";
  const metres = (x: number) => `${formatNumber(Math.ceil(x * 10) / 10, 1)} m`;
  return `Khu đất không đủ chỗ cho một nhà nữa: cần rộng thêm khoảng ${metres(width)}, hoặc sâu thêm khoảng ` +
    `${metres(depth)}${far ? `, vì hai nhà phải cách nhau ${metres(OPEN_GAP)} để lửa không lan sang (QCVN 06)` : ""}. ` +
    "Sửa cỡ đất ở mục Khu đất rồi thử lại.";
}
