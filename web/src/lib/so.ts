// Số kiểu Việt Nam: dấu chấm ngăn nghìn, dấu phẩy thập phân (1.448,28), giống phía Python (_so, _vn).

export function so(x: number | null | undefined, chuSoLe = 1): string {
  if (x === null || x === undefined || Number.isNaN(x)) return "–";
  return x.toLocaleString("vi-VN", { minimumFractionDigits: 0, maximumFractionDigits: chuSoLe });
}

export function phut(giay: number | null | undefined): string {
  if (giay === null || giay === undefined) return "–";
  return giay < 60 ? `${Math.round(giay)} giây` : `${so(giay / 60)} phút`;
}

export function tien(dong: number | null | undefined): string {
  if (dong === null || dong === undefined) return "–";
  if (Math.abs(dong) >= 1e9) return `${so(dong / 1e9, 2)} tỷ đồng`;
  if (Math.abs(dong) >= 1e6) return `${so(dong / 1e6, 1)} triệu đồng`;
  return `${so(dong, 0)} đồng`;
}
