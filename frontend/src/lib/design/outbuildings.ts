// Nhà phụ đứng rời trên sân: nhà bảo vệ cạnh lối vào, nhà xe. Là khối một tầng có chiều cao, cốt nền riêng (`cao_m`,
// `nen_m`), dựng cùng phòng, cửa và mái trong một lần bấm; đặt xong kéo đi chỗ khác được như mọi khối.
import { OPEN_GAP, type Use } from "./fireSpacing";
import { storeyIndex } from "./geometry";
import { groundStoreyId } from "./items";
import { EditBatch, offer, type ActionResult, type Choice, type Choices } from "./ops";
import {
  inwardSide, outbuildingSpots, type Corner, type OutbuildingSize, type OutbuildingSpot,
} from "./outbuildingSpots";
import { isHome } from "./site";
import type { BanThietKe, Cua, Khoi, Mai, Phong } from "./types";
import { formatNumber } from "../format";

const GUARD_HEIGHT = 3; // m, từ nền tới mặt sàn mái
const GUARD_PLINTH = 0.15; // m: nền cao hơn sân một bậc thấp
const PARKING_HEIGHT = 2.8; // m: dưới dầm còn khoảng 2,4 m
const PARKING_PLINTH = 0.05; // m: nước không chảy vào mà xe vẫn lăn lên được; máy chủ không nhận thấp hơn
const PARKING_BAY = 5; // m: mỗi gian giữa hai cột đậu hai ô tô
const LOW_PARAPET = 0.3;
// m: khoảng hở tới nhà chính, đủ một lối đi; nhà xe của công trình thì rộng hơn cho đỡ sát cửa sổ
const NEAR = 1;
const PUBLIC_PARKING_GAP = 2;

const GUARD_SIZES: OutbuildingSize[] = [
  { wide: 3.6, deep: 3, name: "" },
  { wide: 3, deep: 2.4, name: "" },
];
const car = { lane: 3, apron: 5, entry: "wide" } as const; // ô tô đậu vuông góc với cạnh dài
const bike = { lane: 1.5, apron: 2, entry: "wide" } as const;
const PUBLIC_PARKING: OutbuildingSize[] = [
  { wide: 15, deep: 5, name: "6 ô tô", vehicle: car },
  { wide: 10, deep: 5, name: "4 ô tô", vehicle: car },
  { wide: 12, deep: 4, name: "xe máy", vehicle: bike },
  { wide: 6, deep: 4, name: "xe máy", vehicle: bike },
];
const homeCar = { lane: 2.4, apron: 2.5, entry: "deep" } as const; // ô tô đậu dọc, vào ở đầu hẹp
const HOME_PARKING: OutbuildingSize[] = [
  { wide: 5.5, deep: 3.5, name: "1 ô tô", vehicle: homeCar },
  { wide: 5, deep: 3, name: "1 ô tô", vehicle: homeCar },
  { wide: 4, deep: 2.5, name: "xe máy", vehicle: { lane: 1.2, apron: 1.2, entry: "deep" } },
];

const CORNERS: Record<Corner, string> = {
  "truoc-trai": "Phía trước, bên trái", "truoc-phai": "Phía trước, bên phải",
  "sau-trai": "Phía sau, bên trái", "sau-phai": "Phía sau, bên phải",
};

/** Mái nhỏ cùng kiểu với mái đang có; mái cong của chùa thì nhà phụ dùng mái chóp. */
function smallRoof(design: BanThietKe): Partial<Mai> {
  const sample = (design.mai ?? [])[0];
  const kind = sample ? (sample.kieu ?? "chop") : "bang";
  if (kind === "bang") return { kieu: "bang", tuong_chan_m: LOW_PARAPET };
  if (kind === "ton") return { kieu: "ton", doc_deg: sample.doc_deg, vuon_m: 0.3 };
  return { kieu: "chop", doc_deg: Math.min(sample.doc_deg ?? 30, 30), vuon_m: 0.4 };
}

type Kind = { block: string; room: string; roof: string; name: string; use: string; height: number; plinth: number };
const GUARD: Kind = {
  block: "NBV0", room: "BV0", roof: "MBV0", name: "Phòng bảo vệ", use: "khac", height: GUARD_HEIGHT, plinth: GUARD_PLINTH,
};
const PARKING: Kind = {
  block: "NXE0", room: "XE0", roof: "MXE0", name: "Nhà để xe", use: "de_xe", height: PARKING_HEIGHT, plinth: PARKING_PLINTH,
};

