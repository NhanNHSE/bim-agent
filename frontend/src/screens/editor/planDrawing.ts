// Màu nét và phép đổi toạ độ dùng chung cho các hình mặt bằng, mặt đứng của màn chuyên sâu.
import type { HCN } from "../../lib/design/types";

export const ACCENT = "#1F5FBF"; // mục đang chọn
export const LINE = "#3B3F46"; // nét tường, cột
export const FAINT_LINE = "#9AA3AF"; // nét phụ
export const FAINT_TEXT = "#5A6170"; // chữ phụ trong hình
export const STEP_FILL = "#EEEAE1"; // bậc tam cấp
export const BALCONY_FILL = "#F4F1EA";

/** Toạ độ bản thiết kế có y hướng từ đường vào trong lô, SVG có y hướng xuống: lật lại để đường nằm ở phía dưới hình. */
export function planAxes(siteDepth: number) {
  const flipY = (y: number) => siteDepth - y;
  const rect = (h: HCN) => ({ x: h.x, y: flipY(h.y + h.sau), width: h.rong, height: h.sau });
  return { flipY, rect };
}
export type PlanAxes = ReturnType<typeof planAxes>;
