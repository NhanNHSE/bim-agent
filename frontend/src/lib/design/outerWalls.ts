// Kéo tường ngoài trên mặt bằng tầng: dời một đường tường ngoài của cả nhà (buildingLines.ts) cùng khối nhà, phòng ở mọi
// tầng chạm đường đó, và những thứ gắn vào nó (followers.ts). Hàm thuần, trả lô thao tác đúng dạng máy chủ nhận.
import { formatNumber, lowerCase } from "../format";
import { buildingLines, craneCountsBays, openSpans, resizeBays, type BuildingLine } from "./buildingLines";
import { findFollowers, moveFollower, type Follower } from "./followers";
import {
  axisRange, crossRange, mergeSpans, moveEdge, overlapLength, overlaps, storeyIndex, TOLERANCE, type Axis, type Span,
} from "./geometry";
import { roomsAlong } from "./innerWalls";
import { editOp, previewDesign } from "./ops";
import { limitOutside } from "./outerWallLimits";
import type { BanThietKe, EditOp, Phong } from "./types";
import { limitByRooms, LimitFinder, resizeRooms, type Wall } from "./walls";

export type OuterWall = Wall & {
  line: BuildingLine;
  followers: Follower[];
  outward: 1 | -1; // ngoài trời ở phía toạ độ lớn (1) hay nhỏ (-1) của đoạn tường ở tầng đang xem
};
export const isOuterWall = (w: Wall): w is OuterWall => "line" in w;

const OUTER_GAP = 0.27; // m: góc nhà cách mép cửa: bề dày tường ngoài 0,22 và 5 cm, như lúc máy chủ dựng tường
const SIDE_NAMES = { x: ["bên trái", "bên phải"], y: ["phía trước", "phía sau"] };
const isShaft = (p: Phong) => p.loai === "thang" || p.loai === "thang_may";

/** Các tường ngoài nhìn thấy ở một tầng. */
export function outerWalls(design: BanThietKe, tang: string): OuterWall[] {
  return buildingLines(design).flatMap((line) => outerWall(design, tang, line) ?? []);
}

function outerWall(design: BanThietKe, tang: string, line: BuildingLine): OuterWall | null {
  const { axis, v, faces } = line;
  const i = storeyIndex(design, tang);
  const low: Phong[] = [];
  const high: Phong[] = [];
  design.tang.forEach((t, j) => {
    const rooms = design.phong.filter((p) => p.tang === t.id);
    for (const span of mergeSpans(faces.filter((f) => f.from <= j && j <= f.to).map((f) => f.span))) {
      const found = roomsAlong(rooms, axis, v, span);
      low.push(...found.low.filter((p) => !low.includes(p)));
      high.push(...found.high.filter((p) => !high.includes(p)));
    }
  });
  // đoạn ngoài trời ở tầng đang xem, chỉ chỗ có phòng (tầng trên của lòng xưởng không có phòng)
  const open = faces.flatMap((f) => openSpans(design, axis, v, f, i).map((span) => ({ span, side: f.side })));
  const roomsBehind = { low, high };
  const seen = open.flatMap(({ span, side }) =>
    roomsBehind[side].filter((p) => p.tang === tang && overlapLength(crossRange(p.hcn, axis), span) > TOLERANCE)
      .map((room) => ({ room, side })));
  if (!seen.length) return null;

  const outward = seen[0].side === "low" ? 1 : -1;
  const names = [...new Set(seen.map(({ room }) => room.ten))].join(", ");
  const limits = new LimitFinder(v);
  for (const t of design.tang) {
    const here = { tang: t.id, axis, low: low.filter((p) => p.tang === t.id), high: high.filter((p) => p.tang === t.id) };
    limitByRooms(limits, design, here, t.id === tang ? "" : ` (${lowerCase(t.ten)})`, OUTER_GAP);
  }
  const followers = findFollowers(design, line);
  limitOutside(limits, design, line, followers);
  const found = limits.result();
  const here = design.phong.filter((p) => p.tang === tang);
  return {
    id: `ngoai-${axis}|${faces.map((f) => `${f.block.id}.${f.side}`).join("+")}`,
    name: `Tường ngoài ${SIDE_NAMES[axis][outward === 1 ? 1 : 0]}: ${names}`,
    tang, axis, v, low, high, line, followers, outward,
    // cả đoạn tường ngăn nối liền với phần ngoài trời; tường ngăn đứng rời trên cùng đường thẳng vẫn kéo riêng được
    spans: mergeSpans(open.map(({ span }) => roomsAlong(here, axis, v, span).span)),
    ...found,
    lockedReason: misalignedShaft(design, low, high) ?? found.lockedReason,
  };
}

