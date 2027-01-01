// Các lớp vẽ của mặt bằng kéo thả: nét tường, tên phòng, tay kéo tường, cửa và cột kéo được.
import type { SVGProps } from "react";
import { doorCenter, doorSegment, isHorizontal, pointOnSide, type Span } from "../../lib/design/geometry";
import type { Cot, Cua, HCN, Phong } from "../../lib/design/types";
import type { Wall, WallLine } from "../../lib/design/walls";
import { formatNumber } from "../../lib/format";
import { ACCENT, FAINT_LINE, FAINT_TEXT, LINE, type PlanAxes } from "./planDrawing";

const LINE_HEIGHT = 1.25; // khoảng cách dòng của tên phòng, theo cỡ chữ
const DOOR_COLORS = { cua_so: "#4F87A8", cua_di: "#8A5A3B" };
/** Bề dày nét tường: ít nhất bằng bề dày thật (m), nhà lớn thì dày theo cỡ chữ để còn thấy. */
const WALL_STROKES = { outer: { min: 0.22, scale: 0.3 }, inner: { min: 0.11, scale: 0.15 } };

type LayerProps = { axes: PlanAxes; textSize: number };

/** Tường là nét liền dày; ranh giới mở thông và cạnh hở ra ngoài trời là nét đứt mảnh. */
export function WallLines({ lines, axes: { flipY }, textSize }: LayerProps & { lines: WallLine[] }) {
  return lines.map(({ kind, a, b }, i) => {
    const ends = { x1: a[0], y1: flipY(a[1]), x2: b[0], y2: flipY(b[1]), pointerEvents: "none" as const };
    if (kind === "open" || kind === "exposed")
      return (
        <line key={i} {...ends} stroke={FAINT_LINE} strokeWidth={1} strokeLinecap="butt" strokeDasharray="5 4"
          vectorEffect="non-scaling-stroke" />
      );
    const { min, scale } = WALL_STROKES[kind];
    const width = Math.max(min, textSize * scale);
    return <line key={i} {...ends} stroke={LINE} strokeWidth={width} strokeLinecap="square" />;
  });
}

/** Tên phòng thành tối đa `limit` dòng, mỗi dòng không quá `maxChars` chữ; dài hơn thì cắt bằng dấu ba chấm. */
function wrapName(name: string, maxChars: number, limit: number): string[] {
  const clip = (x: string) => (x.length > maxChars ? `${x.slice(0, maxChars - 1)}…` : x);
  if (name.length <= maxChars || limit < 2) return [clip(name)];
  const words = name.split(" ");
  let first = words[0];
  let i = 1;
  while (i < words.length && `${first} ${words[i]}`.length <= maxChars) first += ` ${words[i++]}`;
  return i < words.length ? [clip(first), clip(words.slice(i).join(" "))] : [clip(first)];
}

/** Tên và kích thước giữa phòng; phòng nhỏ quá thì bớt kích thước, rồi bớt cả tên. */
export function RoomLabels({ rooms, axes: { flipY }, textSize }: LayerProps & { rooms: Phong[] }) {
  return (
    <g pointerEvents="none" fill="#3A404B" textAnchor="middle">
      {rooms.map(({ id, ten, hcn: { x, y, rong, sau } }) => {
        const maxChars = Math.floor((rong - textSize * 0.8) / (textSize * 0.6));
        if (maxChars < 4 || sau < textSize * 1.5) return null;
        const names = wrapName(ten, maxChars, sau > textSize * 2.8 ? 2 : 1);
        const size = `${formatNumber(rong, 2)} × ${formatNumber(sau, 2)}`;
        const showSize = size.length <= maxChars + 1 && sau > textSize * (LINE_HEIGHT * names.length + 1.75);
        const lines = showSize ? [...names, size] : names;
        const top = flipY(y + sau / 2) - ((lines.length - 1) * textSize * LINE_HEIGHT) / 2 + textSize * 0.35;
        return (
          <g key={id}>
            {lines.map((text, i) => {
              const isName = i < names.length;
              return (
                <text
                  key={i}
                  x={x + rong / 2}
                  y={top + i * textSize * LINE_HEIGHT}
                  fontSize={isName ? textSize : textSize * 0.88}
                  fontWeight={isName ? 600 : 400}
                  fill={isName ? undefined : FAINT_TEXT}
                >
                  {text}
                </text>
              );
            })}
          </g>
        );
      })}
    </g>
  );
}

type HandleProps = LayerProps & { locked: boolean; events: SVGProps<SVGGElement> };

