// Kéo thả tường ngăn và cửa trên mặt bằng tầng ở chế độ chuyên sâu. Hàm thuần như them-xoa.ts: đọc bản thiết kế, trả lô
// thao tác đúng dạng máy chủ nhận.
//
// Phòng của một tầng lát kín mặt bằng, nên "kéo tường" là dời ranh giới chung: các phòng một bên nở ra đúng bằng phần
// các phòng bên kia co lại. Tường ngoài thuộc khối nhà (kéo theo mái, tầng trên) nên không kéo ở đây.
import type { BanThietKe, Cua, HCN, Phong, ThaoTac } from "./thiet-ke";
import {
  CANH, HO_CUA, HO_GOC, coO, dai, dau, doanTrenDuong, doanTrong, duong, giap, laCuaNgoai, ngang, phongCua, tamCua, tron,
  tron5, tru, viTriTang, type Canh, type Doan,
} from "./them-xoa";

const E = 1e-3;
const PHONG_HEP = 0.9; // không kéo cho phòng hẹp hơn chừng này
const HO_TUONG = 0.15; // tường ngăn cách mép cửa
const HUT = 0.15; // gần một hàng tường có sẵn chừng này thì bắt dính vào

/** Ranh giới kéo được giữa hai nhóm phòng. `theo` là trục nó di chuyển: "x" = tường dọc, kéo sang trái phải. */
export type Tuong = {
  ma: string;
  tang: string;
  theo: "x" | "y";
  v: number; // toạ độ hiện tại trên trục di chuyển
  doan: Doan; // hai đầu, trên trục kia
  nho: Phong[]; // các phòng phía toạ độ nhỏ
  lon: Phong[];
  min: number;
  max: number;
  vuongMin: string; // vì sao không kéo quá được
  vuongMax: string;
  khoa: string | null; // lý do không kéo được
};

const lonCua = (h: HCN, theo: "x" | "y"): Doan => (theo === "x" ? [h.x, tron(h.x + h.rong)] : [h.y, tron(h.y + h.sau)]);
const docCua = (h: HCN, theo: "x" | "y"): Doan => lonCua(h, theo === "x" ? "y" : "x");
const chung = (a: Doan, b: Doan) => Math.min(a[1], b[1]) - Math.max(a[0], b[0]);
const ten = (ds: Phong[]) => ds.map((p) => p.ten).join(", ");
export const tenTuong = (t: Tuong) => `Tường giữa ${ten(t.nho)} và ${ten(t.lon)}`;

function phu(ds: Phong[], theo: "x" | "y", doan: Doan): boolean {
  return ds.reduce<Doan[]>((con, p) => tru(con, docCua(p.hcn, theo)), [doan]).every(([a, b]) => b - a < E);
}

/** Mọi tường ngăn của một tầng, mỗi tường là đoạn ngắn nhất dời được mà tầng vẫn kín. */
export function tuongTang(bt: BanThietKe, tang: string): Tuong[] {
  const phong = bt.phong.filter((p) => p.tang === tang);
  const out = new Map<string, Tuong>();
  for (const theo of ["x", "y"] as const)
    for (const p of phong)
      for (const q of phong) {
        const v = lonCua(p.hcn, theo)[1];
        if (Math.abs(lonCua(q.hcn, theo)[0] - v) > E || chung(docCua(p.hcn, theo), docCua(q.hcn, theo)) < E) continue;
        // lan sang các phòng cùng chạm đường này tới khi hai bên dài bằng nhau
        const benNho = phong.filter((x) => Math.abs(lonCua(x.hcn, theo)[1] - v) < E);
        const benLon = phong.filter((x) => Math.abs(lonCua(x.hcn, theo)[0] - v) < E);
        let doan: Doan = docCua(p.hcn, theo);
        let nho: Phong[] = [];
        let lon: Phong[] = [];
        for (let n = -1; n !== nho.length + lon.length; ) {
          n = nho.length + lon.length;
          nho = benNho.filter((x) => chung(docCua(x.hcn, theo), doan) > E);
          lon = benLon.filter((x) => chung(docCua(x.hcn, theo), doan) > E);
          const m = [...nho, ...lon].map((x) => docCua(x.hcn, theo));
          doan = [Math.min(...m.map((d) => d[0])), Math.max(...m.map((d) => d[1]))];
        }
        const ma = `${theo}|${nho.map((x) => x.id).join("+")}|${lon.map((x) => x.id).join("+")}`;
        if (!out.has(ma)) out.set(ma, gioiHan(bt, { ma, tang, theo, v, doan, nho, lon }));
      }
  return [...out.values()];
}

