// Số, tiền, thời gian kiểu Việt Nam: dấu chấm ngăn nghìn, dấu phẩy thập phân (1.448,28), giống backend/number_format.py.

export function formatNumber(x: number | null | undefined, decimals = 1): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "–";
  return x.toLocaleString("vi-VN", { minimumFractionDigits: 0, maximumFractionDigits: decimals });
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "–";
  return seconds < 60 ? `${Math.round(seconds)} giây` : `${formatNumber(seconds / 60)} phút`;
}

export function formatMoney(dong: number | null | undefined): string {
  if (dong === null || dong === undefined) return "–";
  if (Math.abs(dong) >= 1e9) return `${formatNumber(dong / 1e9, 2)} tỷ đồng`;
  if (Math.abs(dong) >= 1e6) return `${formatNumber(dong / 1e6, 1)} triệu đồng`;
  return `${formatNumber(dong, 0)} đồng`;
}

/** "m3" → "m³", "m2" → "m²". */
export function unitText(u: string): string {
  return u.replace(/^m3$/, "m³").replace(/^m2$/, "m²");
}

/** Đơn giá người dùng gõ ("1.950.000", "2 000 000 đ") → số đồng; ô trống → null (về giá mẫu); sai → undefined. */
export function parsePrice(s: string): number | null | undefined {
  const t = s.replace(/đ|đồng/gi, "").trim();
  if (!t) return null;
  if (!/^\d{1,3}([.\s]\d{3})*$|^\d+$/.test(t)) return undefined;
  return Number(t.replace(/[.\s]/g, ""));
}

/** Viết hoa chữ đầu (lời nhắn của bộ luật viết thường). */
export function capitalize(s: string): string {
  return s ? s[0].toLocaleUpperCase("vi-VN") + s.slice(1) : s;
}

/** Viết thường chữ đầu, để ghép vào giữa câu. */
export function uncapitalize(s: string): string {
  return s ? s[0].toLocaleLowerCase("vi-VN") + s.slice(1) : s;
}

export const lowerCase = (s: string): string => s.toLocaleLowerCase("vi-VN");
export const upperCase = (s: string): string => s.toLocaleUpperCase("vi-VN");

/** Mã thư mục của một phiên bản: 3 → "v003". */
export const versionCode = (n: number): string => `v${String(n).padStart(3, "0")}`;