/** Khối, phòng và mái của nhà phụ; trả lô thao tác và phòng vừa đặt. */
function shell(design: BanThietKe, { hcn }: OutbuildingSpot, kind: Kind, more: Partial<Khoi>, open: Partial<Phong>) {
  const ground = groundStoreyId(design)!;
  const batch = new EditBatch(design);
  const nen = Math.round(((design.khu_dat.cot_san_m ?? -0.45) + kind.plinth) * 1000) / 1000;
  const block: Khoi = {
    id: batch.newId(kind.block), hcn, tu_tang: ground, den_tang: ground,
    cao_m: Math.min(kind.height, design.tang[storeyIndex(design, ground)].cao_m), nen_m: Math.min(nen, 0), ...more,
  };
  batch.add("khoi", block);
  const same = design.phong.filter((p) => p.tang === ground && p.ten.startsWith(kind.name)).length;
  const room: Phong = {
    id: batch.newId(kind.room), ten: same ? `${kind.name} ${same + 1}` : kind.name, tang: ground, loai: kind.use, hcn, ...open,
  };
  batch.add("phong", room);
  batch.add("mai", { id: batch.newId(kind.roof), hcn, tren_tang: ground, ...smallRoof(design) });
  return { batch, block, room };
}

/** Cửa sổ nhìn ra đường và nhìn sang lối vào; cửa đi ở phía sau. */
function buildGuardhouse(design: BanThietKe, spot: OutbuildingSpot): ActionResult {
  const { batch, block, room } = shell(design, spot, GUARD, {}, {});
  const opening = (loai: Cua["loai"], canh: string, rong_m: number, cao_m: number) => batch.add("cua", {
    id: batch.newId(loai === "cua_di" ? "DBV0" : "WBV0"), loai, mau: loai === "cua_di" ? "go" : "chu_nhat",
    phong: room.id, canh, rong_m, cao_m,
  } satisfies Cua);
  opening("cua_di", "sau", 0.9, 2.1);
  opening("cua_so", "truoc", 1.4, 1.1);
  opening("cua_so", inwardSide(design, spot.hcn), 1.2, 1.1);
  return { ops: batch.ops, select: block.id };
}

/** Nhà xe để hở bốn phía, chỉ có cột và mái. */
function buildParking(design: BanThietKe, spot: OutbuildingSpot): ActionResult {
  const { batch, block } = shell(design, spot, PARKING, isHome(design) ? {} : { luoi_cot_m: PARKING_BAY }, { ho: "khong" });
  return { ops: batch.ops, select: block.id };
}

function place(
  design: BanThietKe, sizes: OutbuildingSize[], where: { gap: number; use: Use; frontOnly: boolean }, question: string,
  none: string,
  build: (design: BanThietKe, spot: OutbuildingSpot) => ActionResult,
): ActionResult | Choices {
  const repeats = design.tang.find((t) => t.giong_tang === groundStoreyId(design));
  if (repeats)
    return { error: `${repeats.ten} đang lấy phòng theo tầng 1 nên sẽ lặp lại cả nhà phụ. Bỏ "giống tầng" ở tầng đó rồi thử lại.` };
  const choices = outbuildingSpots(design, sizes, smallRoof(design), where).map((spot): Choice => {
    const { rong, sau } = spot.hcn;
    const size = `${formatNumber(rong, 1)} × ${formatNumber(sau, 1)} m`;
    const label = `${CORNERS[spot.corner]} (${[spot.size.name, size].filter(Boolean).join(", ")})`;
    return { label, run: () => build(design, spot) };
  });
  return offer(question, choices, { error: none });
}

export function addGuardhouse(design: BanThietKe): ActionResult | Choices {
  const { wide, deep } = GUARD_SIZES.at(-1)!;
  return place(design, GUARD_SIZES, { gap: NEAR, use: "cong_cong", frontOnly: true }, "Đặt nhà bảo vệ ở đâu?",
    `Sân trước không còn chỗ cho nhà bảo vệ: cần khoảng trống ${formatNumber(wide, 1)} × ${formatNumber(deep, 1)} m, cách nhà ` +
    `${NEAR} m, không chắn lối ra đường.`, buildGuardhouse);
}

export function addParking(design: BanThietKe): ActionResult | Choices {
  const sizes = isHome(design) ? HOME_PARKING : PUBLIC_PARKING;
  const { wide, deep, vehicle } = sizes.at(-1)!;
  const home = isHome(design);
  const away = home ? `${NEAR} m` : `${formatNumber(OPEN_GAP, 1)} m để lửa không lan sang (QCVN 06)`;
  const instead = home || design.tang.some((t) => t.ham) ? "" : " Có thể cho xe xuống tầng hầm: chọn tầng 1 rồi bấm Thêm tầng hầm.";
  return place(design, sizes, { gap: home ? NEAR : PUBLIC_PARKING_GAP, use: "san_xuat", frontOnly: false }, "Đặt nhà xe ở đâu?",
    `Trên sân không còn chỗ cho nhà xe: cần khoảng trống ${formatNumber(wide, 1)} × ${formatNumber(deep, 1)} m, cách nhà ` +
    `${away}, và lối xe rộng ${formatNumber(vehicle!.lane, 1)} m từ đường vào.${instead}`, buildParking);
}
