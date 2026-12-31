// Màn 5: chế độ chuyên sâu (bản phác ChuyenSau). Cây bản thiết kế | sửa thông số (bản nháp, kiểm tra nhanh tức thì,
// xem dạng mã, dựng lại) và nhật ký công cụ | lịch sử phiên bản và cài đặt agent.
import { useEffect, useRef, useState, type ReactNode } from "react";
import { guiJson, layJson, LoiApi } from "../api";
import type { DuAn } from "../lib/du-an";
import { hoaDau } from "../lib/du-an";
import { so } from "../lib/so";
import {
  boBanSao,
  cayThietKe,
  cuaCungKieu,
  docSo,
  docTruong,
  kiemSo,
  mucTuCauKien,
  opSua,
  tenCua,
  tenMai,
  timChon,
  toTien,
  viTri,
  type BanThietKe,
  type CaiDat,
  type ChuyenSauData,
  type Cua,
  type KhuonMau,
  type KiemNhanh,
  type NutCay,
  type PhatHien,
  type PhienBan,
  type LuotNhatKy,
  type ThaoTac,
  type ThietKe,
  type Truong,
} from "../lib/thiet-ke";
import { opsHoanTac } from "../lib/keo-tha";
import { hanhDong, type HanhDong } from "../lib/them-xoa";
import { Link } from "../router";
import { MatBangKeo } from "./MatBangKeo";
import { MatBang, MatDungCua, tangCua } from "./MinhHoa";

type LoiTruong = { muc: string; id: string | null; truong: string; thong_diep: string };
/** Gửi một lô thao tác; trả null nếu được, lời lỗi chung, hoặc lỗi từng ô. */
type Luu = (ops: ThaoTac[], chonSau?: string, keo?: string[]) => Promise<string | LoiTruong[] | null>;

let khuonMau: Promise<KhuonMau> | null = null;
const layKhuonMau = () => (khuonMau ??= layJson<KhuonMau>("/api/khuon-mau"));

/** Mục đang chọn nằm trong đường dẫn (?chon=…): tải lại trang hay mở từ hình 3D vẫn đúng mục. Không thêm lịch sử
 * trình duyệt mỗi lần bấm cây (nút lùi vẫn về màn trước). */
function useChon(): [string | null, (k: string) => void] {
  const [chon, setChon] = useState(() => new URLSearchParams(location.search).get("chon"));
  const dat = (k: string) => {
    history.replaceState(null, "", `${location.pathname}?chon=${encodeURIComponent(k)}`);
    setChon(k);
  };
  return [chon, dat];
}

// ───────────────────────── cây ─────────────────────────

function Cay({
  ma,
  nut,
  chon,
  mo,
  doiMo,
  onChon,
  cap = 0,
}: {
  ma: string;
  nut: NutCay[];
  chon: string;
  mo: Set<string>;
  doiMo: (k: string) => void;
  onChon: (k: string) => void;
  cap?: number;
}) {
  return (
    <ul className="ds-cay" role="list">
      {nut.map((n) => {
        const moRa = mo.has(n.khoa);
        const ten = (
          <>
            <span className="ten-nut">{n.nhan}</span>
            {n.phu && <span className="phu-nut">{n.phu}</span>}
          </>
        );
        return (
          <li key={n.khoa}>
            <div className="dong-cay" style={{ paddingLeft: 4 + cap * 16 }}>
              {n.con ? (
                <button
                  type="button"
                  className="mo-nut"
                  aria-expanded={moRa}
                  aria-label={`${moRa ? "Thu" : "Mở"} ${n.nhan}`}
                  onClick={() => doiMo(n.khoa)}
                >
                  <span aria-hidden="true">{moRa ? "▾" : "▸"}</span>
                </button>
              ) : (
                <span className="mo-nut" aria-hidden="true" />
              )}
              {n.lienKet ? (
                <Link href={`/du-an/${ma}/${n.lienKet}`} className="chon-nut">
                  {ten}
                  <span className="sr-only"> (mở bảng khối lượng)</span>
                </Link>
              ) : (
                <button
                  type="button"
                  className="chon-nut"
                  aria-current={n.khoa === chon ? "true" : undefined}
                  onClick={() => (n.khoa.startsWith("_khoi") ? doiMo(n.khoa) : onChon(n.khoa))}
                >
                  {ten}
                </button>
              )}
            </div>
            {n.con && moRa && <Cay ma={ma} nut={n.con} chon={chon} mo={mo} doiMo={doiMo} onChon={onChon} cap={cap + 1} />}
          </li>
        );
      })}
    </ul>
  );
}

// ───────────────────────── ô nhập ─────────────────────────

const hienSo = (v: unknown) => (typeof v === "number" ? so(v, 3) : "");

function nhanO(f: Truong): string {
  return f.don_vi ? `${f.nhan} (${f.don_vi})` : f.nhan;
}

function OSo({ f, v, id, loi, luu }: { f: Truong; v: unknown; id: string; loi?: string; luu: (x: unknown) => Promise<string | null> }) {
  const [chu, setChu] = useState(hienSo(v));
  const [loiCuc, setLoiCuc] = useState<string | null>(null);
  useEffect(() => setChu(hienSo(v)), [v]);
  const xong = async () => {
    const x = docSo(chu);
    if (x === undefined) return setLoiCuc("Gõ một số, ví dụ 1,6");
    if (x === null && !f.trong) return setLoiCuc("Cần một số");
    if (x !== null) {
      const sai = kiemSo(x, f);
      if (sai) return setLoiCuc(sai);
    }
    setLoiCuc(null);
    if (x === (v ?? null)) return setChu(hienSo(v));
    setLoiCuc(await luu(x));
  };
  const baoLoi = loiCuc ?? loi;
  return (
    <div className="o-truong">
      <label htmlFor={id}>{nhanO(f)}</label>
      <input
        id={id}
        inputMode="decimal"
        autoComplete="off"
        value={chu}
        placeholder={f.trong?.split(" (")[0]}
        aria-invalid={baoLoi ? true : undefined}
        aria-describedby={baoLoi ? `${id}-loi` : f.trong ? `${id}-goi-y` : undefined}
        onChange={(e) => setChu(e.target.value)}
        onBlur={xong}
        onKeyDown={(e) => {
          if (e.key === "Enter") (e.target as HTMLInputElement).blur();
          if (e.key === "Escape") {
            setChu(hienSo(v));
            setLoiCuc(null);
          }
        }}
      />
      {baoLoi ? (
        <span id={`${id}-loi`} className="loi-o">
          {baoLoi}
        </span>
      ) : (
        f.trong && (
          <span id={`${id}-goi-y`} className="goi-y-o">
            Để trống: {f.trong}
          </span>
        )
      )}
    </div>
  );
}

