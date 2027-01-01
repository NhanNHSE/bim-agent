// Tường ngoài kéo được tới đâu: ranh đất, khối nhà và mục ngoài trời đứng phía trước, mục gắn ở tường vuông góc, tầng trên
// và tầng dưới, kích thước nhỏ nhất của khối và mái.
import { lowerCase } from "../format";
import { craneCountsBays, MAX_BAY, MIN_BAY, openSpans, type BlockFace, type BuildingLine } from "./buildingLines";
import { columnRect, type Follower } from "./followers";
import {
  axisRange, blockOnStorey, crossRange, isHorizontal, overlapLength, sharedSpan, SIDES, storeyIndex, subtract,
  TOLERANCE, type Axis, type Span,
} from "./geometry";
import { groundStoreyId } from "./items";
import type { BanThietKe, HCN, Mai } from "./types";
import { MIN_ROOM_WIDTH, type LimitFinder } from "./walls";

const BLOCK_GAP = 0.6; // m: không kéo sát vào khối nhà khác
const TRIM = 0.15; // m: phào tầng, phào quanh cửa, nền và mép ban công nhô ra ngoài mặt tường
const CURVED_CORNER = 1.1; // m: đầu đao mái cong vươn thêm ngoài độ vươn khai báo

type Item = { id: string; name: string; hcn: HCN; storey: number };

/** Mục ngoài trời không đi theo tường: ban công, bậc, dốc xe, cột. */
function fixedItems(design: BanThietKe, followers: Follower[]): Item[] {
  const ground = storeyIndex(design, groundStoreyId(design)!);
  const moving = new Set(followers.map((f) => f.id));
  const all: Item[] = [
    ...(design.ban_cong ?? []).map((b) => ({
      id: b.id, name: lowerCase(b.ten), hcn: b.hcn, storey: storeyIndex(design, b.tang),
    })),
    ...(design.bac ?? []).map((b) => ({ id: b.id, name: `bậc ${b.id}`, hcn: b.hcn, storey: ground })),
    ...(design.doc_xe ?? []).map((d) => ({ id: d.id, name: `dốc xe ${d.id}`, hcn: d.hcn, storey: ground })),
    ...(design.cot ?? []).map((c) => ({
      id: c.id, name: `cột ${c.id}`, hcn: columnRect(c), storey: storeyIndex(design, c.tang),
    })),
  ];
  return all.filter((x) => !moving.has(x.id));
}

export function limitOutside(limits: LimitFinder, design: BanThietKe, line: BuildingLine, followers: Follower[]) {
  const { axis, v, faces } = line;
  const fixed = fixedItems(design, followers);
  limitByLot(limits, design, line, followers);
  for (const f of faces) {
    limitByFace(limits, f, axis, fixed);
    limitByCrane(limits, design, f, axis);
    limitByStoreys(limits, design, line, f, fixed);
  }

  // phía trước mỗi đoạn tường và mỗi mục đi theo: dừng trước vật cản đầu tiên cùng tầng
  const fronts = [
    ...faces.flatMap((f) =>
      design.tang.flatMap((_, storey) =>
        openSpans(design, axis, v, f, storey).map((span) => ({ outside: f.side === "high" ? -1 : 1, edge: v, span, storey })))),
    ...followers.filter((x) => x.how === "shift").map((x) => ({
      outside: x.side === "low" ? -1 : 1,
      edge: axisRange(x.hcn, axis)[x.side === "low" ? 0 : 1],
      span: crossRange(x.hcn, axis),
      storey: x.storey,
    })),
  ];
  for (const { outside, edge, span, storey } of fronts) {
    const inTheWay = [
      ...fixed.filter((x) => x.storey === storey).map((x) => ({ hcn: x.hcn, gap: 0, reason: `vướng ${x.name}` })),
      ...design.khoi.filter((k) => blockOnStorey(k, storey, design)).map((k) => ({
        hcn: k.hcn, gap: BLOCK_GAP, reason: `sát khối nhà ${k.id}`,
      })),
    ];
    for (const { hcn, gap, reason } of inTheWay) {
      if (overlapLength(crossRange(hcn, axis), span) < TOLERANCE) continue;
      const [a, b] = axisRange(hcn, axis);
      if (outside < 0 && b <= edge + TOLERANCE) limits.atLeast(v + b + gap - edge, reason);
      if (outside > 0 && a >= edge - TOLERANCE) limits.atMost(v + a - gap - edge, reason);
    }
  }
}

