// Thêm, xoá, nhân bản, chia, gộp mục của bản thiết kế ở chế độ chuyên sâu. Hàm thuần: đọc bản thiết kế, trả một lô
// thao tác (đúng dạng máy chủ nhận) và mục nên chọn sau đó; không làm được thì trả lời giải thích.
//
// Phòng của một tầng lát kín mặt bằng nên không "thêm phòng" vào chỗ đã kín: phòng mới sinh ra bằng cách chia đôi một
// phòng, và bỏ phòng thì gộp vào phòng bên cạnh. Kiểm tra nhanh của máy chủ vẫn là nơi quyết định đúng sai.
import { soTang, tang1, timChon, type BanCong, type BanThietKe, type Cua, type HCN, type Khoi, type Phong, type ThaoTac } from "./thiet-ke";

export type KetQua = { ops: ThaoTac[]; chon: string } | { loi: string };
export type HanhDong = { nhan: string; lam: () => KetQua; xoa?: boolean };

export type Canh = "truoc" | "sau" | "trai" | "phai";
export type Doan = [number, number];
export const CANH: Canh[] = ["truoc", "sau", "trai", "phai"];
const DOI: Record<Canh, Canh> = { truoc: "sau", sau: "truoc", trai: "phai", phai: "trai" };
const TEN_CANH: Record<Canh, string> = { truoc: "phía trước", sau: "phía sau", trai: "bên trái", phai: "bên phải" };
const E = 1e-6;
export const HO_CUA = 0.2; // khoảng tường tối thiểu giữa cửa mới và góc phòng, tường ngăn, cửa khác
export const HO_GOC = 0.4; // tường ngoài: chừa thêm bề dày tường ở góc nhà

export const tron = (x: number) => Math.round(x * 1000) / 1000;
export const tron5 = (x: number) => tron(Math.round(x * 20) / 20);
export const ngang = (c: string) => c === "truoc" || c === "sau";
export const dai = (h: HCN, c: string) => (ngang(c) ? h.rong : h.sau);
/** Toạ độ đường thẳng chứa cạnh, và đầu nhỏ của cạnh trên trục dọc theo nó. */
export const duong = (h: HCN, c: string) => (c === "truoc" ? h.y : c === "sau" ? h.y + h.sau : c === "trai" ? h.x : h.x + h.rong);
export const dau = (h: HCN, c: string) => (ngang(c) ? h.x : h.y);
export const tamCua = (c: Cua, h: HCN) => c.cach_m ?? dai(h, c.canh) / 2;
const chong = (a: HCN, b: HCN) =>
  a.x < b.x + b.rong - E && b.x < a.x + a.rong - E && a.y < b.y + b.sau - E && b.y < a.y + a.sau - E;
const trongLo = (h: HCN, bt: BanThietKe) =>
  h.x >= -E && h.y >= -E && h.x + h.rong <= bt.khu_dat.rong_m + E && h.y + h.sau <= bt.khu_dat.dai_m + E;
const trong = (a: HCN, b: HCN) =>
  a.x >= b.x - E && a.y >= b.y - E && a.x + a.rong <= b.x + b.rong + E && a.y + a.sau <= b.y + b.sau + E;

export const viTriTang = (bt: BanThietKe, id: string) => bt.tang.findIndex((t) => t.id === id);
export const coO = (k: Khoi, i: number, bt: BanThietKe) => viTriTang(bt, k.tu_tang) <= i && i <= viTriTang(bt, k.den_tang);
export const phongCua = (bt: BanThietKe, c: Cua) => bt.phong.find((p) => p.id === c.phong);

const DS_ID = ["tang", "khoi", "phong", "cua", "cot", "ban_cong", "mai", "bac", "doc_xe", "vach_kinh", "lam", "cau_truc"] as const;
/** Sinh mã mới theo mã có sẵn: "W-07" → "W-08", "BC" → "BC-2"; không trùng mã nào trong bản, kể cả mã vừa sinh. */
export function sinhMa(bt: BanThietKe): (goc: string) => string {
  const co = new Set<string>(DS_ID.flatMap((m) => ((bt[m] ?? []) as { id: string }[]).map((x) => x.id)));
  return (goc) => {
    const m = goc.match(/^(.*?)(\d+)$/);
    const than = (m ? m[1] : `${goc}-`).slice(0, 34);
    let n = m ? Number(m[2]) + 1 : 2;
    const ma = () => `${than}${String(n).padStart(m ? m[2].length : 1, "0")}`;
    while (co.has(ma())) n++;
    co.add(ma());
    return ma();
  };
}

const them = (muc: string, x: object): Extract<ThaoTac, { lam: "them" }> => ({ lam: "them", muc, gia_tri: x as Record<string, unknown> });
const xoa = (muc: string, id: string): ThaoTac => ({ lam: "xoa", muc, id });
const sua = (muc: string, id: string, x: Record<string, unknown>): ThaoTac => ({ lam: "sua", muc, id, gia_tri: x });

/** Tên không trùng trong danh sách: "Phòng ngủ 2" → "Phòng ngủ 3". */
function tenMoi(ten: string, co: string[]): string {
  const m = ten.match(/^(.*?)\s+(\d+)$/);
  const goc = m ? m[1] : ten;
  let n = m ? Number(m[2]) + 1 : 2;
  while (co.includes(`${goc} ${n}`)) n++;
  return `${goc} ${n}`;
}

// ───────────────────────── cửa ─────────────────────────

/** Phần chung (theo toạ độ dọc cạnh) giữa một cạnh của hình h và cạnh đối của hình o; null nếu không giáp nhau. */
export function giap(h: HCN, c: Canh, o: HCN): Doan | null {
  if (Math.abs(duong(h, c) - duong(o, DOI[c])) > 1e-3) return null;
  const a = Math.max(dau(h, c), dau(o, c));
  const b = Math.min(dau(h, c) + dai(h, c), dau(o, c) + dai(o, c));
  return b - a > 1e-3 ? [a, b] : null;
}

export function tru(ds: Doan[], [a, b]: Doan): Doan[] {
  return ds.flatMap(([x, y]) => [[x, Math.min(y, a)], [Math.max(x, b), y]] as Doan[]).filter(([x, y]) => y - x > E);
}