function OChu({ f, v, id, loi, luu }: { f: Truong; v: unknown; id: string; loi?: string; luu: (x: unknown) => Promise<string | null> }) {
  const [chu, setChu] = useState(String(v ?? ""));
  const [loiCuc, setLoiCuc] = useState<string | null>(null);
  useEffect(() => setChu(String(v ?? "")), [v]);
  const xong = async () => {
    const t = chu.trim();
    if (!t) return setLoiCuc("Không để trống");
    setLoiCuc(null);
    if (t === v) return;
    setLoiCuc(await luu(t));
  };
  const baoLoi = loiCuc ?? loi;
  return (
    <div className="o-truong">
      <label htmlFor={id}>{f.nhan}</label>
      <input
        id={id}
        autoComplete="off"
        value={chu}
        aria-invalid={baoLoi ? true : undefined}
        aria-describedby={baoLoi ? `${id}-loi` : undefined}
        onChange={(e) => setChu(e.target.value)}
        onBlur={xong}
        onKeyDown={(e) => {
          if (e.key === "Enter") (e.target as HTMLInputElement).blur();
          if (e.key === "Escape") setChu(String(v ?? ""));
        }}
      />
      {baoLoi && (
        <span id={`${id}-loi`} className="loi-o">
          {baoLoi}
        </span>
      )}
    </div>
  );
}

function OChon({
  f,
  v,
  id,
  lua,
  loi,
  luu,
}: {
  f: Truong;
  v: unknown;
  id: string;
  lua: [string, string][];
  loi?: string;
  luu: (x: unknown) => Promise<string | null>;
}) {
  const [loiCuc, setLoiCuc] = useState<string | null>(null);
  const baoLoi = loiCuc ?? loi;
  return (
    <div className="o-truong">
      <label htmlFor={id}>{f.nhan}</label>
      <select
        id={id}
        value={String(v ?? "")}
        aria-invalid={baoLoi ? true : undefined}
        aria-describedby={baoLoi ? `${id}-loi` : undefined}
        onChange={async (e) => setLoiCuc(await luu(e.target.value === "" && f.trong ? null : e.target.value))}
      >
        {f.trong && <option value="">{hoaDau(f.trong)}</option>}
        {!lua.some(([k]) => k === v) && !(f.trong && v == null) && <option value={String(v ?? "")}>{String(v ?? "")}</option>}
        {lua.map(([k, n]) => (
          <option key={k} value={k}>
            {n}
          </option>
        ))}
      </select>
      {baoLoi && (
        <span id={`${id}-loi`} className="loi-o">
          {baoLoi}
        </span>
      )}
    </div>
  );
}

function ONhieu({
  f,
  v,
  id,
  lua,
  luu,
}: {
  f: Truong;
  v: unknown;
  id: string;
  lua: [string, string][];
  luu: (x: unknown) => Promise<string | null>;
}) {
  const ds = Array.isArray(v) ? (v as string[]) : null;
  const [loi, setLoi] = useState<string | null>(null);
  const doi = async (k: string, bat: boolean) => {
    const cu = ds ?? [];
    const moi = bat ? [...cu, k].filter((x, i, a) => a.indexOf(x) === i) : cu.filter((x) => x !== k);
    setLoi(await luu(moi));
  };
  return (
    <fieldset className="o-truong o-nhieu" aria-describedby={loi ? `${id}-loi` : undefined}>
      <legend>{f.nhan}</legend>
      {lua.length === 0 && <span className="goi-y-o">Không có lựa chọn nào.</span>}
      <div className="hang-hop">
        {lua.map(([k, n]) => (
          <label key={k} className="hop-chon">
            <input type="checkbox" checked={ds?.includes(k) ?? false} onChange={(e) => doi(k, e.target.checked)} />
            {n}
          </label>
        ))}
      </div>
      {f.trong &&
        (ds === null ? (
          <span className="goi-y-o">Đang để tự động: {f.trong}</span>
        ) : (
          <button type="button" className="nut-chu" onClick={async () => setLoi(await luu(null))}>
            Về tự động ({f.trong})
          </button>
        ))}
      {loi && (
        <span id={`${id}-loi`} className="loi-o">
          {loi}
        </span>
      )}
    </fieldset>
  );
}

function OBat({ f, v, id, luu }: { f: Truong; v: unknown; id: string; luu: (x: unknown) => Promise<string | null> }) {
  const [loi, setLoi] = useState<string | null>(null);
  return (
    <div className="o-truong o-bat">
      <label className="hop-chon" htmlFor={id}>
        <input id={id} type="checkbox" checked={v === undefined ? f.khoa === "co_san" : v === true} onChange={async (e) => setLoi(await luu(e.target.checked))} />
        {f.nhan}
      </label>
      {loi && <span className="loi-o">{loi}</span>}
    </div>
  );
}

// ───────────────────────── sửa thông số ─────────────────────────

function luaChon(f: Truong, it: Record<string, unknown>, bt: BanThietKe): [string, string][] {
  if (f.lua_chon_theo) return f.lua_chon_theo[String(it.loai)] ?? [];
  if (f.lua_chon) return f.lua_chon;
  if (f.tham_chieu === "tang") return bt.tang.filter((t) => t.id !== it.id).map((t) => [t.id, t.ten]);
  if (f.tham_chieu === "phong_cung_tang")
    return bt.phong.filter((p) => p.tang === it.tang && p.id !== it.id).map((p) => [p.id, p.ten]);
  return [];
}

