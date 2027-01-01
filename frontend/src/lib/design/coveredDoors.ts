// Cửa của nhà cũ bị khối mới áp vào che mất: tìm ra, bỏ đi, và trổ cửa sổ khác cho phòng không còn cửa sổ nào.
import { addDoor, isExteriorDoor, spanOnLine } from "./doors";
import {
  EPS, isHorizontal, overlapLength, roomOfDoor, sideLength, sideLine, SIDES, sideStart, storeyIndex, type Span,
} from "./geometry";
import { deleteOp, type EditBatch } from "./ops";
import type { BanThietKe, Cua, HCN } from "./types";
import { uncapitalize } from "../format";

/** Tường ngoài phải dài quá mép cửa chừng này: bề dày tường ở góc (dày nhất 30 cm, ở chùa) và 5 cm. Khối mới tạo thêm góc
 * tường nên cửa sát góc đó không xây được nữa. */
export const CORNER_WALL = 0.35;

/** Cửa của nhà cũ nằm trên đường viền khối mới. `usable`: cửa đi nằm trọn trong chỗ giáp, thành cửa thông sang khối mới. */
export type CoveredDoor = { door: Cua; usable: boolean };

/** Các cửa ở tường ngoài bị hình `h` (cao từ tầng thứ `from` tới `to`) che. Cửa sổ xưởng cao hơn nóc khối mới thì không. */
export function coveredDoors(design: BanThietKe, h: HCN, from: number, to: number): CoveredDoor[] {
  const heightUpTo = (n: number) => design.tang.slice(0, n).reduce((sum, t) => sum + t.cao_m, 0);
  const top = heightUpTo(to + 1);
  return (design.cua ?? []).flatMap((door) => {
    const p = roomOfDoor(design, door);
    const i = p ? storeyIndex(design, p.tang) : -1;
    if (i < from || i > to || !isExteriorDoor(design, door)) return [];
    if (door.loai === "cua_so" && heightUpTo(i) + (door.be_cua_m ?? 0.9) > top - EPS) return [];
    for (const side of SIDES) {
      const d = spanOnLine(design, door, p!.tang, isHorizontal(side), sideLine(h, side));
      const wall: Span = [sideStart(h, side), sideStart(h, side) + sideLength(h, side)];
      if (d && overlapLength(d, wall) > EPS - CORNER_WALL)
        return [{ door, usable: door.loai === "cua_di" && overlapLength(d, wall) > door.rong_m - EPS &&
          d[0] > wall[0] + CORNER_WALL - EPS && d[1] < wall[1] - CORNER_WALL + EPS }];
    }
    return [];
  });
}

const list = (names: string[], noun: string) =>
  names.length > 4 ? `${names.length} ${noun}` : `${noun} ${names.join(", ")}`;

/** Bỏ các cửa `ids`; phòng nào mất cửa sổ cuối cùng thì trổ cửa sổ ở tường ngoài khác, nếu còn chỗ. Gọi sau khi đã đặt
 * phòng mới. `silent`: cửa của chính khối mới, không cần báo. `by`: cái che. Trả câu báo cho người dùng. */
export function removeCovered(
  batch: EditBatch, ids: string[], silent: ReadonlySet<string> = new Set(), by = "khối mới",
): string {
  const gone = (batch.design.cua ?? []).filter((c) => ids.includes(c.id));
  if (!gone.length) return "";
  batch.push(...gone.map((c) => deleteOp("cua", c.id)));
  const windowless = new Set(gone.filter((c) => c.loai === "cua_so").map((c) => c.phong));
  const relit: string[] = [];
  for (const p of batch.design.phong.filter((x) => windowless.has(x.id))) {
    if (batch.design.cua!.some((c) => c.phong === p.id && c.loai === "cua_so")) continue;
    const r = addDoor(batch.design, p, "cua_so", batch.newId);
    if ("error" in r) continue;
    batch.push(...r.ops);
    if (gone.some((c) => c.phong === p.id && !silent.has(c.id))) relit.push(uncapitalize(p.ten));
  }
  const told = gone.filter((c) => !silent.has(c.id));
  if (!told.length) return "";
  const of = (loai: Cua["loai"]) => told.filter((c) => c.loai === loai).map((c) => c.id);
  const names = [of("cua_so").length && list(of("cua_so"), "cửa sổ"), of("cua_di").length && list(of("cua_di"), "cửa đi")];
  return `Đã bỏ ${names.filter(Boolean).join(" và ")} vì ${by} che mất` +
    (relit.length ? `, trổ cửa sổ khác cho ${relit.join(", ")}.` : ".");
}
