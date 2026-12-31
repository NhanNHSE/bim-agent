// Kéo tường và cửa trên mặt bằng bằng chuột, chạm hay bàn phím. Trong lúc kéo chỉ đổi bản xem trước; thả tay mới lưu vào
// bản nháp. Phần tính toán ở lib/design/drag.ts.
import { useRef, useState, type KeyboardEvent, type PointerEvent, type RefObject } from "react";
import {
  doorSlots, moveDoor, moveWall, nearestPlace, snapWall, type DoorPlace, type DoorSlot, type MovableWall,
} from "../../lib/design/drag";
import { doorCenter, isHorizontal, roundMm, type Side } from "../../lib/design/geometry";
import { previewDesign } from "../../lib/design/ops";
import type { BanThietKe, Cua, EditOp } from "../../lib/design/types";
import { formatNumber } from "../../lib/format";
import type { SaveEdits } from "./save";

export type Drag =
  | { kind: "wall"; wall: MovableWall; v: number; note: string; grabOffset: number }
  | { kind: "door"; door: Cua; slots: DoorSlot[]; place: DoorPlace };

const CLICK_TOLERANCE = 4; // px: nhích ít hơn là bấm chọn, chưa phải kéo
const KEY_STEP = 0.05; // m: mỗi lần bấm phím mũi tên
const ARROWS: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1],
};

const dragOps = (design: BanThietKe, d: Drag): EditOp[] =>
  d.kind === "wall" ? moveWall(design, d.wall, d.v) : moveDoor(design, d.door, d.place);

/** Dòng chữ dưới hình trong lúc kéo: dời bao xa, về phía nào. */
function dragStatus(design: BanThietKe, d: Drag): string {
  if (d.kind === "door") {
    const room = design.phong.find((p) => p.id === d.place.phong)!;
    return `${d.door.id}: ${room.ten}, tâm cửa cách đầu tường ${formatNumber(d.place.offset, 2)} m.`;
  }
  const delta = d.v - d.wall.v;
  const [backward, forward] = d.wall.axis === "x" ? ["sang trái", "sang phải"] : ["về phía đường", "ra phía sau"];
  const moved = `Dời ${delta < 0 ? backward : forward} ${formatNumber(Math.abs(delta), 2)} m.`;
  return [Math.abs(delta) > 1e-3 ? moved : "", d.note].filter(Boolean).join(" ");
}

