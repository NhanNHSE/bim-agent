// Thêm một khối nhà áp vào mặt còn trống của khối đang chọn: tìm chỗ trên khu đất, rồi đặt khối, phòng, cửa và mái.
import { columnLines } from "./columnLines";
import { coveredDoors, removeCovered } from "./coveredDoors";
import { freeSpans } from "./doors";
import { fireKeeper, useOf } from "./fireSpacing";
import {
  blockStoreys, crossRange, EPS, isHorizontal, isInside, overlapLength, overlaps, roundMm, sharedSpan, sideLine, SIDES,
  sideStart, sideLength, storeyIndex, subtract, type Axis, type Side, type Span,
} from "./geometry";
import { groundStoreyId } from "./items";
import { storeyText } from "./labels";
import { addWindows, connectRoom, ownStoreys, placeRoom } from "./newRooms";
import { addOp, EditBatch, offer, type ActionResult, type Choice, type Choices } from "./ops";
import { occupied, roofReach, TRIM } from "./site";
import { addRoof } from "./storeys";
import type { BanThietKe, HCN, Khoi, Mai } from "./types";
import { formatNumber } from "../format";

const DEPTHS = [4, 3.5, 3, 2.5, 2]; // m: khối nhô ra khỏi nhà bao nhiêu, thử từ sâu tới nông
const MAX_LENGTH = 8; // m: dài hơn thì kéo tường ngoài ra, máy không đoán
const USUAL_LENGTH = 6;
const MIN_LENGTH = 2.4;
const LOW_PARAPET = 0.3; // m: mái bằng nằm dưới cửa sổ tầng trên của nhà, tường chắn thấp để khỏi che

const SIDE_LABEL: Record<Side, string> = { truoc: "Phía trước", sau: "Phía sau", trai: "Bên trái", phai: "Bên phải" };

/** Mái của khối mới theo kiểu mái đang có; khối thấp hơn nhà thì mái bằng cho khỏi vướng cửa sổ và tường tầng trên. */
function roofStyle(design: BanThietKe, lower: boolean): Partial<Mai> {
  const sample = (design.mai ?? [])[0];
  if (!sample) return { kieu: "bang" };
  if (lower) return { kieu: "bang", doc_deg: undefined, tuong_chan_m: LOW_PARAPET };
  return sample.kieu === "ton" ? { kieu: "ton", doc_deg: sample.doc_deg, vuon_m: 0.3 } : {};
}

const wallSpan = (h: HCN, side: Side): Span => [sideStart(h, side), sideStart(h, side) + sideLength(h, side)];

/** Hình nhô ra khỏi mặt `side` của khối, chiếm đoạn `span` dọc theo mặt đó. */
function rectBeside(host: HCN, side: Side, [a, b]: Span, depth: number): HCN {
  const line = sideLine(host, side);
  const start = roundMm(side === "truoc" || side === "trai" ? line - depth : line);
  return isHorizontal(side)
    ? { x: roundMm(a), y: start, rong: roundMm(b - a), sau: depth }
    : { x: start, y: roundMm(a), rong: depth, sau: roundMm(b - a) };
}

/** Ở mỗi tầng trên, khối mới phải giáp một phòng đủ chỗ trổ cửa sang; tầng 1 thì ra thẳng sân cũng được. */
function reachable(design: BanThietKe, h: HCN, from: number, to: number): boolean {
  const upper = design.tang.slice(from, to + 1).filter((t) => !t.giong_tang && t.id !== groundStoreyId(design));
  const room = (tang: string) => ({ id: "", ten: "", tang, loai: "khac", hcn: h });
  return upper.every((t) => {
    const rooms = design.phong.filter((q) => q.tang === t.id && q.loai !== "thang" && q.loai !== "thang_may");
    return SIDES.some((side) => {
      const free = freeSpans(design, room(t.id), side, "cua_di", false);
      const shared = rooms.map((q) => sharedSpan(h, side, q.hcn)).filter((d): d is Span => d !== null);
      return shared.some((d) => free.some((f) => overlapLength(d, f) >= 1.2 - EPS));
    });
  });
}

