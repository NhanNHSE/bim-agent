// Dự án đang ở đâu: chọn màn, chọn thẻ, tiến độ, nhãn trạng thái.
import type { Job, Project, ProjectResult, Step, Tang } from "./types";

type Jobs = Pick<Project, "viec">;
/** Việc làm thêm đầu ra từ bản đã giao (xuất hồ sơ, render riêng một góc ảnh): không đổi thiết kế. */
const SIDE_JOBS = ["xuat", "render_goc"];
/** Mọi việc còn lại: agent thiết kế, dựng bản sửa tay, quay lại bản cũ… */
const isDesignJob = (v: Job) => !SIDE_JOBS.includes(v.loai);

/** Việc thiết kế hay dựng gần nhất. */
export const lastDesignJob = (d: Jobs) => d.viec.findLast(isDesignJob);
/** Lần xuất hồ sơ gần nhất. */
export const lastExportJob = (d: Jobs) => d.viec.findLast((v) => v.loai === "xuat");
/** Đang có việc thiết kế hay dựng, đang chạy hoặc chờ tới lượt. */
export const isAgentRunning = (d: Jobs) =>
  d.viec.some((v) => isDesignJob(v) && (v.trang_thai === "dang_chay" || v.trang_thai === "cho"));

/** Màn nào cho dự án: hỏi lại, kết quả (đã có bản giao và agent không chạy), còn lại là màn đang làm. */
export function pickScreen(d: Pick<Project, "trang_thai" | "ket_qua" | "viec">): "hoi_lai" | "ket_qua" | "dang_lam" {
  if (d.trang_thai === "hoi_lai") return "hoi_lai";
  return d.ket_qua && !isAgentRunning(d) ? "ket_qua" : "dang_lam";
}

/** Tiêu đề thẻ báo cáo của agent ở màn kết quả. */
export function reportTitle(k: Pick<ProjectResult, "ly_do" | "so_vong">): string {
  if (k.ly_do === "hoan_tac") return "Đã quay lại bản trước";
  if (k.ly_do === "sua_tay") return "Đã dựng lại bản bạn sửa tay";
  if (k.ly_do === "mo_ban") return "Đã dựng xong";
  const rounds = k.so_vong ? ` sau ${k.so_vong} vòng` : "";
  return k.ly_do === "dat" ? `Đã xong${rounds}` : `Agent dừng${rounds}`;
}

/** Thẻ kết quả nằm trong đường dẫn (/du-an/<mã>/<thẻ>): nút lùi của trình duyệt đi qua các thẻ. "" = 3D. */
export type ResultTab = "" | "anh" | "bao-cao" | "ban-ve" | "khoi-luong" | "chuyen-sau";

export function parseTab(t: string | undefined): ResultTab | null {
  if (!t) return "";
  return (["anh", "bao-cao", "ban-ve", "khoi-luong", "chuyen-sau"] as const).find((x) => x === t) ?? null;
}

/** Tiến độ ước theo danh sách bước: đã xong / tổng (kể cả bước đang chạy và sắp tới). */
export function stepProgress(steps: Step[]): { done: number; total: number } {
  const done = steps.filter((b) => b.trang_thai === "xong" || b.trang_thai === "loi").length;
  return { done, total: steps.length };
}

/** Nhãn ở đầu trang: lúc agent làm thì kèm số vòng. */
export function headerLabel(d: Pick<Project, "trang_thai" | "nhan" | "vong" | "vong_toi_da" | "mau_thuan">): string {
  if (d.trang_thai === "dang_lam" && d.nhan === "Agent đang làm")
    return `Đang thiết kế · vòng ${Math.max(d.vong, 1)} / ${d.vong_toi_da}`;
  if (d.trang_thai === "hoi_lai") return `Cần bạn trả lời · ${d.mau_thuan.length} câu`;
  return d.nhan;
}

/** Việc gần nhất là dựng căn mẫu hay file có sẵn (không phải agent thiết kế). */
export const isOpenedDesign = (d: Project) => lastDesignJob(d)?.loai === "mo_ban";

/** Lọc theo tầng: chọn tầng k thì hiện tầng k và các tầng dưới (nhìn từ trên thấy mặt bằng tầng k).
 * Cấu kiện không thuộc tầng nào trong danh sách thì luôn hiện. */
export function visibleOnStorey(elementStorey: string, storeys: Tang[], chosen: string | null): boolean {
  if (!chosen) return true;
  const k = storeys.findIndex((t) => t.ten === chosen);
  const i = storeys.findIndex((t) => t.ten === elementStorey);
  return i < 0 || k < 0 || i <= k;
}
