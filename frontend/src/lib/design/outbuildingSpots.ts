// Chỗ đặt nhà phụ (nhà bảo vệ, nhà xe) trên sân: sát ranh đất, cách nhà chính, không chắn cửa, bậc, lối ra đường; nhà xe
// thì xe phải chạy vào được.
import { accessKeeper, driveways } from "./driveways";
import { fireKeeper, type Use } from "./fireSpacing";
import { blockOnStorey, grow, isInside, overlaps, roundMm, roundTo5cm, storeyIndex, type Side } from "./geometry";
import { groundStoreyId } from "./items";
import { outdoorItems, roofReach, wallTrim } from "./site";
import type { BanThietKe, HCN, Mai } from "./types";
import { ahead, keepClear, standingOnYard } from "./yard";

const EAVES_GAP = 0.1; // m: mép mái còn cách ranh đất chừng này
const STEP = 0.5; // m: bước dò chỗ dọc theo ranh đất
const TURNED = 0.2; // m: xoay cạnh ngắn ra đường thì coi như xa góc đất thêm chừng này, để cạnh dài ra đường được ưu tiên

/** Một cỡ nhà phụ. `wide`: cạnh dài, `deep`: cạnh ngắn. Nhà xe có `lane`: bề rộng lối xe; `apron`: khoảng sân trống trước
 * cạnh xe ra vào; `entry`: xe ra vào ở cạnh dài hay cạnh ngắn. */
export type OutbuildingSize = {
  wide: number; deep: number; name: string;
  vehicle?: { lane: number; apron: number; entry: "wide" | "deep" };
};
export type Corner = "truoc-trai" | "truoc-phai" | "sau-trai" | "sau-phai";
export type OutbuildingSpot = { hcn: HCN; size: OutbuildingSize; corner: Corner };

type Vehicle = NonNullable<OutbuildingSize["vehicle"]>;

/** Cạnh xe ra vào được: trước nó đủ sân trống (phần ngoài ranh trước là mặt đường), và xe từ đường tới được đó. */
export function vehicleSides(
  design: BanThietKe, h: HCN, vehicle: Vehicle, reach?: (zone: HCN) => boolean,
): Side[] {
  const across = h.rong >= h.sau === (vehicle.entry === "wide"); // cạnh ra vào nằm ngang
  const things = standingOnYard(design).filter((o) => !isInside(o, h));
  const { rong_m, dai_m } = design.khu_dat;
  const canEnter = reach ?? driveways(design, vehicle.lane, [h]);
  return (across ? ["truoc", "sau"] as const : ["trai", "phai"] as const).filter((side) => {
    const zone = ahead(h, side, vehicle.apron);
    return zone.x >= 0 && zone.x + zone.rong <= rong_m && zone.y + zone.sau <= dai_m &&
      !things.some((o) => overlaps(o, zone)) && canEnter(zone);
  });
}

/** Các chỗ đặt được, mỗi góc đất một chỗ tốt nhất: cỡ đứng trước trong `sizes` được ưu tiên, rồi tới chỗ gần góc đất.
 * `gap`: khoảng hở để đi lại quanh nhà chính; `use`: công dụng, để giữ khoảng cách chống cháy lan; `frontOnly`: chỉ ở nửa
 * trước khu đất, nhìn thẳng ra đường. */
