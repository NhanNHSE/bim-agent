// Khối nhà (hay cả nhà) là một thứ kéo được, cùng dạng với tường, cửa, cột ở dragTargets.ts.
import { describeMove, moveEdit, shiftAll, slidingHint } from "../../lib/design/moveBlock";
import { nudgeShift, snapShift, type MoveRange, type Shift } from "../../lib/design/moveRange";
import type { ActionResult } from "../../lib/design/ops";
import type { BanThietKe } from "../../lib/design/types";
import { KEY_STEP, type DragTarget } from "./dragTargets";

const STILL: Shift = { dx: 0, dy: 0, note: "" };

/** Hình khu đất nhỏ: một điểm ảnh ứng với vài cm tới vài chục cm, nên đất càng rộng thì bước kéo càng thô và bắt dính từ
 * càng xa. Muốn chính xác hơn thì dùng phím mũi tên hay gõ số. */
function grain({ khu_dat }: BanThietKe): { step: number; reach: number } {
  const size = Math.max(khu_dat.rong_m, khu_dat.dai_m);
  return { step: size > 60 ? 0.5 : size > 25 ? 0.1 : 0.05, reach: Math.max(0.15, size / 80) };
}

export function blockTarget(design: BanThietKe, range: MoveRange, shift = STILL): DragTarget {
  let result: ActionResult | undefined; // mỗi bước kéo chỉ tính một lần
  const edit = () => (result ??= moveEdit(design, range, shift));
  const problem = () => {
    const r = edit();
    return "error" in r ? r.error : null;
  };
  const to = (next: Shift) => blockTarget(design, range, next);
  return {
    key: `${range.unit.block.id}${range.unit.whole ? "+" : ""}`,
    lockedReason: null,
    selects: null,
    movableDoors: (design.cua ?? []).map((c) => c.id),
    ops: () => {
      const r = edit();
      return "error" in r ? shiftAll(range.unit, shift) : r.ops; // chưa được thì khối vẫn theo con trỏ
    },
    problem,
    note: () => {
      const r = edit();
      return "error" in r ? "" : (r.note ?? "");
    },
    status: () => problem() ?? (describeMove(design, range, shift) || (range.unit.axes.length < 2 ? slidingHint(range) : "")),
    dragTo: ([x, y], [x0, y0]) => to(snapShift(range, x - x0, y - y0, grain(design))),
    nudge: ([dx, dy]) => to(nudgeShift(range, shift, dx * KEY_STEP, dy * KEY_STEP)),
  };
}