/** Đoạn của một cửa trên trục dọc theo tường, hoặc null nếu cửa không nằm trên đường thẳng đó. */
export function doanTrenDuong(bt: BanThietKe, c: Cua, tang: string, doc: boolean, line: number): Doan | null {
  const p = phongCua(bt, c);
  if (!p || p.tang !== tang || ngang(c.canh) !== doc || Math.abs(duong(p.hcn, c.canh) - line) > 1e-3) return null;
  const tam = dau(p.hcn, c.canh) + tamCua(c, p.hcn);
  return [tam - c.rong_m / 2, tam + c.rong_m / 2];
}

/** Các đoạn tường còn trống trên một cạnh của phòng: tường ngoài (ngoai = true) hoặc tường ngăn với phòng khác.
 * Cửa đi ra ngoài ở tầng trên chỉ đặt chỗ có ban công, sân thượng phía bên kia. */
export function doanTrong(bt: BanThietKe, p: Phong, c: Canh, loai: Cua["loai"], ngoai: boolean): Doan[] {
  const h = p.hcn;
  const canh: Doan = [dau(h, c), dau(h, c) + dai(h, c)];
  const ben = bt.phong.filter((q) => q.tang === p.tang && q.id !== p.id).map((q) => ({ q, d: giap(h, c, q.hcn) }));
  const kin = ben.filter((x): x is { q: Phong; d: Doan } => x.d !== null);
  let ds: Doan[];
  if (ngoai) {
    if (p.ho) return []; // cạnh hở ra ngoài trời không có tường
    ds = kin.reduce<Doan[]>((acc, x) => tru(acc, x.d), [canh]);
    const i = viTriTang(bt, p.tang);
    for (const v of bt.vach_kinh ?? []) {
      const k = bt.khoi.find((x) => x.id === v.khoi);
      if (!k || v.canh !== c || Math.abs(duong(k.hcn, c) - duong(h, c)) > 1e-3) continue;
      const a = viTriTang(bt, v.tu_tang ?? k.tu_tang);
      const b = viTriTang(bt, v.den_tang ?? k.den_tang);
      if (a <= i && i <= b) ds = tru(ds, [dau(k.hcn, c), dau(k.hcn, c) + dai(k.hcn, c)]);
    }
    if (loai === "cua_di" && p.tang !== tang1(bt)) {
      const bc = (bt.ban_cong ?? []).filter((b) => b.tang === p.tang).map((b) => giap(h, c, b.hcn));
      ds = bc.flatMap((d) => (d ? ds.map(([x, y]): Doan => [Math.max(x, d[0]), Math.min(y, d[1])]) : [])).filter(([x, y]) => y - x > E);
    }
  } else {
    ds = kin
      .filter(({ q }) => !(p.mo_thong ?? []).includes(q.id) && !(q.mo_thong ?? []).includes(p.id))
      .map(({ d }) => d);
  }
  for (const x of bt.cua ?? []) {
    const d = doanTrenDuong(bt, x, p.tang, ngang(c), duong(h, c));
    if (d) ds = tru(ds, d);
  }
  return ds;
}

/** Chỗ đặt cửa rộng w trên cạnh: tâm (cách đầu cạnh) ở giữa đoạn trống dài nhất; null nếu không đoạn nào đủ dài. */
function choDat(bt: BanThietKe, p: Phong, c: Canh, loai: Cua["loai"], w: number, ngoai: boolean): { tam: number; du: number } | null {
  const [a, b] = doanTrong(bt, p, c, loai, ngoai).reduce<Doan>((m, d) => (d[1] - d[0] > m[1] - m[0] ? d : m), [0, 0]);
  if (b - a < w + 2 * (ngoai ? HO_GOC : HO_CUA) - E) return null;
  return { tam: tron5((a + b) / 2 - dau(p.hcn, c)), du: b - a };
}

export const laCuaNgoai = (bt: BanThietKe, c: Cua): boolean => {
  const p = phongCua(bt, c);
  if (!p) return false;
  const t = dau(p.hcn, c.canh) + tamCua(c, p.hcn);
  return !bt.phong.some((q) => {
    const d = q.tang === p.tang && q.id !== p.id ? giap(p.hcn, c.canh as Canh, q.hcn) : null;
    return d !== null && d[0] <= t && t <= d[1];
  });
};

/** Kiểu cửa hay gặp nhất trong nhà (cùng mẫu, cùng cỡ) để cửa mới hợp với các cửa đang có. */
function cuaPhoBien(ds: Cua[], macDinh: Pick<Cua, "mau" | "rong_m" | "cao_m">): Pick<Cua, "id" | "mau" | "rong_m" | "cao_m" | "be_cua_m"> {
  const dem = new Map<string, { n: number; c: Cua }>();
  for (const c of ds) {
    const k = `${c.mau}|${c.rong_m}|${c.cao_m}|${c.be_cua_m ?? ""}`;
    const x = dem.get(k);
    if (x) x.n++;
    else dem.set(k, { n: 1, c });
  }
  const top = [...dem.values()].sort((a, b) => b.n - a.n)[0];
  return top ? top.c : { id: "", ...macDinh };
}

function mauCua(bt: BanThietKe, loai: Cua["loai"], tang: string) {
  const ds = (bt.cua ?? []).filter((c) => c.loai === loai && !["cuon", "thang_may", "mat_kinh"].includes(c.mau));
  const cungTang = ds.filter((c) => phongCua(bt, c)?.tang === tang);
  if (loai === "cua_so") return cuaPhoBien(cungTang.length ? cungTang : ds, { mau: "chu_nhat", rong_m: 1.2, cao_m: 1.4 });
  const trongNha = ds.filter((c) => !laCuaNgoai(bt, c));
  return cuaPhoBien(trongNha.length ? trongNha : [], { mau: "go", rong_m: 0.9, cao_m: 2.2 });
}

