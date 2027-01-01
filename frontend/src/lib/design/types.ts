// Kiểu dữ liệu bản thiết kế và câu trả lời của máy chủ cho chế độ chuyên sâu. Nhãn tiếng Việt và giới hạn của ô nhập đến
// từ /api/khuon-mau (máy chủ sinh từ khuôn mẫu pydantic): không khai lại ở đây.

export type HCN = { x: number; y: number; rong: number; sau: number };

export type Tang = {
  id: string;
  ten: string;
  cao_m: number;
  giong_tang?: string | null;
  ham?: boolean; // tầng hầm: dưới ±0.00, đứng đầu danh sách
  vat_lieu_tuong?: string | null;
};

export type Khoi = {
  id: string;
  hcn: HCN;
  tu_tang: string;
  den_tang: string;
  luoi_cot_m?: number | null;
  nhip_x_m?: number[] | null; // bề rộng từng gian (chùa, đình): cột đặt theo các nhịp này
  nhip_y_m?: number[] | null;
  cao_m?: number | null; // chiều cao, cốt nền riêng: chỉ khối một tầng đứng rời (nhà bảo vệ, nhà xe)
  nen_m?: number | null;
  thong_tang?: boolean; // lòng nhà xưởng: một không gian cao suốt các tầng của khối, không sàn bên trong
};

export type Phong = {
  id: string;
  ten: string;
  tang: string;
  loai: string;
  hcn: HCN;
  mo_thong?: string[];
  dt_yeu_cau_m2?: number | null; // diện tích người dùng nêu cho phòng này
  ho?: string | null; // phòng hở: kiểu lan can ở các cạnh giáp ngoài trời
};

export type Cua = {
  id: string;
  loai: "cua_so" | "cua_di";
  mau: string;
  phong: string;
  canh: string;
  cach_m?: number | null;
  rong_m: number;
  cao_m: number;
  be_cua_m?: number | null;
};

export type Cot = { id: string; x: number; y: number; tang: string; duong_kinh_m?: number; mau?: string };

export type BanCong = {
  id: string;
  ten: string;
  tang: string;
  hcn: HCN;
  lan_can?: string;
  canh_lan_can?: string[] | null;
  co_san?: boolean;
};

export type Mai = {
  id: string;
  hcn: HCN;
  tren_tang: string;
  doc_deg?: number;
  vuon_m?: number;
  kieu?: string; // "chop" | "bang" | "cong" | "ton"
  tuong_chan_m?: number;
  lan_can?: string; // mái bằng: "tuong" | "kinh"
  vuon?: boolean; // mái bằng: vườn trên mái
  chong_diem?: boolean; // mái cong: hai tầng mái, cổ diêm ở giữa
  lui_m?: number;
  co_diem_m?: number;
  cua_troi?: boolean; // mái tôn: cửa trời thông gió dọc nóc
  cua_troi_rong_m?: number;
  xa_go_m?: number;
};

export type Bac = { id: string; hcn: HCN; huong_xuong: string };
export type DocXe = { id: string; hcn: HCN; huong_xuong: string; tang: string };

/** Vách kính treo hay lam che nắng trên một mặt của khối; tu_tang/den_tang trống = theo khối. */
export type MatDung = { id: string; khoi: string; canh: string; tu_tang?: string | null; den_tang?: string | null };

export type VachKinh = MatDung & { o_rong_m?: number };
export type Lam = MatDung & { buoc_m?: number; sau_m?: number };

/** Cầu trục chạy dọc nhịp thứ `nhip` (đếm từ 1) của khối nhà xưởng. */
export type CauTruc = { id: string; khoi: string; nhip?: number; tai_trong_t?: number; cao_ray_m?: number };

export type BanThietKe = {
  loai_cong_trinh?: string; // vắng là nhà ở
  tieu_de: string;
  khu_dat: { rong_m: number; dai_m: number; cot_san_m?: number };
  phong_cach?: { goi?: string; vat_lieu?: Record<string, string> };
  tang: Tang[];
  khoi: Khoi[];
  phong: Phong[];
  cua?: Cua[];
  cot?: Cot[];
  ban_cong?: BanCong[];
  mai?: Mai[];
  bac?: Bac[];
  doc_xe?: DocXe[];
  vach_kinh?: VachKinh[];
  lam?: Lam[];
  cau_truc?: CauTruc[];
  gia_dinh?: string[];
};

