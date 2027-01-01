// Nhân bản khối nhà cùng mọi thứ của nó. Khối đang áp tường vào khối khác thì bản sao trượt dọc theo khối đó; khối hay
// cả ngôi nhà đứng riêng thì bản sao đặt cách ra, người dùng chọn phía. Bản sao soi gương bản gốc, hoặc giống hệt nó.
// Tìm chỗ ở copyPlacement.ts, chép ở copyParts.ts.
import { carriedWith, carrierOf, houseOf, insideHall } from "./blockGroups";
import { copyGroup } from "./copyParts";
import { detachedSpot, groupOf, slidingSpot, whyNoRoom, wideGap, type Group } from "./copyPlacement";
import { distinctChoices } from "./distinctChoices";
import { emptyFloor } from "./emptyFloor";
import {
  blockOnStorey, isInside, overlaps, sharedSpan, SIDES, storeyIndex, type Axis, type Side,
} from "./geometry";
import { groundStoreyId } from "./items";
import { addWindows, placeRoom } from "./newRooms";
import { deleteOp, EditBatch, editOp, offer, type ActionResult, type Choices } from "./ops";
import { deleteRoomsOps } from "./rooms";
import type { BanThietKe, HCN, Khoi } from "./types";
import { formatNumber } from "../format";

/** Chỗ đặt nhà đứng riêng. Chỉ soi gương trái phải: soi gương trước sau thì nhà quay lưng ra đường. */
const DIRECTIONS: { axis: Axis; sign: 1 | -1; mirrored?: boolean; label: string }[] = [
  { axis: "x", sign: 1, label: "Bên phải" },
  { axis: "x", sign: 1, mirrored: true, label: "Bên phải, đối xứng" },
  { axis: "x", sign: -1, label: "Bên trái" },
  { axis: "x", sign: -1, mirrored: true, label: "Bên trái, đối xứng" },
  { axis: "y", sign: 1, label: "Phía sau" },
  { axis: "y", sign: -1, label: "Phía trước" },
];

/** Khối khác mà `base` đang áp tường vào, và mặt của `base` ở chỗ đó; mặt áp dài nhất. */
function hostOf(design: BanThietKe, base: Khoi, group: Khoi[]): { host: Khoi; side: Side } | undefined {
  const ground = storeyIndex(design, groundStoreyId(design)!);
  const others = design.khoi.filter((o) => !group.includes(o) && blockOnStorey(o, ground, design));
  const contacts = others.flatMap((host) =>
    SIDES.flatMap((side) => {
      const shared = sharedSpan(base.hcn, side, host.hcn);
      return shared ? [{ host, side, length: shared[1] - shared[0] }] : [];
    }));
  return contacts.sort((p, q) => q.length - p.length)[0];
}

/** Phòng nằm vắt qua ranh giới nhóm khối. */
const crossingRoom = (design: BanThietKe, g: Group) =>
  design.phong.find((p) => !g.phong.includes(p) &&
    g.khoi.some((k) => blockOnStorey(k, storeyIndex(design, p.tang), design) && overlaps(p.hcn, k.hcn)));

/** Nhân bản khối `k` cùng các khối đứng trên nó hay nằm trong lòng nó. */
export function copyBlock(design: BanThietKe, k: Khoi): ActionResult | Choices {
  const carrier = carrierOf(design, k);
  if (carrier) return { error: `Khối này nằm trên hoặc nằm trong khối ${carrier.id}. Chọn khối ${carrier.id} để nhân bản cả hai.` };
  const group = carriedWith(design, k);
  const contact = hostOf(design, k, group);
  if (!contact) return copyDetached(design, group);
  // xưởng nối dài thì không cần thêm văn phòng; văn phòng chép theo còn bị kẹt giữa hai xưởng, không có lối ra
  const offices = insideHall(design, k);
  const source = offices.length ? emptyHall(design, k, offices) : design;
  const g = groupOf(source, group.filter((x) => !offices.includes(x)));
  const crossing = crossingRoom(source, g);
  if (crossing) return { error: `${crossing.ten} nằm trên cả khối này lẫn khối bên cạnh nên không chép riêng khối này được.` };
  const names = offices.map((o) => o.id).join(", ");
  const note = offices.length ? `Bản sao không có văn phòng (khối ${names}); nền chỗ đó thành nền xưởng.` : "";
  const options = [true, false].flatMap((mirrored) => {
    const at = slidingSpot(design, g, k, contact, mirrored);
    const label = mirrored ? "Đối xứng với khối gốc" : "Giống hệt khối gốc";
    return at ? [{ label, edit: copyGroup(design, g, at, note, source) }] : [];
  });
  return offer("Bản sao quay mặt thế nào?", distinctChoices(design, options), {
    error: `Dọc theo khối ${contact.host.id} không còn đủ chỗ cho một khối nữa cùng cỡ.`,
  });
}

/** Bản thiết kế mà khối xưởng `hall` không còn văn phòng, sàn lửng bên trong: chỗ đó thành nền xưởng. */
function emptyHall(design: BanThietKe, hall: Khoi, offices: Khoi[]): BanThietKe {
  const batch = new EditBatch(design);
  const inOffice = (x: { hcn: HCN }) => offices.some((o) => isInside(x.hcn, o.hcn));
  batch.push(...deleteRoomsOps(design, design.phong.filter(inOffice)), ...offices.map((o) => deleteOp("khoi", o.id)));
  const floor = batch.design.phong.find((p) => p.tang === hall.tu_tang && isInside(p.hcn, hall.hcn));
  for (const hcn of emptyFloor(batch.design, hall.tu_tang).filter((h) => isInside(h, hall.hcn))) {
    const id = placeRoom(batch, hall.tu_tang, hcn, floor?.ten ?? "Xưởng", "xuong");
    const beside = batch.design.phong.filter((p) =>
      p.tang === hall.tu_tang && isInside(p.hcn, hall.hcn) && SIDES.some((side) => sharedSpan(hcn, side, p.hcn)));
    batch.push(editOp("phong", id, { mo_thong: beside.map((p) => p.id) }));
    addWindows(batch, id, 2);
  }
  return batch.design;
}

/** Ngôi nhà còn khối khác ngoài nhóm của khối `k`: có thêm nút nhân bản cả nhà. */
export const hasWiderHouse = (design: BanThietKe, k: Khoi) => houseOf(design, k).length > carriedWith(design, k).length;
export const copyHouse = (design: BanThietKe, k: Khoi) => copyDetached(design, houseOf(design, k));

function copyDetached(design: BanThietKe, khoi: Khoi[]): ActionResult | Choices {
  const g = groupOf(design, khoi);
  const options = DIRECTIONS.flatMap(({ axis, sign, mirrored = false, label }) => {
    const spot = detachedSpot(design, g, axis, sign, mirrored);
    if (!spot) return [];
    const gap = `${formatNumber(spot.gap, 1)} m`;
    const note = spot.gap < wideGap(design, g) - 0.05 ? `Hai nhà chỉ cách nhau ${gap} vì khu đất không đủ rộng.` : "";
    return [{ label: `${label}, cách ${gap}`, edit: copyGroup(design, g, spot.at, note) }];
  });
  return offer("Đặt bản sao ở đâu?", distinctChoices(design, options), { error: whyNoRoom(design, g) });
}