function cuaMoi(bt: BanThietKe, loai: Cua["loai"], p: Phong, canh: Canh, tam: number, rong: number, ma: (g: string) => string, goc = p.id): Cua {
  const m = mauCua(bt, loai, p.tang);
  // mã nối theo cửa cùng loại của chính phòng đó ("W1-bep-2" → "W1-bep-3"), phòng chưa có thì theo cửa mẫu
  const cungPhong = (bt.cua ?? []).filter((x) => x.phong === goc && x.loai === loai).at(-1);
  const id = ma(cungPhong?.id ?? (m.id || (loai === "cua_so" ? "W0" : "D0")));
  const c: Cua = { id, loai, mau: m.mau, phong: p.id, canh, cach_m: tam, rong_m: rong, cao_m: m.cao_m };
  if (m.be_cua_m != null) c.be_cua_m = m.be_cua_m;
  // chừa sàn và dầm phía trên: tầng thấp hơn tầng của cửa mẫu thì cửa thấp lại
  const tranCua = (bt.tang.find((t) => t.id === p.tang)?.cao_m ?? 3.3) - 0.6 - (c.be_cua_m ?? (loai === "cua_so" ? 0.9 : 0));
  if (c.cao_m > tranCua) c.cao_m = tron5(Math.max(0.6, tranCua));
  return c;
}

export function themCua(bt: BanThietKe, p: Phong, loai: Cua["loai"]): KetQua {
  const t = bt.tang.find((x) => x.id === p.tang);
  if (loai === "cua_so" && t?.ham) return { loi: "Tầng hầm nằm dưới đất nên không đặt cửa sổ." };
  const chuan = mauCua(bt, loai, p.tang).rong_m;
  // cửa sổ ra ngoài trời; cửa đi sang phòng bên trước, không được thì ra ngoài ở tầng 1
  const kieu = loai === "cua_so" ? [true] : p.tang === tang1(bt) ? [false, true] : [false];
  for (const w of [chuan, loai === "cua_so" ? 0.6 : 0.8].filter((x, i) => i === 0 || x < chuan))
    for (const ngoai of kieu) {
      const cho = CANH.map((c) => ({ c, d: choDat(bt, p, c, loai, w, ngoai) })).filter((x) => x.d !== null);
      const tot = cho.sort((a, b) => b.d!.du - a.d!.du)[0];
      if (tot) {
        const c = cuaMoi(bt, loai, p, tot.c, tot.d!.tam, w, sinhMa(bt));
        return { ops: [them("cua", c)], chon: c.id };
      }
    }
  return {
    loi:
      loai === "cua_so"
        ? "Phòng này không còn đoạn tường ngoài nào đủ chỗ cho cửa sổ."
        : "Phòng này không còn đoạn tường nào đủ chỗ cho cửa đi.",
  };
}

export function saoCua(bt: BanThietKe, c: Cua): KetQua {
  const p = phongCua(bt, c);
  if (!p) return { loi: "Cửa này không thuộc phòng nào." };
  const d = choDat(bt, p, c.canh as Canh, c.loai, c.rong_m, laCuaNgoai(bt, c));
  if (!d) return { loi: `Tường ${TEN_CANH[c.canh as Canh]} của ${p.ten} không còn chỗ cho một cửa nữa cùng cỡ.` };
  const moi = { ...c, id: sinhMa(bt)(c.id), cach_m: d.tam };
  return { ops: [them("cua", moi)], chon: moi.id };
}

/** Bậc tam cấp trước một cửa đi ra ngoài ở tầng 1; cửa ra sảnh thì bậc đặt ở mép ngoài sảnh. */
export function themBac(bt: BanThietKe, c: Cua): KetQua {
  const p = phongCua(bt, c)!;
  const canh = c.canh as Canh;
  const tam = dau(p.hcn, canh) + tamCua(c, p.hcn);
  const w = tron(Math.max(1.2, c.rong_m + 0.6));
  let line = duong(p.hcn, canh);
  const ra = canh === "truoc" || canh === "trai" ? -1 : 1;
  for (const b of (bt.ban_cong ?? []).filter((x) => x.tang === p.tang)) {
    const quaTam = dau(b.hcn, canh) <= tam && tam <= dau(b.hcn, canh) + dai(b.hcn, canh);
    if (quaTam && Math.abs(duong(b.hcn, DOI[canh]) - line) < 1e-3) line = duong(b.hcn, canh);
  }
  const s = 0.9;
  const a = tron(tam - w / 2);
  const sat = tron(ra < 0 ? line - s : line);
  const hcn: HCN = ngang(canh) ? { x: a, y: sat, rong: w, sau: s } : { x: sat, y: a, rong: s, sau: w };
  if ((bt.bac ?? []).some((b) => chong(b.hcn, hcn))) return { loi: "Trước cửa này đã có bậc tam cấp." };
  if (!trongLo(hcn, bt)) return { loi: "Trước cửa này không đủ đất trong lô để làm bậc." };
  const id = sinhMa(bt)((bt.bac ?? [])[0]?.id ?? "BAC0");
  return { ops: [them("bac", { id, hcn, huong_xuong: canh })], chon: id };
}

// ───────────────────────── phòng ─────────────────────────

const CO_GIAP = (a: HCN, b: HCN) => CANH.some((c) => giap(a, c, b) !== null);

