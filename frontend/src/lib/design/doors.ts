// Cửa: tìm chỗ trống trên tường, thêm, nhân bản.
import {
  doorCenter, EPS, isHorizontal, isInside, roomOfDoor, roundTo5cm, sharedSpan, sideLength, sideLine, SIDES, sideStart,
  storeyIndex, subtract, type Side, type Span,
} from "./geometry";
import { groundStoreyId } from "./items";
import { addOp, idGenerator, type ActionResult } from "./ops";
import type { BanThietKe, Cua, Phong } from "./types";

const SIDE_NAMES: Record<Side, string> = { truoc: "phía trước", sau: "phía sau", trai: "bên trái", phai: "bên phải" };
export const DOOR_GAP = 0.2; // khoảng tường tối thiểu giữa cửa mới và góc phòng, tường ngăn, cửa khác
export const CORNER_GAP = 0.4; // tường ngoài: chừa thêm bề dày tường ở góc nhà

/** Đoạn của một cửa trên trục dọc theo tường, hoặc null nếu cửa không nằm trên đường thẳng đó. */
export function spanOnLine(design: BanThietKe, c: Cua, tang: string, horizontal: boolean, line: number): Span | null {
  const p = roomOfDoor(design, c);
  if (!p || p.tang !== tang || isHorizontal(c.canh) !== horizontal || Math.abs(sideLine(p.hcn, c.canh) - line) > 1e-3)
    return null;
  const center = sideStart(p.hcn, c.canh) + doorCenter(c, p.hcn);
  return [center - c.rong_m / 2, center + c.rong_m / 2];
}

/** Các đoạn tường còn trống trên một cạnh của phòng: tường ngoài (exterior = true) hoặc tường ngăn với phòng khác.
 * Cửa đi ra ngoài ở tầng trên chỉ đặt chỗ có ban công, sân thượng phía bên kia. */
export function freeSpans(design: BanThietKe, p: Phong, c: Side, loai: Cua["loai"], exterior: boolean): Span[] {
  const h = p.hcn;
  const wholeSide: Span = [sideStart(h, c), sideStart(h, c) + sideLength(h, c)];
  const touchingRooms = design.phong
    .filter((q) => q.tang === p.tang && q.id !== p.id)
    .map((q) => ({ q, d: sharedSpan(h, c, q.hcn) }))
    .filter((x): x is { q: Phong; d: Span } => x.d !== null);
  let free: Span[];
  if (exterior) {
    if (p.ho) return []; // cạnh hở ra ngoài trời không có tường
    free = touchingRooms.reduce<Span[]>((acc, x) => subtract(acc, x.d), [wholeSide]);
    const i = storeyIndex(design, p.tang);
    for (const v of design.vach_kinh ?? []) {
      const k = design.khoi.find((x) => x.id === v.khoi);
      if (!k || v.canh !== c || Math.abs(sideLine(k.hcn, c) - sideLine(h, c)) > 1e-3) continue;
      const a = storeyIndex(design, v.tu_tang ?? k.tu_tang);
      const b = storeyIndex(design, v.den_tang ?? k.den_tang);
      if (a <= i && i <= b) free = subtract(free, [sideStart(k.hcn, c), sideStart(k.hcn, c) + sideLength(k.hcn, c)]);
    }
    if (loai === "cua_di" && p.tang !== groundStoreyId(design)) {
      const balconySpans = (design.ban_cong ?? []).filter((b) => b.tang === p.tang).map((b) => sharedSpan(h, c, b.hcn));
      free = balconySpans
        .flatMap((d) => (d ? free.map(([x, y]): Span => [Math.max(x, d[0]), Math.min(y, d[1])]) : []))
        .filter(([x, y]) => y - x > EPS);
    }
  } else {
    free = touchingRooms
      .filter(({ q }) => !(p.mo_thong ?? []).includes(q.id) && !(q.mo_thong ?? []).includes(p.id))
      .map(({ d }) => d);
  }
  for (const x of design.cua ?? []) {
    const d = spanOnLine(design, x, p.tang, isHorizontal(c), sideLine(h, c));
    if (d) free = subtract(free, d);
  }
  return free;
}

/** Chỗ đặt cửa rộng w trên cạnh: tâm (cách đầu cạnh) ở giữa đoạn trống dài nhất; null nếu không đoạn nào đủ dài. */
function findDoorSpot(
  design: BanThietKe,
  p: Phong,
  c: Side,
  loai: Cua["loai"],
  width: number,
  exterior: boolean,
): { center: number; room: number } | null {
  const [a, b] = freeSpans(design, p, c, loai, exterior).reduce<Span>(
    (m, d) => (d[1] - d[0] > m[1] - m[0] ? d : m),
    [0, 0],
  );
  if (b - a < width + 2 * (exterior ? CORNER_GAP : DOOR_GAP) - EPS) return null;
  return { center: roundTo5cm((a + b) / 2 - sideStart(p.hcn, c)), room: b - a };
}

export const isExteriorDoor = (design: BanThietKe, c: Cua): boolean => {
  const p = roomOfDoor(design, c);
  if (!p) return false;
  const t = sideStart(p.hcn, c.canh) + doorCenter(c, p.hcn);
  return !design.phong.some((q) => {
    const d = q.tang === p.tang && q.id !== p.id ? sharedSpan(p.hcn, c.canh as Side, q.hcn) : null;
    return d !== null && d[0] <= t && t <= d[1];
  });
};

