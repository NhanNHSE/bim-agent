// Dời khối nhà cùng mọi thứ của nó, bằng cách kéo trên hình hay gõ số. Cái gì dời cùng nhau ở moveUnit.ts, dời được tới
// đâu ở moveRange.ts. Dời cả nhà chỉ đổi toạ độ; trượt một khối dọc khối bên cạnh thì nhấc khối ra rồi đặt lại như lúc
// nhân bản (copyParts.ts), để cửa thông, chỗ mở thông và cửa sổ bị che ở chỗ giáp được sửa theo.
import { copyGroup, roomsAcross } from "./copyParts";
import { doorTarget, reachableRooms } from "./reachability";
import { roomOfDoor, shiftRect, TOLERANCE, type Axis } from "./geometry";
import { clearances, moveRange, nearestFree, whyBlocked, type MoveRange, type Shift } from "./moveRange";
import { isJoined, singleBlock, wholeHouse, type MoveUnit } from "./moveUnit";
import { connectTo } from "./newRooms";
import { deleteOp, diffOps, EditBatch, editOp, previewDesign, type ActionResult } from "./ops";
import { moveOuterWall, outerWalls } from "./outerWalls";
import type { BanThietKe, EditOp, HCN, Khoi } from "./types";
import { formatNumber } from "../format";

/** Hai cách dời một khối. `alone` là null khi khối chính là cả ngôi nhà. */
export type MoveOptions = { whole: MoveRange; alone: MoveRange | { error: string } | null };

export function moveOptions(design: BanThietKe, k: Khoi): MoveOptions {
  const range = (unit: MoveUnit) => moveRange(design, unit);
  const whole = range(wholeHouse(design, k));
  if (!isJoined(design, k)) return { whole, alone: null };
  const unit = singleBlock(design, k);
  return { whole, alone: "error" in unit ? unit : range(unit) };
}

const isStill = ({ dx, dy }: Pick<Shift, "dx" | "dy">) => Math.abs(dx) < TOLERANCE && Math.abs(dy) < TOLERANCE;

export function moveEdit(design: BanThietKe, { unit }: MoveRange, shift: Pick<Shift, "dx" | "dy">): ActionResult {
  if (isStill(shift)) return { ops: [], select: unit.block.id };
  if (unit.contacts.length) return slide(design, unit, shift.dx || shift.dy);
  return { ops: shiftAll(unit, shift), select: unit.block.id, movable: (design.cua ?? []).map((c) => c.id) };
}

/** Dời nguyên cả nhóm: mọi toạ độ cộng thêm (dx, dy). */
export function shiftAll({ items }: MoveUnit, { dx, dy }: Pick<Shift, "dx" | "dy">): EditOp[] {
  const moved = (h: HCN) => shiftRect(shiftRect(h, "x", dx), "y", dy);
  const rects = (["khoi", "phong", "mai", "ban_cong", "bac", "doc_xe"] as const).flatMap((muc): EditOp[] =>
    items[muc].map((x) => editOp(muc, x.id, { hcn: moved(x.hcn) })));
  const columns = items.cot.map((c) => {
    const at = moved({ x: c.x, y: c.y, rong: 0, sau: 0 });
    return editOp("cot", c.id, { x: at.x, y: at.y });
  });
  return [...rects, ...columns];
}

/** Bản thiết kế còn lại sau khi nhấc nhóm ra, kể cả cửa của phòng bên mở sang nhóm. */
function without(design: BanThietKe, { items }: MoveUnit): BanThietKe {
  const gone = new Set(Object.values(items).flatMap((list) => list.map((x) => x.id)));
  const keep = <T extends { id: string }>(list: T[] = []) => list.filter((x) => !gone.has(x.id));
  const onBlock = <T extends { khoi: string }>(list: T[] = []) => list.filter((x) => !gone.has(x.khoi));
  return {
    ...design,
    khoi: keep(design.khoi), mai: keep(design.mai), ban_cong: keep(design.ban_cong), cot: keep(design.cot),
    bac: keep(design.bac), vach_kinh: onBlock(design.vach_kinh), lam: onBlock(design.lam),
    cau_truc: onBlock(design.cau_truc),
    phong: keep(design.phong).map((p) => ({ ...p, mo_thong: p.mo_thong?.filter((id) => !gone.has(id)) })),
    cua: keep(design.cua).filter((c) => roomOfDoor(design, c) && !roomsAcross(design, c).some((x) => gone.has(x.id))),
  };
}