/** Chia đôi phòng theo cạnh dài, kèm cửa đi thông hai nửa. Cửa sẵn có theo nửa chứa nó. */
export function chiaPhong(bt: BanThietKe, p: Phong): KetQua {
  if (p.loai === "thang" || p.loai === "thang_may") return { loi: "Không chia được cầu thang, thang máy." };
  const h = p.hcn;
  const theoX = h.rong >= h.sau;
  const L = theoX ? h.rong : h.sau;
  if (L < 2.4 - E) return { loi: "Phòng quá nhỏ để chia đôi: mỗi nửa cần rộng ít nhất 1,2 m." };
  const goc = theoX ? h.x : h.y;
  // tường mới không được cắt ngang cửa nào ở hai cạnh nó chạm vào (kể cả cửa khai ở phòng bên)
  const chan: Doan[] = [];
  for (const c of (theoX ? ["truoc", "sau"] : ["trai", "phai"]) as Canh[])
    for (const x of bt.cua ?? []) {
      const d = doanTrenDuong(bt, x, p.tang, theoX, duong(h, c));
      if (d) chan.push([d[0] - goc - 0.15, d[1] - goc + 0.15]);
    }
  const vuong = (v: number) => chan.some(([a, b]) => a < v - E && v + E < b);
  let cat = tron5(L / 2);
  for (let k = 1; vuong(cat) && k * 0.05 <= L * 0.25; k++)
    cat = [tron5(L / 2 - k * 0.05), tron5(L / 2 + k * 0.05)].find((v) => v >= 1.2 && L - v >= 1.2 && !vuong(v)) ?? cat;
  if (vuong(cat)) return { loi: "Chỗ nào chia cũng cắt ngang một cửa. Dời hoặc bỏ bớt cửa rồi chia lại." };

  const A: HCN = theoX ? { ...h, rong: cat } : { ...h, sau: cat };
  const B: HCN = theoX ? { ...h, x: tron(h.x + cat), rong: tron(h.rong - cat) } : { ...h, y: tron(h.y + cat), sau: tron(h.sau - cat) };
  const ma = sinhMa(bt);
  const { dt_yeu_cau_m2: _, ...khung } = p as Phong & { dt_yeu_cau_m2?: number }; // diện tích yêu cầu ở lại phòng cũ
  const moi: Phong = { ...khung, id: ma(p.id), ten: tenMoi(p.ten, bt.phong.map((q) => q.ten)), hcn: B, mo_thong: [] };
  const ops: ThaoTac[] = [];

  // phòng đang mở thông với phòng này: nối tiếp với nửa còn giáp nó
  let cu = [...(p.mo_thong ?? [])];
  const noi = bt.phong.filter((q) => cu.includes(q.id) || (q.mo_thong ?? []).includes(p.id));
  for (const q of noi) {
    if (!CO_GIAP(q.hcn, B)) continue;
    const conA = CO_GIAP(q.hcn, A);
    if (!conA) cu = cu.filter((x) => x !== q.id);
    moi.mo_thong!.push(q.id);
    ops.push(sua("phong", q.id, { mo_thong: [...(q.mo_thong ?? []).filter((x) => conA || x !== p.id), moi.id] }));
  }
  if (p.ho) {
    cu.push(moi.id); // hành lang hở: hai nửa vẫn thông nhau, không xây tường ngăn
    moi.mo_thong!.push(p.id);
  }
  const suaCu: Record<string, unknown> = { hcn: A };
  if (cu.length || p.mo_thong) suaCu.mo_thong = cu;
  ops.unshift(sua("phong", p.id, suaCu), them("phong", moi));

  const xa: Canh = theoX ? "phai" : "sau";
  for (const c of (bt.cua ?? []).filter((x) => x.phong === p.id)) {
    const tam = tamCua(c, h);
    if (c.canh === xa) ops.push(sua("cua", c.id, { phong: moi.id }));
    else if (ngang(c.canh) === theoX) {
      if (tam > cat) ops.push(sua("cua", c.id, { phong: moi.id, cach_m: tron(tam - cat) }));
      else if (c.cach_m == null) ops.push(sua("cua", c.id, { cach_m: tron(tam) }));
    }
  }
  if (!p.ho) {
    const rongTuong = theoX ? h.sau : h.rong;
    const w = Math.min(mauCua(bt, "cua_di", p.tang).rong_m, 1.2, tron5(rongTuong - 2 * HO_CUA));
    if (w >= 0.7) ops.push(them("cua", cuaMoi(bt, "cua_di", moi, DOI[xa], tron(rongTuong / 2), w, ma, p.id)));
  }
  return { ops, chon: moi.id };
}

/** Các phòng cùng tầng chung trọn một cạnh với phòng này: gộp vào thì vẫn là hình chữ nhật. Không nới buồng thang. */
export function phongGopDuoc(bt: BanThietKe, p: Phong): Phong[] {
  const thang = ["thang", "thang_may"];
  return bt.phong.filter(
    (q) => q.tang === p.tang && q.id !== p.id && !thang.includes(q.loai) && canhChung(p.hcn, q.hcn) !== null,
  );
}

function canhChung(a: HCN, b: HCN): Canh | null {
  return (
    CANH.find((c) => {
      const d = giap(a, c, b);
      return d !== null && Math.abs(dai(a, c) - dai(b, c)) < 1e-3 && Math.abs(d[1] - d[0] - dai(a, c)) < 1e-3;
    }) ?? null
  );
}

/** Bỏ phòng p, phòng q nới ra nhận chỗ của nó. Cửa ở tường giữa hai phòng bỏ đi; cửa khác của p chuyển sang q. */
export function gopPhong(bt: BanThietKe, p: Phong, q: Phong): KetQua {
  const c = canhChung(p.hcn, q.hcn);
  if (!c) return { loi: `${p.ten} và ${q.ten} không chung trọn một cạnh nên không gộp được.` };
  const x = Math.min(p.hcn.x, q.hcn.x);
  const y = Math.min(p.hcn.y, q.hcn.y);
  const h: HCN = {
    x,
    y,
    rong: tron(Math.max(p.hcn.x + p.hcn.rong, q.hcn.x + q.hcn.rong) - x),
    sau: tron(Math.max(p.hcn.y + p.hcn.sau, q.hcn.y + q.hcn.sau) - y),
  };
  const ops: ThaoTac[] = [];
  const cuaP = bt.phong.filter((r) => r.id !== q.id && r.id !== p.id && ((p.mo_thong ?? []).includes(r.id) || (r.mo_thong ?? []).includes(p.id)));
  // phòng sau khi gộp mở thông với mọi phòng p hoặc q đang mở thông: tường giữa chúng mất, cửa trên đó bỏ theo
  const cuaQ = bt.phong.filter((r) => r.id !== p.id && ((q.mo_thong ?? []).includes(r.id) || (r.mo_thong ?? []).includes(q.id)));
  const hetTuong = (d: Cua): boolean =>
    [...cuaP, ...cuaQ].some((r) => {
      const nha = [p, q, r].find((x) => x.id === d.phong);
      if (!nha) return false;
      return (nha === r ? [p, q] : [r]).some((kia) => {
        const g = giap(nha.hcn, d.canh as Canh, kia.hcn);
        const t = dau(nha.hcn, d.canh) + tamCua(d, nha.hcn);
        return g !== null && g[0] <= t && t <= g[1];
      });
    });
  for (const d of (bt.cua ?? []).filter((k) => k.phong !== p.id && k.phong !== q.id && hetTuong(k))) ops.push(xoa("cua", d.id));
  for (const d of (bt.cua ?? []).filter((k) => k.phong === p.id || k.phong === q.id)) {
    const cu = d.phong === p.id ? p : q;
    if (d.canh === (cu === p ? c : DOI[c]) || hetTuong(d)) {
      ops.push(xoa("cua", d.id));
      continue;
    }
    const doi: Record<string, unknown> = cu === p ? { phong: q.id } : {};
    if (ngang(d.canh) !== ngang(c)) {
      const tam = tron(dau(cu.hcn, d.canh) + tamCua(d, cu.hcn) - dau(h, d.canh));
      if (tam !== d.cach_m) doi.cach_m = tam;
    }
    if (Object.keys(doi).length) ops.push(sua("cua", d.id, doi));
  }
  const noi = [...new Set([...(q.mo_thong ?? []), ...cuaP.map((r) => r.id)])].filter((r) => r !== p.id);
  for (const r of cuaP) ops.push(sua("phong", r.id, { mo_thong: [...new Set((r.mo_thong ?? []).map((v) => (v === p.id ? q.id : v)).concat(q.id))] }));
  ops.push(sua("phong", q.id, noi.length || q.mo_thong ? { hcn: h, mo_thong: noi } : { hcn: h }), xoa("phong", p.id));
  return { ops, chon: q.id };
}

