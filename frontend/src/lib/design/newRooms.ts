// Phòng mới trên chỗ sàn trống: đặt phòng, trổ cửa đi sang phòng bên và cửa sổ ra ngoài.
import { columnLines } from "./columnLines";
import { addDoor, CORNER_GAP, DOOR_GAP, doorTemplate, freeSpans, isExteriorDoor, newDoor, spanOnLine } from "./doors";
import { emptyFloor } from "./emptyFloor";
import {
  blockOnStorey, blockStoreys, EPS, isHorizontal, isInside, overlapLength, roundTo5cm, sharedSpan, sideLength,
  sideLine, SIDES, sideStart, storeyIndex, type Side, type Span,
} from "./geometry";
import { groundStoreyId } from "./items";
import { addOp, EditBatch, uniqueName, type ActionResult } from "./ops";
import type { BanThietKe, HCN, Phong } from "./types";

const MIN_DOOR = 0.8; // m: cửa đi hẹp nhất khi tường không đủ chỗ cho cỡ cửa hay dùng
const MAX_DOOR = 1.2; // m: cửa hay dùng của chùa là bức bàn rộng cả gian, cửa phòng thêm vào không cần vậy
const PUBLIC_EXIT = 1.2; // m: lối ra của công trình đông người (QCVN 06:2022 mục 3.2.9)
const COLUMN = 0.7; // m: cột ở hai đầu gian chiếm chừng này của bề rộng gian, kể cả khe hở
const SHAFTS = ["thang", "thang_may"];
// Đi qua phòng nào để vào phòng mới thì hợp lý: lối đi chung trước, phòng riêng tư sau cùng.
const WAY_IN = ["hanh_lang", "sanh", "khach", "sinh_hoat", "an", "xuong", "de_xe", "van_phong", "lam_viec", "bep"];
const PRIVATE = ["ngu", "can_ho", "tho", "wc"];
const wayInRank = (loai: string) => {
  const [open, closed] = [WAY_IN.indexOf(loai), PRIVATE.indexOf(loai)];
  return open >= 0 ? open : closed >= 0 ? 200 + closed : 100;
};

const longest = (spans: Span[]) => spans.reduce<Span>((m, d) => (d[1] - d[0] > m[1] - m[0] ? d : m), [0, 0]);
const roomsBeside = (design: BanThietKe, p: Phong) => design.phong.filter((q) => q.tang === p.tang && q.id !== p.id);

/** Phòng đã có lối vào: mở thông, cửa sang phòng bên, hay cửa ra sân ở tầng 1. */
export function hasWayIn(design: BanThietKe, p: Phong): boolean {
  if (p.mo_thong?.length || design.phong.some((q) => q.mo_thong?.includes(p.id))) return true;
  return (design.cua ?? []).some((c) => {
    if (c.loai !== "cua_di") return false;
    if (c.phong === p.id) return p.tang === groundStoreyId(design) || !isExteriorDoor(design, c);
    return SIDES.some((side) => {
      const d = spanOnLine(design, c, p.tang, isHorizontal(side), sideLine(p.hcn, side));
      const wall: Span = [sideStart(p.hcn, side), sideStart(p.hcn, side) + sideLength(p.hcn, side)];
      return d !== null && overlapLength(d, wall) > c.rong_m - EPS;
    });
  });
}

/** Trổ một cửa đi cho phòng chưa có lối vào: sang phòng bên hợp lý nhất, không được thì ra sân (chỉ ở tầng 1).
 * Trả false nếu không có chỗ nào. */