function limitByLot(limits: LimitFinder, design: BanThietKe, { axis, v }: BuildingLine, followers: Follower[]) {
  const size = axis === "x" ? design.khu_dat.rong_m : design.khu_dat.dai_m;
  limits.atLeast(TRIM, "chạm ranh đất");
  limits.atMost(size - TRIM, "chạm ranh đất");
  for (const f of followers.filter((x) => x.how === "shift")) {
    const [a, b] = axisRange(f.hcn, axis);
    const trim = f.muc === "ban_cong" ? TRIM : 0;
    limits.atLeast(v - a + trim, `${f.name} ${f.id} chạm ranh đất`);
    limits.atMost(v + size - b - trim, `${f.name} ${f.id} chạm ranh đất`);
  }
  for (const f of followers.filter((x) => x.muc === "mai")) {
    const reach = roofReach(design.mai!.find((m) => m.id === f.id)!);
    limits.atLeast(reach, `mái ${f.id} vươn tới ranh đất`);
    limits.atMost(size - reach, `mái ${f.id} vươn tới ranh đất`);
    // chỗ tối thiểu cho mái chồng diêm và cửa trời, như bước kiểm nhất quán của máy chủ
    const roof = design.mai!.find((m) => m.id === f.id)!;
    const least = roof.chong_diem ? 2 * (roof.lui_m ?? 2) + 2 : roof.cua_troi ? 3 * (roof.cua_troi_rong_m ?? 3) : 0;
    const [a, b] = axisRange(f.hcn, axis);
    if (f.side === "low") limits.atLeast(a + least, `mái ${f.id} sẽ quá hẹp`);
    else limits.atMost(b - least, `mái ${f.id} sẽ quá hẹp`);
  }
}

/** Mái dốc vươn ra khỏi mặt tường bao xa; độ vươn mặc định như máy chủ. */
function roofReach({ kieu, vuon_m = 0.8 }: Mai): number {
  if (kieu === "bang") return 0;
  return vuon_m + (kieu === "cong" ? CURVED_CORNER : 0);
}

/** Thu vào thì khối không hẹp quá, và mục gắn ở hai tường vuông góc vẫn còn tường để gắn. */
function limitByFace(limits: LimitFinder, { block, side, from, to }: BlockFace, axis: Axis, fixed: Item[]) {
  const [a, b] = axisRange(block.hcn, axis);
  const tooNarrow = `khối ${block.id} sẽ hẹp dưới 0,9 m`;
  if (side === "low") limits.atLeast(a + MIN_ROOM_WIDTH, tooNarrow);
  else limits.atMost(b - MIN_ROOM_WIDTH, tooNarrow);
  const crossSides = SIDES.filter((c) => isHorizontal(c) === (axis === "x"));
  for (const x of fixed) {
    if (x.storey < from || x.storey > to || !crossSides.some((c) => sharedSpan(block.hcn, c, x.hcn))) continue;
    const [c, d] = axisRange(x.hcn, axis);
    if (side === "high" && c >= limits.v - TOLERANCE) limits.atMost(c, `vướng ${x.name}`);
    if (side === "low" && d <= limits.v + TOLERANCE) limits.atLeast(d, `vướng ${x.name}`);
  }
}