function xoaPhongOps(bt: BanThietKe, bo: Phong[]): ThaoTac[] {
  const ids = new Set(bo.map((p) => p.id));
  return [
    ...(bt.cua ?? []).filter((c) => ids.has(c.phong)).map((c) => xoa("cua", c.id)),
    ...bt.phong
      .filter((q) => !ids.has(q.id) && (q.mo_thong ?? []).some((x) => ids.has(x)))
      .map((q) => sua("phong", q.id, { mo_thong: q.mo_thong!.filter((x) => !ids.has(x)) })),
    ...bo.map((p) => xoa("phong", p.id)),
  ];
}

export function xoaPhong(bt: BanThietKe, p: Phong): KetQua {
  if (bt.phong.length === 1) return { loi: "Nhà phải còn ít nhất một phòng." };
  return { ops: xoaPhongOps(bt, [p]), chon: p.tang };
}

// ───────────────────────── tầng, khối ─────────────────────────

/** Thêm một tầng ngay trên tầng này, chép phòng, cửa, ban công, cột. Khối và mái đang dừng ở tầng này nâng lên theo. */
export function saoTang(bt: BanThietKe, id: string): KetQua {
  const i = viTriTang(bt, id);
  const t = bt.tang[i];
  if (t.ham) return { loi: "Chưa nhân bản được tầng hầm." };
  const ma = sinhMa(bt);
  const moi = { ...t, id: ma(t.id), ten: tenMoi(t.ten, bt.tang.map((x) => x.ten)) };
  const ops: ThaoTac[] = [{ lam: "thay", muc: "tang", gia_tri: [...bt.tang.slice(0, i + 1), moi, ...bt.tang.slice(i + 1)] }];
  // lòng khối thông tầng (xưởng) ở tầng trên là khoảng trống: chỉ chép phòng đứng trên sàn thật
  const phong = bt.phong.filter((p) => p.tang === id && bt.khoi.some((k) => !k.thong_tang && coO(k, i, bt) && trong(p.hcn, k.hcn)));
  const laTang1 = id === tang1(bt);
  const maPhong = new Map(phong.map((p) => [p.id, ma(p.id)]));
  for (const p of phong) {
    const x: Phong = { ...p, id: maPhong.get(p.id)!, tang: moi.id };
    if (p.mo_thong) x.mo_thong = p.mo_thong.map((o) => maPhong.get(o) ?? o);
    ops.push(them("phong", x));
  }
  for (const c of (bt.cua ?? []).filter((x) => maPhong.has(x.phong) && !(laTang1 && x.loai === "cua_di" && laCuaNgoai(bt, x))))
    ops.push(them("cua", { ...c, id: ma(c.id), phong: maPhong.get(c.phong)! }));
  // sảnh tầng 1, cửa ra sân và sân thượng nằm trên mái tầng dưới không lặp lại ở tầng mới; cột đỡ ban công tầng trên
  // thì nối thêm một đốt cho ban công đã nâng lên
  if (laTang1) {
    const tren = (bt.ban_cong ?? []).filter((b) => b.tang === bt.tang[i + 1]?.id);
    const do_ = (x: number, y: number) => tren.some(({ hcn: h }) => h.x <= x && x <= h.x + h.rong && h.y <= y && y <= h.y + h.sau);
    for (const c of (bt.cot ?? []).filter((x) => x.tang === id && do_(x.x, x.y))) ops.push(them("cot", { ...c, id: ma(c.id), tang: moi.id }));
  } else {
    for (const b of (bt.ban_cong ?? []).filter((x) => x.tang === id && x.co_san !== false))
      ops.push(them("ban_cong", { ...b, id: ma(b.id), tang: moi.id }));
    for (const c of (bt.cot ?? []).filter((x) => x.tang === id)) ops.push(them("cot", { ...c, id: ma(c.id), tang: moi.id }));
  }
  for (const k of bt.khoi.filter((x) => x.den_tang === id)) ops.push(sua("khoi", k.id, { den_tang: moi.id }));
  for (const m of (bt.mai ?? []).filter((x) => x.tren_tang === id)) ops.push(sua("mai", m.id, { tren_tang: moi.id }));
  for (const muc of ["vach_kinh", "lam"] as const)
    for (const v of (bt[muc] ?? []).filter((x) => x.den_tang === id)) ops.push(sua(muc, v.id, { den_tang: moi.id }));
  return { ops, chon: moi.id };
}

