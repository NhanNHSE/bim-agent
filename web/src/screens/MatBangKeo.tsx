// Mặt bằng tầng kéo thả được ở chế độ chuyên sâu: kéo tường ngăn để đổi cỡ phòng, kéo cửa để dời chỗ. Trong lúc kéo chỉ
// vẽ xem trước; thả tay mới lưu vào bản nháp và kiểm tra nhanh. Phần tính toán ở lib/keo-tha.ts.
import { useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import {
  choCua, diemCanh, doiCua, doiTuong, hutTuong, netTuong, tenTuong, timCho, tuongTang, xemTruoc,
  type ChoCua, type Tuong, type ViTriCua,
} from "../lib/keo-tha";
import { so } from "../lib/so";
import { tamCua, ngang } from "../lib/them-xoa";
import type { BanThietKe, Cua, HCN, ThaoTac } from "../lib/thiet-ke";
import { doanCua } from "./MinhHoa";

const NET = "#3B3F46";
const NHAN = "#1F5FBF";
const DAY = { ngoai: 0.22, ngan: 0.11 };

type Keo =
  | { loai: "tuong"; t: Tuong; v: number; ghiChu: string; lech: number }
  | { loai: "cua"; c: Cua; cho: ChoCua[]; v: ViTriCua };
type Luu = (ops: ThaoTac[], chonSau?: string, keo?: string[]) => Promise<string | { truong?: string; muc?: string; thong_diep: string }[] | null>;

/** Tên phòng thành tối đa `toiDa` dòng, mỗi dòng không quá n chữ; dài hơn thì cắt bằng dấu ba chấm. */
function xuongDong(ten: string, n: number, toiDa: number): string[] {
  const cat = (x: string) => (x.length > n ? `${x.slice(0, n - 1)}…` : x);
  if (ten.length <= n || toiDa < 2) return [cat(ten)];
  const tu = ten.split(" ");
  let dau = tu[0];
  let i = 1;
  while (i < tu.length && `${dau} ${tu[i]}`.length <= n) dau += ` ${tu[i++]}`;
  return i < tu.length ? [cat(dau), cat(tu.slice(i).join(" "))] : [cat(dau)];
}

const opsCua = (bt: BanThietKe, k: Keo): ThaoTac[] => (k.loai === "tuong" ? doiTuong(bt, k.t, k.v) : doiCua(bt, k.c, k.v));

export function MatBangKeo({ bt, tang, chon, khoa, luu, onChon, hoanTac, moi: vanDe }: {
  bt: BanThietKe;
  tang: string;
  chon: string;
  khoa: boolean;
  luu: Luu;
  onChon: (k: string) => void;
  hoanTac: (() => Promise<void>) | null;
  moi: number; // số vấn đề mới của bản nháp so với bản gốc
}) {
  const svg = useRef<SVGSVGElement>(null);
  const [keo, setKeo] = useState<Keo | null>(null);
  const keoMoi = useRef<Keo | null>(null); // sự kiện tới liền nhau, không đợi được lượt vẽ
  const batDau = useRef<{ x: number; y: number; di: boolean } | null>(null);
  const [dangLuu, setDangLuu] = useState(false);
  const [bao, setBao] = useState<{ loi: boolean; noi: string } | null>(null);

  const t = bt.tang.find((x) => x.id === tang)!;
  const goc = t.giong_tang ?? tang; // tầng điển hình: phòng khai ở tầng mẫu
  const tuong = useMemo(() => tuongTang(bt, goc), [bt, goc]);
  const xem = keo ? xemTruoc(bt, opsCua(bt, keo)) : bt;

  const dat = (k: Keo | null) => {
    keoMoi.current = k;
    setKeo(k);
  };
  const diem = (e: PointerEvent): [number, number] => {
    const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(svg.current!.getScreenCTM()!.inverse());
    return [p.x, bt.khu_dat.dai_m - p.y];
  };
  const xong = async () => {
    const k = keoMoi.current;
    // chọn cửa khi thả tay, không phải lúc bắt đầu kéo: trên điện thoại chọn mục làm trang cuộn
    if (k?.loai === "cua" && batDau.current) onChon(k.c.id);
    batDau.current = null;
    if (!k) return;
    const ops = opsCua(bt, k);
    if (!ops.length) return dat(null);
    setDangLuu(true);
    const e = await luu(ops, undefined, k.loai === "cua" ? [k.c.id] : []);
    setDangLuu(false);
    dat(null);
    setBao(e ? { loi: true, noi: Array.isArray(e) ? e.map((x) => x.thong_diep).join("; ") : e } : null);
  };
  const huy = () => {
    batDau.current = null;
    dat(null);
  };

  const batTuong = (e: PointerEvent<SVGElement>, w: Tuong) => {
    if (khoa || dangLuu || e.button !== 0) return;
    if (w.khoa) return setBao({ loi: false, noi: w.khoa });
    setBao(null);
    e.currentTarget.setPointerCapture(e.pointerId);
    const [x, y] = diem(e);
    batDau.current = { x: e.clientX, y: e.clientY, di: false };
    dat({ loai: "tuong", t: w, v: w.v, ghiChu: "", lech: (w.theo === "x" ? x : y) - w.v });
  };
  const batCua = (e: PointerEvent<SVGElement>, c: Cua) => {
    if (e.button !== 0) return;
    if (khoa || dangLuu) return onChon(c.id);
    setBao(null);
    e.currentTarget.setPointerCapture(e.pointerId);
    batDau.current = { x: e.clientX, y: e.clientY, di: false };
    const h = bt.phong.find((p) => p.id === c.phong)!.hcn;
    dat({ loai: "cua", c, cho: choCua(bt, c), v: { phong: c.phong, canh: c.canh as ViTriCua["canh"], cach: tamCua(c, h) } });
  };
  const di = (e: PointerEvent<SVGElement>) => {
    const k = keoMoi.current;
    const b = batDau.current;
    if (!k || !b) return;
    if (!b.di && Math.hypot(e.clientX - b.x, e.clientY - b.y) < 4) return; // bấm chọn, chưa phải kéo
    b.di = true;
    const [x, y] = diem(e);
    if (k.loai === "tuong") dat({ ...k, ...hutTuong(bt, k.t, (k.t.theo === "x" ? x : y) - k.lech) });
    else dat({ ...k, v: timCho(bt, k.c, k.cho, x, y) });
  };
  const suKien = { onPointerMove: di, onPointerUp: () => void xong(), onPointerCancel: huy };

  // bàn phím: mũi tên dời 5 cm, Enter hay rời đi thì lưu, Esc thì thôi
  const phim = (e: KeyboardEvent, w: Tuong | Cua) => {
    if (e.key === "Escape") return huy();
    const laTuong = "theo" in w;
    if (e.key === "Enter") {
      if (keoMoi.current) void xong();
      else if (!laTuong) onChon(w.id);
      return;
    }
    const buoc = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] }[e.key];
    if (!buoc || khoa || dangLuu) return;
    e.preventDefault();
    if (laTuong) {
      if (w.khoa) return setBao({ loi: false, noi: w.khoa });
      const d = w.theo === "x" ? buoc[0] : buoc[1];
      if (!d) return;
      const k = keoMoi.current?.loai === "tuong" && keoMoi.current.t.ma === w.ma ? keoMoi.current : null;
      const v = Math.min(w.max, Math.max(w.min, Math.round(((k?.v ?? w.v) + d * 0.05) * 1000) / 1000));
      dat({ loai: "tuong", t: w, v, ghiChu: v === w.max || v === w.min ? hutTuong(bt, w, d * 1e6).ghiChu : "", lech: 0 });
    } else {
      const h = bt.phong.find((p) => p.id === w.phong)!.hcn;
      const d = ngang(w.canh) ? buoc[0] : buoc[1];
      const k = keoMoi.current?.loai === "cua" && keoMoi.current.c.id === w.id ? keoMoi.current : null;
      const cho = k?.cho ?? choCua(bt, w);
      const nay = k?.v.cach ?? tamCua(w, h);
      const cach = Math.round((nay + d * 0.05) * 1000) / 1000;
      const duoc = cho.some((s) => s.phong === w.phong && s.canh === w.canh && s.min - 0.051 < cach && cach < s.max + 0.051 && s.max > s.min);
      if (d && duoc) dat({ loai: "cua", c: w, cho, v: { phong: w.phong, canh: w.canh as ViTriCua["canh"], cach } });
    }
  };
  const roi = () => {
    if (!batDau.current && keoMoi.current && !dangLuu) void xong();
  };

  // ── khung nhìn: nhà và ban công của tầng, không cần cả khu đất ──
  const phong = xem.phong.filter((p) => p.tang === goc);
  const banCong = (xem.ban_cong ?? []).filter((b) => b.tang === goc);
  const cot = (xem.cot ?? []).filter((c) => c.tang === goc);
  const cua = (xem.cua ?? []).filter((c) => phong.some((p) => p.id === c.phong));
  const net = netTuong(xem, goc);
  const laTang1 = bt.tang.find((x) => !x.ham)?.id === goc;
  const bac = laTang1 ? (xem.bac ?? []) : [];
  const D = bt.khu_dat.dai_m;
  const moi = [...bt.phong.filter((p) => p.tang === goc), ...(bt.ban_cong ?? []).filter((b) => b.tang === goc), ...bac].map((x) => x.hcn);
  if (!moi.length) return null;
  const x0 = Math.min(...moi.map((h) => h.x));
  const x1 = Math.max(...moi.map((h) => h.x + h.rong));
  const y0 = Math.min(...moi.map((h) => h.y));
  const y1 = Math.max(...moi.map((h) => h.y + h.sau));
  const cao = Math.max(y1 - y0, (x1 - x0) * 0.62);
  const chu = Math.max(x1 - x0, cao * 1.3) / 52; // cỡ chữ đọc được dù nhà 10 m hay 90 m
  const le = chu * 2.4;
  const Y = (y: number) => D - y;
  const r = (h: HCN) => ({ x: h.x, y: Y(h.y + h.sau), width: h.rong, height: h.sau });
  const tay = chu * 0.7; // nửa bề rộng vùng bắt tay kéo

  let trangThai = "";
  if (keo?.loai === "tuong") {
    const lech = keo.v - keo.t.v;
    const huong = keo.t.theo === "x" ? (lech < 0 ? "sang trái" : "sang phải") : lech < 0 ? "về phía đường" : "ra phía sau";
    trangThai = [Math.abs(lech) > 1e-3 ? `Dời ${huong} ${so(Math.abs(lech), 2)} m.` : "", keo.ghiChu].filter(Boolean).join(" ");
  } else if (keo?.loai === "cua") {
    const p = bt.phong.find((x) => x.id === keo.v.phong)!;
    trangThai = `${keo.c.id}: ${p.ten}, tâm cửa cách đầu tường ${so(keo.v.cach, 2)} m.`;
  }
  const tenTang = t.ten.toLocaleLowerCase("vi-VN");
  const mau = t.giong_tang ? bt.tang.find((x) => x.id === t.giong_tang) : null;

  return (
    <section className="the khoi mat-bang-keo" aria-labelledby="ten-mat-bang">
      <div className="hang-giua dau-mat-bang">
        <div className="cot-ten">
          <h2 id="ten-mat-bang">Mặt bằng {tenTang}</h2>
          <span className="chu-phu nho">
            {khoa ? "Đang có việc chạy nên chưa sửa được." : "Kéo tường ngăn để đổi cỡ phòng, kéo cửa để dời chỗ. Bấm vào phòng hay cửa để sửa bằng số."}
            {mau && ` Tầng này giống ${mau.ten.toLocaleLowerCase("vi-VN")}: sửa ở đây là sửa mọi tầng giống nhau.`}
          </span>
        </div>
        <button type="button" className="nut nut-nho" disabled={!hoanTac || khoa || dangLuu} onClick={() => { setBao(null); void hoanTac?.(); }} title="Ctrl+Z">
          Hoàn tác
        </button>
      </div>
      <svg ref={svg} viewBox={`${x0 - le} ${Y(y1) - le} ${x1 - x0 + 2 * le} ${y1 - y0 + 2 * le + chu * 1.4}`}
        className={keo && batDau.current?.di ? "dang-keo" : undefined} role="group" aria-label={`Mặt bằng ${tenTang}, kéo thả được`}>
        {bac.map((b) => (
          <rect key={b.id} {...r(b.hcn)} fill="#EEEAE1" stroke="#9AA3AF" vectorEffect="non-scaling-stroke" />
        ))}
        {banCong.map((b) => (
          <rect key={b.id} {...r(b.hcn)} fill={b.id === chon ? "#DCE7F7" : "#F4F1EA"} stroke={b.id === chon ? NHAN : "#9AA3AF"}
            vectorEffect="non-scaling-stroke" className="bam-duoc" onClick={() => onChon(b.id)}>
            <title>{b.ten}</title>
          </rect>
        ))}
        {phong.map((p) => {
          const doi = keo?.loai === "tuong" && [...keo.t.nho, ...keo.t.lon].some((q) => q.id === p.id);
          return (
            <rect key={p.id} {...r(p.hcn)} fill={p.id === chon ? "#DCE7F7" : doi ? "#EEF4FC" : "#FFFFFF"} className="bam-duoc"
              data-phong={p.id} onClick={() => onChon(p.id)}>
              <title>{p.ten}</title>
            </rect>
          );
        })}
        {net.map((n, i) => {
          const mong = n.kieu === "mo" || n.kieu === "ho";
          return (
            <line key={i} x1={n.a[0]} y1={Y(n.a[1])} x2={n.b[0]} y2={Y(n.b[1])} stroke={mong ? "#9AA3AF" : NET} pointerEvents="none"
              strokeWidth={mong ? 1 : Math.max(DAY[n.kieu as "ngoai" | "ngan"], chu * (n.kieu === "ngoai" ? 0.3 : 0.15))}
              strokeLinecap={mong ? "butt" : "square"} strokeDasharray={mong ? "5 4" : undefined} vectorEffect={mong ? "non-scaling-stroke" : undefined} />
          );
        })}
        {cot.map((c) => {
          const d = Math.max(c.duong_kinh_m ?? 0.32, chu * 0.35);
          return (
            <circle key={c.id} cx={c.x} cy={Y(c.y)} r={d / 2} fill={c.id === chon ? NHAN : NET} className="bam-duoc" onClick={() => onChon(c.id)}>
              <title>{`Cột ${c.id}`}</title>
            </circle>
          );
        })}
        <g pointerEvents="none" fill="#3A404B" textAnchor="middle">
          {phong.map((p) => {
            const { rong, sau } = p.hcn;
            const so1 = Math.floor((rong - chu * 0.8) / (chu * 0.6));
            if (so1 < 4 || sau < chu * 1.5) return null;
            const dong = xuongDong(p.ten, so1, sau > chu * 2.8 ? 2 : 1);
            const kt = `${so(rong, 2)} × ${so(sau, 2)}`;
            const coKt = kt.length <= so1 + 1 && sau > chu * (1.25 * dong.length + 1.75);
            const n = dong.length + (coKt ? 1 : 0);
            const tren = Y(p.hcn.y + sau / 2) - ((n - 1) * chu * 1.25) / 2 + chu * 0.35;
            return (
              <g key={p.id}>
                {[...dong, ...(coKt ? [kt] : [])].map((d, i) => (
                  <text key={i} x={p.hcn.x + rong / 2} y={tren + i * chu * 1.25} fontSize={i < dong.length ? chu : chu * 0.88}
                    fontWeight={i < dong.length ? 600 : 400} fill={i < dong.length ? undefined : "#5A6170"}>
                    {d}
                  </text>
                ))}
              </g>
            );
          })}
        </g>
        {tuong.map((w) => {
          const dang = keo?.loai === "tuong" && keo.t.ma === w.ma;
          const v = dang ? keo.v : w.v;
          const [a, b] = w.doan;
          const h: HCN = w.theo === "x" ? { x: v - tay, y: a, rong: 2 * tay, sau: b - a } : { x: a, y: v - tay, rong: b - a, sau: 2 * tay };
          const vach = w.theo === "x" ? { x1: v, y1: Y(a), x2: v, y2: Y(b) } : { x1: a, y1: Y(v), x2: b, y2: Y(v) };
          return (
            <g key={w.ma} role="slider" tabIndex={khoa ? -1 : 0} aria-label={tenTuong(w)} aria-disabled={!!w.khoa || khoa}
              aria-orientation={w.theo === "x" ? "horizontal" : "vertical"} aria-valuemin={w.min} aria-valuemax={w.max} aria-valuenow={v}
              aria-valuetext={`${so(v, 2)} m`} className={`tay-keo ${w.khoa || khoa ? "bi-khoa" : w.theo === "x" ? "keo-ngang" : "keo-doc"}${dang ? " dang" : ""}`}
              onPointerDown={(e) => batTuong(e, w)} {...suKien} onKeyDown={(e) => phim(e, w)} onBlur={roi}>
              <title>{w.khoa ?? `${tenTuong(w)}: kéo để dời`}</title>
              <rect {...r(h)} fill="transparent" />
              <line {...vach} strokeWidth={chu * 0.35} strokeLinecap="round" />
            </g>
          );
        })}
        {cua.map((c) => {
          const p = phong.find((x) => x.id === c.phong)!;
          const [ax, ay, bx, by] = doanCua(p.hcn, c);
          const n = ngang(c.canh);
          const day = chu * 0.34;
          const o: HCN = n ? { x: ax, y: ay - day / 2, rong: bx - ax, sau: day } : { x: ax - day / 2, y: ay, rong: day, sau: by - ay };
          const bat: HCN = n ? { x: ax, y: ay - tay, rong: bx - ax, sau: 2 * tay } : { x: ax - tay, y: ay, rong: 2 * tay, sau: by - ay };
          const mauNet = c.id === chon ? NHAN : c.loai === "cua_so" ? "#4F87A8" : "#8A5A3B";
          const [tx, ty] = diemCanh(p.hcn, c.canh, tamCua(c, p.hcn));
          return (
            <g key={c.id} data-cua={c.id} role="button" tabIndex={0} aria-label={`${c.loai === "cua_so" ? "Cửa sổ" : "Cửa đi"} ${c.id}, ${p.ten}`}
              className={`tay-cua${khoa ? " bi-khoa" : ""}`} onPointerDown={(e) => batCua(e, c)} {...suKien} onKeyDown={(e) => phim(e, c)} onBlur={roi}>
              <title>{`${c.id}: kéo để dời`}</title>
              <rect {...r(bat)} fill="transparent" />
              <rect {...r(o)} fill="#FFFFFF" stroke={mauNet} strokeWidth={c.id === chon ? 2.5 : 1.5} vectorEffect="non-scaling-stroke" />
              {c.loai === "cua_so"
                ? <line x1={ax} y1={Y(ay)} x2={bx} y2={Y(by)} stroke={mauNet} strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
                : <circle cx={tx} cy={Y(ty)} r={day * 0.28} fill={mauNet} />}
            </g>
          );
        })}
        <text x={(x0 + x1) / 2} y={Y(y0) + le + chu * 0.6} fontSize={chu * 0.9} textAnchor="middle" fill="#5A6170">
          Phía đường
        </text>
      </svg>
      <p className={`trang-thai-keo${bao?.loi ? " bao-loi" : ""}`} role="status">
        {dangLuu ? "Đang lưu và kiểm tra nhanh…" : trangThai || bao?.noi || (vanDe > 0 && `Kiểm tra nhanh thấy ${vanDe} vấn đề mới, xem ở khung bên dưới. Bấm Hoàn tác để bỏ bước vừa rồi.`) || "Ô nâu là cửa đi, ô xanh là cửa sổ. Kích thước phòng theo mét, tính cả bề dày tường."}
      </p>
    </section>
  );
}