export function usePlanDrag({ design, svgRef, locked, save, onSelect }: {
  design: BanThietKe;
  svgRef: RefObject<SVGSVGElement | null>;
  locked: boolean;
  save: SaveEdits;
  onSelect: (key: string) => void;
}) {
  const [drag, setDrag] = useState<Drag | null>(null);
  const currentDrag = useRef<Drag | null>(null); // sự kiện tới liền nhau, không đợi được lượt vẽ
  const pressed = useRef<{ x: number; y: number; moved: boolean } | null>(null); // chỗ bấm xuống, khi kéo bằng con trỏ
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<{ isError: boolean; text: string } | null>(null);

  const updateDrag = (d: Drag | null) => {
    currentDrag.current = d;
    setDrag(d);
  };
  const cancel = () => {
    pressed.current = null;
    updateDrag(null);
  };
  const commit = async () => {
    const d = currentDrag.current;
    // chọn cửa khi thả tay, không phải lúc bắt đầu kéo: trên điện thoại chọn mục làm trang cuộn
    if (d?.kind === "door" && pressed.current) onSelect(d.door.id);
    pressed.current = null;
    if (!d) return;
    const ops = dragOps(design, d);
    if (!ops.length) return updateDrag(null);
    setSaving(true);
    const problem = await save(ops, undefined, d.kind === "door" ? [d.door.id] : []);
    setSaving(false);
    updateDrag(null);
    const text = Array.isArray(problem) ? problem.map((x) => x.thong_diep).join("; ") : problem;
    setNotice(text ? { isError: true, text } : null);
  };

  // ── con trỏ ──
  const pointAt = (e: PointerEvent): [number, number] => {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svgRef.current!.getScreenCTM()!.inverse());
    return [p.x, design.khu_dat.dai_m - p.y];
  };
  const press = (e: PointerEvent<SVGElement>) => {
    setNotice(null);
    e.currentTarget.setPointerCapture(e.pointerId);
    pressed.current = { x: e.clientX, y: e.clientY, moved: false };
  };
  const grabWall = (e: PointerEvent<SVGElement>, wall: MovableWall) => {
    if (locked || saving || e.button !== 0) return;
    if (wall.lockedReason) return setNotice({ isError: false, text: wall.lockedReason });
    press(e);
    const [x, y] = pointAt(e);
    updateDrag({ kind: "wall", wall, v: wall.v, note: "", grabOffset: (wall.axis === "x" ? x : y) - wall.v });
  };
  const placeOf = (door: Cua): DoorPlace => {
    const room = design.phong.find((p) => p.id === door.phong)!;
    return { phong: door.phong, canh: door.canh as Side, offset: doorCenter(door, room.hcn) };
  };
  const grabDoor = (e: PointerEvent<SVGElement>, door: Cua) => {
    if (e.button !== 0) return;
    if (locked || saving) return onSelect(door.id);
    press(e);
    updateDrag({ kind: "door", door, slots: doorSlots(design, door), place: placeOf(door) });
  };
  const onPointerMove = (e: PointerEvent<SVGElement>) => {
    const d = currentDrag.current;
    const start = pressed.current;
    if (!d || !start) return;
    if (!start.moved && Math.hypot(e.clientX - start.x, e.clientY - start.y) < CLICK_TOLERANCE) return;
    start.moved = true;
    const [x, y] = pointAt(e);
    if (d.kind === "wall")
      updateDrag({ ...d, ...snapWall(design, d.wall, (d.wall.axis === "x" ? x : y) - d.grabOffset) });
    else updateDrag({ ...d, place: nearestPlace(design, d.door, d.slots, x, y) });
  };

  // ── bàn phím: mũi tên dời 5 cm, Enter hay rời đi thì lưu, Esc thì thôi ──
  const nudgeWall = (wall: MovableWall, [dx, dy]: [number, number]) => {
    if (wall.lockedReason) return setNotice({ isError: false, text: wall.lockedReason });
    const step = wall.axis === "x" ? dx : dy;
    if (!step) return;
    const d = currentDrag.current;
    const from = d?.kind === "wall" && d.wall.id === wall.id ? d.v : wall.v;
    const v = Math.min(wall.max, Math.max(wall.min, roundMm(from + step * KEY_STEP)));
    const atLimit = v === wall.max || v === wall.min;
    updateDrag({ kind: "wall", wall, v, note: atLimit ? snapWall(design, wall, step * 1e6).note : "", grabOffset: 0 });
  };
  const nudgeDoor = (door: Cua, [dx, dy]: [number, number]) => {
    const step = isHorizontal(door.canh) ? dx : dy;
    const d = currentDrag.current;
    const dragging = d?.kind === "door" && d.door.id === door.id ? d : null;
    const slots = dragging?.slots ?? doorSlots(design, door);
    const home = placeOf(door);
    const offset = roundMm((dragging?.place.offset ?? home.offset) + step * KEY_STEP);
    const slack = KEY_STEP + 0.001;
    const allowed = slots.some(
      (s) =>
        s.phong === home.phong &&
        s.canh === home.canh &&
        s.max > s.min &&
        s.min - slack < offset &&
        offset < s.max + slack,
    );
    if (step && allowed) updateDrag({ kind: "door", door, slots, place: { ...home, offset } });
  };
  const onKey = (e: KeyboardEvent, item: MovableWall | Cua) => {
    const isWall = "axis" in item;
    if (e.key === "Escape") return cancel();
    if (e.key === "Enter") {
      if (currentDrag.current) void commit();
      else if (!isWall) onSelect(item.id);
      return;
    }
    const arrow = ARROWS[e.key];
    if (!arrow || locked || saving) return;
    e.preventDefault();
    if (isWall) nudgeWall(item, arrow);
    else nudgeDoor(item, arrow);
  };

  const events = {
    onPointerMove,
    onPointerUp: () => void commit(),
    onPointerCancel: cancel,
    onBlur: () => {
      if (!pressed.current && currentDrag.current && !saving) void commit();
    },
  };
  return {
    drag,
    saving,
    notice,
    clearNotice: () => setNotice(null),
    /** Bản thiết kế để vẽ: đang kéo thì là bản xem trước. */
    shown: drag ? previewDesign(design, dragOps(design, drag)) : design,
    status: drag ? dragStatus(design, drag) : "",
    isMoving: drag !== null && !!pressed.current?.moved,
    wallEvents: (w: MovableWall) => ({
      ...events,
      onPointerDown: (e: PointerEvent<SVGElement>) => grabWall(e, w),
      onKeyDown: (e: KeyboardEvent) => onKey(e, w),
    }),
    doorEvents: (c: Cua) => ({
      ...events,
      onPointerDown: (e: PointerEvent<SVGElement>) => grabDoor(e, c),
      onKeyDown: (e: KeyboardEvent) => onKey(e, c),
    }),
  };
}