function BangThongSo({
  muc,
  it,
  bt,
  kh,
  luu,
}: {
  muc: string;
  it: Record<string, unknown>;
  bt: BanThietKe;
  kh: KhuonMau;
  luu: Luu;
}) {
  const [loi, setLoi] = useState<LoiTruong[]>([]);
  const [caDay, setCaDay] = useState(false);
  const id = it.id as string | undefined;
  const anhEm = muc === "cua" ? cuaCungKieu(bt, it as unknown as Cua) : [];

  const luuTruong = (khoa: string) => async (v: unknown) => {
    const ids = caDay && anhEm.length ? [id!, ...anhEm.map((c) => c.id)] : [id];
    const r = await luu(ids.map((x) => opSua(muc, x, khoa, v)));
    if (Array.isArray(r)) {
      setLoi(r);
      return r.find((x) => x.truong === khoa)?.thong_diep ?? r[0]?.thong_diep ?? "Chưa lưu được";
    }
    setLoi([]);
    return r;
  };
  const truong = kh.muc[muc]?.truong ?? [];
  const tangCua =
    muc === "cua" ? bt.tang.find((t) => t.id === bt.phong.find((p) => p.id === it.phong)?.tang)?.ten : undefined;
  return (
    <div className="luoi-o">
      {truong.map((f) => {
        const oid = `o-${muc}-${id ?? "chung"}-${f.khoa.replace(".", "-")}`;
        const v = docTruong(it, f.khoa);
        const loiO = loi.find((x) => x.truong === f.khoa)?.thong_diep;
        const p = { f, v, id: oid, luu: luuTruong(f.khoa) };
        if (f.kieu === "so") return <OSo key={f.khoa} {...p} loi={loiO} />;
        if (f.kieu === "chu") return <OChu key={f.khoa} {...p} loi={loiO} />;
        if (f.kieu === "bat") return <OBat key={f.khoa} {...p} />;
        if (f.kieu === "nhieu") return <ONhieu key={f.khoa} {...p} lua={luaChon(f, it, bt)} />;
        return <OChon key={f.khoa} {...p} lua={luaChon(f, it, bt)} loi={loiO} />;
      })}
      {anhEm.length > 0 && (
        <label className="hop-chon ca-dong">
          <input type="checkbox" checked={caDay} onChange={(e) => setCaDay(e.target.checked)} />
          Áp dụng cho cả {anhEm.length + 1} {kh.ten_loai_cua[String(it.loai)]?.toLocaleLowerCase("vi-VN") ?? "cửa"} cùng
          kiểu ở {tangCua?.toLocaleLowerCase("vi-VN")} ({[id, ...anhEm.map((c) => c.id)].join(", ")})
        </label>
      )}
    </div>
  );
}

function PhongCach({ bt, kh, luu }: { bt: BanThietKe; kh: KhuonMau; luu: Luu }) {
  const goi = bt.phong_cach?.goi ?? "tan_co_dien";
  const rieng = bt.phong_cach?.vat_lieu ?? {};
  const mau = kh.phong_cach.vai_tro[goi] ?? {};
  const [loi, setLoi] = useState<string | null>(null);
  const gui = async (ops: ThaoTac[]) => {
    const r = await luu(ops);
    setLoi(Array.isArray(r) ? r.map((x) => x.thong_diep).join("; ") : r);
  };
  return (
    <div className="luoi-o">
      <div className="o-truong">
        <label htmlFor="o-goi">Gói phong cách</label>
        <select id="o-goi" value={goi} onChange={(e) => gui([opSua("phong_cach", undefined, "goi", e.target.value)])}>
          {kh.phong_cach.goi.map(([k, n]) => (
            <option key={k} value={k}>
              {n}
            </option>
          ))}
        </select>
      </div>
      {Object.keys(mau).map((role) => {
        const v = rieng[role] ?? mau[role];
        return (
          <div className="o-truong" key={role}>
            <label htmlFor={`o-vl-${role}`}>
              {kh.phong_cach.nhan_vai_tro[role] ?? role}
              {rieng[role] && rieng[role] !== mau[role] && <span className="da-doi"> · đã đổi</span>}
            </label>
            <select
              id={`o-vl-${role}`}
              value={v}
              onChange={(e) => {
                const x = e.target.value;
                // chọn lại vật liệu mặc định của gói = bỏ phần đổi riêng
                const gt = x === mau[role] ? (rieng[role] ? null : undefined) : x;
                if (gt !== undefined) gui([opSua("phong_cach", undefined, `vat_lieu.${role}`, gt)]);
              }}
            >
              {kh.phong_cach.vat_lieu.map(([k, n]) => (
                <option key={k} value={k}>
                  {n}
                  {k === mau[role] ? " (mặc định)" : ""}
                </option>
              ))}
            </select>
          </div>
        );
      })}
      {loi && <p className="loi-o ca-dong">{loi}</p>}
    </div>
  );
}

function DongVanDe({ f }: { f: PhatHien }) {
  return (
    <article className={`van-de${f.muc === "loi" ? "" : " van-de-canh-bao"}`}>
      <span className="loai-van-de">{f.nhom_ten.toLocaleUpperCase("vi-VN")}</span>
      <span className="chi-tiet-van-de">{hoaDau(f.noi_dung)}</span>
    </article>
  );
}