/** Buồng thang, thang máy phải thẳng hàng giữa các tầng: dời ở tầng này mà tầng kia không dời theo thì khoá. */
function misalignedShaft(design: BanThietKe, low: Phong[], high: Phong[]): string | null {
  const moved = [...low, ...high].filter(isShaft);
  const shaft = moved.find((p) =>
    design.phong.some((q) => isShaft(q) && q.tang !== p.tang && !moved.includes(q) && overlaps(p.hcn, q.hcn)));
  return shaft
    ? `${shaft.ten} phải thẳng hàng giữa các tầng nên không kéo tường này được. Cần đổi thì sửa bằng số ở từng tầng.`
    : null;
}

/** Dời tường ngoài tới toạ độ v, cùng mọi thứ đi theo. */
export function moveOuterWall(design: BanThietKe, w: OuterWall, v: number): EditOp[] {
  if (w.lockedReason || Math.abs(v - w.v) < TOLERANCE) return [];
  const { axis } = w;
  const bayField = axis === "x" ? "nhip_x_m" : "nhip_y_m";
  const blocks = w.line.faces.map(({ block, side }) => {
    const changes: Record<string, unknown> = { hcn: moveEdge(block.hcn, axis, side, v) };
    const bays = block[bayField];
    const longer = side === "low" ? v - w.v : w.v - v;
    if (bays?.length)
      changes[bayField] = resizeBays(bays, side === "high", longer, craneCountsBays(design, block, axis));
    return editOp("khoi", block.id, changes);
  });
  return [...blocks, ...resizeRooms(design, w, v), ...w.followers.map((f) => moveFollower(design, f, axis, w.v, v))];
}

/** Bề nhà theo trục, từ mép này tới mép kia của mọi khối. */
function houseSize(design: BanThietKe, axis: Axis): number {
  const ranges: Span[] = design.khoi.map((k) => axisRange(k.hcn, axis));
  return Math.max(...ranges.map((r) => r[1])) - Math.min(...ranges.map((r) => r[0]));
}
/** Tổng diện tích phòng của mọi tầng, tầng điển hình tính đủ số tầng giống nhau. */
function floorArea(design: BanThietKe): number {
  return design.phong.reduce((sum, p) => {
    const storeys = 1 + design.tang.filter((t) => t.giong_tang === p.tang).length;
    return sum + p.hcn.rong * p.hcn.sau * storeys;
  }, 0);
}

/** Lời tả lúc kéo: nới ra hay thu vào bao xa, bề nhà và diện tích sàn đổi ra sao, cái gì đi theo. */
export function describeOuterMove(design: BanThietKe, w: OuterWall, v: number): string {
  const delta = (v - w.v) * w.outward;
  if (Math.abs(delta) < TOLERANCE) return "";
  const after = previewDesign(design, moveOuterWall(design, w, v));
  const parts = [`${delta > 0 ? "Nới ra" : "Thu vào"} ${formatNumber(Math.abs(delta), 2)} m`];
  const size = houseSize(after, w.axis);
  if (Math.abs(size - houseSize(design, w.axis)) > TOLERANCE)
    parts.push(`nhà ${w.axis === "x" ? "rộng" : "sâu"} ${formatNumber(size, 2)} m`);
  const area = floorArea(after) - floorArea(design);
  if (Math.abs(area) > 0.05) parts.push(`sàn ${area > 0 ? "thêm" : "bớt"} ${formatNumber(Math.abs(area), 1)} m²`);
  const along = followersText(design, w);
  return `${parts.join(", ")}.${along ? ` Đi theo: ${along}.` : ""}`;
}

function followersText(design: BanThietKe, w: OuterWall): string {
  const storeys = design.tang.filter((t) => [...w.low, ...w.high].some((p) => p.tang === (t.giong_tang ?? t.id))).length;
  const count = new Map<string, number>();
  for (const f of w.followers) count.set(f.name, (count.get(f.name) ?? 0) + 1);
  const items = [...count].map(([name, n]) => (n > 1 ? `${n} ${name}` : name));
  return [...(storeys > 1 ? [`${storeys} tầng`] : []), ...items].join(", ");
}
