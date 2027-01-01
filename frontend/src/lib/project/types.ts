// Dữ liệu một dự án, đúng dạng máy chủ gửi (GET /api/du-an/<mã> và sự kiện SSE).

export type Severity = "dat" | "canh_bao" | "loi" | "trung";

export type ProjectStatus = "dang_lam" | "tam_dung" | "loi" | "moi" | "hoi_lai" | "xong";

export type Step = {
  tieu_de: string;
  chi_tiet: string;
  trang_thai: "xong" | "loi" | "chay" | "cho";
  vong: number;
  luc: string;
  cong_cu: string;
  anh?: string;
};

export type Finding = {
  muc: "loi" | "canh_bao";
  ma: string;
  noi_dung: string;
  doi_tuong: string[];
  nhom_ten: string;
  nguon: string;
  da_sua: { vong: number; phien_ban: number } | null;
};

export type CheckRound = {
  vong: number;
  phien_ban: number;
  dem: { loi: number; canh_bao: number; goi_y: number };
  phat_hien: Finding[];
};

export type Conflict = {
  van_de: string;
  cach_xu_ly: string[];
  loai?: string;
  loai_ten?: string;
  khuyen_dung?: number;
};

export type Job = {
  so: number;
  loai: string;
  trang_thai: string;
  thong_diep?: string | null;
};

export type CheckLine = { ten: string; chi_tiet: string; muc: "dat" | "canh_bao" | "loi" };

export type OpenIssue = { nhom_ten: string; noi_dung: string; doi_tuong: string[] };

export type ChatMessage =
  | { ai: "nguoi"; noi_dung: string }
  | { ai: "agent"; noi_dung: string; phien_ban: number | null; so_vong: number; ly_do: string | null };

export type RepairTurn = { tieu_de: string; vong: { vong: number; tim_thay: string; da_sua: string }[] };

/** Ảnh một góc nhìn từ một phía của nhà; `url` null là chưa render. */
export type RenderShot = { ma: string; ten: string; url: string | null; dang_render: boolean; loi: string | null };
/** `nhe`: ảnh xem trước nhẹ thay tạm khi chưa có ảnh đầy đủ. `huong` rỗng là chưa xuất, chưa render được. */
export type RenderView = { goc: string; ten: string; ghi_chu: string; nhe: string | null; huong: RenderShot[] };

export type DownloadFile = { ten: string; dinh_dang: string; url: string };

export type DrawingSheet = {
  so: string;
  ten: string;
  ti_le: number;
  anh: string | null;
  pdf: string | null;
  dxf: string | null;
};

export type DrawingSet = { ngay: string; kho: string; pdf: string | null; dxf: string | null; to: DrawingSheet[] };

/** Một dòng bảng khối lượng và chi phí (GET /api/du-an/<mã>/chi-phi/<n>). Tiền tính ở máy chủ. */
export type CostLine = {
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
  /** Hạng mục ngoài mô hình do người dùng tự nhập (cổng, tường rào…). */
  tu_them: boolean;
};

export type OwnItem = Pick<CostLine, "ten" | "don_vi" | "khoi_luong" | "don_gia">;

/** Gợi ý hạng mục ngoài mô hình: số lượng tính từ khu đất (null: chưa tính được), không có đơn giá. */
export type CostSuggestion = { ten: string; don_vi: string; khoi_luong: number | null; ghi_chu: string };

export type CostData = {
  phien_ban: number;
  dong: CostLine[];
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
  /** Tiền các hạng mục tự thêm, gồm thuế. */
  tong_tu_them: number;
  goi_y_them: CostSuggestion[];
  doi_chieu: { van_ban: string; chi_phi_m2: number | null; ti_le: number | null } | null;
  xlsx: string;
  canh_bao?: string[];
};

export type ProjectResult = {
  phien_ban: number;
  ly_do: string | null;
  dem: { loi: number; canh_bao: number; goi_y: number };
  so_vong: number;
  tu_quyet: number;
  /** Công trình không phải nhà ở: nhãn "Chưa kiểm đủ quy chuẩn" kèm câu "Đã kiểm: …. Chưa kiểm: …" của loại đó. */
  chua_kiem?: { nhan: string; chi_tiet: string } | null;
  nhom: CheckLine[];
  anh: { diem: number; tieu_chi: { ten: string; diem: number; nhan_xet: string }[]; can_sua: string[] } | null;
  loi: OpenIssue[];
  canh_bao: OpenIssue[];
  goi_y: string[];
  anh_render: RenderView[];
  tai_ve: DownloadFile[];
  ban_ve: DrawingSet | null;
  chi_phi: { tong: number; tren_m2: number; dien_tich_san: number } | null;
  da_xuat: boolean;
  dang_xuat: boolean;
  mo_hinh_3d: string;
  hoi_thoai: ChatMessage[];
  cac_vong: RepairTurn[];
  hoan_tac: { ve_ban: number } | null;
};

/** Một tầng của mô hình 3D (extras của scene glb), xếp theo cao độ. */
export type Tang = { ten: string; cao: number };

/** Một cấu kiện người dùng bấm trong hình 3D (extras của node glb, do máy chủ ghi). */
export type BuildingElement = {
  id: string;
  ten: string;
  loai: string;
  tang: string;
  vat_lieu: string;
  thong_so: [string, string][];
};

export type Project = {
  ma: string;
  tieu_de: string;
  trang_thai: ProjectStatus;
  nhan: string;
  muc: Severity;
  phien_ban: number | null;
  mo_ta: string;
  viec: Job[];
  ket_thuc: { ly_do: string; phien_ban?: number; tom_tat?: string; chi_tiet?: string } | null;
  mau_thuan: Conflict[];
  tam_dung: { ly_do: string; chi_tiet?: string } | null;
  vong: number;
  vong_toi_da: number;
  yeu_cau: { yeu_cau?: string[]; tu_quyet?: string[]; chua_dung_duoc?: string[] };
  gia_dinh: string[];
  buoc: Step[];
  van_de: CheckRound[];
  anh_xem: string | null;
  cham: Record<string, number>;
  ket_qua: ProjectResult | null;
  /** Bản nháp sửa tay ở chế độ chuyên sâu chưa dựng lại. */
  nhap: { tu_ban: number; so_thay_doi: number } | null;
};