export type FormField = {
  khoa: string;
  nhan: string;
  kieu: "so" | "chon" | "chu" | "bat" | "nhieu";
  don_vi?: string;
  buoc?: number;
  lon_hon?: number;
  toi_thieu?: number;
  nho_hon?: number;
  toi_da?: number;
  lua_chon?: [string, string][];
  lua_chon_theo?: Record<string, [string, string][]>;
  tham_chieu?: "tang" | "phong_cung_tang";
  trong?: string;
  goi_y?: string;
};

export type EditorForm = {
  muc: Record<string, { nhan: string; truong: FormField[] }>;
  phong_cach: {
    goi: [string, string][];
    vai_tro: Record<string, Record<string, string>>;
    nhan_vai_tro: Record<string, string>;
    vat_lieu: [string, string][];
    khung?: Record<string, string>; // gói → "btct" | "go" | "thep"
  };
  ten_loai_cua: Record<string, string>;
  ten_kieu_mai: Record<string, string>;
};

export type Finding = {
  muc: "loi" | "canh_bao" | "goi_y";
  ma: string;
  noi_dung: string;
  doi_tuong: string[];
  nhom_ten: string;
};

export type QuickCheck = {
  dem: { loi: number; canh_bao: number; goi_y: number };
  phat_hien: Finding[];
  moi: Finding[];
  het: Finding[];
  dung_duoc: boolean;
};

export type DesignState = {
  phien_ban: number | null;
  moi_nhat: number | null;
  ban_thiet_ke: BanThietKe | null;
  nhap: { tu_ban: number; luc: number; thay_doi: string[]; cu: boolean } | null;
  kiem_tra: QuickCheck | null;
  khoa: string | null;
};

export type DesignVersion = {
  so: number;
  luc: string;
  ai: string;
  noi_dung: string;
  ket_qua: string;
  da_giao: boolean;
  hien_tai: boolean;
  quay_lai_duoc: boolean;
};

export type LogTurn = { tieu_de: string; dong: { gio: string; cong_cu: string; tom_tat: string; loi: boolean }[] };
export type EditorData = { thiet_ke: DesignState; lich_su: DesignVersion[]; nhat_ky: LogTurn[] };

export type AgentSettingsData = {
  so_vong: number;
  diem_anh: number;
  gioi_han: { so_vong: [number, number]; diem_anh: [number, number] };
  mac_dinh: { so_vong: number; diem_anh: number };
  model: string;
  luot_hom_nay: number;
  viec_nang: number;
  luong_render: number;
};

/** Đúng dạng thao tác của công cụ sua_thiet_ke (máy chủ: apply_ops). */
export type EditOp =
  | { lam: "sua"; muc: string; id?: string; gia_tri: Record<string, unknown> }
  | { lam: "them"; muc: string; gia_tri: Record<string, unknown> }
  | { lam: "xoa"; muc: string; id?: string }
  | { lam: "thay"; muc: string; gia_tri: unknown };

/** Mục chung không có id trong bản thiết kế: khoá bắt đầu bằng "_" (id thật không bao giờ bắt đầu như vậy). */
export const SHARED_ITEMS = {
  _khu_dat: "khu_dat",
  _phong_cach: "phong_cach",
  _gia_dinh: "gia_dinh",
  _ket_cau: "ket_cau",
} as const;

/** Các mục là danh sách, mỗi phần tử có id. */
export const LIST_SECTIONS = [
  "tang", "khoi", "phong", "cua", "cot", "ban_cong", "mai", "bac", "doc_xe", "vach_kinh", "lam", "cau_truc",
] as const;
type ListSection = (typeof LIST_SECTIONS)[number];

/** Mục đang chọn: tên mục và dữ liệu của nó trong bản thiết kế. */
export type SelectedItem =
  | { [K in ListSection]: { muc: K; it: NonNullable<BanThietKe[K]>[number] } }[ListSection]
  | { muc: "khu_dat"; it: BanThietKe["khu_dat"] }
  | { muc: "phong_cach"; it: NonNullable<BanThietKe["phong_cach"]> }
  | { muc: "gia_dinh"; it: string[] }
  | { muc: "ket_cau"; it: null };