/** Trượt nhóm khối đi `d` mét dọc theo khối bên cạnh. */
function slide(design: BanThietKe, unit: MoveUnit, d: number): ActionResult {
  const rest = without(design, unit);
  const edit = copyGroup(rest, unit.items, { axis: unit.axes[0], sign: 1, offset: d }, "", design, true);
  const batch = new EditBatch(previewDesign(rest, edit.ops));
  const repaired = repairDoors(design, batch);
  if (typeof repaired !== "string") return repaired;
  const note = [edit.note, repaired].filter(Boolean).join(" ") || undefined;
  return { ops: diffOps(design, batch.design), select: unit.block.id, movable: (batch.design.cua ?? []).map((c) => c.id), note };
}

/** Sửa cửa đi ở chỗ giáp cũ và mới: cửa trong nhà nay mở ra khoảng không, ra sân, hay trúng đầu tường ngăn thì bỏ; phòng
 * mất đường vào thì trổ cửa khác. Trả câu báo, hoặc lỗi khi có phòng không còn lối vào. */
function repairDoors(design: BanThietKe, batch: EditBatch): string | { error: string } {
  const before = new Map((design.cua ?? []).filter((c) => roomOfDoor(design, c)).map((c) => [c.id, doorTarget(design, c)]));
  const rooms = new Set(design.phong.map((p) => p.id));
  const dead = (batch.design.cua ?? []).filter((c) => {
    const was = before.get(c.id);
    if (c.loai !== "cua_di" || !was) return false;
    const now = doorTarget(batch.design, c);
    return now === null || (rooms.has(was) && !rooms.has(now)) || roomsAcross(batch.design, c).some((x) => !x.whole);
  });
  batch.push(...dead.map((c) => deleteOp("cua", c.id)));

  const reachable = reachableRooms(design);
  const added: string[] = [];
  for (;;) {
    const now = reachableRooms(batch.design);
    const lost = batch.design.phong.filter((p) => reachable.has(p.id) && !now.has(p.id));
    if (!lost.length) break;
    const door = connectTo(batch, lost.map((p) => p.id), now);
    if (!door) return { error: `Dời tới đó thì ${lost.slice(0, 3).map((p) => p.ten).join(", ")} không còn lối vào.` };
    added.push(door);
  }
  const names = (ids: string[]) => `cửa đi ${ids.join(", ")}`;
  return [
    dead.length ? `Đã bỏ ${names(dead.map((c) => c.id))} vì hết giáp phòng bên kia.` : "",
    added.length ? `Đã trổ ${names(added)} để có lối vào.` : "",
  ].filter(Boolean).join(" ");
}

const DIRECTIONS: Record<Axis, [string, string]> = { x: ["sang trái", "sang phải"], y: ["về phía đường", "ra phía sau"] };

/** Lời tả lúc kéo: dời đi bao xa, cách các ranh đất bao nhiêu. */
export function describeMove(design: BanThietKe, r: MoveRange, shift: Shift): string {
  const parts = ([["x", shift.dx], ["y", shift.dy]] as const).filter(([, d]) => Math.abs(d) > TOLERANCE)
    .map(([axis, d]) => `${DIRECTIONS[axis][d > 0 ? 1 : 0]} ${formatNumber(Math.abs(d), 2)} m`);
  const moved = parts.length ? `Dời ${parts.join(", ")}. ${clearances(design, r.unit, shift)}` : "";
  return [moved, shift.note].filter(Boolean).join(" ");
}