function KhungKiem({ k, coNhap, khoa }: { k: KiemNhanh; coNhap: boolean; khoa: string }) {
  const cuaMuc = k.phat_hien.filter((f) => f.doi_tuong.includes(khoa) && !k.moi.some((m) => m.ma === f.ma && m.doi_tuong.join() === f.doi_tuong.join()));
  return (
    <div className="khung-kiem" role="status" aria-live="polite">
      {!k.dung_duoc && (
        <p className="bao-loi">
          <strong>Chưa dựng được:</strong> bản nháp còn lỗi dữ liệu. Sửa lại thông số theo lời báo dưới đây hoặc huỷ thay đổi.
        </p>
      )}
      {k.moi.length > 0 ? (
        <>
          <span className="chu-dam nho">{coNhap ? "Thay đổi của bạn làm phát sinh:" : "Vấn đề:"}</span>
          {k.moi.slice(0, 5).map((f, i) => (
            <DongVanDe key={i} f={f} />
          ))}
          {k.moi.length > 5 && <span className="chu-phu nho">… và {k.moi.length - 5} vấn đề khác.</span>}
          {k.dung_duoc && (
            <span className="chu-phu nho">
              Bạn vẫn dựng được với các vấn đề này; báo cáo sẽ ghi lại, agent không tự sửa thay bạn.
            </span>
          )}
        </>
      ) : (
        <p className="bao-dat">
          {coNhap ? "Kiểm tra nhanh trên bản nháp: không phát sinh vấn đề mới." : "Kiểm tra nhanh trên bản thiết kế:"}{" "}
          {coNhap ? "" : k.dem.loi + k.dem.canh_bao === 0 ? "không có vấn đề." : `${k.dem.loi} lỗi, ${k.dem.canh_bao} cảnh báo.`}
        </p>
      )}
      {k.het.length > 0 && (
        <p className="bao-dat">
          Đã hết {k.het.length} vấn đề: {k.het.slice(0, 3).map((f) => hoaDau(f.noi_dung)).join("; ")}
          {k.het.length > 3 ? "…" : ""}
        </p>
      )}
      {cuaMuc.length > 0 && (
        <details className="van-de-muc">
          <summary>Vấn đề sẵn có ở mục này ({cuaMuc.length})</summary>
          {cuaMuc.map((f, i) => (
            <DongVanDe key={i} f={f} />
          ))}
        </details>
      )}
    </div>
  );
}

function ThanhNhap({ ma, tk, onBo }: { ma: string; tk: ThietKe; onBo: () => Promise<void> }) {
  const [hoi, setHoi] = useState(false);
  const [dangGui, setDangGui] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const n = tk.nhap!;
  const dung = async () => {
    setDangGui(true);
    setLoi(null);
    try {
      await guiJson(`/api/du-an/${encodeURIComponent(ma)}/nhap/dung`, {});
    } catch (e) {
      setLoi(e instanceof LoiApi ? e.message : String(e));
    } finally {
      setDangGui(false);
    }
  };
  return (
    <section className="thanh-nhap" aria-labelledby="tieu-de-nhap">
      <h2 id="tieu-de-nhap" className="nho-hon">
        Thay đổi chưa dựng ({n.thay_doi.length})
      </h2>
      <ul className="ds-thay-doi">
        {n.thay_doi.map((t, i) => (
          <li key={i}>{t}</li>
        ))}
      </ul>
      {n.cu && (
        <p className="luu-y">
          Bản nháp này sửa từ phiên bản {n.tu_ban}, nhưng sau đó đã có phiên bản {tk.phien_ban}. Dựng bản nháp sẽ thay
          những gì phiên bản {tk.phien_ban} đã đổi.
        </p>
      )}
      {loi && <p className="bao-loi">{loi}</p>}
      <div className="hang-nut-lon">
        <button type="button" className="nut nut-chinh-nho" disabled={!tk.kiem_tra?.dung_duoc || dangGui} onClick={dung}>
          {dangGui ? "Đang gửi…" : "Kiểm tra đầy đủ và dựng lại"}
        </button>
        <button
          type="button"
          className={`nut${hoi ? " nut-do" : ""}`}
          onClick={async () => {
            if (!hoi) return setHoi(true);
            await onBo();
            setHoi(false);
          }}
          onBlur={() => setHoi(false)}
        >
          {hoi ? `Bấm lần nữa để bỏ ${n.thay_doi.length} thay đổi` : "Huỷ thay đổi"}
        </button>
        <span className="chu-phu nho">Dựng lại khoảng 1 phút, không gọi AI; máy chạy một việc nặng mỗi lúc.</span>
      </div>
    </section>
  );
}

/** Nút thêm, nhân bản, chia, gộp, xoá cho mục đang chọn. Việc xoá phải bấm hai lần: bản nháp chỉ huỷ được cả loạt. */
function NutHanhDong({ ds, luu }: { ds: HanhDong[]; luu: Luu }) {
  const [hoi, setHoi] = useState<string | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [dang, setDang] = useState(false);
  if (!ds.length) return null;
  const bam = async (h: HanhDong) => {
    setLoi(null);
    if (h.xoa && hoi !== h.nhan) return setHoi(h.nhan);
    setHoi(null);
    const r = h.lam();
    if ("loi" in r) return setLoi(r.loi);
    setDang(true);
    const e = await luu(r.ops, r.chon);
    setDang(false);
    if (e) setLoi(Array.isArray(e) ? e.map((x) => `${x.truong || x.muc} ${x.thong_diep}`).join("; ") : e);
  };
  return (
    <div className="hanh-dong-muc">
      <div className="hang-nut" role="group" aria-label="Thêm, nhân bản, xoá">
        {ds.map((h) => (
          <button
            key={h.nhan}
            type="button"
            className={`nut nut-nho${h.xoa ? " nut-do" : ""}`}
            disabled={dang}
            onClick={() => bam(h)}
            onBlur={() => setHoi(null)}
          >
            {hoi === h.nhan ? `Bấm lần nữa: ${h.nhan.toLocaleLowerCase("vi-VN")}` : h.nhan}
          </button>
        ))}
      </div>
      {loi && (
        <p className="luu-y" role="status">
          {loi}
        </p>
      )}
    </div>
  );
}

function ThongTinChung({ muc, bt }: { muc: string; bt: BanThietKe }) {
  if (muc === "gia_dinh")
    return (bt.gia_dinh ?? []).length ? (
      <ul className="ds-thay-doi">
        {(bt.gia_dinh ?? []).map((g, i) => (
          <li key={i}>{g}</li>
        ))}
      </ul>
    ) : (
      <p className="chu-phu nho">Agent không phải tự quyết điều gì.</p>
    );
  return (
    <p className="nho chu-dam">
      Khung bê tông cốt thép tự sinh từ mặt bằng: cột ở góc phòng và giao tường, dầm theo tường, móng đơn dưới cột, cạnh
      ngắn mỗi ô sàn không quá 8 m. Không sửa trực tiếp ở đây: đổi phòng hay khối thì khung tự sinh lại khi dựng. Cần
      kỹ sư có chứng chỉ kiểm tra.
    </p>
  );
}