/** Khối có cầu trục: gian ngoài cùng còn dựng được, và cạnh ngắn vẫn là cạnh ngắn (cầu trục đếm nhịp theo cạnh đó). */
function limitByCrane(limits: LimitFinder, design: BanThietKe, { block, side }: BlockFace, axis: Axis) {
  if (!(design.cau_truc ?? []).some((c) => c.khoi === block.id)) return;
  const isShort = craneCountsBays(design, block, axis);
  const bays = axis === "x" ? block.nhip_x_m : block.nhip_y_m;
  const [size, other] = axis === "x" ? [block.hcn.rong, block.hcn.sau] : [block.hcn.sau, block.hcn.rong];
  const edgeBay = (side === "low" ? bays?.at(-1) : bays?.[0]) ?? size;
  const shrink = isShort ? edgeBay - MIN_BAY : size - other - 0.1;
  const grow = isShort ? Math.min(MAX_BAY - edgeBay, other - size - 0.1) : Infinity;
  const reason = `vướng nhịp cầu trục của khối ${block.id}`;
  limits.atLeast(limits.v - (side === "low" ? shrink : grow), reason);
  limits.atMost(limits.v + (side === "low" ? grow : shrink), reason);
}

/** Tầng trên không hẫng: thu tầng dưới vào không quá tường tầng trên, nới tầng trên ra không quá mép tầng dưới. Phần nằm
 * dưới tầng 1 thì bỏ qua, vì nhà ngoài phạm vi tầng hầm đứng trên nền đất. */
function limitByStoreys(
  limits: LimitFinder, design: BanThietKe, { axis, v, faces }: BuildingLine, f: BlockFace, fixed: Item[],
) {
  const ground = storeyIndex(design, groundStoreyId(design)!);
  const above = f.to + 1;
  if (above < design.tang.length && above !== ground) {
    const standing = [
      ...design.khoi.filter((k) => storeyIndex(design, k.tu_tang) === above).map((k) => k.hcn),
      ...fixed.filter((x) => x.storey === above).map((x) => x.hcn),
    ];
    const reason = `${lowerCase(design.tang[above].ten)} phía trên sẽ hẫng`;
    for (const h of standing) {
      if (overlapLength(crossRange(h, axis), f.span) < TOLERANCE) continue;
      const [a, b] = axisRange(h, axis);
      if (f.side === "high" && a > v + TOLERANCE) limits.atMost(a, reason);
      if (f.side === "low" && b < v - TOLERANCE) limits.atLeast(b, reason);
    }
  }
  const below = f.from - 1;
  if (below < 0 || f.from <= ground || faces.some((g) => g.from <= below && below <= g.to && g.side === f.side)) return;
  const lower = design.khoi.filter((k) => blockOnStorey(k, below, design)).map((k) => k.hcn);
  for (const span of openSpans(design, axis, v, f, f.from)) {
    const reach = supportReach(lower, axis, v, span, f.side === "high" ? -1 : 1);
    const reason = `${lowerCase(design.tang[below].ten)} phía dưới chỉ tới đó, tường sẽ hẫng`;
    if (Math.abs(reach - v) < TOLERANCE) continue; // đang vươn ra ngoài tầng dưới sẵn rồi
    if (f.side === "high") limits.atLeast(reach, reason);
    else limits.atMost(reach, reason);
  }
}

/** Từ đường v đi ra phía ngoài, các khối tầng dưới còn phủ kín cả đoạn `span` tới toạ độ nào. */
function supportReach(lower: HCN[], axis: Axis, v: number, span: Span, outside: 1 | -1): number {
  const ahead = (x: number, y: number) => (y - x) * outside > TOLERANCE;
  const stops = [...new Set(lower.flatMap((h) => axisRange(h, axis)))].filter((x) => ahead(v, x))
    .sort((x, y) => (x - y) * outside);
  let at = v;
  for (const next of stops) {
    const middle = (at + next) / 2;
    const under = lower.filter((h) => axisRange(h, axis)[0] < middle && middle < axisRange(h, axis)[1]);
    const left = under.reduce<Span[]>((rest, h) => subtract(rest, crossRange(h, axis)), [span]);
    if (left.some(([a, b]) => b - a > TOLERANCE)) break;
    at = next;
  }
  return at;
}
