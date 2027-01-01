// Gửi thao tác sửa vào bản nháp: kiểu dùng chung của các ô sửa.
import { movedDoorsText, shiftedDoors } from "../../lib/design/doorDrag";
import { previewDesign, type Edit } from "../../lib/design/ops";
import type { BanThietKe, EditOp } from "../../lib/design/types";

/** Lỗi của một ô nhập, máy chủ trả về. */
export type FieldError = { muc: string; id: string | null; truong: string; thong_diep: string };

/** Gửi một lô thao tác; trả null nếu được, lời lỗi chung, hoặc lỗi từng ô.
 * `selectAfter`: mục nên chọn sau khi lưu. `movableDoors`: mã các cửa máy chủ được dời để né cột khuất trong tường.
 * `onSaved`: nhận bản vừa lưu. */
export type SaveEdits = (
  ops: EditOp[],
  selectAfter?: string,
  movableDoors?: string[],
  onSaved?: (saved: BanThietKe) => void,
) => Promise<string | FieldError[] | null>;

/** Lưu một việc sửa tính sẵn ở lib/design. Trả lỗi, hoặc điều cần báo: những gì đã bỏ kèm theo, cửa máy chủ đã dời để né
 * cột (cửa vừa thêm mà bị dời thì người dùng không cần biết). */
export async function saveEdit(
  save: SaveEdits, design: BanThietKe, { ops, select, movable, note }: Omit<Edit, "select"> & { select?: string },
): Promise<{ problem: string | null; note: string }> {
  let moved: string[] = [];
  const e = await save(ops, select, movable, (saved) => {
    moved = shiftedDoors(previewDesign(design, ops), saved).filter((id) => design.cua?.some((c) => c.id === id));
  });
  const problem = Array.isArray(e) ? e.map((x) => `${x.truong || x.muc} ${x.thong_diep}`).join("; ") : e;
  return { problem, note: [note, movedDoorsText(moved)].filter(Boolean).join(" ") };
}