/** Các đoạn thử đặt khối mới trong đoạn tường trống: giữa hai hàng cột, hoặc dài bằng cỡ hay dùng từ một mép phòng. */
function spansWithin([a, b]: Span, columns: number[], roomEdges: number[]): Span[] {
  const lines = [a, ...columns.filter((v) => v > a + EPS && v < b - EPS), b];
  const between = lines.flatMap((p) => lines.map((q): Span => [p, q]));
  const length = Math.min(USUAL_LENGTH, b - a);
  const starts = [a, b - length, ...roomEdges.filter((v) => v > a && v + length < b)].map(roundMm);
  return [...between, ...[...new Set(starts)].map((v): Span => [v, roundMm(v + length)])]
    .filter(([p, q]) => q - p >= MIN_LENGTH - EPS && q - p <= MAX_LENGTH + EPS);
}

type Spot = { hcn: HCN; score: number };

/** Chỗ tốt nhất cho khối mới ở mặt `side`, cao từ tầng 1 tới tầng thứ `to`: rộng, ít che cửa sổ, không chắn cửa ra vào,
 * hai đầu trùng hàng cột của nhà (lệch thì máy phải chia lại cột, cột mới dễ trúng cửa và cầu thang đang có). Khối thấp
 * hơn nhà thì tránh áp vào buồng thang: tường trệt ở đó thành tường trong, mỏng hơn tường ngoài của tầng trên. */
function findSpot(design: BanThietKe, host: Khoi, side: Side, to: number): HCN | null {
  const from = storeyIndex(design, groundStoreyId(design)!);
  const facade = [...(design.vach_kinh ?? []), ...(design.lam ?? [])].some((v) =>
    v.khoi === host.id && v.canh === side && storeyIndex(design, v.tu_tang ?? host.tu_tang) <= to);
  if (facade) return null;
  // ban công ngay trên nóc khối mới: mái sẽ đâm vào sàn ban công
  const balconiesAbove = (design.ban_cong ?? []).filter((b) => storeyIndex(design, b.tang) === to + 1);
  const inTheWay = [...occupied(design, from, to), ...balconiesAbove.map((b) => b.hcn)];
  const lower = to < blockStoreys(design, host)[1];
  const style = roofStyle(design, lower);
  const reach = Math.max(TRIM, roofReach({ ...(design.mai ?? [])[0], ...style }));
  const along: Axis = isHorizontal(side) ? "y" : "x"; // trục vuông góc với mặt nhà; crossRange là dọc theo mặt nhà
  const { rong_m, dai_m } = design.khu_dat;
  const lotAlong: Span = along === "y" ? [reach, rong_m - reach] : [reach, dai_m - reach];
  const columns = columnLines(design, host, along === "y" ? "x" : "y");
  const roomEdges = design.phong.flatMap((p) => crossRange(p.hcn, along));
  const stairwells = design.phong.filter((p) => lower && p.loai === "thang" && storeyIndex(design, p.tang) <= to);
  const besideStairs = (h: HCN) => stairwells.some((p) => SIDES.some((s) => sharedSpan(h, s, p.hcn)));
  // khối mới thành một phần của nhà này, nên vẫn phải đủ xa nhà xe, nhà bảo vệ đứng rời
  const farEnough = fireKeeper(design, host);
  const use = useOf(design, design.phong.filter((p) => isInside(p.hcn, host.hcn)));
  const offGrid = (v: number) => !columns.some((c) => Math.abs(c - v) < EPS);
  const spots: Spot[] = [];
  for (const depth of DEPTHS) {
    const whole = rectBeside(host.hcn, side, wallSpan(host.hcn, side), depth);
    const outer = sideLine(whole, side);
    if (outer < reach - EPS || outer > (along === "y" ? dai_m : rong_m) - reach + EPS) continue;
    const free = inTheWay
      .filter((h) => overlaps(h, whole))
      .reduce<Span[]>((spans, h) => subtract(spans, crossRange(h, along)), [wallSpan(host.hcn, side)])
      .map(([a, b]): Span => [Math.max(a, lotAlong[0]), Math.min(b, lotAlong[1])]);
    for (const [a, b] of free.filter((d) => d[1] - d[0] >= MIN_LENGTH - EPS)) {
      for (const span of spansWithin([a, b], columns, roomEdges)) {
        const hcn = rectBeside(host.hcn, side, span, depth);
        const covered = coveredDoors(design, hcn, from, to);
        const exits = covered.filter((c) => c.door.loai === "cua_di");
        if (exits.some((c) => !c.usable) || !reachable(design, hcn, from, to)) continue;
        if (!farEnough({ blocks: [hcn], use, storeys: to - from + 1 })) continue;
        const area = Math.min(span[1] - span[0], USUAL_LENGTH) * depth;
        const windows = covered.length - exits.length;
        const score = area - 3 * windows - 40 * exits.length - 15 * span.filter(offGrid).length;
        spots.push({ hcn, score: besideStairs(hcn) ? score - 20 : score });
      }
    }
  }
  return spots.sort((p, q) => q.score - p.score)[0]?.hcn ?? null;
}

