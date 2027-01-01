// Chữ và bảng rút ra từ dữ liệu dự án: câu trả lời cho agent, gợi ý sửa, tên file tải, gom bảng chi phí.
import { capitalize, lowerCase } from "../format";
import type { BuildingElement, CheckLine, Conflict, CostLine, CostSuggestion, ProjectResult } from "./types";

/** Gom các dòng liền nhau cùng phần (máy chủ đã xếp theo phần), kèm tổng thành tiền của phần. */
export function groupBySection(lines: CostLine[]): { phan: string; dong: CostLine[]; cong: number }[] {
  const out: { phan: string; dong: CostLine[]; cong: number }[] = [];
  for (const d of lines) {
    const last = out[out.length - 1];
    if (last && last.phan === d.phan) {
      last.dong.push(d);
      last.cong += d.thanh_tien;
    } else out.push({ phan: d.phan, dong: [d], cong: d.thanh_tien });
  }
  return out;
}

/** Gợi ý hạng mục chưa có trong bảng ("Cổng" coi như đã có khi bảng có "Cổng sắt"). */
export function unusedSuggestions(suggestions: CostSuggestion[], items: Pick<CostLine, "ten">[]): CostSuggestion[] {
  return suggestions.filter((s) => !items.some((r) => lowerCase(r.ten).startsWith(lowerCase(s.ten))));
}

/** Chữ trên nhãn đầu mục kiểm tra ở báo cáo. */
export function checkLabel(muc: CheckLine["muc"]): string {
  return muc === "dat" ? "Đạt" : muc === "canh_bao" ? "Đạt, có cảnh báo" : "Có lỗi";
}

/** Gợi ý sửa nhanh: gợi ý của bộ luật (sau khi xuất) rồi điều ảnh tự chấm còn chê; bỏ trùng, tối đa 4. */
export function quickSuggestions(k: Pick<ProjectResult, "goi_y" | "anh">, limit = 4): string[] {
  const ideas = [...k.goi_y, ...(k.anh?.can_sua ?? [])]
    .map((s) => capitalize(s.trim().replace(/\.$/, "")))
    .filter(Boolean);
  return [...new Set(ideas)].slice(0, limit);
}

/** Lời mở đầu khi nhờ agent sửa riêng một cấu kiện đang chọn. */
export function editRequestText(c: Pick<BuildingElement, "ten" | "id" | "tang">): string {
  const storey = c.tang ? `, ${c.tang}` : "";
  return `${c.ten} (${c.id}${storey}): `;
}

/** "Mô hình BIM" + ".ifc · mở bằng Revit" → tên file gợi ý khi tải (giữ đuôi của đường dẫn). */
export function downloadName(url: string, projectId: string): string {
  const fileName = url.split("?")[0].split("/").pop() ?? "";
  const extension = fileName.includes(".") ? fileName.slice(fileName.lastIndexOf(".")) : ".glb";
  const baseName = fileName.includes(".") ? fileName.slice(0, fileName.lastIndexOf(".")) : "mo-hinh";
  return `${projectId}-${baseName}${extension}`;
}

/** "Chiều cao tầng: 3,3 m" →["Chiều cao tầng", "3,3 m"]; câu không có dấu hai chấm thì để nguyên ở cột phải. */
export function splitAssumption(s: string): [string, string] {
  const i = s.indexOf(":");
  if (i <= 0 || i > 40) return ["", s.trim()];
  return [s.slice(0, i).trim(), s.slice(i + 1).trim()];
}

/** Cách xử lý dạng "tên ngắn — được gì, mất gì" → tên và lời giải thích (agent được dặn viết như vậy). */
export function splitOption(s: string): { nhan: string; ta: string } {
  const m = s.split(/\s+[—–-]\s+/);
  if (m.length < 2) return { nhan: s.trim(), ta: "" };
  return { nhan: m[0].trim(), ta: m.slice(1).join(" — ").trim() };
}

/** Lời trả lời gửi cho agent từ các lựa chọn ở màn hỏi lại. */
export function composeAnswer(conflicts: Conflict[], choices: (number | null)[]): string {
  return conflicts
    .map((m, i) => {
      const c = choices[i];
      const option = c === null || c === undefined ? null : m.cach_xu_ly[c];
      return option ? `Chỗ ${i + 1} (${m.van_de}): tôi chọn "${splitOption(option).nhan}".` : null;
    })
    .filter(Boolean)
    .join("\n");
}