export function connectRoom(batch: EditBatch, id: string): boolean {
  const { design } = batch;
  const p = design.phong.find((x) => x.id === id)!;
  if (hasWayIn(design, p)) return true;
  const width = Math.min(doorTemplate(design, "cua_di", p.tang).rong_m, MAX_DOOR);
  const walls = SIDES.flatMap((side) =>
    roomsBeside(design, p).filter((q) => !SHAFTS.includes(q.loai)).flatMap((q) => {
      const shared = sharedSpan(p.hcn, side, q.hcn);
      if (!shared) return [];
      const free = freeSpans(design, p, side, "cua_di", false).map(
        ([a, b]): Span => [Math.max(a, shared[0]), Math.min(b, shared[1])],
      );
      return [{ side, span: longest(free), rank: wayInRank(q.loai), edge: DOOR_GAP, width }];
    }),
  );
  if (p.tang === groundStoreyId(design)) {
    const exit = (design.loai_cong_trinh ?? "nha_o") === "nha_o" ? width : Math.max(width, PUBLIC_EXIT);
    for (const side of SIDES) {
      const span = longest(freeSpans(design, p, side, "cua_di", true));
      walls.push({ side, span, rank: 999, edge: CORNER_GAP, width: exit });
    }
  }
  const room = (w: (typeof walls)[number]) => w.span[1] - w.span[0] - 2 * w.edge;
  const best = walls
    .filter((w) => room(w) >= Math.min(w.width, MIN_DOOR) - EPS)
    .sort((a, b) => a.rank - b.rank || room(b) - room(a))[0];
  if (!best) return false;
  const center = roundTo5cm((best.span[0] + best.span[1]) / 2 - sideStart(p.hcn, best.side));
  batch.add("cua", newDoor(design, "cua_di", p, best.side, center, Math.min(best.width, room(best)), batch.newId));
  return true;
}

/** Trổ `count` cửa sổ cho phòng, không rộng hơn khoảng hở giữa hai cột của khối chứa phòng. */
export function addWindows(batch: EditBatch, id: string, count: number) {
  const p = batch.design.phong.find((x) => x.id === id)!;
  const block = batch.design.khoi.find((k) =>
    isInside(p.hcn, k.hcn) && blockOnStorey(k, storeyIndex(batch.design, p.tang), batch.design))!;
  const widest = (side: Side) => {
    const lines = columnLines(batch.design, block, isHorizontal(side) ? "x" : "y");
    return roundTo5cm(Math.min(...lines.slice(1).map((v, n) => v - lines[n])) - COLUMN);
  };
  for (let n = 0; n < count; n++) {
    const r = addDoor(batch.design, p, "cua_so", batch.newId, widest);
    if ("error" in r) return;
    batch.push(...r.ops);
  }
}

/** Đặt một phòng mới vào hình `h` của tầng; chưa có cửa. Trả mã phòng. */
export function placeRoom(batch: EditBatch, tang: string, h: HCN, ten: string, loai: string): string {
  const { design } = batch;
  const id = batch.newId("PM0");
  const names = design.phong.filter((p) => p.tang === tang).map((p) => p.ten);
  batch.push(addOp("phong", {
    id, ten: names.includes(ten) ? uniqueName(ten, names) : ten, tang, loai, hcn: h,
  } satisfies Phong));
  return id;
}

/** Chỗ trống đủ làm phòng ở một tầng. Tầng điển hình lấy phòng của tầng mẫu nên không có. */
export function roomGaps(design: BanThietKe, tang: string): HCN[] {
  if (design.tang.find((t) => t.id === tang)?.giong_tang) return [];
  return emptyFloor(design, tang).filter((h) => Math.min(h.rong, h.sau) >= 0.9 - EPS);
}

/** Thêm một phòng vào chỗ trống lớn nhất của tầng. */
export function addRoomInGap(design: BanThietKe, tang: string): ActionResult {
  const gap = roomGaps(design, tang)[0];
  if (!gap) return { error: "Tầng này không còn chỗ trống nào đủ làm phòng." };
  const batch = new EditBatch(design);
  const id = placeRoom(batch, tang, gap, "Phòng mới", "khac");
  connectRoom(batch, id);
  addWindows(batch, id, 1);
  return { ops: batch.ops, select: id, movable: (batch.design.cua ?? []).map((c) => c.id) };
}

/** Các tầng của khối có phòng khai riêng (bỏ tầng điển hình, tầng trên của khối thông tầng). */
export function ownStoreys(design: BanThietKe, khoi: string): string[] {
  const k = design.khoi.find((x) => x.id === khoi)!;
  const [from, to] = blockStoreys(design, k);
  return design.tang.slice(from, (k.thong_tang ? from : to) + 1).filter((t) => !t.giong_tang).map((t) => t.id);
}
