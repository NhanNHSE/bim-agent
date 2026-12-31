// Gửi thao tác sửa vào bản nháp: kiểu dùng chung của các ô sửa.
import type { EditOp } from "../../lib/design/types";

/** Lỗi của một ô nhập, máy chủ trả về. */
export type FieldError = { muc: string; id: string | null; truong: string; thong_diep: string };

/** Gửi một lô thao tác; trả null nếu được, lời lỗi chung, hoặc lỗi từng ô.
 * `selectAfter`: mục nên chọn sau khi lưu. `dragged`: mã các mục vừa kéo thả (máy chủ được nhích chúng để né cột). */
export type SaveEdits = (
  ops: EditOp[],
  selectAfter?: string,
  dragged?: string[],
) => Promise<string | FieldError[] | null>;
