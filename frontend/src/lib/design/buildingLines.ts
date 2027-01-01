// Đường tường ngoài của cả nhà: các mặt khối nhà cùng nằm trên một đường thẳng và nối liền nhau, suốt các tầng. Kéo tường
// ngoài là dời cả đường này, nên biệt thự ba khối xây phẳng mặt sau thì mặt sau dời cùng lúc, không bị răng cưa.
import {
  axisRange, blockOnStorey, crossRange, overlapLength, roundMm, storeyIndex, subtract, TOLERANCE, type Axis, type LineSide,
  type Span,
} from "./geometry";
import type { BanThietKe, Khoi } from "./types";

/** Một mặt của khối nhà. `side`: khối nằm phía nào của mặt đó, tức ngoài trời ở phía ngược lại. */
export type BlockFace = { block: Khoi; side: LineSide; span: Span; from: number; to: number };
export type BuildingLine = { axis: Axis; v: number; faces: BlockFace[] };

export const onStorey = (f: BlockFace, i: number) => f.from <= i && i <= f.to;

/** Các đoạn của mặt khối nhìn ra ngoài trời ở tầng thứ i (bỏ chỗ khối khác áp vào). */
export function openSpans(design: BanThietKe, axis: Axis, v: number, f: BlockFace, i: number): Span[] {
  if (!onStorey(f, i)) return [];
  let spans: Span[] = [f.span];
  for (const k of design.khoi) {
    if (!blockOnStorey(k, i, design)) continue;
    const [a, b] = axisRange(k.hcn, axis);
    const coversOutside = f.side === "high" ? a < v - TOLERANCE && b > v - TOLERANCE : b > v + TOLERANCE && a < v + TOLERANCE;
    if (coversOutside) spans = subtract(spans, crossRange(k.hcn, axis));
  }
  return spans.filter(([a, b]) => b - a > TOLERANCE);
}

/** Mọi đường tường ngoài của nhà. */
export function buildingLines(design: BanThietKe): BuildingLine[] {
  const out: BuildingLine[] = [];
  for (const axis of ["x", "y"] as const) {
    const faces: (BlockFace & { v: number })[] = design.khoi.flatMap((block) => {
      const [low, high] = axisRange(block.hcn, axis);
      const common = {
        block,
        span: crossRange(block.hcn, axis),
        from: storeyIndex(design, block.tu_tang),
        to: storeyIndex(design, block.den_tang),
      };
      return [{ ...common, side: "high" as const, v: low }, { ...common, side: "low" as const, v: high }];
    });
    const rest = new Set(faces);
    for (const first of faces) {
      if (!rest.delete(first)) continue;
      const line: BuildingLine = { axis, v: first.v, faces: [first] };
      for (const f of line.faces) // danh sách dài thêm trong lúc duyệt: lan tới khi không còn mặt nào nối tiếp
        for (const g of [...rest])
          if (Math.abs(g.v - first.v) < TOLERANCE && connected(design, axis, first.v, f, g)) {
            rest.delete(g);
            line.faces.push(g);
          }
      out.push(line);
    }
  }
  return out;
}

/** Hai mặt cùng đường thẳng phải dời cùng nhau: xây liền trên một tầng, hoặc tường tầng trên đứng trên tường tầng dưới. */
function connected(design: BanThietKe, axis: Axis, v: number, f: BlockFace, g: BlockFace): boolean {
  if (f.from <= g.to && g.from <= f.to) {
    const shared = overlapLength(f.span, g.span);
    return f.side === g.side ? shared > -TOLERANCE : shared > TOLERANCE;
  }
  if (f.side !== g.side) return false;
  const [below, above] = f.to < g.from ? [f, g] : [g, f];
  if (above.from !== below.to + 1) return false;
  const lower = openSpans(design, axis, v, below, below.to);
  return openSpans(design, axis, v, above, above.from).some((a) => lower.some((b) => overlapLength(a, b) > TOLERANCE));
}

export const MIN_BAY = 1; // m: khuôn mẫu không nhận nhịp hẹp hơn
export const MAX_BAY = 36; // m: cũng là giới hạn của khuôn mẫu, chỉ khung thép vượt được
const MAX_CONCRETE_BAY = 12; // m: rộng hơn phải là khung thép

/** Khối có cầu trục đếm nhịp theo cạnh ngắn: theo trục đó số gian phải giữ nguyên. */
export function craneCountsBays(design: BanThietKe, block: Khoi, axis: Axis): boolean {
  const { rong, sau } = block.hcn;
  return (design.cau_truc ?? []).some((c) => c.khoi === block.id) && (axis === "x" ? rong <= sau : sau < rong);
}

/** Các nhịp cột sau khi khối dài thêm d mét ở một đầu. Chỉ gian ngoài cùng đổi, cột bên trong đứng yên; gian đó rộng quá
 * thì chia đôi, hẹp quá thì nhập vào gian bên cạnh. `keepCount`: không đổi số gian (xem craneCountsBays). */
export function resizeBays(bays: number[], atStart: boolean, d: number, keepCount: boolean): number[] {
  const inner = atStart ? [...bays].reverse() : [...bays];
  const widest = Math.max(...bays);
  let last = inner.pop()! + d;
  if (!keepCount) while (last < MIN_BAY - 1e-9 && inner.length) last += inner.pop()!;
  const limit = Math.min(1.5 * widest, Math.max(widest, MAX_CONCRETE_BAY), MAX_BAY);
  const parts = keepCount || last <= limit + 1e-9 ? 1 : Math.ceil(last / widest - 1e-9);
  const even = roundMm(last / parts);
  const out = [...inner, ...Array<number>(parts - 1).fill(even), roundMm(last - even * (parts - 1))];
  return atStart ? out.reverse() : out;
}