function SuaMuc({
  khoa,
  tk,
  kh,
  luu,
  ghiChu,
  ma,
  onBo,
}: {
  khoa: string;
  tk: ThietKe;
  kh: KhuonMau;
  luu: Luu;
  ghiChu: string | null;
  ma: string;
  onBo: () => Promise<void>;
}) {
  const [xemMa, setXemMa] = useState(false);
  const bt = tk.ban_thiet_ke!;
  const c = timChon(khoa, bt);
  if (!c) return <p className="chu-phu">Mục này không còn trong bản thiết kế.</p>;
  const it = c.it as Record<string, unknown>;
  const ten =
    c.muc === "cua"
      ? tenCua(it as unknown as Cua, kh)
      : c.muc === "mai"
        ? tenMai(it as never, kh)
        : c.muc === "khoi"
          ? `Khối ${it.id}`
          : c.muc === "cot"
            ? `Cột ${it.id}`
            : c.muc === "bac"
              ? `Bậc tam cấp ${it.id}`
              : c.muc === "khu_dat"
                ? "Khu đất"
                : c.muc === "phong_cach"
                  ? "Phong cách"
                  : c.muc === "gia_dinh"
                    ? "Điều agent tự quyết"
                    : c.muc === "ket_cau"
                      ? "Kết cấu sơ bộ"
                      : String(it.ten ?? it.id);
  const phu = viTri(khoa, bt, kh) || (c.muc === "khu_dat" ? "Kích thước lô và cao độ sân" : "");
  const suaDuoc = c.muc in kh.muc || c.muc === "phong_cach";
  let hinh: ReactNode = null;
  if (c.muc === "cua") hinh = <MatDungCua c={it as unknown as Cua} />;
  else if (["khoi", "mai", "bac", "khu_dat"].includes(c.muc))
    hinh = <MatBang bt={bt} chon={khoa} />;
  const json = c.muc === "ket_cau" ? null : JSON.stringify(it, null, 2);
  return (
    <section className="the khoi sua-muc" aria-labelledby="ten-muc">
      <div className="dau-sua">
        <div className="cot-ten">
          <h2 id="ten-muc">{ten}</h2>
          {phu && <span className="chu-phu nho">{phu}</span>}
        </div>
        {json && (
          <div role="group" aria-label="Cách xem" className="nhom-xem">
            <button type="button" aria-pressed={!xemMa} onClick={() => setXemMa(false)}>
              Thông số
            </button>
            <button type="button" aria-pressed={xemMa} onClick={() => setXemMa(true)}>
              Xem dạng mã
            </button>
          </div>
        )}
      </div>
      {ghiChu && <p className="luu-y">{ghiChu}</p>}
      {!tk.khoa && <NutHanhDong ds={hanhDong(bt, khoa)} luu={luu} />}
      {xemMa && json ? (
        <>
          <pre className="ma-json" tabIndex={0} aria-label={`Dữ liệu của ${ten}`}>
            {json}
          </pre>
          <span className="chu-phu nho">
            Đây đúng là dữ liệu agent đọc và sửa. Mô hình 3D, bản vẽ và khối lượng đều dựng lại từ đây.
          </span>
        </>
      ) : (
        <div className="hai-cot-sua">
          <div className="cot-o">
            {c.muc === "phong_cach" ? (
              <PhongCach bt={bt} kh={kh} luu={luu} />
            ) : suaDuoc ? (
              <BangThongSo key={khoa} muc={c.muc} it={it} bt={bt} kh={kh} luu={luu} />
            ) : (
              <ThongTinChung muc={c.muc} bt={bt} />
            )}
          </div>
          {hinh}
        </div>
      )}
      {tk.kiem_tra && <KhungKiem k={tk.kiem_tra} coNhap={!!tk.nhap} khoa={khoa} />}
      {tk.nhap ? (
        <ThanhNhap ma={ma} tk={tk} onBo={onBo} />
      ) : (
        <p className="chu-phu nho">
          Sửa một ô rồi nhấn Enter hoặc bấm ra ngoài: thay đổi lưu thành bản nháp và được kiểm tra nhanh ngay. Bản đã
          giao chỉ đổi khi bạn bấm "Kiểm tra đầy đủ và dựng lại".
        </p>
      )}
    </section>
  );
}

// ───────────────────────── nhật ký, lịch sử, cài đặt ─────────────────────────