export function outbuildingSpots(
  design: BanThietKe, sizes: OutbuildingSize[], roof: Partial<Mai>,
  { gap, use, frontOnly }: { gap: number; use: Use; frontOnly: boolean },
): OutbuildingSpot[] {
  const { rong_m, dai_m } = design.khu_dat;
  const lot: HCN = { x: 0, y: 0, rong: rong_m, sau: dai_m };
  const eaves = Math.max(wallTrim(design), roofReach({ kieu: roof.kieu, vuon_m: roof.vuon_m })) + EAVES_GAP;
  const ground = groundStoreyId(design)!;
  const groundIndex = storeyIndex(design, ground);
  const blocks = design.khoi.map((k) => grow(k.hcn, blockOnStorey(k, groundIndex, design) ? gap : EAVES_GAP));
  const roofs = (design.mai ?? []).filter((m) => m.tren_tang === ground).map((m) => grow(m.hcn, roofReach(m)));
  const outdoor = outdoorItems(design).map((x) => x.hcn);
  const clear = keepClear(design);
  const farEnough = fireKeeper(design);
  const fits = (h: HCN) => {
    const wide = grow(h, eaves);
    return isInside(wide, lot) && !blocks.some((o) => overlaps(o, h)) &&
      ![...roofs, ...outdoor, ...clear].some((o) => overlaps(o, wide)) && farEnough({ blocks: [h], use, storeys: 1 });
  };
  const seesStreet = (h: HCN) => !design.khoi.some((k) => overlaps(k.hcn, ahead(h, "truoc", h.y)));
  // thêm nhà phụ mà chắn mất lối xe của nhà xe, dốc xe đang có thì không được
  const lanes = [...new Set(sizes.map((s) => s.vehicle?.lane ?? 0))].filter((lane) => lane > 0);
  const open = new Map(lanes.map((lane) => [lane, driveways(design, lane)]));
  const keepsAccess = accessKeeper(design);

  const best = new Map<Corner, OutbuildingSpot>();
  for (const size of sizes) {
    const found = new Map<Corner, { hcn: HCN; far: number }[]>();
    for (const [rong, sau] of [[size.wide, size.deep], [size.deep, size.wide]])
      for (const [x, y] of alongBorder(rong_m, dai_m, rong, sau, eaves)) {
        const hcn = { x, y, rong, sau };
        const [front, left] = [y + sau / 2 <= dai_m / 2, x + rong / 2 <= rong_m / 2];
        if (!fits(hcn) || (frontOnly && !(front && seesStreet(hcn)))) continue;
        const corner = `${front ? "truoc" : "sau"}-${left ? "trai" : "phai"}` as Corner;
        const far = (left ? x : rong_m - x - rong) + (front ? y : dai_m - y - sau) + (rong < sau ? TURNED : 0);
        found.set(corner, [...(found.get(corner) ?? []), { hcn, far }]);
      }
    for (const [corner, list] of found) {
      if (best.has(corner)) continue;
      const { vehicle } = size;
      const spot = list.sort((a, b) => a.far - b.far).find(({ hcn }) =>
        (!vehicle || (vehicleSides(design, hcn, vehicle, open.get(vehicle.lane)).length > 0 &&
          vehicleSides(design, hcn, vehicle).length > 0)) && keepsAccess(hcn));
      if (spot) best.set(corner, { hcn: spot.hcn, size, corner });
    }
  }
  return (["truoc-trai", "truoc-phai", "sau-trai", "sau-phai"] as const).flatMap((c) => best.get(c) ?? []);
}

/** Các vị trí dọc theo bốn ranh đất cho một hình rong × sau. */
function alongBorder(width: number, depth: number, rong: number, sau: number, eaves: number): [number, number][] {
  const edges = (size: number, own: number) => [
    Math.ceil((eaves - 1e-6) * 20) / 20, Math.floor((size - own - eaves + 1e-6) * 20) / 20].map(roundMm);
  const [[x0, x1], [y0, y1]] = [edges(width, rong), edges(depth, sau)];
  if (x1 < x0 || y1 < y0) return [];
  const steps = (a: number, b: number) =>
    [...Array.from({ length: Math.floor((b - a) / STEP) + 1 }, (_, n) => roundTo5cm(a + n * STEP)), b];
  const spots = [
    ...steps(x0, x1).flatMap((x): [number, number][] => [[x, y0], [x, y1]]),
    ...steps(y0, y1).flatMap((y): [number, number][] => [[x0, y], [x1, y]]),
  ];
  return [...new Map(spots.map((s) => [s.join(), s])).values()];
}

/** Mặt của nhà phụ nhìn về phía giữa khu đất theo bề ngang. */
export const inwardSide = (design: BanThietKe, h: HCN): Side =>
  h.x + h.rong / 2 <= design.khu_dat.rong_m / 2 ? "phai" : "trai";
