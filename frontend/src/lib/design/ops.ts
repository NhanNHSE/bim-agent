// Thao tác sửa bản thiết kế (đúng dạng máy chủ nhận), sinh mã và tên mới, xem trước và hoàn tác.
import { LIST_SECTIONS, type BanThietKe, type EditOp } from "./types";

export type ActionResult = { ops: EditOp[]; select: string } | { error: string };

export const addOp = (muc: string, x: object): Extract<EditOp, { lam: "them" }> => ({
  lam: "them",
  muc,
  gia_tri: x as Record<string, unknown>,
});
export const deleteOp = (muc: string, id: string): EditOp => ({ lam: "xoa", muc, id });
export const editOp = (muc: string, id: string, x: Record<string, unknown>): EditOp => ({
  lam: "sua",
  muc,
  id,
  gia_tri: x,
});

/** Sinh mã mới theo mã có sẵn: "W-07" → "W-08", "BC" → "BC-2"; không trùng mã nào trong bản, kể cả mã vừa sinh. */
export function idGenerator(design: BanThietKe): (base: string) => string {
  const used = new Set<string>(LIST_SECTIONS.flatMap((m) => ((design[m] ?? []) as { id: string }[]).map((x) => x.id)));
  return (base) => {
    const m = base.match(/^(.*?)(\d+)$/);
    const stem = (m ? m[1] : `${base}-`).slice(0, 34);
    let n = m ? Number(m[2]) + 1 : 2;
    const makeId = () => `${stem}${String(n).padStart(m ? m[2].length : 1, "0")}`;
    while (used.has(makeId())) n++;
    used.add(makeId());
    return makeId();
  };
}

/** Tên không trùng trong danh sách: "Phòng ngủ 2" → "Phòng ngủ 3". */
export function uniqueName(ten: string, used: string[]): string {
  const m = ten.match(/^(.*?)\s+(\d+)$/);
  const base = m ? m[1] : ten;
  let n = m ? Number(m[2]) + 1 : 2;
  while (used.includes(`${base} ${n}`)) n++;
  return `${base} ${n}`;
}

/** Áp thao tác lên bản sao để vẽ xem trước (máy chủ vẫn là nơi áp thật). Chỉ cần cho "sua" các mục có id. */
export function previewDesign(design: BanThietKe, ops: EditOp[]): BanThietKe {
  const out = { ...design } as unknown as Record<string, { id: string }[]>;
  for (const o of ops)
    if (o.lam === "sua" && o.id)
      out[o.muc] = (out[o.muc] ?? []).map((x) => (x.id === o.id ? { ...x, ...o.gia_tri } : x));
  return out as unknown as BanThietKe;
}

/** Thao tác đưa bản đang có về đúng bản trước đó: thay từng mục khác nhau. */
export function undoOps(current: BanThietKe, previous: BanThietKe): EditOp[] {
  const a = current as unknown as Record<string, unknown>;
  const b = previous as unknown as Record<string, unknown>;
  return [...new Set([...Object.keys(a), ...Object.keys(b)])]
    .filter((k) => k !== "khuon" && JSON.stringify(a[k]) !== JSON.stringify(b[k]))
    .map((muc) => {
      if (b[muc] !== undefined) return { lam: "thay", muc, gia_tri: b[muc] };
      return Array.isArray(a[muc]) ? { lam: "thay", muc, gia_tri: [] } : { lam: "xoa", muc };
    });
}