export function xoaTang(bt: BanThietKe, id: string): KetQua {
  const i = viTriTang(bt, id);
  if (bt.tang.filter((t) => !t.ham).length === 1 && !bt.tang[i].ham) return { loi: "Nhà phải còn ít nhất một tầng trên mặt đất." };
  const theo = bt.tang.filter((t) => t.giong_tang === id);
  if (theo.length)
    return { loi: `${theo.map((t) => t.ten).join(", ")} đang lấy phòng theo tầng này nên chưa xoá được. Xoá các tầng đó trước.` };
  const ops: ThaoTac[] = [];
  const phong = bt.phong.filter((p) => p.tang === id);
  if (phong.length === bt.phong.length) return { loi: "Mọi phòng đều ở tầng này nên không xoá được." };
  ops.push(...xoaPhongOps(bt, phong));
  for (const b of (bt.ban_cong ?? []).filter((x) => x.tang === id)) ops.push(xoa("ban_cong", b.id));
  for (const c of (bt.cot ?? []).filter((x) => x.tang === id)) ops.push(xoa("cot", c.id));
  for (const d of (bt.doc_xe ?? []).filter((x) => x.tang === id)) ops.push(xoa("doc_xe", d.id));
  const duoi = bt.tang[i - 1]?.id;
  const tren = bt.tang[i + 1]?.id;
  const boKhoi = bt.khoi.filter((k) => k.tu_tang === id && k.den_tang === id);
  if (boKhoi.length === bt.khoi.length) return { loi: "Khối nhà nào cũng chỉ có tầng này nên không xoá được." };
  const ma = new Set(boKhoi.map((k) => k.id));
  // mái đặt trên tầng bị xoá: hạ xuống tầng dưới cùng khối, hoặc bỏ nếu cả khối dưới nó bị bỏ
  for (const m of (bt.mai ?? []).filter((x) => x.tren_tang === id))
    ops.push(!duoi || boKhoi.some((k) => trong(m.hcn, k.hcn)) ? xoa("mai", m.id) : sua("mai", m.id, { tren_tang: duoi }));
  for (const muc of ["vach_kinh", "lam"] as const)
    for (const v of bt[muc] ?? []) {
      if (ma.has(v.khoi) || (v.tu_tang === id && v.den_tang === id)) ops.push(xoa(muc, v.id));
      else if (v.tu_tang === id) ops.push(sua(muc, v.id, { tu_tang: tren }));
      else if (v.den_tang === id) ops.push(sua(muc, v.id, { den_tang: duoi }));
    }
  for (const c of (bt.cau_truc ?? []).filter((x) => ma.has(x.khoi))) ops.push(xoa("cau_truc", c.id));
  for (const k of bt.khoi) {
    if (ma.has(k.id)) ops.push(xoa("khoi", k.id));
    else if (k.tu_tang === id) ops.push(sua("khoi", k.id, { tu_tang: tren }));
    else if (k.den_tang === id) ops.push(sua("khoi", k.id, { den_tang: duoi }));
  }
  ops.push(xoa("tang", id));
  return { ops, chon: duoi ?? tren };
}

/** Xoá khối cùng mọi thứ chỉ thuộc về nó: phòng nằm gọn trong khối, cửa, mái, vách kính, lam, cầu trục. */
export function xoaKhoi(bt: BanThietKe, k: Khoi): KetQua {
  if (bt.khoi.length === 1) return { loi: "Nhà phải còn ít nhất một khối." };
  const phong = bt.phong.filter((p) => {
    const i = viTriTang(bt, p.tang);
    return coO(k, i, bt) && trong(p.hcn, k.hcn) && !bt.khoi.some((o) => o.id !== k.id && coO(o, i, bt) && (!o.thong_tang || o.tu_tang === p.tang) && trong(p.hcn, o.hcn));
  });
  const conLai = bt.phong.filter((p) => !phong.includes(p));
  const mau = bt.tang.find((t) => bt.tang.some((x) => x.giong_tang === t.id) && !conLai.some((p) => p.tang === t.id));
  if (mau) return { loi: `Các tầng điển hình lấy phòng của ${mau.ten} trong khối này nên chưa xoá được.` };
  if (phong.length === bt.phong.length) return { loi: "Mọi phòng đều nằm trong khối này nên không xoá được." };
  const ops = xoaPhongOps(bt, phong);
  for (const m of (bt.mai ?? []).filter((x) => x.tren_tang === k.den_tang && trong(x.hcn, k.hcn))) ops.push(xoa("mai", m.id));
  for (const muc of ["vach_kinh", "lam", "cau_truc"] as const)
    for (const v of (bt[muc] ?? []).filter((x) => x.khoi === k.id)) ops.push(xoa(muc, v.id));
  ops.push(xoa("khoi", k.id));
  return { ops, chon: bt.khoi.find((x) => x.id !== k.id)!.id };
}

/** Mặt của khối không giáp khối nào khác (cùng tầng). */
const matThoang = (bt: BanThietKe, k: Khoi) => {
  const [a, b] = [viTriTang(bt, k.tu_tang), viTriTang(bt, k.den_tang)];
  return CANH.filter(
    (c) => !bt.khoi.some((o) => o.id !== k.id && giap(k.hcn, c, o.hcn) && viTriTang(bt, o.tu_tang) <= b && viTriTang(bt, o.den_tang) >= a),
  );
};

export function themMatDung(bt: BanThietKe, k: Khoi, muc: "vach_kinh" | "lam"): KetQua {
  const ten = muc === "lam" ? "lam che nắng" : "vách kính";
  const trongMat = matThoang(bt, k).filter((c) => !(bt[muc] ?? []).some((v) => v.khoi === k.id && v.canh === c));
  if (!trongMat.length) return { loi: `Mặt ngoài nào của khối này cũng đã có ${ten} hoặc giáp khối khác.` };
  const coCua = (c: Canh, loai: Cua["loai"]) =>
    (bt.cua ?? []).some((x) => {
      const p = phongCua(bt, x);
      return x.loai === loai && x.canh === c && p && trong(p.hcn, k.hcn) && Math.abs(duong(p.hcn, c) - duong(k.hcn, c)) < 1e-3;
    });
  // vách kính không chung mặt với cửa sổ; lam không che cửa đi
  const duoc = trongMat.filter((c) => !coCua(c, muc === "lam" ? "cua_di" : "cua_so"));
  const hop = duoc.find((c) => !coCua(c, "cua_di")) ?? duoc[0];
  if (!hop)
    return {
      loi:
        muc === "lam"
          ? "Mặt nào của khối này cũng có cửa đi, lam sẽ che mất lối ra."
          : "Mặt nào của khối này cũng đang có cửa sổ. Xoá cửa sổ ở một mặt rồi thêm vách kính vào đó.",
    };
  const id = sinhMa(bt)((bt[muc] ?? [])[0]?.id ?? (muc === "lam" ? "LAM0" : "VK0"));
  return { ops: [them(muc, { id, khoi: k.id, canh: hop })], chon: id };
}

const coMai = (bt: BanThietKe, k: Khoi) => (bt.mai ?? []).some((m) => m.tren_tang === k.den_tang && chong(m.hcn, k.hcn));
export function themMai(bt: BanThietKe, k: Khoi): KetQua {
  const mau = (bt.mai ?? [])[0];
  const id = sinhMa(bt)(mau?.id ?? "M0");
  return { ops: [them("mai", { id, kieu: mau?.kieu ?? "bang", hcn: { ...k.hcn }, tren_tang: k.den_tang, ...(mau?.doc_deg ? { doc_deg: mau.doc_deg } : {}) })], chon: id };
}