function gioiHan(bt: BanThietKe, t: Pick<Tuong, "ma" | "tang" | "theo" | "v" | "doan" | "nho" | "lon">): Tuong {
  const { theo, v, doan, nho, lon } = t;
  let min = -Infinity;
  let max = Infinity;
  let vuongMin = "";
  let vuongMax = "";
  const canMin = (x: number, vi: string) => { if (x > min) [min, vuongMin] = [x, vi]; };
  const canMax = (x: number, vi: string) => { if (x < max) [max, vuongMax] = [x, vi]; };
  for (const p of nho) canMin(lonCua(p.hcn, theo)[0] + PHONG_HEP, `${p.ten} sẽ hẹp dưới 0,9 m`);
  for (const p of lon) canMax(lonCua(p.hcn, theo)[1] - PHONG_HEP, `${p.ten} sẽ hẹp dưới 0,9 m`);
  // cửa trên các tường vuông góc mà đầu tường này trượt dọc theo (kể cả cửa khai ở phòng bên): không cắt, không vượt qua
  const vuongGoc = new Set([...nho, ...lon].flatMap((p) => docCua(p.hcn, theo)));
  for (const line of vuongGoc)
    for (const c of bt.cua ?? []) {
      const d = doanTrenDuong(bt, c, t.tang, theo === "x", line);
      if (!d) continue;
      const vi = `vướng ${c.loai === "cua_so" ? "cửa sổ" : "cửa đi"} ${c.id}`;
      if ((d[0] + d[1]) / 2 < v) canMin(d[1] + HO_TUONG, vi);
      else canMax(d[0] - HO_TUONG, vi);
    }
  min = Math.min(v, tron(Math.ceil((min - 1e-6) * 20) / 20));
  max = Math.max(v, tron(Math.floor((max + 1e-6) * 20) / 20));

  const i = viTriTang(bt, t.tang);
  const thang = [...nho, ...lon].find((p) => p.loai === "thang" || p.loai === "thang_may");
  const mepKhoi = bt.khoi.some((k) => k.thong_tang && coO(k, i, bt)) &&
    bt.khoi.some((k) => coO(k, i, bt) && lonCua(k.hcn, theo).some((x) => Math.abs(x - v) < E) && chung(docCua(k.hcn, theo), doan) > E);
  let khoa: string | null = null;
  if (!phu(nho, theo, doan) || !phu(lon, theo, doan))
    khoa = "Tường này nối liền một đoạn tường ngoài nên không kéo riêng được. Muốn đổi thì sửa kích thước khối nhà.";
  else if (thang) khoa = `${thang.ten} phải thẳng hàng giữa các tầng nên không kéo được. Cần đổi thì sửa bằng số ở từng tầng.`;
  else if (mepKhoi) khoa = "Tường này nằm đúng mép khối nhà nên không kéo được. Muốn đổi thì sửa kích thước khối nhà.";
  else if (max - min < E) khoa = `Tường này không còn chỗ dời: ${[vuongMin, vuongMax].filter(Boolean).join("; ")}.`;
  return { ...t, min, max, vuongMin, vuongMax, khoa };
}

/** Toạ độ đặt tường khi con trỏ ở `x`: trong giới hạn, bước 5 cm, bắt dính vào hàng tường khác. */
export function hutTuong(bt: BanThietKe, t: Tuong, x: number): { v: number; ghiChu: string } {
  if (x <= t.min) return { v: t.min, ghiChu: t.vuongMin ? `Không kéo thêm được: ${t.vuongMin}.` : "" };
  if (x >= t.max) return { v: t.max, ghiChu: t.vuongMax ? `Không kéo thêm được: ${t.vuongMax}.` : "" };
  const i = viTriTang(bt, t.tang);
  const minh = new Set([...t.nho, ...t.lon].map((p) => p.id));
  let tot: { v: number; ghiChu: string; d: number } | null = null;
  for (const p of bt.phong) {
    const j = viTriTang(bt, p.tang);
    if (Math.abs(j - i) > 1) continue;
    for (const v of lonCua(p.hcn, t.theo)) {
      const d = Math.abs(v - x);
      if ((i === j && minh.has(p.id) && Math.abs(v - t.v) < E) || d > HUT || v < t.min - E || v > t.max + E) continue;
      // cùng khoảng cách thì ưu tiên tường cùng tầng
      if (!tot || d < tot.d - 1e-9 || (d < tot.d + 1e-9 && i === j))
        tot = { v, d, ghiChu: i === j ? "Thẳng hàng với tường khác cùng tầng." : `Thẳng hàng với tường ${bt.tang[j].ten.toLocaleLowerCase("vi-VN")}.` };
    }
  }
  if (tot) return { v: tot.v, ghiChu: tot.ghiChu };
  return { v: Math.min(t.max, Math.max(t.min, tron5(x))), ghiChu: "" };
}

