// Dữ liệu một dự án (GET /api/du-an/<mã> và sự kiện SSE) và các phép đổi thuần cho màn đang làm, hỏi lại.

export type Muc = "dat" | "canh_bao" | "loi" | "trung";
export type TrangThai = "dang_lam" | "tam_dung" | "loi" | "moi" | "hoi_lai" | "xong";

export type Buoc = {
  tieu_de: string;
  chi_tiet: string;
  trang_thai: "xong" | "loi" | "chay" | "cho";
  vong: number;
  luc: string;
  cong_cu: string;
  anh?: string;
};

export type PhatHien = {
  muc: "loi" | "canh_bao";
  ma: string;
  noi_dung: string;
  doi_tuong: string[];
  nhom_ten: string;
  nguon: string;
  da_sua: { vong: number; phien_ban: number } | null;
};

export type VongKiem = {
  vong: number;
  phien_ban: number;
  dem: { loi: number; canh_bao: number; goi_y: number };
  phat_hien: PhatHien[];
};

export type MauThuan = {
  van_de: string;
  cach_xu_ly: string[];
  loai?: string;
  loai_ten?: string;
  khuyen_dung?: number;
};

export type Viec = {
  so: number;
  loai: string;
  trang_thai: string;
  thong_diep?: string | null;
};

export type DongKiem = { ten: string; chi_tiet: string; muc: "dat" | "canh_bao" | "loi" };
export type VanDeCon = { nhom_ten: string; noi_dung: string; doi_tuong: string[] };
export type TinHoiThoai =
  | { ai: "nguoi"; noi_dung: string }
  | { ai: "agent"; noi_dung: string; phien_ban: number | null; so_vong: number; ly_do: string | null };
export type LuotSua = { tieu_de: string; vong: { vong: number; tim_thay: string; da_sua: string }[] };
export type AnhRender = { goc: string; ten: string; url: string; nhe: boolean };
export type FileTai = { ten: string; dinh_dang: string; url: string };
export type ToBanVe = { so: string; ten: string; ti_le: number; anh: string | null; pdf: string | null; dxf: string | null };
export type BanVe = { ngay: string; kho: string; pdf: string | null; dxf: string | null; to: ToBanVe[] };

/** Một dòng bảng khối lượng và chi phí (GET /api/du-an/<mã>/chi-phi/<n>). Tiền tính ở máy chủ. */
export type DongChiPhi = {
  ma: string;
  phan: string;
  ten: string;
  don_vi: string;
  khoi_luong: number;
  cach_tinh: string;
  don_gia: number | null;
  don_gia_mau: number | null;
  da_sua: boolean;
  thanh_tien: number;
  nguon: string;
};

export type ChiPhi = {
  phien_ban: number;
  dong: DongChiPhi[];
  truoc_thue: number;
  vat: number;
  thue: number;
  tong: number;
  dien_tich_san: number;
  tren_m2: number;
  thieu_gia: string[];
  bang_gia: string;
  ghi_chu: string;
  so_da_sua: number;
  doi_chieu: { van_ban: string; chi_phi_m2: number | null; ti_le: number | null } | null;
  xlsx: string;
  canh_bao?: string[];
};

export type KetQua = {
  phien_ban: number;
  ly_do: string | null;
  dem: { loi: number; canh_bao: number; goi_y: number };
  so_vong: number;
  tu_quyet: number;
  /** Công trình không phải nhà ở: nhãn "Chưa kiểm đủ quy chuẩn" kèm câu "Đã kiểm: …. Chưa kiểm: …" của loại đó. */
  chua_kiem?: { nhan: string; chi_tiet: string } | null;
  nhom: DongKiem[];
  anh: { diem: number; tieu_chi: { ten: string; diem: number; nhan_xet: string }[]; can_sua: string[] } | null;
  loi: VanDeCon[];
  canh_bao: VanDeCon[];
  goi_y: string[];
  anh_render: AnhRender[];
  tai_ve: FileTai[];
  ban_ve: BanVe | null;
  chi_phi: { tong: number; tren_m2: number; dien_tich_san: number } | null;
  da_xuat: boolean;
  dang_xuat: boolean;
  mo_hinh_3d: string;
  hoi_thoai: TinHoiThoai[];
  cac_vong: LuotSua[];
  hoan_tac: { ve_ban: number } | null;
};

/** Một tầng của mô hình 3D (extras của scene glb), xếp theo cao độ. */
export type Tang = { ten: string; cao: number };