/** Vì sao khối chỉ dời được theo một trục. */
export function slidingHint({ unit }: MoveRange): string {
  const hosts = [...new Set(unit.contacts.map((c) => c.host.id))].join(", ");
  const [low, high] = DIRECTIONS[unit.axes[0]];
  return `Khối này áp vào khối ${hosts} nên một mình nó chỉ dời được ${low}, ${high}. Muốn dời hướng khác thì chọn Cả nhà.`;
}

/** Việc phải làm khi người dùng gõ số vào ô của khối: ô vị trí thì dời khối, ô cỡ thì kéo tường ngoài. Ô khác (null) thì
 * chỉ đổi đúng ô đó. */
export function blockFieldEdit(
  design: BanThietKe, k: Khoi, r: MoveRange, key: string, value: unknown,
): ActionResult | null {
  if (typeof value !== "number") return null;
  if (key === "hcn.x" || key === "hcn.y") return moveTo(design, r, key === "hcn.x" ? "x" : "y", value);
  if (key === "hcn.rong" || key === "hcn.sau") return resizeBlock(design, k, key === "hcn.rong" ? "x" : "y", value);
  return null;
}

/** Gõ vị trí mới của khối vào ô: dời đúng tới đó, hoặc nói vì sao không được và gần nhất là bao nhiêu. */
export function moveTo(design: BanThietKe, r: MoveRange, axis: Axis, value: number): ActionResult {
  const { unit } = r;
  const now = unit.block.hcn[axis];
  const d = value - now;
  if (!unit.axes.includes(axis)) return { error: slidingHint(r) };
  const [dx, dy] = axis === "x" ? [d, 0] : [0, d];
  const why = whyBlocked(r, dx, dy);
  if (!why) return moveEdit(design, r, { dx, dy });
  const same = nearestFree({ ...r, free: { ...r.free, [axis === "x" ? "y" : "x"]: STILL } }, dx, dy);
  const nearest = formatNumber(now + same[axis === "x" ? 0 : 1], 2);
  return { error: `Không dời được tới đó: ${why}. Gần nhất là ${nearest} m.` };
}
const STILL: MoveRange["free"]["x"] = [{ at: 0, reason: "" }, { at: 0, reason: "" }];

/** Gõ bề rộng hay chiều sâu mới của khối: kéo tường ngoài bên phải (phía sau) ra vào, mặt đó áp vào khối khác thì kéo
 * tường bên kia; phòng, mái và những thứ gắn vào tường đi theo. */
export function resizeBlock(design: BanThietKe, k: Khoi, axis: Axis, size: number): ActionResult {
  const length = axis === "x" ? k.hcn.rong : k.hcn.sau;
  const start = k.hcn[axis];
  const walls = design.tang.filter((t) => !t.giong_tang).flatMap((t) => outerWalls(design, t.id)).filter((w) => w.axis === axis);
  const reasons: string[] = [];
  for (const side of ["low", "high"] as const) {
    const w = walls.find((x) => x.line.faces.some((f) => f.block.id === k.id && f.side === side));
    if (!w) continue;
    const to = side === "low" ? start + size : start + length - size;
    if (!w.lockedReason && to >= w.min - TOLERANCE && to <= w.max + TOLERANCE)
      return { ops: moveOuterWall(design, w, to), select: k.id, movable: (design.cua ?? []).map((c) => c.id) };
    reasons.push(w.lockedReason ?? (to < w.min ? w.minReason : w.maxReason));
  }
  const word = axis === "x" ? "bề rộng" : "chiều sâu";
  if (!reasons.length) return { error: `Hai mặt của khối đều áp vào khối khác nên không đổi riêng ${word} được.` };
  return { error: `Chưa đổi được ${word}: ${reasons[0].replace(/\.$/, "")}.` };
}
