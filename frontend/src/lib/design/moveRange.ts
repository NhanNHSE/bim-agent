// Dời khối nhà, phần 2: dời được tới đâu. Mọi vật của nhóm phải nằm trong đất, không đè lên vật khác, không sát quá vào
// nhà khác. Chỗ bị cấm là những hình chữ nhật trên mặt phẳng (dx, dy); chỗ người dùng kéo tới mà bị cấm thì lấy chỗ được
// phép gần đó nhất.
import {
  axisRange, blockStoreys, grow, overlaps, roundMm, storeyIndex, TOLERANCE, type Axis, type Span,
} from "./geometry";
import { contactLength, type MoveUnit } from "./moveUnit";
import { blockEnvelope, outdoorItems, roofReach, TRIM } from "./site";
import type { BanThietKe, HCN, Khoi, Mai } from "./types";
import { formatNumber } from "../format";

const BLOCK_GAP = 0.6; // m: như lúc kéo tường ngoài, không dời sát vào nhà khác
const MIN_CONTACT = 1.5; // m: hai khối còn áp nhau ít nhất chừng này để trổ được cửa thông

export type Shift = { dx: number; dy: number; note: string };
type Limit = { at: number; reason: string };
type Zone = { x: Span; y: Span; reason: string };
/** `free`: khoảng dời dọc mỗi trục; `zones`: chỗ cấm nằm trong khoảng đó. */
export type MoveRange = { unit: MoveUnit; free: Record<Axis, [Limit, Limit]>; zones: Zone[]; snaps: Record<Axis, Snap[]> };
type Snap = { d: number; note: string };

/** `reach`: hình kể cả phần nhô ra (phào, lam), phải nằm trong đất. */
type Part = { hcn: HCN; reach?: HCN; from: number; to: number; kind: "khoi" | "mai" | "ngoai"; name: string };

const roofParts = (design: BanThietKe, roofs: Mai[]): Part[] => roofs.filter((m) => roofReach(m) > 0).map((m) => {
  const i = storeyIndex(design, m.tren_tang);
  return { hcn: grow(m.hcn, roofReach(m)), from: i, to: i, kind: "mai", name: `mái ${m.id}` };
});
const blockParts = (design: BanThietKe, blocks: Khoi[]): Part[] => blocks.map((k) => {
  const [from, to] = blockStoreys(design, k);
  return { hcn: k.hcn, reach: blockEnvelope(design, k), from, to, kind: "khoi", name: `khối nhà ${k.id}` };
});
const outdoorParts = (design: BanThietKe, keep: (id: string) => boolean): Part[] => {
  const balconies = new Set((design.ban_cong ?? []).map((b) => b.id));
  return outdoorItems(design).filter((x) => keep(x.id)).map(({ id, hcn, name, storey }) =>
    ({ hcn, reach: balconies.has(id) ? grow(hcn, TRIM) : hcn, from: storey, to: storey, kind: "ngoai", name }));
};

export function moveRange(design: BanThietKe, unit: MoveUnit): MoveRange {
  const { items } = unit;
  const ids = new Set([...items.khoi, ...items.mai, ...items.ban_cong, ...items.bac, ...items.doc_xe, ...items.cot].map((x) => x.id));
  const mine = [
    ...blockParts(design, items.khoi), ...roofParts(design, items.mai), ...outdoorParts(design, (id) => ids.has(id)),
  ];
  const rest = [
    ...blockParts(design, design.khoi.filter((k) => !ids.has(k.id))),
    ...roofParts(design, (design.mai ?? []).filter((m) => !ids.has(m.id))),
    ...outdoorParts(design, (id) => !ids.has(id)),
  ];
  const free = { x: lotLimits(design, mine, "x"), y: lotLimits(design, mine, "y") };
  const sliding = unit.contacts.length ? unit.axes[0] : null;
  if (sliding) keepContact(free[sliding], unit, sliding);
  for (const axis of ["x", "y"] as const) {
    if (!unit.axes.includes(axis)) free[axis] = [{ at: 0, reason: "" }, { at: 0, reason: "" }];
    // chỗ đang đứng luôn hợp lệ; làm tròn vào phía trong theo bước 5 cm
    const [low, high] = free[axis];
    low.at = Math.min(0, roundMm(Math.ceil((low.at - 1e-6) * 20) / 20) + 0);
    high.at = Math.max(0, roundMm(Math.floor((high.at + 1e-6) * 20) / 20));
  }
  const zones = mine.flatMap((a) => rest.flatMap((b) => zone(a, b) ?? []));
  return { unit, free, zones, snaps: { x: snapsOf(design, unit, "x"), y: snapsOf(design, unit, "y") } };
}

