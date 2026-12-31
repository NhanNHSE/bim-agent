// Ô nhập thông số: đọc số người dùng gõ, kiểm giới hạn, đọc và sửa một trường (khoá có thể lồng).
import type { EditOp, FormField } from "./types";
import { formatNumber } from "../format";

/** "1,6" hay "1.6" → 1.6; ô trống → null; không phải số → undefined. */
export function parseNumber(s: string): number | null | undefined {
  const t = s.trim().replace(",", ".");
  if (!t) return null;
  if (!/^-?\d+(\.\d+)?$/.test(t)) return undefined;
  return Number(t);
}

const withUnit = (x: number, unit?: string) =>
  (unit ? `${formatNumber(x, 3)}${unit === "°" ? "" : " "}${unit}` : formatNumber(x, 3));

/** Lời báo khi số vượt giới hạn của khuôn mẫu, hoặc null nếu được. */
export function rangeError(v: number, f: FormField): string | null {
  if (f.lon_hon !== undefined && !(v > f.lon_hon)) return `Phải lớn hơn ${withUnit(f.lon_hon, f.don_vi)}`;
  if (f.toi_thieu !== undefined && v < f.toi_thieu) return `Ít nhất ${withUnit(f.toi_thieu, f.don_vi)}`;
  if (f.nho_hon !== undefined && !(v < f.nho_hon)) return `Phải nhỏ hơn ${withUnit(f.nho_hon, f.don_vi)}`;
  if (f.toi_da !== undefined && v > f.toi_da) return `Tối đa ${withUnit(f.toi_da, f.don_vi)}`;
  return null;
}

/** Giá trị của trường (khoá có thể lồng: "hcn.rong", "vat_lieu.mai"). */
export function readField(it: unknown, fieldKey: string): unknown {
  let v: unknown = it;
  for (const k of fieldKey.split(".")) v = v && typeof v === "object" ? (v as Record<string, unknown>)[k] : undefined;
  return v;
}

/** Một thao tác "sua" đúng dạng công cụ sua_thiet_ke của agent; null = xoá trường (về mặc định). */
export function editFieldOp(muc: string, id: string | undefined, fieldKey: string, v: unknown): EditOp {
  const keys = fieldKey.split(".");
  let gia_tri: Record<string, unknown> = { [keys[keys.length - 1]]: v };
  for (const k of keys.slice(0, -1).reverse()) gia_tri = { [k]: gia_tri };
  return id === undefined ? { lam: "sua", muc, gia_tri } : { lam: "sua", muc, id, gia_tri };
}
