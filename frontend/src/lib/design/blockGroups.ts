// Các khối đi cùng nhau: khối đứng trên hay nằm trong khối khác, các khối xây liền thành một ngôi nhà.
import { blockStoreys, isInside, overlaps, sharedSpan, SIDES, storeyIndex } from "./geometry";
import { groundStoreyId } from "./items";
import type { BanThietKe, Khoi } from "./types";

const meetsStoreys = (design: BanThietKe, a: Khoi, b: Khoi, slack = 0) => {
  const [[a0, a1], [b0, b1]] = [blockStoreys(design, a), blockStoreys(design, b)];
  return a0 <= b1 + slack && b0 <= a1 + slack;
};
export const isBasement = (design: BanThietKe, k: Khoi) =>
  blockStoreys(design, k)[1] < storeyIndex(design, groundStoreyId(design)!);

/** Nhà phụ đứng rời: khối một tầng có chiều cao hay cốt nền riêng. Xây liền khối khác hay chồng thêm tầng thì sai. */
export const standsAlone = (k: Khoi) => k.cao_m != null || k.nen_m != null;

/** Khối đỡ hay chứa khối `k`: khối dưới nó (tum thang trên mái), hoặc khối xưởng có nó trong lòng. Không tính tầng hầm. */
export function carrierOf(design: BanThietKe, k: Khoi): Khoi | undefined {
  const [from] = blockStoreys(design, k);
  return design.khoi.find((o) => {
    if (o.id === k.id || isBasement(design, o) || !isInside(k.hcn, o.hcn)) return false;
    return blockStoreys(design, o)[1] < from || (!!o.thong_tang && !k.thong_tang && meetsStoreys(design, o, k));
  });
}

/** Văn phòng, sàn lửng nằm trong lòng khối xưởng `k`. */
export const insideHall = (design: BanThietKe, k: Khoi): Khoi[] =>
  k.thong_tang ? design.khoi.filter((o) => !o.thong_tang && isInside(o.hcn, k.hcn) && meetsStoreys(design, o, k)) : [];

/** Khối `k` cùng mọi khối đứng trên nó hay nằm trong lòng nó. */
export function carriedWith(design: BanThietKe, k: Khoi): Khoi[] {
  const out = [k];
  for (const x of out) // danh sách dài thêm trong lúc duyệt
    for (const o of design.khoi)
      if (!out.includes(o) && carrierOf(design, o) && isInside(o.hcn, x.hcn) && standsOnOrIn(design, o, x)) out.push(o);
  return out;
}
const standsOnOrIn = (design: BanThietKe, o: Khoi, x: Khoi) =>
  blockStoreys(design, x)[1] < blockStoreys(design, o)[0] ||
  (!!x.thong_tang && !o.thong_tang && meetsStoreys(design, o, x));

/** Cả ngôi nhà chứa khối `k`: các khối giáp tường hay chồng lên nhau. `withBasement`: kể cả tầng hầm bên dưới. */
export function houseOf(design: BanThietKe, k: Khoi, withBasement = false): Khoi[] {
  const out = [k];
  for (const x of out)
    for (const o of design.khoi) {
      if (out.includes(o) || (!withBasement && isBasement(design, o)) || !meetsStoreys(design, o, x, 1)) continue;
      if (overlaps(o.hcn, x.hcn) || SIDES.some((c) => sharedSpan(x.hcn, c, o.hcn))) out.push(o);
    }
  return out;
}
