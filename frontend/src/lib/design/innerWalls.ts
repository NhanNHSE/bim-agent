// Kéo tường ngăn trên mặt bằng tầng. Hàm thuần: đọc bản thiết kế, trả lô thao tác đúng dạng máy chủ nhận.
//
// Phòng của một tầng lát kín mặt bằng, nên "kéo tường" là dời ranh giới chung: các phòng một bên nở ra đúng bằng phần
// các phòng bên kia co lại. Tường ngoài thuộc khối nhà, kéo ở outerWalls.ts.
import {
  axisRange, blockOnStorey, crossRange, overlapLength, storeyIndex, subtract, TOLERANCE, type Axis, type Span,
} from "./geometry";
import type { BanThietKe, EditOp, Khoi, Phong } from "./types";
import { limitByRooms, LimitFinder, resizeRooms, type Wall } from "./walls";

const roomNames = (ds: Phong[]) => ds.map((p) => p.ten).join(", ");

function covers(ds: Phong[], axis: Axis, span: Span): boolean {
  return ds
    .reduce<Span[]>((rest, p) => subtract(rest, crossRange(p.hcn, axis)), [span])
    .every(([a, b]) => b - a < TOLERANCE);
}

/** Các phòng hai bên một đường thẳng, lan từ đoạn `start` sang mọi phòng cùng chạm đường đó tới khi hai bên dài bằng
 * nhau: đó là phần ngắn nhất dời được mà tầng vẫn kín. */
export function roomsAlong(rooms: Phong[], axis: Axis, v: number, start: Span) {
  const lowSide = rooms.filter((x) => Math.abs(axisRange(x.hcn, axis)[1] - v) < TOLERANCE);
  const highSide = rooms.filter((x) => Math.abs(axisRange(x.hcn, axis)[0] - v) < TOLERANCE);
  let span = start;
  let low: Phong[] = [];
  let high: Phong[] = [];
  for (let n = -1; n !== low.length + high.length; ) {
    n = low.length + high.length;
    low = lowSide.filter((x) => overlapLength(crossRange(x.hcn, axis), span) > TOLERANCE);
    high = highSide.filter((x) => overlapLength(crossRange(x.hcn, axis), span) > TOLERANCE);
    if (!low.length && !high.length) break;
    const m = [...low, ...high].map((x) => crossRange(x.hcn, axis));
    span = [Math.min(...m.map((d) => d[0])), Math.max(...m.map((d) => d[1]))];
  }
  return { low, high, span };
}

/** Mọi tường ngăn của một tầng. */
export function innerWalls(design: BanThietKe, tang: string): Wall[] {
  const phong = design.phong.filter((p) => p.tang === tang);
  const out = new Map<string, Wall>();
  for (const axis of ["x", "y"] as const)
    for (const p of phong)
      for (const q of phong) {
        const v = axisRange(p.hcn, axis)[1];
        if (Math.abs(axisRange(q.hcn, axis)[0] - v) > TOLERANCE) continue;
        if (overlapLength(crossRange(p.hcn, axis), crossRange(q.hcn, axis)) < TOLERANCE) continue;
        const { low, high, span } = roomsAlong(phong, axis, v, crossRange(p.hcn, axis));
        const id = `${axis}|${low.map((x) => x.id).join("+")}|${high.map((x) => x.id).join("+")}`;
        if (out.has(id)) continue;
        const name = `Tường giữa ${roomNames(low)} và ${roomNames(high)}`;
        out.set(id, withLimits(design, { id, name, tang, axis, v, low, high }, span));
      }
  return [...out.values()];
}

function withLimits(
  design: BanThietKe,
  t: Pick<Wall, "id" | "name" | "tang" | "axis" | "v" | "low" | "high">,
  span: Span,
): Wall {
  const { axis, v, low, high } = t;
  const limits = new LimitFinder(v);
  limitByRooms(limits, design, t);
  const found = limits.result();

  const i = storeyIndex(design, t.tang);
  const shaft = [...low, ...high].find((p) => p.loai === "thang" || p.loai === "thang_may");
  const blocks = design.khoi.filter((k) => blockOnStorey(k, i, design));
  const onEdge = (k: Khoi) =>
    axisRange(k.hcn, axis).some((x) => Math.abs(x - v) < TOLERANCE) &&
    overlapLength(crossRange(k.hcn, axis), span) > TOLERANCE;
  const atBlockEdge = blocks.some((k) => k.thong_tang) && blocks.some(onEdge);
  let lockedReason = found.lockedReason;
  if (!covers(low, axis, span) || !covers(high, axis, span))
    lockedReason =
      "Tường này nối liền một đoạn tường ngoài nên không kéo riêng được. Muốn đổi thì sửa kích thước khối nhà.";
  else if (shaft)
    lockedReason =
      `${shaft.ten} phải thẳng hàng giữa các tầng nên không kéo được. Cần đổi thì sửa bằng số ở từng tầng.`;
  else if (atBlockEdge)
    lockedReason = "Tường này nằm đúng mép khối nhà nên không kéo được. Muốn đổi thì sửa kích thước khối nhà.";
  return { ...t, spans: [span], ...found, lockedReason };
}

/** Dời tường ngăn tới toạ độ v. */
export function moveInnerWall(design: BanThietKe, t: Wall, v: number): EditOp[] {
  return t.lockedReason || Math.abs(v - t.v) < TOLERANCE ? [] : resizeRooms(design, t, v);
}
