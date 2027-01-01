// Kéo tường, cửa và cột trên mặt bằng bằng chuột, chạm hay bàn phím. Trong lúc kéo chỉ đổi bản xem trước; thả tay mới lưu
// vào bản nháp. Mỗi thứ kéo được có cách tính riêng ở dragTargets.ts; ở đây chỉ lo sự kiện.
import { useRef, useState, type KeyboardEvent, type PointerEvent, type RefObject } from "react";
import { shiftedDoors } from "../../lib/design/doorDrag";
import { previewDesign } from "../../lib/design/ops";
import type { BanThietKe, Cot, Cua } from "../../lib/design/types";
import type { Wall } from "../../lib/design/walls";
import { columnTarget, doorTarget, wallTarget, type DragTarget } from "./dragTargets";
import type { SaveEdits } from "./save";

const CLICK_TOLERANCE = 4; // px: nhích ít hơn là bấm chọn, chưa phải kéo
const ARROWS: Record<string, [number, number]> = {
  ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1],
};

export function usePlanDrag({ design, svgRef, locked, save, onSelect }: {
  design: BanThietKe;
  svgRef: RefObject<SVGSVGElement | null>;
  locked: boolean;
  save: SaveEdits;
  onSelect: (key: string) => void;
}) {
  const [drag, setDrag] = useState<DragTarget | null>(null);
  const currentDrag = useRef<DragTarget | null>(null); // sự kiện tới liền nhau, không đợi được lượt vẽ
  // chỗ bấm xuống, khi kéo bằng con trỏ: trên màn hình và trên mặt bằng
  const pressed = useRef<{ x: number; y: number; at: [number, number]; moved: boolean } | null>(null);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState<{ isError: boolean; text: string } | null>(null);

  const updateDrag = (d: DragTarget | null) => {
    currentDrag.current = d;
    setDrag(d);
  };
  const cancel = () => {
    pressed.current = null;
    updateDrag(null);
  };
  const commit = async () => {
    const d = currentDrag.current;
    // chọn mục khi thả tay, không phải lúc bắt đầu kéo: trên điện thoại chọn mục làm trang cuộn
    if (d?.selects && pressed.current) onSelect(d.selects);
    pressed.current = null;
    if (!d) return;
    const ops = d.ops();
    if (!ops.length) return updateDrag(null);
    setSaving(true);
    let shifted: string[] = [];
    const problem = await save(ops, undefined, d.movableDoors, (saved) => {
      shifted = shiftedDoors(previewDesign(design, ops), saved);
    });
    setSaving(false);
    updateDrag(null);
    const text = Array.isArray(problem) ? problem.map((x) => x.thong_diep).join("; ") : problem;
    if (text) setNotice({ isError: true, text });
    else if (shifted.length) {
      const doors = shifted.length > 4 ? `${shifted.length} cửa` : shifted.join(", ");
      setNotice({ isError: false, text: `Đã dời ${doors} để né cột trong tường.` });
    } else setNotice(null);
  };

  // ── con trỏ ──
  const pointAt = (e: PointerEvent): [number, number] => {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svgRef.current!.getScreenCTM()!.inverse());
    return [p.x, design.khu_dat.dai_m - p.y];
  };
  const grab = (e: PointerEvent<SVGElement>, target: DragTarget) => {
    if (e.button !== 0) return;
    if (locked || saving) return target.selects ? onSelect(target.selects) : undefined;
    if (target.lockedReason) return setNotice({ isError: false, text: target.lockedReason });
    setNotice(null);
    e.currentTarget.setPointerCapture(e.pointerId);
    pressed.current = { x: e.clientX, y: e.clientY, at: pointAt(e), moved: false };
    updateDrag(target);
  };
  const onPointerMove = (e: PointerEvent<SVGElement>) => {
    const d = currentDrag.current;
    const start = pressed.current;
    if (!d || !start) return;
    if (!start.moved && Math.hypot(e.clientX - start.x, e.clientY - start.y) < CLICK_TOLERANCE) return;
    start.moved = true;
    updateDrag(d.dragTo(pointAt(e), start.at));
  };

  // ── bàn phím: mũi tên dời 5 cm, Enter hay rời đi thì lưu, Esc thì thôi ──
  const onKey = (e: KeyboardEvent, target: DragTarget) => {
    if (e.key === "Escape") return cancel();
    if (e.key === "Enter") {
      if (currentDrag.current) void commit();
      else if (target.selects) onSelect(target.selects);
      return;
    }
    const arrow = ARROWS[e.key];
    if (!arrow || locked || saving) return;
    e.preventDefault();
    if (target.lockedReason) return setNotice({ isError: false, text: target.lockedReason });
    const d = currentDrag.current;
    const next = (d?.key === target.key ? d : target).nudge(arrow);
    if (next) updateDrag(next);
  };

  const events = (target: DragTarget) => ({
    onPointerDown: (e: PointerEvent<SVGElement>) => grab(e, target),
    onPointerMove,
    onPointerUp: () => void commit(),
    onPointerCancel: cancel,
    onKeyDown: (e: KeyboardEvent) => onKey(e, target),
    onBlur: () => {
      if (!pressed.current && currentDrag.current && !saving) void commit();
    },
  });
  return {
    drag,
    saving,
    notice,
    clearNotice: () => setNotice(null),
    /** Bản thiết kế để vẽ: đang kéo thì là bản xem trước. */
    shown: drag ? previewDesign(design, drag.ops()) : design,
    status: drag?.status() ?? "",
    isMoving: drag !== null && !!pressed.current?.moved,
    wallEvents: (w: Wall) => events(wallTarget(design, w)),
    doorEvents: (c: Cua) => events(doorTarget(design, c)),
    columnEvents: (c: Cot) => events(columnTarget(design, c)),
  };
}
