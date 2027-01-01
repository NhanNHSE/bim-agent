// Thao tác sửa bản thiết kế (đúng dạng máy chủ nhận), sinh mã và tên mới, xem trước và hoàn tác.
import { LIST_SECTIONS, type BanThietKe, type EditOp } from "./types";

/** Kết quả của một nút việc. `movable`: các cửa máy chủ được dời để né cột. `note`: điều người dùng cần biết mà không thấy
 * ngay trên hình, vd cửa sổ nào đã bỏ. */
export type Edit = { ops: EditOp[]; select: string; movable?: string[]; note?: string };
export type ActionResult = Edit | { error: string };
/** Việc làm được theo vài cách (đặt bên nào, chạy nhịp nào): người dùng chọn một. */
export type Choice = { label: string; run: () => ActionResult };
export type Choices = { question: string; choices: Choice[] };

/** Nhiều cách thì hỏi, một cách thì làm luôn, không cách nào thì báo lý do. */
export function offer(question: string, choices: Choice[], none: { error: string }): ActionResult | Choices {
  if (choices.length > 1) return { question, choices };
  return choices[0]?.run() ?? none;
}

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

/** Áp thao tác lên bản sao, để vẽ xem trước hay tính bước sau (máy chủ vẫn là nơi áp thật). Chỉ cho các mục có id. */
export function previewDesign(design: BanThietKe, ops: EditOp[]): BanThietKe {
  const out = { ...design } as unknown as Record<string, { id: string }[]>;
  for (const o of ops) {
    const items = out[o.muc] ?? [];
    if (o.lam === "thay") out[o.muc] = o.gia_tri as { id: string }[];
    else if (o.lam === "them") out[o.muc] = [...items, o.gia_tri as { id: string }];
    else if (o.lam === "xoa") out[o.muc] = items.filter((x) => x.id !== o.id);
    else if (o.id) out[o.muc] = items.map((x) => (x.id === o.id ? { ...x, ...o.gia_tri } : x));
  }
  return out as unknown as BanThietKe;
}

/** Việc gồm nhiều bước, bước sau tính trên kết quả của bước trước: thêm khối, rồi phòng trong khối, rồi cửa của phòng. */
export class EditBatch {
  design: BanThietKe;
  readonly ops: EditOp[] = [];
  /** Mã vừa xoá trong lô cũng không dùng lại, để câu báo "đã bỏ W1" không trỏ nhầm sang cửa sổ mới. */
  readonly newId: (base: string) => string;

  constructor(design: BanThietKe) {
    this.design = design;
    this.newId = idGenerator(design);
  }
  push(...ops: EditOp[]) {
    this.ops.push(...ops);
    this.design = previewDesign(this.design, ops);
  }
  add(muc: string, item: object) {
    this.push(addOp(muc, item));
  }
}

/** Trường trống, `null` và danh sách rỗng là như nhau với máy chủ. */
const meaning = (v: unknown) => (v === undefined || (Array.isArray(v) && !v.length) ? "null" : JSON.stringify(v));

/** Thao tác biến bản `a` thành bản `b`, chỉ gồm những trường đổi. Chỉ so các mục có mã. */
export function diffOps(a: BanThietKe, b: BanThietKe): EditOp[] {
  type Item = Record<string, unknown> & { id: string };
  return LIST_SECTIONS.flatMap((muc) => {
    const [before, after] = [(a[muc] ?? []) as Item[], (b[muc] ?? []) as Item[]];
    const old = new Map(before.map((x) => [x.id, x]));
    const kept = new Set(after.map((x) => x.id));
    return [
      ...before.filter((x) => !kept.has(x.id)).map((x) => deleteOp(muc, x.id)),
      ...after.flatMap((x) => {
        const was = old.get(x.id);
        if (!was) return [addOp(muc, x)];
        const keys = [...new Set([...Object.keys(was), ...Object.keys(x)])].filter((k) => meaning(was[k]) !== meaning(x[k]));
        return keys.length ? [editOp(muc, x.id, Object.fromEntries(keys.map((k) => [k, x[k] ?? null])))] : [];
      }),
    ];
  });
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