function build(design: BanThietKe, host: Khoi, h: HCN, to: number): ActionResult {
  const from = storeyIndex(design, groundStoreyId(design)!);
  const batch = new EditBatch(design);
  const covered = coveredDoors(design, h, from, to).filter((c) => !c.usable).map((c) => c.door.id);
  const block: Khoi = {
    id: batch.newId("K0"), hcn: h, tu_tang: design.tang[from].id, den_tang: design.tang[to].id,
  };
  batch.add("khoi", block);
  const rooms = ownStoreys(batch.design, block.id).map((tang) => placeRoom(batch, tang, h, "Phòng mới", "khac"));
  const note = removeCovered(batch, covered) || undefined;
  for (const id of rooms) {
    connectRoom(batch, id);
    addWindows(batch, id, 2);
  }
  const roof = addRoof(batch.design, block);
  if ("ops" in roof) {
    const style = roofStyle(design, to < blockStoreys(design, host)[1]);
    for (const o of roof.ops)
      if (o.lam === "them") {
        const item = Object.fromEntries(Object.entries({ ...o.gia_tri, ...style }).filter(([, v]) => v !== undefined));
        batch.push(addOp("mai", item));
      }
  }
  return { ops: batch.ops, select: rooms[0], note, movable: (batch.design.cua ?? []).map((c) => c.id) };
}

/** Thêm khối nhà cạnh khối `host`: người dùng chọn phía và cao mấy tầng trong những chỗ còn đặt được. */
export function addBlock(design: BanThietKe, host: Khoi): ActionResult | Choices {
  const ground = storeyIndex(design, groundStoreyId(design)!);
  const [low, high] = blockStoreys(design, host);
  if (low > ground) return { error: `Khối này đứng trên ${storeyText(design, design.tang[low - 1].id)}, không đứng trên đất. Chọn khối bên dưới.` };
  if (high < ground) return { error: "Khối này nằm dưới đất. Chọn một khối trên mặt đất." };
  // cao một tầng thì các tầng điển hình không được lặp theo tầng 1
  const oneStorey = !design.tang.some((t) => t.giong_tang === design.tang[ground].id);
  const heights = [...new Set([...(oneStorey ? [ground] : []), high])];
  const choices: Choice[] = SIDES.flatMap((side) =>
    heights.flatMap((to) => {
      const h = findSpot(design, host, side, to);
      if (!h) return [];
      const size = `${formatNumber(h.rong, 1)} × ${formatNumber(h.sau, 1)} m`;
      const label = `${SIDE_LABEL[side]}, ${to - ground + 1} tầng (${size})`;
      return [{ label, run: () => build(design, host, h, to) }];
    }),
  );
  return offer("Đặt khối mới ở đâu?", choices, {
    error: `Quanh khối này không còn chỗ cho một khối nữa: cần khoảng đất trống sâu ít nhất ${formatNumber(DEPTHS.at(-1)!, 1)} m tính cả mái vươn.`,
  });
}