function lotLimits(design: BanThietKe, mine: Part[], axis: Axis): [Limit, Limit] {
  const size = axis === "x" ? design.khu_dat.rong_m : design.khu_dat.dai_m;
  const low: Limit = { at: -Infinity, reason: "" };
  const high: Limit = { at: Infinity, reason: "" };
  for (const p of mine) {
    const [a, b] = axisRange(p.reach ?? p.hcn, axis);
    const reason = p.kind === "khoi" ? "chạm ranh đất" : `${p.name} chạm ranh đất`;
    if (-a > low.at) Object.assign(low, { at: -a, reason });
    if (size - b < high.at) Object.assign(high, { at: size - b, reason });
  }
  return [low, high];
}

/** Khối trượt dọc mặt tường chung: còn áp vào khối kia, và phần mái phủ sang khối kia không thò ra ngoài khối đó. */
function keepContact([low, high]: [Limit, Limit], { contacts, items }: MoveUnit, axis: Axis) {
  const atLeast = (at: number, reason: string) => at > low.at && Object.assign(low, { at, reason });
  const atMost = (at: number, reason: string) => at < high.at && Object.assign(high, { at, reason });
  for (const { mine, host } of contacts) {
    const need = Math.min(MIN_CONTACT, contactLength(mine.hcn, host.hcn, axis));
    const [[a, b], [c, e]] = [axisRange(mine.hcn, axis), axisRange(host.hcn, axis)];
    const reason = `sẽ rời khỏi khối ${host.id}`;
    atLeast(c + need - b, reason);
    atMost(e - need - a, reason);
    for (const m of items.mai.filter((x) => overlaps(x.hcn, host.hcn))) {
      const [p, q] = axisRange(m.hcn, axis);
      const over = `mái ${m.id} sẽ thò ra ngoài khối ${host.id}`;
      if (p >= c - TOLERANCE) atLeast(c - p, over);
      if (q <= e + TOLERANCE) atMost(e - q, over);
    }
  }
}

/** Các độ dời làm vật `a` đè lên vật `b`. Hai vật đang chạm hay chồng nhau sẵn thì không tính khe hở, hoặc bỏ qua. */
function zone(a: Part, b: Part): Zone | null {
  if (a.from > b.to || b.from > a.to) return null;
  const now = (by: number) => overlaps(grow(a.hcn, by), b.hcn);
  if (now(-TOLERANCE)) return null;
  const by = a.kind === "khoi" && b.kind === "khoi" && !now(BLOCK_GAP - TOLERANCE) ? BLOCK_GAP : 0;
  const along = (axis: Axis): Span => {
    const [[p, q], [c, d]] = [axisRange(a.hcn, axis), axisRange(b.hcn, axis)];
    return [c - q - by, d - p + by];
  };
  const reason = b.kind === "khoi" ? `sát ${b.name}` : a.kind === "mai" ? `${a.name} vướng ${b.name}` : `vướng ${b.name}`;
  return { x: along("x"), y: along("y"), reason };
}

const inside = (v: number, [a, b]: Span) => v > a + TOLERANCE && v < b - TOLERANCE;
const blockedBy = (r: MoveRange, dx: number, dy: number) => r.zones.find((z) => inside(dx, z.x) && inside(dy, z.y));
const beyond = (r: MoveRange, axis: Axis, d: number): string | null =>
  d < r.free[axis][0].at - TOLERANCE ? r.free[axis][0].reason : d > r.free[axis][1].at + TOLERANCE ? r.free[axis][1].reason : null;

/** Vì sao không dời được đúng (dx, dy); null nếu được. */
export const whyBlocked = (r: MoveRange, dx: number, dy: number): string | null =>
  beyond(r, "x", dx) ?? beyond(r, "y", dy) ?? blockedBy(r, dx, dy)?.reason ?? null;