/** Kiểu cửa hay gặp nhất trong nhà (cùng mẫu, cùng cỡ) để cửa mới hợp với các cửa đang có. */
function mostCommonDoor(
  doors: Cua[],
  fallback: Pick<Cua, "mau" | "rong_m" | "cao_m">,
): Pick<Cua, "id" | "mau" | "rong_m" | "cao_m" | "be_cua_m"> {
  const counts = new Map<string, { n: number; c: Cua }>();
  for (const c of doors) {
    const k = `${c.mau}|${c.rong_m}|${c.cao_m}|${c.be_cua_m ?? ""}`;
    const x = counts.get(k);
    if (x) x.n++;
    else counts.set(k, { n: 1, c });
  }
  const top = [...counts.values()].sort((a, b) => b.n - a.n)[0];
  return top ? top.c : { id: "", ...fallback };
}

export function doorTemplate(design: BanThietKe, loai: Cua["loai"], tang: string) {
  const doors = (design.cua ?? []).filter((c) => c.loai === loai && !["cuon", "thang_may", "mat_kinh"].includes(c.mau));
  const sameStorey = doors.filter((c) => roomOfDoor(design, c)?.tang === tang);
  if (loai === "cua_so")
    return mostCommonDoor(sameStorey.length ? sameStorey : doors, { mau: "chu_nhat", rong_m: 1.2, cao_m: 1.4 });
  const interiorDoors = doors.filter((c) => !isExteriorDoor(design, c));
  return mostCommonDoor(interiorDoors.length ? interiorDoors : [], { mau: "go", rong_m: 0.9, cao_m: 2.2 });
}

export function newDoor(
  design: BanThietKe,
  loai: Cua["loai"],
  p: Phong,
  canh: Side,
  center: number,
  width: number,
  newId: (g: string) => string,
  nameRoom = p.id,
): Cua {
  const template = doorTemplate(design, loai, p.tang);
  // mã nối theo cửa cùng loại của chính phòng đó ("W1-bep-2" → "W1-bep-3"), phòng chưa có thì theo cửa mẫu
  const sameRoom = (design.cua ?? []).filter((x) => x.phong === nameRoom && x.loai === loai).at(-1);
  const id = newId(sameRoom?.id ?? (template.id || (loai === "cua_so" ? "W0" : "D0")));
  const c: Cua = {
    id,
    loai,
    mau: template.mau,
    phong: p.id,
    canh,
    cach_m: center,
    rong_m: width,
    cao_m: template.cao_m,
  };
  if (template.be_cua_m != null) c.be_cua_m = template.be_cua_m;
  // chừa sàn và dầm phía trên: tầng thấp hơn tầng của cửa mẫu thì cửa thấp lại
  const low = design.khoi.find((k) => k.cao_m != null && k.tu_tang === p.tang && isInside(p.hcn, k.hcn));
  const storeyHeight = low?.cao_m ?? design.tang.find((t) => t.id === p.tang)?.cao_m ?? 3.3;
  const maxDoorHeight = storeyHeight - 0.6 - (c.be_cua_m ?? (loai === "cua_so" ? 0.9 : 0));
  if (c.cao_m > maxDoorHeight) c.cao_m = roundTo5cm(Math.max(0.6, maxDoorHeight));
  return c;
}

/** `widest`: cửa rộng nhất đặt được trên một cạnh, khi hàng cột của khối mới còn chia tường ngắn hơn. */
export function addDoor(
  design: BanThietKe, p: Phong, loai: Cua["loai"], newId = idGenerator(design), widest = (_: Side) => Infinity,
): ActionResult {
  const t = design.tang.find((x) => x.id === p.tang);
  if (loai === "cua_so" && t?.ham) return { error: "Tầng hầm nằm dưới đất nên không đặt cửa sổ." };
  const standardWidth = doorTemplate(design, loai, p.tang).rong_m;
  // cửa sổ ra ngoài trời; cửa đi sang phòng bên trước, không được thì ra ngoài ở tầng 1
  const exteriorOptions = loai === "cua_so" ? [true] : p.tang === groundStoreyId(design) ? [false, true] : [false];
  for (const w of [standardWidth, loai === "cua_so" ? 0.6 : 0.8].filter((x, i) => i === 0 || x < standardWidth))
    for (const exterior of exteriorOptions) {
      const spots = SIDES.map((c) => {
        const width = Math.min(w, widest(c));
        return { c, width, d: findDoorSpot(design, p, c, loai, width, exterior) };
      }).filter((x) => x.d !== null);
      const best = spots.sort((a, b) => b.d!.room - a.d!.room)[0];
      if (best) {
        const c = newDoor(design, loai, p, best.c, best.d!.center, best.width, newId);
        return { ops: [addOp("cua", c)], select: c.id };
      }
    }
  return {
    error:
      loai === "cua_so"
        ? "Phòng này không còn đoạn tường ngoài nào đủ chỗ cho cửa sổ."
        : "Phòng này không còn đoạn tường nào đủ chỗ cho cửa đi.",
  };
}

export function copyDoor(design: BanThietKe, c: Cua): ActionResult {
  const p = roomOfDoor(design, c);
  if (!p) return { error: "Cửa này không thuộc phòng nào." };
  const d = findDoorSpot(design, p, c.canh as Side, c.loai, c.rong_m, isExteriorDoor(design, c));
  if (!d) return { error: `Tường ${SIDE_NAMES[c.canh as Side]} của ${p.ten} không còn chỗ cho một cửa nữa cùng cỡ.` };
  const copy = { ...c, id: idGenerator(design)(c.id), cach_m: d.center };
  return { ops: [addOp("cua", copy)], select: copy.id };
}
