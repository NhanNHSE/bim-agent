// Chế độ chuyên sâu (màn 5): kiểu dữ liệu bản thiết kế, cây cấu trúc, đọc và kiểm số, thao tác sửa gửi máy chủ.
// Nhãn tiếng Việt và giới hạn của ô nhập đến từ /api/khuon-mau (máy chủ sinh từ khuôn mẫu pydantic): không khai lại ở đây.
import { so } from "./so";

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
  thong_tang?: boolean; // lòng nhà xưởng: một không gian cao suốt các tầng của khối, không sàn bên trong
};
export type Phong = {
  id: string;
  ten: string;
  tang: string;
  loai: string;
  hcn: HCN;
  mo_thong?: string[];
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

export type Truong = {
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
export type KhuonMau = {
  muc: Record<string, { nhan: string; truong: Truong[] }>;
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

export type PhatHien = {
  muc: "loi" | "canh_bao" | "goi_y";
  ma: string;
  noi_dung: string;
  doi_tuong: string[];
  nhom_ten: string;
};
export type KiemNhanh = {
  dem: { loi: number; canh_bao: number; goi_y: number };
  phat_hien: PhatHien[];
  moi: PhatHien[];
  het: PhatHien[];
  dung_duoc: boolean;
};
export type ThietKe = {
  phien_ban: number | null;
  moi_nhat: number | null;
  ban_thiet_ke: BanThietKe | null;
  nhap: { tu_ban: number; luc: number; thay_doi: string[]; cu: boolean } | null;
  kiem_tra: KiemNhanh | null;
  khoa: string | null;
};
export type PhienBan = {
  so: number;
  luc: string;
  ai: string;
  noi_dung: string;
  ket_qua: string;
  da_giao: boolean;
  hien_tai: boolean;
  quay_lai_duoc: boolean;
};
export type LuotNhatKy = { tieu_de: string; dong: { gio: string; cong_cu: string; tom_tat: string; loi: boolean }[] };
export type ChuyenSauData = { thiet_ke: ThietKe; lich_su: PhienBan[]; nhat_ky: LuotNhatKy[] };
export type CaiDat = {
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
export type ThaoTac =
  | { lam: "sua"; muc: string; id?: string; gia_tri: Record<string, unknown> }
  | { lam: "them"; muc: string; gia_tri: Record<string, unknown> }
  | { lam: "xoa"; muc: string; id: string }
  | { lam: "thay"; muc: string; gia_tri: unknown[] };

/** Mục chung không có id trong bản thiết kế: khoá bắt đầu bằng "_" (id thật không bao giờ bắt đầu như vậy). */
export const MUC_CHUNG = {
  _khu_dat: "khu_dat",
  _phong_cach: "phong_cach",
  _gia_dinh: "gia_dinh",
  _ket_cau: "ket_cau",
} as const;
const DS = ["tang", "khoi", "phong", "cua", "cot", "ban_cong", "mai", "bac", "doc_xe", "vach_kinh", "lam", "cau_truc"] as const;
type MucDS = (typeof DS)[number];

export type NutCay = { khoa: string; nhan: string; phu?: string; con?: NutCay[]; lienKet?: string };

const m = (x: number) => `${so(x, 2)} m`;
const kichThuoc = (h: HCN) => `${so(h.rong, 2)} × ${so(h.sau, 2)} m`;

function nhanTu(kh: KhuonMau, muc: string, khoa: string, gt: string): string {
  const f = kh.muc[muc]?.truong.find((t) => t.khoa === khoa);
  return f?.lua_chon?.find(([v]) => v === gt)?.[1] ?? gt;
}

const thuong = (s: string) => (s ? s[0].toLocaleLowerCase("vi-VN") + s.slice(1) : s);

/** Id của tầng 1 (tầng đầu tiên không phải hầm, sàn ở ±0.00). */
export function tang1(bt: BanThietKe): string | undefined {
  return (bt.tang.find((t) => !t.ham) ?? bt.tang[0])?.id;
}

/** "tầng 1–2" theo thứ tự tầng trên mặt đất (người đọc nhớ số tầng hơn mã tầng); tầng hầm gọi theo tên. */
export function soTang(bt: BanThietKe, a: string, b?: string): string {
  const ham = bt.tang.filter((t) => t.ham).length;
  const so1 = (id: string) => bt.tang.findIndex((t) => t.id === id) - ham + 1;
  const ten = (id: string) => {
    const t = bt.tang.find((x) => x.id === id);
    return t?.ham ? thuong(t.ten) : `tầng ${so1(id)}`;
  };
  if (!b || a === b) return ten(a);
  const laHam = (id: string) => bt.tang.find((t) => t.id === id)?.ham;
  return laHam(a) || laHam(b) ? `${ten(a)}–${ten(b)}` : `tầng ${so1(a)}–${so1(b)}`;
}

/** "mặt trước · tầng 2–7": mặt nhà và các tầng vách kính / lam chạy qua (trống thì theo khối, bỏ tầng hầm). */
function matDung(x: MatDung, bt: BanThietKe, kh: KhuonMau, muc: string): string {
  const k = bt.khoi.find((v) => v.id === x.khoi);
  const order = bt.tang.map((t) => t.id);
  let a = x.tu_tang ?? k?.tu_tang;
  if (!x.tu_tang && k) a = bt.tang.slice(order.indexOf(k.tu_tang)).find((t) => !t.ham)?.id ?? k.tu_tang;
  const b = x.den_tang ?? k?.den_tang;
  const mat = `mặt ${thuong(nhanTu(kh, muc, "canh", x.canh)).replace(/ \(.*\)$/, "")}`;
  return a && b ? `${mat} · ${soTang(bt, a, b)}` : mat;
}

/** Cao độ sàn của tầng so với ±0.00 (tầng hầm âm). */
function caoDo(bt: BanThietKe, t: Tang): number {
  const duoi = bt.tang.slice(0, bt.tang.indexOf(t)).reduce((a, x) => a + x.cao_m, 0);
  return duoi - bt.tang.filter((x) => x.ham).reduce((a, x) => a + x.cao_m, 0);
}

export function tenCua(c: Cua, kh: KhuonMau): string {
  return `${kh.ten_loai_cua[c.loai] ?? "Cửa"} ${c.id}`;
}

export function tenMai(r: Mai, kh: KhuonMau): string {
  return `${kh.ten_kieu_mai[r.kieu ?? "chop"] ?? "Mái"} ${r.id}`;
}

function nutPhong(p: Phong, bt: BanThietKe, kh: KhuonMau): NutCay {
  const cua = (bt.cua ?? []).filter((c) => c.phong === p.id);
  return {
    khoa: p.id,
    nhan: p.ten,
    phu: `${so(p.hcn.rong * p.hcn.sau, 1)} m²`,
    con: cua.length ? cua.map((c) => ({ khoa: c.id, nhan: tenCua(c, kh), phu: `${so(c.rong_m, 2)} × ${m(c.cao_m)}` })) : undefined,
  };
}

const KHUNG: Record<string, string> = {
  btct: "khung bê tông cốt thép",
  go: "khung gỗ, cột tròn kê chân tảng",
  thep: "khung thép tiền chế, cột kèo chữ I",
};

const nhipCau = (c: CauTruc) => `khối ${c.khoi} · nhịp ${c.nhip ?? 1}`;

/** Cây cấu trúc như bản phác: khu đất, khối, tầng (phòng → cửa, ban công, cột), mái, bậc, rồi các mục chung. */
export function cayThietKe(bt: BanThietKe, kh: KhuonMau): NutCay[] {
  const out: NutCay[] = [{ khoa: "_khu_dat", nhan: "Khu đất", phu: `${so(bt.khu_dat.rong_m, 2)} × ${m(bt.khu_dat.dai_m)}` }];
  const khoi = bt.khoi.map((k) => {
    const gian = k.thong_tang ? " · thông tầng" : k.nhip_x_m?.length ? ` · ${k.nhip_x_m.length} gian` : "";
    return { khoa: k.id, nhan: `Khối ${k.id}`, phu: `${kichThuoc(k.hcn)}${gian} · ${soTang(bt, k.tu_tang, k.den_tang)}` };
  });
  if (khoi.length > 1) out.push({ khoa: "_khoi", nhan: "Khối nhà", phu: `${khoi.length} khối`, con: khoi });
  else out.push(...khoi);
  for (const t of bt.tang) {
    const phong = bt.phong.filter((p) => p.tang === t.id);
    const con: NutCay[] = [
      ...phong.map((p) => nutPhong(p, bt, kh)),
      ...(bt.ban_cong ?? []).filter((b) => b.tang === t.id).map((b) => ({ khoa: b.id, nhan: b.ten, phu: kichThuoc(b.hcn) })),
      ...(bt.cot ?? [])
        .filter((c) => c.tang === t.id)
        .map((c) => ({ khoa: c.id, nhan: `Cột ${c.id}`, phu: `Ø ${m(c.duong_kinh_m ?? 0.32)}${c.mau === "go" ? " · gỗ" : ""}` })),
    ];
    const mau = t.giong_tang ? bt.tang.find((x) => x.id === t.giong_tang) : undefined;
    const phu = mau ? `${m(t.cao_m)} · giống ${mau.ten.toLocaleLowerCase("vi-VN")}` : `${m(t.cao_m)} · ${phong.length} phòng`;
    out.push({ khoa: t.id, nhan: t.ten, phu, con: con.length ? con : undefined });
  }
  for (const r of bt.mai ?? []) {
    const mep = r.lan_can === "kinh" ? "lan can kính" : `tường chắn ${m(r.tuong_chan_m ?? 1.1)}`;
    const doc = `dốc ${so(r.doc_deg ?? 30, 1)}°${r.chong_diem ? " · chồng diêm" : ""}${r.kieu === "ton" && r.cua_troi ? " · cửa trời" : ""}`;
    const dang = r.kieu === "bang" ? `${mep}${r.vuon ? " · vườn" : ""}` : doc;
    out.push({ khoa: r.id, nhan: tenMai(r, kh), phu: `${dang} · trên ${soTang(bt, r.tren_tang)}` });
  }
  for (const b of bt.bac ?? []) out.push({ khoa: b.id, nhan: `Bậc tam cấp ${b.id}`, phu: kichThuoc(b.hcn) });
  for (const d of bt.doc_xe ?? []) out.push({ khoa: d.id, nhan: `Dốc xe ${d.id}`, phu: `${kichThuoc(d.hcn)} · xuống ${soTang(bt, d.tang)}` });
  for (const v of bt.vach_kinh ?? []) out.push({ khoa: v.id, nhan: `Vách kính ${v.id}`, phu: matDung(v, bt, kh, "vach_kinh") });
  for (const l of bt.lam ?? []) out.push({ khoa: l.id, nhan: `Lam che nắng ${l.id}`, phu: matDung(l, bt, kh, "lam") });
  for (const c of bt.cau_truc ?? []) out.push({ khoa: c.id, nhan: `Cầu trục ${c.id}`, phu: `${so(c.tai_trong_t ?? 5, 1)} tấn · ${nhipCau(c)}` });
  const goi = bt.phong_cach?.goi ?? "tan_co_dien";
  out.push(
    {
      khoa: "_ket_cau",
      nhan: "Kết cấu sơ bộ",
      phu: KHUNG[kh.phong_cach.khung?.[goi] ?? "btct"] ?? KHUNG.btct,
    },
    { khoa: "_phong_cach", nhan: "Phong cách", phu: thuong(kh.phong_cach.goi.find(([k]) => k === goi)?.[1] ?? goi) },
    { khoa: "_gia_dinh", nhan: "Điều agent tự quyết", phu: String((bt.gia_dinh ?? []).length) },
    { khoa: "_don_gia", nhan: "Bảng đơn giá", lienKet: "khoi-luong" },
  );
  return out;
}

/** Các nút phải mở để thấy mục đang chọn. */
export function toTien(khoa: string, bt: BanThietKe): string[] {
  const c = (bt.cua ?? []).find((x) => x.id === khoa);
  if (c) {
    const p = bt.phong.find((x) => x.id === c.phong);
    return p ? [p.tang, p.id] : [];
  }
  const p = bt.phong.find((x) => x.id === khoa) ?? (bt.ban_cong ?? []).find((x) => x.id === khoa) ?? (bt.cot ?? []).find((x) => x.id === khoa);
  if (p) return [p.tang];
  if (bt.khoi.length > 1 && bt.khoi.some((k) => k.id === khoa)) return ["_khoi"];
  return [];
}

export type Chon = { muc: string; it: unknown } | null;

/** Mục ứng với một khoá chọn: mục của danh sách (theo id) hoặc mục chung. */
export function timChon(khoa: string, bt: BanThietKe): Chon {
  if (khoa in MUC_CHUNG) {
    const muc = MUC_CHUNG[khoa as keyof typeof MUC_CHUNG];
    const it = muc === "khu_dat" ? bt.khu_dat : muc === "phong_cach" ? (bt.phong_cach ?? {}) : muc === "gia_dinh" ? (bt.gia_dinh ?? []) : null;
    return { muc, it };
  }
  for (const muc of DS) {
    const it = ((bt[muc] ?? []) as { id: string }[]).find((x) => x.id === khoa);
    if (it) return { muc, it };
  }
  return null;
}

/** Dòng phụ dưới tên mục: nằm ở đâu trong nhà. */
export function viTri(khoa: string, bt: BanThietKe, kh: KhuonMau): string {
  const tang = (id: string) => bt.tang.find((t) => t.id === id)?.ten ?? id;
  const c = (bt.cua ?? []).find((x) => x.id === khoa);
  if (c) {
    const p = bt.phong.find((x) => x.id === c.phong);
    return [p && tang(p.tang), p?.ten, `cạnh ${thuong(nhanTu(kh, "cua", "canh", c.canh))}`].filter(Boolean).join(" · ");
  }
  const p = bt.phong.find((x) => x.id === khoa);
  if (p) return `${tang(p.tang)} · ${thuong(nhanTu(kh, "phong", "loai", p.loai))} · ${so(p.hcn.rong * p.hcn.sau, 1)} m²`;
  const b = (bt.ban_cong ?? []).find((x) => x.id === khoa) ?? (bt.cot ?? []).find((x) => x.id === khoa);
  if (b) return tang(b.tang);
  const r = (bt.mai ?? []).find((x) => x.id === khoa);
  if (r) return `Đặt trên ${soTang(bt, r.tren_tang)}`;
  const d = (bt.doc_xe ?? []).find((x) => x.id === khoa);
  if (d) return `Từ sân xuống ${soTang(bt, d.tang)}`;
  const v = (bt.vach_kinh ?? []).find((x) => x.id === khoa);
  if (v) return `Khối ${v.khoi} · ${matDung(v, bt, kh, "vach_kinh")}`;
  const l = (bt.lam ?? []).find((x) => x.id === khoa);
  if (l) return `Khối ${l.khoi} · ${matDung(l, bt, kh, "lam")}`;
  const ct = (bt.cau_truc ?? []).find((x) => x.id === khoa);
  if (ct) return `Chạy dọc ${nhipCau(ct)} · ray cao ${m(ct.cao_ray_m ?? 7)}`;
  const k = bt.khoi.find((x) => x.id === khoa);
  if (k) return `Từ ${soTang(bt, k.tu_tang, k.den_tang)}`;
  const t = bt.tang.find((x) => x.id === khoa);
  if (t) return `Sàn ở cao độ ${so(caoDo(bt, t), 2)} m`;
  return "";
}

/** Cấu kiện bấm trong hình 3D (mã IFC) → mục sửa được: cửa, phòng… là chính nó; phào, lan can, sàn ban công về mục
 * sinh ra nó; tường và sàn về tầng; cột, dầm, móng của khung về "Kết cấu sơ bộ". Không đoán được thì null. */
/** Cấu kiện ở tầng điển hình mang id "<id gốc>~<id tầng>" (vd "P2-ngu~T5", "BC~T5-SAN"): bỏ phần "~<id tầng>". */
export function boBanSao(id: string, bt: BanThietKe): string {
  for (const t of bt.tang) {
    const k = `~${t.id}`;
    const i = id.indexOf(k);
    if (i > 0 && (i + k.length === id.length || id[i + k.length] === "-")) return id.slice(0, i) + id.slice(i + k.length);
  }
  return id;
}

export function mucTuCauKien(id: string, bt: BanThietKe): string | null {
  id = boBanSao(id, bt);
  const co = (k: string) => timChon(k, bt) !== null && !(k in MUC_CHUNG);
  if (co(id)) return id;
  // mái tôn: tôn đầu hồi, kèo, xà gồ, cột cửa trời "<mái>-HOI1", "<mái>-KEO03"…; cầu trục: dầm ray, vai cột
  for (const re of [/^CHI-(.+)$/, /^CT-(.+)$/, /^TM-(.+)$/, /^(.+)-(?:SAN|LAT|LC|PHAO|TC|CO|BON)$/,
    /^(.+)-(?:HOI|KEO|XG|CT)\d+$/, /^(.+)-(?:DR|VC)\d+$/]) {
    const g = id.match(re)?.[1];
    if (g && co(g)) return g;
  }
  // vách kính treo: "<vách>-<tầng>", đố và tấm kính "<vách>-<tầng>-K001"
  const vach = id.replace(/-[DNKB]\d{3}$/, "");
  for (const t of bt.tang) {
    const g = vach.endsWith(`-${t.id}`) ? vach.slice(0, -t.id.length - 1) : "";
    if (g && (bt.vach_kinh ?? []).some((v) => v.id === g)) return g;
  }
  for (const re of [/^(.+)-(?:T[NT]|OT)\d+$/, /^SAN-(.+)-\d+$/, /^NEN-(.+)-\d+$/, /^PHAO-(.+)$/]) {
    const g = id.match(re)?.[1];
    if (g && bt.tang.some((t) => t.id === g)) return g;
  }
  if (/^NEN-\d+$/.test(id)) return tang1(bt) ?? null;
  if (/^(C-\d+(-.+)?|D-.+-\d+|GM-\d+|M-C-\d+|XGT\d+)$/.test(id)) return "_ket_cau";
  return null;
}

/** "1,6" hay "1.6" → 1.6; ô trống → null; không phải số → undefined. */
export function docSo(s: string): number | null | undefined {
  const t = s.trim().replace(",", ".");
  if (!t) return null;
  if (!/^-?\d+(\.\d+)?$/.test(t)) return undefined;
  return Number(t);
}

const voiDonVi = (x: number, dv?: string) => (dv ? `${so(x, 3)}${dv === "°" ? "" : " "}${dv}` : so(x, 3));

/** Lời báo khi số vượt giới hạn của khuôn mẫu, hoặc null nếu được. */
export function kiemSo(v: number, f: Truong): string | null {
  if (f.lon_hon !== undefined && !(v > f.lon_hon)) return `Phải lớn hơn ${voiDonVi(f.lon_hon, f.don_vi)}`;
  if (f.toi_thieu !== undefined && v < f.toi_thieu) return `Ít nhất ${voiDonVi(f.toi_thieu, f.don_vi)}`;
  if (f.nho_hon !== undefined && !(v < f.nho_hon)) return `Phải nhỏ hơn ${voiDonVi(f.nho_hon, f.don_vi)}`;
  if (f.toi_da !== undefined && v > f.toi_da) return `Tối đa ${voiDonVi(f.toi_da, f.don_vi)}`;
  return null;
}

/** Giá trị của trường (khoá có thể lồng: "hcn.rong", "vat_lieu.mai"). */
export function docTruong(it: unknown, khoa: string): unknown {
  let v: unknown = it;
  for (const k of khoa.split(".")) v = v && typeof v === "object" ? (v as Record<string, unknown>)[k] : undefined;
  return v;
}

/** Một thao tác "sua" đúng dạng công cụ sua_thiet_ke của agent; null = xoá trường (về mặc định). */
export function opSua(muc: string, id: string | undefined, khoa: string, v: unknown): ThaoTac {
  const keys = khoa.split(".");
  let gia_tri: Record<string, unknown> = { [keys[keys.length - 1]]: v };
  for (const k of keys.slice(0, -1).reverse()) gia_tri = { [k]: gia_tri };
  return id === undefined ? { lam: "sua", muc, gia_tri } : { lam: "sua", muc, id, gia_tri };
}

/** Các cửa khác cùng kiểu với cửa này (cùng loại, mẫu, kích thước) trên cùng tầng: để sửa một lần cho cả dãy. */
export function cuaCungKieu(bt: BanThietKe, c: Cua): Cua[] {
  const tang = (x: Cua) => bt.phong.find((p) => p.id === x.phong)?.tang;
  return (bt.cua ?? []).filter(
    (x) => x.id !== c.id && x.loai === c.loai && x.mau === c.mau && x.rong_m === c.rong_m && x.cao_m === c.cao_m && tang(x) === tang(c),
  );
}

export function laMucDS(muc: string): muc is MucDS {
  return (DS as readonly string[]).includes(muc);
}
