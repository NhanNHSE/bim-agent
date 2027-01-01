// Những thứ kéo được trên mặt bằng (tường, cửa, cột; khối nhà ở blockTarget.ts) dưới cùng một dạng: đang ở đâu, kéo tới đâu, lưu những thao tác nào.
// Mỗi đích kéo là giá trị bất biến: dragTo, nudge trả đích mới. Phần tính toán ở lib/design.
import { describeColumn, movableColumn, moveColumn, snapColumn, type ColumnPlace } from "../../lib/design/columns";
import { doorSlots, moveDoor, nearestPlace, type DoorPlace, type DoorSlot } from "../../lib/design/doorDrag";
import { doorCenter, isHorizontal, roundMm, type Side } from "../../lib/design/geometry";
import { moveInnerWall } from "../../lib/design/innerWalls";
import { describeOuterMove, isOuterWall, moveOuterWall } from "../../lib/design/outerWalls";
import type { BanThietKe, Cot, Cua, EditOp } from "../../lib/design/types";
import { snapWall, type Wall } from "../../lib/design/walls";
import { formatNumber } from "../../lib/format";

export const KEY_STEP = 0.05; // m: mỗi lần bấm phím mũi tên

type Point = [number, number];
export type DragTarget = {
  key: string;
  lockedReason: string | null;
  selects: string | null; // mã của mục được chọn khi bấm; tường không phải một mục
  movableDoors: string[]; // các cửa máy chủ được dời để né cột: kéo tường ngoài thì lưới cột cả nhà chia lại
  wall?: { wall: Wall; v: number }; // đang kéo tường: để vẽ tay kéo ở chỗ mới và tô các phòng đổi cỡ
  ops: () => EditOp[];
  problem?: () => string | null; // vì sao thả ở đây thì không lưu được
  note?: () => string; // điều cần báo sau khi lưu
  status: () => string; // dòng chữ dưới hình trong lúc kéo
  dragTo: (at: Point, grabbedAt: Point) => DragTarget;
  nudge: (arrow: Point) => DragTarget | null; // null: phím này không dời được
};

export function wallTarget(design: BanThietKe, wall: Wall, v = wall.v, note = ""): DragTarget {
  const k = wall.axis === "x" ? 0 : 1;
  const moved = () => {
    if (isOuterWall(wall)) return describeOuterMove(design, wall, v);
    const delta = v - wall.v;
    const [backward, forward] = wall.axis === "x" ? ["sang trái", "sang phải"] : ["về phía đường", "ra phía sau"];
    return Math.abs(delta) > 1e-3 ? `Dời ${delta < 0 ? backward : forward} ${formatNumber(Math.abs(delta), 2)} m.` : "";
  };
  return {
    key: wall.id,
    lockedReason: wall.lockedReason,
    selects: null,
    movableDoors: isOuterWall(wall) ? (design.cua ?? []).map((c) => c.id) : [],
    wall: { wall, v },
    ops: () => (isOuterWall(wall) ? moveOuterWall(design, wall, v) : moveInnerWall(design, wall, v)),
    status: () => [moved(), note].filter(Boolean).join(" "),
    dragTo: (at, grabbedAt) => {
      const to = snapWall(design, wall, at[k] - (grabbedAt[k] - wall.v));
      return wallTarget(design, wall, to.v, to.note);
    },
    nudge: (arrow) => {
      if (!arrow[k]) return null;
      const to = Math.min(wall.max, Math.max(wall.min, roundMm(v + arrow[k] * KEY_STEP)));
      const atLimit = to === wall.max || to === wall.min;
      return wallTarget(design, wall, to, atLimit ? snapWall(design, wall, arrow[k] * 1e6).note : "");
    },
  };
}

export function doorTarget(design: BanThietKe, door: Cua, place?: DoorPlace, knownSlots?: DoorSlot[]): DragTarget {
  const roomOf = (id: string) => design.phong.find((p) => p.id === id)!;
  const home = { phong: door.phong, canh: door.canh as Side, offset: doorCenter(door, roomOf(door.phong).hcn) };
  const at = place ?? home;
  let slots = knownSlots; // chỉ tìm chỗ đặt cửa khi bắt đầu kéo
  const allSlots = () => (slots ??= doorSlots(design, door));
  return {
    key: door.id,
    lockedReason: null,
    selects: door.id,
    movableDoors: [door.id],
    ops: () => moveDoor(design, door, at),
    status: () => `${door.id}: ${roomOf(at.phong).ten}, tâm cửa cách đầu tường ${formatNumber(at.offset, 2)} m.`,
    dragTo: ([x, y]) => doorTarget(design, door, nearestPlace(design, door, allSlots(), x, y), allSlots()),
    nudge: (arrow) => {
      const step = isHorizontal(door.canh) ? arrow[0] : arrow[1];
      const offset = roundMm(at.offset + step * KEY_STEP);
      const slack = KEY_STEP + 0.001;
      const allowed = allSlots().some(
        (s) =>
          s.phong === home.phong &&
          s.canh === home.canh &&
          s.max > s.min &&
          s.min - slack < offset &&
          offset < s.max + slack,
      );
      return step && allowed ? doorTarget(design, door, { ...home, offset }, allSlots()) : null;
    },
  };
}

export function columnTarget(design: BanThietKe, column: Cot, place?: ColumnPlace): DragTarget {
  const m = movableColumn(design, column);
  const at = place ?? { x: column.x, y: column.y, note: "" };
  const to = (x: number, y: number) => columnTarget(design, column, snapColumn(design, m, x, y));
  return {
    key: column.id,
    lockedReason: null,
    selects: column.id,
    movableDoors: [],
    ops: () => moveColumn(m, at),
    status: () => describeColumn(design, m, at),
    dragTo: ([x, y], [x0, y0]) => to(column.x + x - x0, column.y + y - y0),
    nudge: ([dx, dy]) => {
      // bàn phím dời đúng từng bước, không bắt dính, để thoát ra được khỏi hàng cột
      const x = roundMm(Math.min(m.max[0], Math.max(m.min[0], at.x + dx * KEY_STEP)));
      const y = roundMm(Math.min(m.max[1], Math.max(m.min[1], at.y + dy * KEY_STEP)));
      return columnTarget(design, column, { x, y, note: "" });
    },
  };
}