// ───────────────────────── ban công, cột, bậc ─────────────────────────

function datDuoc(bt: BanThietKe, h: HCN, tang: string, tranh: { hcn: HCN }[]): boolean {
  const i = viTriTang(bt, tang);
  return trongLo(h, bt) && !tranh.some((x) => chong(x.hcn, h)) && !bt.khoi.some((k) => coO(k, i, bt) && chong(k.hcn, h));
}

export function themBanCong(bt: BanThietKe, tang: string): KetQua {
  const i = viTriTang(bt, tang);
  if (bt.tang[i].ham) return { loi: "Tầng hầm nằm dưới đất nên không có ban công." };
  const co = (bt.ban_cong ?? []).filter((b) => b.tang === tang);
  const sau = 1.2;
  for (const w of [3, 2, 1.5])
    for (const c of CANH)
      for (const k of bt.khoi.filter((x) => coO(x, i, bt))) {
        const [a, L] = [dau(k.hcn, c), dai(k.hcn, c)];
        const buoc = Math.max(0, Math.floor((L - w) / 0.1 + E));
        // thử từ giữa mặt nhà ra hai bên
        for (const n of Array.from({ length: buoc + 1 }, (_, j) => j).sort((p, q) => Math.abs(p - buoc / 2) - Math.abs(q - buoc / 2))) {
          const u = tron(a + n * 0.1);
          const v = tron(c === "truoc" || c === "trai" ? duong(k.hcn, c) - sau : duong(k.hcn, c));
          const h: HCN = ngang(c) ? { x: u, y: v, rong: w, sau } : { x: v, y: u, rong: sau, sau: w };
          if (L < w || !datDuoc(bt, h, tang, co)) continue;
          const mau = (bt.ban_cong ?? [])[0];
          const id = sinhMa(bt)(mau?.id ?? "BC0");
          const ten = tang === tang1(bt) ? "Sảnh" : "Ban công";
          const tenDs = (bt.ban_cong ?? []).map((b) => b.ten);
          return {
            ops: [them("ban_cong", { id, ten: tenDs.includes(ten) ? tenMoi(ten, tenDs) : ten, tang, hcn: h, lan_can: mau?.lan_can ?? "kinh" })],
            chon: id,
          };
        }
      }
  return { loi: "Quanh tầng này không còn chỗ trống trong lô đất để đặt ban công." };
}

/** Dời một hình dọc mặt nhà tới chỗ trống gần nhất (thử cả hai phía). */
function doiCho(h: HCN, theoX: boolean, ok: (h: HCN) => boolean): HCN | null {
  const w = theoX ? h.rong : h.sau;
  for (let n = 0; n <= 1000; n++)
    for (const s of [w + 0.3 + n * 0.1, -(w + 0.3 + n * 0.1)]) {
      const x = theoX ? { ...h, x: tron(h.x + s) } : { ...h, y: tron(h.y + s) };
      if (ok(x)) return x;
    }
  return null;
}

/** Cạnh của hình h áp vào nhà (khối cùng tầng). */
const canhAp = (bt: BanThietKe, h: HCN, i: number) => CANH.find((c) => bt.khoi.some((k) => coO(k, i, bt) && giap(h, c, k.hcn)));

export function saoBanCong(bt: BanThietKe, b: BanCong): KetQua {
  const i = viTriTang(bt, b.tang);
  const ap = canhAp(bt, b.hcn, i);
  const h = doiCho(b.hcn, !ap || ngang(ap), (x) => datDuoc(bt, x, b.tang, (bt.ban_cong ?? []).filter((o) => o.tang === b.tang)) && (!ap || canhAp(bt, x, i) === ap));
  if (!h) return { loi: "Mặt nhà này không còn chỗ cho một ban công nữa cùng cỡ." };
  const moi = { ...b, id: sinhMa(bt)(b.id), ten: tenMoi(b.ten, (bt.ban_cong ?? []).map((x) => x.ten)), hcn: h };
  return { ops: [them("ban_cong", moi)], chon: moi.id };
}

/** Cột đỡ ở góc ngoài của ban công (đứng ở tầng dưới) hoặc của sảnh tầng 1; mỗi lần thêm một góc còn trống. */
export function themCotDo(bt: BanThietKe, b: BanCong): KetQua {
  const i = viTriTang(bt, b.tang);
  const i1 = viTriTang(bt, tang1(bt)!);
  const tang = i === i1 ? b.tang : bt.tang[i - 1].id;
  const ngoai = DOI[canhAp(bt, b.hcn, i) ?? "sau"];
  const mau = (bt.cot ?? [])[0];
  const r = (mau ? (mau.duong_kinh_m ?? 0.32) : 0.3) / 2 + 0.05;
  const h = b.hcn;
  const xs = [h.x + r, h.x + h.rong - r];
  const ys = [h.y + r, h.y + h.sau - r];
  const goc = ngang(ngoai) ? xs.map((x) => [x, ngoai === "truoc" ? ys[0] : ys[1]]) : ys.map((y) => [ngoai === "trai" ? xs[0] : xs[1], y]);
  const cho = goc.find(([x, y]) => !(bt.cot ?? []).some((c) => c.tang === tang && Math.hypot(c.x - x, c.y - y) < 0.6));
  if (!cho) return { loi: "Hai góc ngoài đã có cột đỡ. Muốn thêm nữa thì chọn một cột rồi nhân bản." };
  const [x, y] = [tron(cho[0]), tron(cho[1])];
  const ma = sinhMa(bt);
  const ops: Extract<ThaoTac, { lam: "them" }>[] = [];
  // cột phải có chỗ đứng: nối từng tầng xuống tới đất, hoặc tới tầng có nhà ngay bên dưới
  for (let j = Math.max(i - 1, i1); j >= i1; j--) {
    const t = bt.tang[j];
    if (bt.khoi.some((k) => coO(k, j, bt) && chong(k.hcn, { x: x - 0.01, y: y - 0.01, rong: 0.02, sau: 0.02 }))) break;
    if ((bt.cot ?? []).some((c) => c.tang === t.id && Math.hypot(c.x - x, c.y - y) < 0.6)) break;
    if (t.giong_tang) return { loi: `${t.ten} lấy cột theo tầng mẫu nên chưa thêm cột riêng ở đây được.` };
    ops.push(them("cot", { ...(mau ? { mau: mau.mau, duong_kinh_m: mau.duong_kinh_m } : { mau: "vuong", duong_kinh_m: 0.3 }), id: ma(mau?.id ?? "C0"), x, y, tang: t.id }));
  }
  if (!ops.length) return { loi: "Dưới ban công này là nhà nên không cần cột đỡ." };
  return { ops, chon: String(ops[0].gia_tri.id) };
}

