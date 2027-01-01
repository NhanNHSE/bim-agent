// Gửi thao tác sửa vào bản nháp: kiểu dùng chung của các ô sửa.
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