function NhatKy({ luot }: { luot: LuotNhatKy[] }) {
  const [i, setI] = useState(0);
  if (!luot.length) return null;
  const l = luot[Math.min(i, luot.length - 1)];
  return (
    <section className="the khoi" aria-labelledby="tieu-de-nhat-ky">
      <div className="hang-giua dau-nhat-ky">
        <h2 id="tieu-de-nhat-ky">Nhật ký agent</h2>
        {luot.length > 1 ? (
          <select aria-label="Chọn lượt" value={i} onChange={(e) => setI(Number(e.target.value))} className="chon-luot">
            {luot.map((x, k) => (
              <option key={k} value={k}>
                {k === 0 ? `Lần gần nhất · ${x.tieu_de}` : x.tieu_de}
              </option>
            ))}
          </select>
        ) : (
          <span className="chu-phu nho">{l.tieu_de}</span>
        )}
      </div>
      <span className="chu-phu nho-hon">Từng công cụ agent đã gọi, theo thứ tự</span>
      {l.dong.length === 0 ? (
        <p className="chu-phu nho">Lượt này không gọi công cụ nào.</p>
      ) : (
        <div className="bang-nhat-ky" role="table" aria-label={`Nhật ký: ${l.tieu_de}`}>
          {l.dong.map((r, k) => (
            <div key={k} role="row" className={`dong-nhat-ky${r.loi ? " loi" : ""}`}>
              <span role="cell" className="gio">
                {r.gio}
              </span>
              <span role="cell" className="cong-cu">
                {r.cong_cu}
              </span>
              <span role="cell">{r.tom_tat}</span>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}

function SoSanh({ ma, a, b }: { ma: string; a: number; b: number }) {
  const [ds, setDs] = useState<string[] | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  useEffect(() => {
    layJson<{ thay_doi: string[] }>(`/api/du-an/${encodeURIComponent(ma)}/so-sanh/${a}/${b}`).then(
      (r) => setDs(r.thay_doi),
      (e: Error) => setLoi(e.message),
    );
  }, [ma, a, b]);
  if (loi) return <p className="loi-o">{loi}</p>;
  if (!ds) return <p className="chu-phu nho">Đang so sánh…</p>;
  return (
    <div className="so-sanh">
      <span className="chu-phu nho-hon">
        Từ phiên bản {a} tới bản đang dùng ({b}):
      </span>
      {ds.length ? (
        <ul className="ds-thay-doi">
          {ds.slice(0, 12).map((t, i) => (
            <li key={i}>{t}</li>
          ))}
          {ds.length > 12 && <li>… và {ds.length - 12} thay đổi khác</li>}
        </ul>
      ) : (
        <span className="nho">Hai bản giống nhau.</span>
      )}
    </div>
  );
}

function LichSu({ ma, ds, tk }: { ma: string; ds: PhienBan[]; tk: ThietKe }) {
  const [tatCa, setTatCa] = useState(false);
  const [soSanh, setSoSanh] = useState<number | null>(null);
  const [dangGui, setDangGui] = useState<number | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const chinh = ds.filter((v) => v.da_giao || v.hien_tai);
  const hien = tatCa ? ds : chinh;
  const quayLai = async (n: number) => {
    setDangGui(n);
    setLoi(null);
    try {
      await guiJson(`/api/du-an/${encodeURIComponent(ma)}/quay-lai`, { phien_ban: n });
    } catch (e) {
      setLoi(e instanceof LoiApi ? e.message : String(e));
    } finally {
      setDangGui(null);
    }
  };
  return (
    <section className="the khoi lich-su" aria-labelledby="tieu-de-lich-su">
      <h2 id="tieu-de-lich-su">Lịch sử phiên bản</h2>
      {tk.nhap && (
        <div className="ban-nhap">
          <span className="chu-dam-ten">Bản nháp · đang sửa</span>
          <span className="nho">
            {tk.nhap.thay_doi.slice(0, 2).join("; ")}
            {tk.nhap.thay_doi.length > 2 ? ` và ${tk.nhap.thay_doi.length - 2} thay đổi khác` : ""}
          </span>
          <span className="nho-hon chu-canh-bao">Chưa kiểm tra đầy đủ</span>
        </div>
      )}
      {loi && <p className="bao-loi">{loi}</p>}
      <ol className="ds-phien-ban" reversed>
        {hien.map((v) => (
          <li key={v.so} className={v.hien_tai ? "dang-dung" : undefined}>
            <div className="hang-giua">
              <span className="chu-dam-ten">
                Phiên bản {v.so}
                {v.hien_tai && <span className="nhan nhan-dat">Đang dùng</span>}
              </span>
              <span className="chu-phu nho-hon">{v.luc}</span>
            </div>
            <span className="nho">{v.noi_dung || "—"}</span>
            <span className="chu-phu nho-hon">
              {[v.ai, v.ket_qua].filter(Boolean).join(" · ")}
              {!v.da_giao && !v.hien_tai ? " · bản trung gian" : ""}
            </span>
            {!v.hien_tai && tk.phien_ban && (
              <div className="hang-lien-ket">
                <button
                  type="button"
                  className="nut-chu"
                  aria-expanded={soSanh === v.so}
                  onClick={() => setSoSanh(soSanh === v.so ? null : v.so)}
                >
                  So sánh
                </button>
                {v.quay_lai_duoc && (
                  <button type="button" className="nut-chu" disabled={dangGui !== null} onClick={() => quayLai(v.so)}>
                    {dangGui === v.so ? "Đang gửi…" : "Quay lại bản này"}
                  </button>
                )}
              </div>
            )}
            {soSanh === v.so && tk.phien_ban && <SoSanh ma={ma} a={v.so} b={tk.phien_ban} />}
          </li>
        ))}
      </ol>
      {ds.length > chinh.length && (
        <button type="button" className="nut-chu" aria-expanded={tatCa} onClick={() => setTatCa(!tatCa)}>
          {tatCa ? "Chỉ hiện các bản đã giao" : `Hiện cả ${ds.length - chinh.length} bản trung gian của agent`}
        </button>
      )}
      <span className="chu-phu nho-hon">Quay lại một bản cũ lưu thành phiên bản mới, không xoá bản nào.</span>
    </section>
  );
}

function CaiDatAgent() {
  const [c, setC] = useState<CaiDat | null>(null);
  const [sua, setSua] = useState(false);
  const [vong, setVong] = useState("");
  const [diem, setDiem] = useState("");
  const [loi, setLoi] = useState<string | null>(null);
  useEffect(() => {
    layJson<CaiDat>("/api/cai-dat").then(setC, (e: Error) => setLoi(e.message));
  }, []);
  if (!c) return loi ? <p className="bao-loi">{loi}</p> : null;
  const moSua = () => {
    setVong(String(c.so_vong));
    setDiem(so(c.diem_anh, 1));
    setLoi(null);
    setSua(true);
  };
  const luu = async () => {
    const v = docSo(vong);
    const dd = docSo(diem);
    const [v0, v1] = c.gioi_han.so_vong;
    const [d0, d1] = c.gioi_han.diem_anh;
    if (typeof v !== "number" || !Number.isInteger(v) || v < v0 || v > v1)
      return setLoi(`Số vòng là số nguyên từ ${v0} tới ${v1}.`);
    if (typeof dd !== "number" || dd < d0 || dd > d1) return setLoi(`Điểm hình ảnh từ ${so(d0)} tới ${so(d1)}.`);
    try {
      setC(await guiJson<CaiDat>("/api/cai-dat", { so_vong: v, diem_anh: dd }, "PUT"));
      setSua(false);
    } catch (e) {
      setLoi(e instanceof LoiApi ? e.message : String(e));
    }
  };
  return (
    <section className="the khoi" aria-labelledby="tieu-de-cai-dat">
      <h2 id="tieu-de-cai-dat">Cài đặt agent</h2>
      {sua ? (
        <form
          className="luoi-o mot-cot"
          onSubmit={(e) => {
            e.preventDefault();
            luu();
          }}
        >
          <div className="o-truong">
            <label htmlFor="o-so-vong">Số vòng tự sửa tối đa</label>
            <input id="o-so-vong" inputMode="numeric" value={vong} onChange={(e) => setVong(e.target.value)} />
            <span className="goi-y-o">
              Từ {c.gioi_han.so_vong[0]} tới {c.gioi_han.so_vong[1]}; mặc định {c.mac_dinh.so_vong}
            </span>
          </div>
          <div className="o-truong">
            <label htmlFor="o-diem-anh">Điểm hình ảnh cần đạt (thang 10)</label>
            <input id="o-diem-anh" inputMode="decimal" value={diem} onChange={(e) => setDiem(e.target.value)} />
            <span className="goi-y-o">
              Từ {so(c.gioi_han.diem_anh[0])} tới {so(c.gioi_han.diem_anh[1])}; mặc định {so(c.mac_dinh.diem_anh)}. Căn
              biệt thự mẫu đã duyệt được chấm 7.
            </span>
          </div>
          {loi && <p className="loi-o">{loi}</p>}
          <div className="hang-nut">
            <button type="submit" className="nut nut-chinh-nho">
              Lưu
            </button>
            <button type="button" className="nut" onClick={() => setSua(false)}>
              Huỷ
            </button>
          </div>
          <span className="chu-phu nho-hon">Dùng chung cho mọi dự án, áp từ lần agent chạy sau.</span>
        </form>
      ) : (
        <>
          <dl className="bang-gia-dinh">
            <div>
              <dt>Số vòng tự sửa tối đa</dt>
              <dd>{c.so_vong}</dd>
            </div>
            <div>
              <dt>Điểm hình ảnh cần đạt</dt>
              <dd>{so(c.diem_anh, 1)} / 10</dd>
            </div>
            <div>
              <dt>Model AI</dt>
              <dd>{c.model}</dd>
            </div>
            <div>
              <dt>Lượt gọi AI hôm nay</dt>
              <dd>{c.luot_hom_nay}</dd>
            </div>
            <div>
              <dt>Tải máy</dt>
              <dd>
                {c.viec_nang} việc nặng mỗi lúc, render {c.luong_render} luồng
              </dd>
            </div>
          </dl>
          <span className="chu-phu nho-hon">
            Lượt gọi đếm các việc chạy từ giao diện này; hạn mức của gói miễn phí xem trong Google AI Studio.
          </span>
          <button type="button" className="nut nut-nho canh-trai" onClick={moSua}>
            Sửa cài đặt
          </button>
        </>
      )}
    </section>
  );
}

// ───────────────────────── màn ─────────────────────────

export default function ChuyenSau({ d }: { d: DuAn }) {
  const ma = d.ma;
  const [kh, setKh] = useState<KhuonMau | null>(null);
  const [data, setData] = useState<ChuyenSauData | null>(null);
  const [loi, setLoi] = useState<string | null>(null);
  const [chonUrl, datChon] = useChon();
  const [mo, setMo] = useState<Set<string>>(new Set());
  const [ghiChu, setGhiChu] = useState<string | null>(null);
  const lan = useRef(0); // chỉ nhận câu trả lời mới nhất (sửa liền tay hai ô, hay tải lại đúng lúc đang lưu)
  const dangLuu = useRef(0);
  const [truoc, setTruoc] = useState<BanThietKe[]>([]); // các bản trước mỗi lần sửa, để hoàn tác từng bước
  const phimHoanTac = useRef<() => void>(() => undefined);
  const chonMoi = useRef(chonUrl);
  chonMoi.current = chonUrl;
  const sua = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const phim = (e: KeyboardEvent) => {
      const o = e.target as HTMLElement;
      if (!(e.ctrlKey || e.metaKey) || e.shiftKey || e.key.toLowerCase() !== "z" || o.closest("input, textarea, select")) return;
      e.preventDefault();
      phimHoanTac.current();
    };
    window.addEventListener("keydown", phim);
    return () => window.removeEventListener("keydown", phim);
  }, []);

  useEffect(() => {
    layKhuonMau().then(setKh, (e: Error) => setLoi(e.message));
  }, []);

  // tải lại khi dự án có phiên bản hay việc mới (không theo bản nháp: bản nháp đổi do chính màn này)
  const viecCuoi = d.viec[d.viec.length - 1];
  const khoaTai = `${d.ket_qua?.phien_ban}|${d.phien_ban}|${d.viec.length}|${viecCuoi?.trang_thai}`;
  useEffect(() => {
    const k = ++lan.current;
    layJson<ChuyenSauData>(`/api/du-an/${encodeURIComponent(ma)}/chuyen-sau`).then(
      (r) => {
        if (k === lan.current && dangLuu.current === 0) setData(r);
      },
      (e: Error) => setLoi(e.message),
    );
  }, [ma, khoaTai]);

  useEffect(() => setTruoc([]), [ma, d.phien_ban, d.ket_qua?.phien_ban]); // bản gốc đã đổi: các bước cũ không còn áp được

  const bt = data?.thiet_ke.ban_thiet_ke ?? null;
  // mục mở từ hình 3D có thể là cấu kiện máy tự sinh (tường, phào…): đổi sang mục sinh ra nó
  const chon = (() => {
    if (!bt) return null;
    if (chonUrl && timChon(chonUrl, bt)) return chonUrl;
    if (chonUrl) return mucTuCauKien(chonUrl, bt);
    return bt.tang[0]?.id ?? "_khu_dat";
  })();
  useEffect(() => {
    if (!bt || !chonUrl || timChon(chonUrl, bt)) return;
    const k = mucTuCauKien(chonUrl, bt);
    setGhiChu(
      k && boBanSao(chonUrl, bt) !== chonUrl
        ? `${chonUrl} là bản sao ở tầng điển hình; đang mở mục gốc ở tầng mẫu. Sửa mục này là sửa mọi tầng giống tầng mẫu.`
        : k
        ? `${chonUrl} do máy tự sinh từ bản thiết kế nên không sửa trực tiếp; đang mở mục sinh ra nó.`
        : `Không tìm thấy ${chonUrl} trong bản thiết kế (có thể là cấu kiện máy tự sinh). Chọn mục ở cây bên trái.`,
    );
    datChon(k ?? bt.tang[0]?.id ?? "_khu_dat");
  }, [bt, chonUrl]); // datChon chỉ ghi đường dẫn và trạng thái, không cần theo dõi
  useEffect(() => {
    if (!bt || !chon) return;
    setMo((m) => {
      // mở các mục cha và cả chính mục vừa chọn (nếu nó có mục con)
      const can = [...toTien(chon, bt), chon].filter((k) => !m.has(k));
      return can.length ? new Set([...m, ...can]) : m;
    });
  }, [bt, chon]);

  if (loi && !data) return <p className="bao-loi" style={{ margin: 16 }}>{loi}</p>;
  if (!data || !kh) {
    return (
      <main className="trang-giua" aria-busy="true">
        <p className="chu-phu">Đang mở chế độ chuyên sâu…</p>
      </main>
    );
  }
  const tk = data.thiet_ke;
  if (!bt || !chon) {
    return (
      <main className="trang-giua">
        <p className="chu-phu">{tk.khoa ?? "Chưa có bản nào dựng xong để sửa."}</p>
      </main>
    );
  }

  const luu: Luu = async (ops, chonSau, keo = []) => {
    const k = ++lan.current;
    dangLuu.current++;
    const luc = chonMoi.current;
    try {
      const r = await guiJson<ThietKe>(`/api/du-an/${encodeURIComponent(ma)}/nhap`, { thao_tac: ops, keo }, "PUT");
      setTruoc((x) => [...x.slice(-49), bt]);
      if (k === lan.current) setData((x) => (x ? { ...x, thiet_ke: r } : x));
      // cùng lượt vẽ với dữ liệu mới: mục vừa xoá không kịp báo "không tìm thấy". Trong lúc lưu mà người dùng đã sang
      // mục khác thì ở yên đó
      if (chonSau && chonMoi.current === luc) {
        setGhiChu(null);
        datChon(chonSau);
      }
      return null;
    } catch (e) {
      if (e instanceof LoiApi) {
        const lt = (e.chiTiet.loi_truong ?? []) as LoiTruong[];
        return lt.length ? lt : e.message;
      }
      return String(e);
    } finally {
      dangLuu.current--;
    }
  };
  const hoanTac = async () => {
    const cu = truoc.at(-1);
    if (!cu || dangLuu.current) return;
    const k = ++lan.current;
    dangLuu.current++;
    try {
      const r = await guiJson<ThietKe>(`/api/du-an/${encodeURIComponent(ma)}/nhap`, { thao_tac: opsHoanTac(bt, cu) }, "PUT");
      setTruoc((x) => x.slice(0, -1));
      if (k === lan.current) setData((x) => (x ? { ...x, thiet_ke: r } : x));
      // mục đang chọn vừa được thêm ở bước bị hoàn tác thì không còn nữa
      if (chonMoi.current && r.ban_thiet_ke && !timChon(chonMoi.current, r.ban_thiet_ke)) datChon(tangXem ?? r.ban_thiet_ke.tang[0].id);
    } catch (e) {
      setLoi(e instanceof LoiApi ? e.message : String(e));
    } finally {
      dangLuu.current--;
    }
  };
  phimHoanTac.current = tk.khoa ? () => undefined : () => void hoanTac();
  const boNhap = async () => {
    setTruoc([]);
    const k = ++lan.current;
    try {
      const r = await guiJson<ThietKe>(`/api/du-an/${encodeURIComponent(ma)}/nhap`, {}, "DELETE");
      if (k === lan.current) setData((x) => (x ? { ...x, thiet_ke: r } : x));
    } catch (e) {
      setLoi(e instanceof LoiApi ? e.message : String(e));
    }
  };
  const chonMuc = (k: string) => {
    setGhiChu(null);
    datChon(k);
    // điện thoại: cây ở trên, ô sửa ở dưới; đưa ô sửa vào tầm nhìn
    if (window.matchMedia("(max-width: 900px)").matches) sua.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  const muc = timChon(chon, bt)?.muc;
  const tangXem = muc && ["tang", "phong", "cua", "cot", "ban_cong"].includes(muc) ? (tangCua(bt, chon) ?? chon) : null;
  const doiMo = (k: string) =>
    setMo((m) => {
      const n = new Set(m);
      if (n.has(k)) n.delete(k);
      else n.add(k);
      return n;
    });

  return (
    <div className="man-chuyen-sau">
      <nav className="the cay" aria-label="Cấu trúc bản thiết kế">
        <span className="dau-cay">Bản thiết kế · phiên bản {tk.phien_ban}</span>
        <Cay ma={ma} nut={cayThietKe(bt, kh)} chon={chon} mo={mo} doiMo={doiMo} onChon={chonMuc} />
      </nav>
      <main className="cot-giua" aria-label="Chỉnh thông số" ref={sua}>
        {loi && <p className="bao-loi">{loi}</p>}
        {tangXem && (
          <MatBangKeo key={`mat-bang-${tangXem}`} bt={bt} tang={tangXem} chon={chon} khoa={!!tk.khoa} luu={luu} onChon={chonMuc}
            hoanTac={truoc.length ? hoanTac : null} moi={tk.nhap ? (tk.kiem_tra?.moi.length ?? 0) : 0} />
        )}
        <SuaMuc key={chon} khoa={chon} tk={tk} kh={kh} luu={luu} ghiChu={ghiChu} ma={ma} onBo={boNhap} />
        <NhatKy luot={data.nhat_ky} />
      </main>
      <aside className="cot-phai" aria-label="Lịch sử và cài đặt">
        <LichSu ma={ma} ds={data.lich_su} tk={tk} />
        <CaiDatAgent />
        <p className="chu-phu nho-hon mien-tru">
          Kiểm tra nhanh chỉ đọc bản thiết kế; các luật đọc trên mô hình IFC chạy khi dựng lại. Kiểm tra quy chuẩn và
          kết cấu chỉ là sơ bộ, cần kỹ sư có chứng chỉ kiểm tra.
        </p>
      </aside>
    </div>
  );
}