/** Vùng bắt tay kéo trên một tường; `v` là toạ độ đang hiện (đổi trong lúc kéo). */
export function WallHandle({ wall, v, active, locked, events, axes: { flipY, rect }, textSize }: HandleProps & {
  wall: Wall;
  v: number;
  active: boolean;
}) {
  const reach = textSize * 0.7; // nửa bề rộng vùng bắt
  const vertical = wall.axis === "x";
  const hitArea = ([a, b]: Span): HCN =>
    vertical ? { x: v - reach, y: a, rong: 2 * reach, sau: b - a } : { x: a, y: v - reach, rong: b - a, sau: 2 * reach };
  const ends = ([a, b]: Span) =>
    vertical ? { x1: v, y1: flipY(a), x2: v, y2: flipY(b) } : { x1: a, y1: flipY(v), x2: b, y2: flipY(v) };
  const cannotMove = !!wall.lockedReason || locked;
  const direction = cannotMove ? "bi-khoa" : vertical ? "keo-ngang" : "keo-doc";
  return (
    <g
      role="slider"
      tabIndex={locked ? -1 : 0}
      aria-label={wall.name}
      aria-disabled={cannotMove}
      aria-orientation={vertical ? "horizontal" : "vertical"}
      aria-valuemin={wall.min}
      aria-valuemax={wall.max}
      aria-valuenow={v}
      aria-valuetext={`${formatNumber(v, 2)} m`}
      className={`tay-keo ${direction}${active ? " dang" : ""}`}
      {...events}
    >
      <title>{wall.lockedReason ?? `${wall.name}: kéo để dời`}</title>
      {wall.spans.map((span) => (
        <g key={span[0]}>
          <rect {...rect(hitArea(span))} fill="transparent" />
          <line {...ends(span)} strokeWidth={textSize * 0.35} strokeLinecap="round" />
        </g>
      ))}
    </g>
  );
}

/** Cột khai riêng (cột hiên, cột sảnh), kéo được cả hai chiều. */
export function ColumnHandle({ column, selected, locked, events, axes: { flipY }, textSize }: HandleProps & {
  column: Cot;
  selected: boolean;
}) {
  const size = Math.max(column.duong_kinh_m ?? 0.32, textSize * 0.35);
  const at = { cx: column.x, cy: flipY(column.y) };
  const color = selected ? ACCENT : LINE;
  return (
    <g
      data-cot={column.id}
      role="button"
      tabIndex={0}
      aria-label={`Cột ${column.id}`}
      className={`tay-cua tay-cot${locked ? " bi-khoa" : ""}`}
      {...events}
    >
      <title>{`Cột ${column.id}: kéo để dời`}</title>
      <circle {...at} r={size / 2 + textSize * 0.35} fill="transparent" />
      {column.mau === "vuong" ? (
        <rect x={at.cx - size / 2} y={at.cy - size / 2} width={size} height={size} fill={color} />
      ) : (
        <circle {...at} r={size / 2} fill={color} />
      )}
    </g>
  );
}

/** Một cửa trên mặt bằng, kéo được: cửa sổ có nét kính ở giữa, cửa đi có chấm tay nắm. */
export function DoorHandle({ door, room, selected, locked, events, axes: { flipY, rect }, textSize }: HandleProps & {
  door: Cua;
  room: Phong;
  selected: boolean;
}) {
  const [ax, ay, bx, by] = doorSegment(room.hcn, door);
  const [cx, cy] = pointOnSide(room.hcn, door.canh, doorCenter(door, room.hcn));
  const along = isHorizontal(door.canh);
  /** Hình chữ nhật ôm đoạn cửa, rộng ra mỗi bên `half`. */
  const around = (half: number): HCN =>
    along
      ? { x: ax, y: ay - half, rong: bx - ax, sau: 2 * half }
      : { x: ax - half, y: ay, rong: 2 * half, sau: by - ay };
  const thickness = textSize * 0.34;
  const color = selected ? ACCENT : DOOR_COLORS[door.loai];
  const isWindow = door.loai === "cua_so";
  return (
    <g
      data-cua={door.id}
      role="button"
      tabIndex={0}
      aria-label={`${isWindow ? "Cửa sổ" : "Cửa đi"} ${door.id}, ${room.ten}`}
      className={`tay-cua${locked ? " bi-khoa" : ""}`}
      {...events}
    >
      <title>{`${door.id}: kéo để dời`}</title>
      <rect {...rect(around(textSize * 0.7))} fill="transparent" />
      <rect {...rect(around(thickness / 2))} fill="#FFFFFF" stroke={color} strokeWidth={selected ? 2.5 : 1.5}
        vectorEffect="non-scaling-stroke" />
      {isWindow ? (
        <line
          x1={ax}
          y1={flipY(ay)}
          x2={bx}
          y2={flipY(by)}
          stroke={color}
          strokeWidth={1.5}
          vectorEffect="non-scaling-stroke"
        />
      ) : (
        <circle cx={cx} cy={flipY(cy)} r={thickness * 0.28} fill={color} />
      )}
    </g>
  );
}