// ───────────────────────── nút cho mục đang chọn ─────────────────────────

/** Các việc làm được với mục đang chọn (nút trên ô sửa). Xoá luôn đứng cuối. */
export function hanhDong(bt: BanThietKe, khoa: string): HanhDong[] {
  const c = timChon(khoa, bt);
  if (!c) return [];
  const boDon = (muc: string, cha: string): HanhDong => ({ nhan: "Xoá", xoa: true, lam: () => ({ ops: [xoa(muc, khoa)], chon: cha }) });
  switch (c.muc) {
    case "tang": {
      const t = bt.tang.find((x) => x.id === khoa)!;
      return [
        ...(t.ham ? [] : [{ nhan: "Thêm tầng giống vậy ở trên", lam: () => saoTang(bt, khoa) }]),
        ...(t.ham || t.giong_tang ? [] : [{ nhan: t.id === tang1(bt) ? "Thêm sảnh" : "Thêm ban công", lam: () => themBanCong(bt, khoa) }]),
        { nhan: "Xoá tầng", xoa: true, lam: () => xoaTang(bt, khoa) },
      ];
    }
    case "phong": {
      const p = c.it as Phong;
      const gop = phongGopDuoc(bt, p);
      const xoaP: HanhDong = { nhan: gop.length ? "Xoá, để trống chỗ" : "Xoá phòng", xoa: true, lam: () => xoaPhong(bt, p) };
      const gopP = gop.map((q) => ({ nhan: `Gộp vào ${q.ten}`, xoa: true, lam: () => gopPhong(bt, p, q) }));
      if (p.loai === "thang_may") return [...gopP, xoaP];
      return [
        { nhan: "Thêm cửa sổ", lam: () => themCua(bt, p, "cua_so") },
        { nhan: "Thêm cửa đi", lam: () => themCua(bt, p, "cua_di") },
        ...(p.loai === "thang" ? [] : [{ nhan: "Chia đôi phòng", lam: () => chiaPhong(bt, p) }]),
        ...gopP,
        xoaP,
      ];
    }
    case "cua": {
      const d = c.it as Cua;
      const p = phongCua(bt, d);
      const raSan = d.loai === "cua_di" && p?.tang === tang1(bt) && laCuaNgoai(bt, d);
      return [
        { nhan: "Nhân bản", lam: () => saoCua(bt, d) },
        ...(raSan ? [{ nhan: "Thêm bậc trước cửa", lam: () => themBac(bt, d) }] : []),
        boDon("cua", d.phong),
      ];
    }
    case "ban_cong": {
      const b = c.it as BanCong;
      return [
        { nhan: "Nhân bản", lam: () => saoBanCong(bt, b) },
        ...(b.co_san === false ? [] : [{ nhan: "Thêm cột đỡ", lam: () => themCotDo(bt, b) }]),
        boDon("ban_cong", b.tang),
      ];
    }
    case "cot": {
      const x = (bt.cot ?? []).find((k) => k.id === khoa)!;
      return [
        {
          nhan: "Nhân bản",
          lam: () => {
            const trongCho = (v: number) => v >= 0 && v <= bt.khu_dat.rong_m && !(bt.cot ?? []).some((k) => k.tang === x.tang && Math.hypot(k.x - v, k.y - x.y) < 0.6);
            for (let n = 0; n < 1000; n++)
              for (const s of [1 + n * 0.1, -1 - n * 0.1])
                if (trongCho(tron(x.x + s))) {
                  const id = sinhMa(bt)(x.id);
                  return { ops: [them("cot", { ...x, id, x: tron(x.x + s) })], chon: id };
                }
            return { loi: "Hàng cột này không còn chỗ." };
          },
        },
        boDon("cot", x.tang),
      ];
    }
    case "bac": {
      const b = (bt.bac ?? []).find((k) => k.id === khoa)!;
      return [
        {
          nhan: "Nhân bản",
          lam: () => {
            const t = tang1(bt)!;
            const i = viTriTang(bt, t);
            const ap = DOI[b.huong_xuong as Canh];
            const sat = (h: HCN, o: HCN) => {
              const d = giap(h, ap, o);
              return d !== null && d[1] - d[0] > dai(h, ap) - 0.01; // cả bề rộng bậc phải áp vào nhà hoặc sảnh
            };
            const tua = (h: HCN) =>
              bt.khoi.some((k) => coO(k, i, bt) && sat(h, k.hcn)) || (bt.ban_cong ?? []).some((k) => k.tang === t && sat(h, k.hcn));
            const h = doiCho(b.hcn, ngang(b.huong_xuong), (x) => tua(x) && datDuoc(bt, x, t, bt.bac ?? []));
            if (!h) return { loi: "Mặt nhà này không còn chỗ cho một bậc nữa cùng cỡ." };
            const id = sinhMa(bt)(b.id);
            return { ops: [them("bac", { ...b, id, hcn: h })], chon: id };
          },
        },
        boDon("bac", "_khu_dat"),
      ];
    }
    case "khoi": {
      const k = c.it as Khoi;
      return [
        { nhan: "Thêm vách kính", lam: () => themMatDung(bt, k, "vach_kinh") },
        { nhan: "Thêm lam che nắng", lam: () => themMatDung(bt, k, "lam") },
        ...(coMai(bt, k) ? [] : [{ nhan: `Thêm mái trên ${soTang(bt, k.den_tang)}`, lam: () => themMai(bt, k) }]),
        ...(bt.khoi.length > 1 ? [{ nhan: "Xoá khối", xoa: true, lam: () => xoaKhoi(bt, k) }] : []),
      ];
    }
    case "mai":
    case "doc_xe":
      return [boDon(c.muc, "_khu_dat")];
    case "vach_kinh":
    case "lam":
    case "cau_truc":
      return [boDon(c.muc, (c.it as { khoi: string }).khoi)];
    default:
      return [];
  }
}