/** Chỗ được phép gần (dx, dy) nhất. */
export function nearestFree(r: MoveRange, dx: number, dy: number): [number, number] {
  const clamp = (axis: Axis, d: number) => Math.min(r.free[axis][1].at, Math.max(r.free[axis][0].at, d));
  const start: [number, number] = [clamp("x", dx), clamp("y", dy)];
  if (!blockedBy(r, ...start)) return start;
  // mép của các chỗ cấm, làm tròn ra phía ngoài theo bước 5 cm
  const edges = (axis: Axis, from: number) => [from, 0, ...r.zones.flatMap((z) => {
    const [a, b] = z[axis];
    return [roundMm(Math.floor((a + 1e-6) * 20) / 20), roundMm(Math.ceil((b - 1e-6) * 20) / 20)];
  })].filter((d, n, all) => beyond(r, axis, d) === null && all.indexOf(d) === n);
  const spots = edges("x", start[0]).flatMap((x) => edges("y", start[1]).map((y): [number, number] => [x, y]));
  const far = ([x, y]: [number, number]) => Math.hypot(x - dx, y - dy);
  return spots.sort((p, q) => far(p) - far(q)).find(([x, y]) => !blockedBy(r, x, y)) ?? [0, 0];
}

/** Các chỗ đáng dừng: mép nhà thẳng hàng với mép khối khác, hoặc nhà nằm giữa khu đất theo bề ngang. */
function snapsOf(design: BanThietKe, { items, whole }: MoveUnit, axis: Axis): Snap[] {
  const edges = items.khoi.flatMap((k) => axisRange(k.hcn, axis));
  const aligned = design.khoi.filter((o) => !items.khoi.includes(o)).flatMap((o) =>
    axisRange(o.hcn, axis).flatMap((v) => edges.map((e) => ({ d: roundMm(v - e), note: `Thẳng hàng với khối ${o.id}.` }))));
  if (!whole || axis === "y") return aligned;
  const middle = (Math.min(...edges) + Math.max(...edges)) / 2;
  return [...aligned, { d: roundMm(design.khu_dat.rong_m / 2 - middle), note: "Nằm giữa bề ngang khu đất." }];
}

/** Độ dời khi con trỏ kéo đi (dx, dy): theo bước `step`, bắt dính vào chỗ thẳng hàng trong tầm `reach`, không vào chỗ
 * cấm. */
export function snapShift(r: MoveRange, dx: number, dy: number, { step, reach }: { step: number; reach: number }): Shift {
  const notes: string[] = [];
  const along = (axis: Axis, d: number) => {
    if (!r.unit.axes.includes(axis)) return 0;
    const near = r.snaps[axis].filter((s) => Math.abs(s.d - d) < reach && Math.abs(s.d) > TOLERANCE)
      .sort((p, q) => Math.abs(p.d - d) - Math.abs(q.d - d))[0];
    return near ? near.d : roundMm(Math.round(d / step) * step);
  };
  const want = [along("x", dx), along("y", dy)] as const;
  const why = whyBlocked(r, ...want);
  const [x, y] = nearestFree(r, ...want);
  if (why) notes.push(`Không dời thêm được: ${why}.`);
  else for (const [axis, d] of [["x", x], ["y", y]] as const)
    notes.push(...r.snaps[axis].filter((s) => Math.abs(s.d - d) < TOLERANCE && Math.abs(d) > TOLERANCE).slice(0, 1).map((s) => s.note));
  return { dx: x, dy: y, note: [...new Set(notes)].join(" ") };
}

/** Dời thêm một bước bằng phím mũi tên, không bắt dính; bị chặn thì đứng yên và nói vì sao. */
export function nudgeShift(r: MoveRange, { dx, dy }: Shift, stepX: number, stepY: number): Shift {
  const [x, y] = [dx + (r.unit.axes.includes("x") ? stepX : 0), dy + (r.unit.axes.includes("y") ? stepY : 0)].map(roundMm);
  const why = whyBlocked(r, x, y);
  return why ? { dx, dy, note: `Không dời thêm được: ${why}.` } : { dx: x, dy: y, note: "" };
}

/** Khoảng cách từ nhà tới bốn ranh đất sau khi dời, để người dùng đọc trong lúc kéo. */
export function clearances(design: BanThietKe, unit: MoveUnit, { dx, dy }: Pick<Shift, "dx" | "dy">): string {
  const { rong_m, dai_m } = design.khu_dat;
  const span = (axis: Axis, d: number): Span => {
    const all = unit.items.khoi.map((k) => axisRange(k.hcn, axis));
    return [Math.min(...all.map((s) => s[0])) + d, Math.max(...all.map((s) => s[1])) + d];
  };
  const [[x0, x1], [y0, y1]] = [span("x", dx), span("y", dy)];
  const m = (v: number) => formatNumber(v, 2);
  return `Cách đường ${m(y0)} m, ranh trái ${m(x0)} m, ranh phải ${m(rong_m - x1)} m, ranh sau ${m(dai_m - y1)} m.`;
}