/** Dời tường tới toạ độ v. Cửa trên chính tường đó đi theo tường; cửa ở các tường khác đứng yên tại chỗ. */
export function doiTuong(bt: BanThietKe, t: Tuong, v: number): ThaoTac[] {
  if (t.khoa || Math.abs(v - t.v) < E) return [];
  const ops: ThaoTac[] = [];
  for (const [ds, laLon] of [[t.nho, false], [t.lon, true]] as const)
    for (const p of ds) {
      const [a, b] = lonCua(p.hcn, t.theo);
      const [a2, b2] = laLon ? [v, b] : [a, v];
      const hcn: HCN = t.theo === "x" ? { ...p.hcn, x: a2, rong: tron(b2 - a2) } : { ...p.hcn, y: a2, sau: tron(b2 - a2) };
      ops.push({ lam: "sua", muc: "phong", id: p.id, gia_tri: { hcn } });
      for (const c of (bt.cua ?? []).filter((x) => x.phong === p.id && ngang(x.canh) === (t.theo === "x"))) {
        const cach = tron(a + tamCua(c, p.hcn) - a2);
        if (cach !== c.cach_m) ops.push({ lam: "sua", muc: "cua", id: c.id, gia_tri: { cach_m: cach } });
      }
    }
  return ops;
}

// ───────────────────────── cửa ─────────────────────────

/** Một đoạn tường đặt được cửa đang kéo: tâm cửa cách đầu cạnh từ `min` tới `max`. */
export type ChoCua = { phong: string; canh: Canh; min: number; max: number };
export type ViTriCua = { phong: string; canh: Canh; cach: number };

/** Điểm trên mặt bằng ở vị trí `cach` dọc một cạnh của phòng. */
export function diemCanh(h: HCN, c: string, cach: number): [number, number] {
  return ngang(c) ? [dau(h, c) + cach, duong(h, c)] : [duong(h, c), dau(h, c) + cach];
}

/** Những chỗ cửa c dời tới được trên cùng tầng. Cửa ra ngoài chỉ sang tường ngoài, cửa trong nhà chỉ sang tường ngăn;
 * cửa thang máy chỉ trượt trên cạnh của nó. Luôn có chỗ hiện tại. */
export function choCua(bt: BanThietKe, c: Cua): ChoCua[] {
  const p0 = phongCua(bt, c);
  if (!p0) return [];
  const khong: BanThietKe = { ...bt, cua: (bt.cua ?? []).filter((x) => x.id !== c.id) };
  const ngoai = laCuaNgoai(bt, c);
  const ho = ngoai ? HO_GOC : HO_CUA;
  const tam0 = tamCua(c, p0.hcn);
  const out: ChoCua[] = [{ phong: p0.id, canh: c.canh as Canh, min: tam0, max: tam0 }];
  for (const p of bt.phong.filter((x) => x.tang === p0.tang))
    for (const k of CANH) {
      if (c.mau === "thang_may" && (p.id !== p0.id || k !== c.canh)) continue;
      for (const [a, b] of doanTrong(khong, p, k, c.loai, ngoai)) {
        const min = tron(Math.ceil((a - dau(p.hcn, k) + ho + c.rong_m / 2 - 1e-6) * 20) / 20);
        const max = tron(Math.floor((b - dau(p.hcn, k) - ho - c.rong_m / 2 + 1e-6) * 20) / 20);
        if (max >= min - 1e-9) out.push({ phong: p.id, canh: k, min, max });
      }
    }
  return out;
}

/** Chỗ gần con trỏ nhất. Tường hiện tại được ưu tiên một chút để cửa không nhảy qua lại ở góc phòng. */
export function timCho(bt: BanThietKe, c: Cua, ds: ChoCua[], x: number, y: number): ViTriCua {
  let tot: (ViTriCua & { d: number }) | null = null;
  for (const s of ds) {
    const h = bt.phong.find((p) => p.id === s.phong)!.hcn;
    const doc = (ngang(s.canh) ? x : y) - dau(h, s.canh);
    let cach = s.max > s.min ? Math.min(s.max, Math.max(s.min, tron5(doc))) : s.min;
    const giua = dai(h, s.canh) / 2; // bắt dính vào giữa cạnh phòng
    if (Math.abs(cach - giua) < 0.1 && giua >= s.min - 1e-9 && giua <= s.max + 1e-9) cach = tron(giua);
    const [px, py] = diemCanh(h, s.canh, cach);
    const d = Math.hypot(px - x, py - y) + (s.phong === c.phong ? 0 : 0.05) + (s.phong === c.phong && s.canh === c.canh ? 0 : 0.2);
    if (!tot || d < tot.d - 1e-9) tot = { phong: s.phong, canh: s.canh, cach, d };
  }
  const { d: _, ...r } = tot!;
  return r;
}