/** Lọc theo tầng: chọn tầng k thì hiện tầng k và các tầng dưới (nhìn từ trên thấy mặt bằng tầng k).
 * Cấu kiện không thuộc tầng nào trong danh sách thì luôn hiện. */
export function hienTheoTang(tangCauKien: string, dsTang: Tang[], chon: string | null): boolean {
  if (!chon) return true;
  const k = dsTang.findIndex((t) => t.ten === chon);
  const i = dsTang.findIndex((t) => t.ten === tangCauKien);
  return i < 0 || k < 0 || i <= k;
}

/** Một cấu kiện người dùng bấm trong hình 3D (extras của node glb, do máy chủ ghi). */
export type CauKien = {
  id: string;
  ten: string;
  loai: string;
  tang: string;
  vat_lieu: string;
  thong_so: [string, string][];
};

export type DuAn = {
  ma: string;
  tieu_de: string;
  trang_thai: TrangThai;
  nhan: string;
  muc: Muc;
  phien_ban: number | null;
  mo_ta: string;
  viec: Viec[];
  ket_thuc: { ly_do: string; phien_ban?: number; tom_tat?: string; chi_tiet?: string } | null;
  mau_thuan: MauThuan[];
  tam_dung: { ly_do: string; chi_tiet?: string } | null;
  vong: number;
  vong_toi_da: number;
  yeu_cau: { yeu_cau?: string[]; tu_quyet?: string[]; chua_dung_duoc?: string[] };
  gia_dinh: string[];
  buoc: Buoc[];
  van_de: VongKiem[];
  anh_xem: string | null;
  cham: Record<string, number>;
  ket_qua: KetQua | null;
  /** Bản nháp sửa tay ở chế độ chuyên sâu chưa dựng lại. */
  nhap: { tu_ban: number; so_thay_doi: number } | null;
};

/** Màn nào cho dự án: hỏi lại, kết quả (đã có bản giao và agent không chạy), còn lại là màn đang làm. */
export function chonMan(d: Pick<DuAn, "trang_thai" | "ket_qua" | "viec">): "hoi_lai" | "ket_qua" | "dang_lam" {
  if (d.trang_thai === "hoi_lai") return "hoi_lai";
  const agentChay = d.viec.some((v) => v.loai !== "xuat" && (v.trang_thai === "dang_chay" || v.trang_thai === "cho"));
  return d.ket_qua && !agentChay ? "ket_qua" : "dang_lam";
}

/** Tiêu đề thẻ báo cáo của agent ở màn kết quả. */
export function tieuDeKetQua(k: Pick<KetQua, "ly_do" | "so_vong">): string {
  if (k.ly_do === "hoan_tac") return "Đã quay lại bản trước";
  if (k.ly_do === "sua_tay") return "Đã dựng lại bản bạn sửa tay";
  if (k.ly_do === "mo_ban") return "Đã dựng xong";
  const vong = k.so_vong ? ` sau ${k.so_vong} vòng` : "";
  return k.ly_do === "dat" ? `Đã xong${vong}` : `Agent dừng${vong}`;
}

/** Thẻ kết quả nằm trong đường dẫn (/du-an/<mã>/<thẻ>): nút lùi của trình duyệt đi qua các thẻ. "" = 3D. */
export type The = "" | "anh" | "bao-cao" | "ban-ve" | "khoi-luong" | "chuyen-sau";
export function theHopLe(t: string | undefined): The | null {
  if (!t) return "";
  return (["anh", "bao-cao", "ban-ve", "khoi-luong", "chuyen-sau"] as const).find((x) => x === t) ?? null;
}

/** "m3" → "m³", "m2" → "m²". */
export function donVi(u: string): string {
  return u.replace(/^m3$/, "m³").replace(/^m2$/, "m²");
}

/** Đơn giá người dùng gõ ("1.950.000", "2 000 000 đ") → số đồng; ô trống → null (về giá mẫu); sai → undefined. */
export function docGia(s: string): number | null | undefined {
  const t = s.replace(/đ|đồng/gi, "").trim();
  if (!t) return null;
  if (!/^\d{1,3}([.\s]\d{3})*$|^\d+$/.test(t)) return undefined;
  return Number(t.replace(/[.\s]/g, ""));
}

/** Gom các dòng liền nhau cùng phần (máy chủ đã xếp theo phần), kèm tổng thành tiền của phần. */
export function nhomPhan(dong: DongChiPhi[]): { phan: string; dong: DongChiPhi[]; cong: number }[] {
  const out: { phan: string; dong: DongChiPhi[]; cong: number }[] = [];
  for (const d of dong) {
    const cuoi = out[out.length - 1];
    if (cuoi && cuoi.phan === d.phan) {
      cuoi.dong.push(d);
      cuoi.cong += d.thanh_tien;
    } else out.push({ phan: d.phan, dong: [d], cong: d.thanh_tien });
  }
  return out;
}

