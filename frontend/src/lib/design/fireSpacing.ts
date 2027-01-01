// Khoảng cách chống cháy lan giữa các nhà trên cùng khu đất khi máy tìm chỗ đặt (QCVN 06 phụ lục E). Máy chủ
// (backend/rules/house_spacing.py) tính kỹ theo tỷ lệ cửa của từng mặt tường; ở đây chỉ nhận chỗ chắc chắn đạt dù hai
// mặt tường có bao nhiêu cửa, nên chỗ máy gợi ý không bao giờ bị máy chủ báo lỗi.
import { houseOf, isBasement } from "./blockGroups";
import { blockStoreys, EPS, isInside, storeyIndex } from "./geometry";
import { groundStoreyId } from "./items";
import { isHome } from "./site";
import type { BanThietKe, HCN, Khoi, Phong } from "./types";

const PUBLIC_GAP = 6; // m: Bảng E.1, hai nhà ở hay nhà công cộng
export const OPEN_GAP = 6.1; // m: mỗi nhà cách đường ranh giới giữa hai nhà hơn 3 m thì mặt tường để hở cũng được (E.3)
// m²: cả cụm nhà nhỏ hơn một khoang cháy thì không quy định khoảng cách (phụ lục H: bậc chịu lửa I; xưởng, gara bậc IV)
const HOME_LAND = 2500;
const PUBLIC_LAND = (storeys: number) => (storeys <= 1 ? 6000 : storeys <= 9 ? 5000 : 2500);
const INDUSTRY_FLOOR = (storeys: number) => (storeys <= 1 ? 7800 : 1600);

/** Nhà sắp đặt: các khối, công dụng, số tầng. `risky`: kho, bếp của trường học. */
export type NewHouse = { blocks: HCN[]; use: Use; storeys: number; risky?: HCN[] };
export type Use = "nha_o" | "cong_cong" | "san_xuat";

/** Nhà để xe, kho tính như nhà kho; nhà bảo vệ, văn phòng trong nhà máy tính như nhà công cộng. */
export function useOf(design: BanThietKe, rooms: Phong[]): Use {
  const kinds = rooms.map((p) => p.loai);
  if (kinds.includes("xuong") || (kinds.length > 0 && kinds.every((l) => l === "de_xe" || l === "kho"))) return "san_xuat";
  return design.loai_cong_trinh === "chung_cu" ? "nha_o" : "cong_cong";
}

/** Số tầng trên mặt đất; xưởng cao suốt là nhà một tầng, dù có văn phòng hai tầng bên trong. */
export const storeysOf = (design: BanThietKe, khoi: Khoi[]) => khoi.some((k) => k.thong_tang)
  ? 1 : Math.max(...khoi.map((k) => blockStoreys(design, k)[1])) - storeyIndex(design, groundStoreyId(design)!) + 1;

/** Kho, bếp của trường học: nằm ở chỗ tiếp giáp giữa hai nhà thì hai nhà phải đứng xa nhau. */
export const riskyRooms = (design: BanThietKe, rooms: Phong[]): HCN[] =>
  design.loai_cong_trinh === "truong_hoc" ? rooms.filter((p) => p.loai === "kho" || p.loai === "bep").map((p) => p.hcn) : [];

/** Khoảng cách thông thuỷ giữa hai hình, kể cả khi đứng chéo nhau. */
const clearance = (a: HCN, b: HCN) => Math.hypot(
  Math.max(0, a.x - b.x - b.rong, b.x - a.x - a.rong), Math.max(0, a.y - b.y - b.sau, b.y - a.y - a.sau));
const nearest = (a: HCN[], b: HCN[]) => Math.min(Infinity, ...a.flatMap((x) => b.map((y) => clearance(x, y))));

/** Diện tích hình chữ nhật ôm mọi nhà: không nhỏ hơn đất xây dựng cộng đất trống giữa các nhà. */
function landAround(hs: HCN[]): number {
  const [x0, y0] = [Math.min(...hs.map((h) => h.x)), Math.min(...hs.map((h) => h.y))];
  return (Math.max(...hs.map((h) => h.x + h.rong)) - x0) * (Math.max(...hs.map((h) => h.y + h.sau)) - y0);
}

/** Hàm xét nhà mới có đứng đủ xa các nhà đang có không. `joined`: khối mà nhà mới xây liền vào, không phải giữ khoảng
 * cách. Nhà ở riêng lẻ thấp tầng nằm ngoài phạm vi quy chuẩn (mục 1.1.2). */
export function fireKeeper(design: BanThietKe, joined?: Khoi): (house: NewHouse) => boolean {
  if (isHome(design)) return () => true;
  const own = joined ? houseOf(design, joined) : [];
  const left = design.khoi.filter((k) => !isBasement(design, k));
  const all = left.map((k) => k.hcn);
  const others: (NewHouse & { floor: number })[] = [];
  while (left.length) {
    const house = houseOf(design, left[0]);
    for (const k of house) left.splice(left.indexOf(k), 1);
    if (house.some((k) => own.includes(k))) continue;
    const rooms = design.phong.filter((p) => house.some((k) => isInside(p.hcn, k.hcn)));
    const storeys = storeysOf(design, house);
    const blocks = house.map((k) => k.hcn);
    const risky = riskyRooms(design, rooms);
    others.push({ blocks, use: useOf(design, rooms), storeys, risky, floor: floorOf(blocks, storeys) });
  }
  return (house) => others.every((o) => {
    const mixed = house.use === "san_xuat" || o.use === "san_xuat";
    if (nearest(house.blocks, o.blocks) >= (mixed ? OPEN_GAP : PUBLIC_GAP) - EPS) return true;
    const storeys = Math.max(house.storeys, o.storeys);
    if (house.use === "san_xuat" && o.use === "san_xuat")
      return floorOf(house.blocks, house.storeys) + others.filter((x) => x.use === "san_xuat")
        .reduce((sum, x) => sum + x.floor, 0) <= INDUSTRY_FLOOR(storeys);
    const land = landAround([...all, ...house.blocks]);
    if (design.loai_cong_trinh === "chung_cu") return land <= HOME_LAND;
    return !mixed && land <= PUBLIC_LAND(storeys) &&
      nearest(house.risky ?? [], o.blocks) >= PUBLIC_GAP && nearest(o.risky ?? [], house.blocks) >= PUBLIC_GAP;
  });
}
const floorOf = (blocks: HCN[], storeys: number) => blocks.reduce((sum, h) => sum + h.rong * h.sau, 0) * storeys;