/** Dời cửa tới vị trí mới; bậc tam cấp đặt đúng giữa trước cửa thì đi theo khi cửa trượt trên cùng một tường. */
export function doiCua(bt: BanThietKe, c: Cua, v: ViTriCua): ThaoTac[] {
  const p = phongCua(bt, c)!;
  const q = bt.phong.find((x) => x.id === v.phong)!;
  const cu = tamCua(c, p.hcn);
  if (v.phong === c.phong && v.canh === c.canh && Math.abs(v.cach - cu) < E) return [];
  const gt: Record<string, unknown> = { cach_m: v.cach };
  if (v.phong !== c.phong) gt.phong = v.phong;
  if (v.canh !== c.canh) gt.canh = v.canh;
  const ops: ThaoTac[] = [{ lam: "sua", muc: "cua", id: c.id, gia_tri: gt }];
  const line = duong(p.hcn, c.canh);
  if (v.canh !== c.canh || Math.abs(duong(q.hcn, v.canh) - line) > E || viTriTang(bt, p.tang) !== bt.tang.findIndex((t) => !t.ham)) return ops;
  const tam = dau(p.hcn, c.canh) + cu;
  const di = dau(q.hcn, v.canh) + v.cach - tam;
  for (const b of bt.bac ?? []) {
    const truc = ngang(c.canh);
    const [a, z] = truc ? [b.hcn.x, b.hcn.rong] : [b.hcn.y, b.hcn.sau];
    if (giap(p.hcn, c.canh as Canh, b.hcn) && Math.abs(a + z / 2 - tam) < 0.06)
      ops.push({ lam: "sua", muc: "bac", id: b.id, gia_tri: { hcn: { ...b.hcn, [truc ? "x" : "y"]: tron(a + di) } } });
  }
  return ops;
}

// ───────────────────────── vẽ, xem trước, hoàn tác ─────────────────────────

export type NetVe = { kieu: "ngoai" | "ngan" | "mo" | "ho"; a: [number, number]; b: [number, number] };

/** Nét tường của một tầng: tường ngoài, tường ngăn, ranh giới mở thông (không có tường), cạnh hở ra ngoài trời. */
export function netTuong(bt: BanThietKe, tang: string): NetVe[] {
  const phong = bt.phong.filter((p) => p.tang === tang);
  const out: NetVe[] = [];
  for (const p of phong)
    for (const c of CANH) {
      const diem = (x: number): [number, number] => (ngang(c) ? [x, duong(p.hcn, c)] : [duong(p.hcn, c), x]);
      let ngoai: Doan[] = [[dau(p.hcn, c), dau(p.hcn, c) + dai(p.hcn, c)]];
      for (const q of phong) {
        const d = q.id === p.id ? null : giap(p.hcn, c, q.hcn);
        if (!d) continue;
        ngoai = tru(ngoai, d);
        if (c === "truoc" || c === "trai") continue; // mỗi ranh giới vẽ một lần
        const mo = (p.mo_thong ?? []).includes(q.id) || (q.mo_thong ?? []).includes(p.id);
        out.push({ kieu: mo ? "mo" : "ngan", a: diem(d[0]), b: diem(d[1]) });
      }
      for (const [a, b] of ngoai) if (b - a > E) out.push({ kieu: p.ho ? "ho" : "ngoai", a: diem(a), b: diem(b) });
    }
  return out;
}

/** Áp thao tác lên bản sao để vẽ xem trước (máy chủ vẫn là nơi áp thật). Chỉ cần cho "sua" các mục có id. */
export function xemTruoc(bt: BanThietKe, ops: ThaoTac[]): BanThietKe {
  const out = { ...bt } as unknown as Record<string, { id: string }[]>;
  for (const o of ops)
    if (o.lam === "sua" && o.id) out[o.muc] = (out[o.muc] ?? []).map((x) => (x.id === o.id ? { ...x, ...o.gia_tri } : x));
  return out as unknown as BanThietKe;
}

/** Thao tác đưa bản đang có về đúng bản trước đó: thay từng mục khác nhau. */
export function opsHoanTac(nay: BanThietKe, truoc: BanThietKe): ThaoTac[] {
  const a = nay as unknown as Record<string, unknown>;
  const b = truoc as unknown as Record<string, unknown>;
  return [...new Set([...Object.keys(a), ...Object.keys(b)])]
    .filter((k) => k !== "khuon" && JSON.stringify(a[k]) !== JSON.stringify(b[k]))
    .map((muc) => (b[muc] !== undefined ? { lam: "thay", muc, gia_tri: b[muc] } : Array.isArray(a[muc]) ? { lam: "thay", muc, gia_tri: [] } : { lam: "xoa", muc }));
}