/** Chữ trên nhãn đầu mục kiểm tra ở báo cáo. */
export function nhanMuc(muc: DongKiem["muc"]): string {
  return muc === "dat" ? "Đạt" : muc === "canh_bao" ? "Đạt, có cảnh báo" : "Có lỗi";
}

/** Gợi ý sửa nhanh: gợi ý của bộ luật (sau khi xuất) rồi điều ảnh tự chấm còn chê; bỏ trùng, tối đa 4. */
export function goiYNhanh(k: Pick<KetQua, "goi_y" | "anh">, toiDa = 4): string[] {
  const ds = [...k.goi_y, ...(k.anh?.can_sua ?? [])].map((s) => hoaDau(s.trim().replace(/\.$/, ""))).filter(Boolean);
  return [...new Set(ds)].slice(0, toiDa);
}

/** Lời mở đầu khi nhờ agent sửa riêng một cấu kiện đang chọn. */
export function nhoSua(c: Pick<CauKien, "ten" | "id" | "tang">): string {
  const o = c.tang ? `, ${c.tang}` : "";
  return `${c.ten} (${c.id}${o}): `;
}

/** "Mô hình BIM" + ".ifc · mở bằng Revit" → tên file gợi ý khi tải (giữ đuôi của đường dẫn). */
export function tenTai(url: string, maDuAn: string): string {
  const cuoi = url.split("/").pop() ?? "";
  const duoi = cuoi.includes(".") ? cuoi.slice(cuoi.lastIndexOf(".")) : ".glb";
  const goc = cuoi.includes(".") ? cuoi.slice(0, cuoi.lastIndexOf(".")) : "mo-hinh";
  return `${maDuAn}-${goc}${duoi}`;
}

/** "Chiều cao tầng: 3,3 m" →["Chiều cao tầng", "3,3 m"]; câu không có dấu hai chấm thì để nguyên ở cột phải. */
export function tachGiaDinh(s: string): [string, string] {
  const i = s.indexOf(":");
  if (i <= 0 || i > 40) return ["", s.trim()];
  return [s.slice(0, i).trim(), s.slice(i + 1).trim()];
}

/** Cách xử lý dạng "tên ngắn — được gì, mất gì" → tên và lời giải thích (agent được dặn viết như vậy). */
export function tachCach(s: string): { nhan: string; ta: string } {
  const m = s.split(/\s+[—–-]\s+/);
  if (m.length < 2) return { nhan: s.trim(), ta: "" };
  return { nhan: m[0].trim(), ta: m.slice(1).join(" — ").trim() };
}

/** Lời trả lời gửi cho agent từ các lựa chọn ở màn hỏi lại. */
export function soanTraLoi(mauThuan: MauThuan[], chon: (number | null)[]): string {
  return mauThuan
    .map((m, i) => {
      const c = chon[i];
      const cach = c === null || c === undefined ? null : m.cach_xu_ly[c];
      return cach ? `Chỗ ${i + 1} (${m.van_de}): tôi chọn "${tachCach(cach).nhan}".` : null;
    })
    .filter(Boolean)
    .join("\n");
}

/** Tiến độ ước theo danh sách bước: đã xong / tổng (kể cả bước đang chạy và sắp tới). */
export function tienDo(buoc: Buoc[]): { xong: number; tong: number } {
  const xong = buoc.filter((b) => b.trang_thai === "xong" || b.trang_thai === "loi").length;
  return { xong, tong: buoc.length };
}

/** Nhãn ở đầu trang: lúc agent làm thì kèm số vòng. */
export function nhanDauTrang(d: Pick<DuAn, "trang_thai" | "nhan" | "vong" | "vong_toi_da" | "mau_thuan">): string {
  if (d.trang_thai === "dang_lam" && d.nhan === "Agent đang làm")
    return `Đang thiết kế · vòng ${Math.max(d.vong, 1)} / ${d.vong_toi_da}`;
  if (d.trang_thai === "hoi_lai") return `Cần bạn trả lời · ${d.mau_thuan.length} câu`;
  return d.nhan;
}

/** Viết hoa chữ đầu (lời nhắn của bộ luật viết thường). */
export function hoaDau(s: string): string {
  return s ? s[0].toLocaleUpperCase("vi-VN") + s.slice(1) : s;
}
