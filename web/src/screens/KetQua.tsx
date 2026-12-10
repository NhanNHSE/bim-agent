// Màn 3: kết quả của bản agent đã giao (bản phác KetQua). Ba cột: hội thoại và sửa bằng lời | 3D, ảnh render,
// báo cáo kiểm tra | cấu kiện đang chọn, lỗi và cảnh báo, file tải về.
import { lazy, Suspense, useRef, useState, type ReactNode, type RefObject } from "react";
import {
  goiYNhanh,
  hoaDau,
  nhanMuc,
  nhoSua,
  tenTai,
  tieuDeKetQua,
  type CauKien,
  type DuAn,
  type KetQua as KQ,
  type TinHoiThoai,
  type VanDeCon,
} from "../lib/du-an";
import { so } from "../lib/so";
import { useHanhDong } from "../lib/useHanhDong";
import { BongMoTa } from "./DangLam";

const Xem3D = lazy(() => import("./Xem3D"));

type The = "3d" | "anh" | "bc";
const THE: [The, string][] = [
  ["3d", "3D"],
  ["anh", "Ảnh render"],
  ["bc", "Báo cáo kiểm tra"],
];

function ChipDem({ k }: { k: KQ }) {
  return (
    <div className="hang-chip">
      <span className={`nhan ${k.dem.loi ? "nhan-loi" : "nhan-dat"}`}>{k.dem.loi} lỗi</span>
      <span className={`nhan ${k.dem.canh_bao ? "nhan-canh-bao" : "nhan-dat"}`}>{k.dem.canh_bao} cảnh báo</span>
      {k.tu_quyet > 0 && <span className="nhan nhan-trung">{k.tu_quyet} điều tự quyết</span>}
    </div>
  );
}

function ChanTin({ t, children }: { t: Extract<TinHoiThoai, { ai: "agent" }>; children?: ReactNode }) {
  const vong = t.so_vong ? ` · ${t.so_vong} vòng` : "";
  return (
    <div className="hang-giua">
      <span className="chu-phu nho">{t.phien_ban ? `Phiên bản ${t.phien_ban}${vong}` : vong.slice(3)}</span>
      {children}
    </div>
  );
}

function HoiThoai({ d, k, xemVong }: { d: DuAn; k: KQ; xemVong: () => void }) {
  const { dangGui, loi, gui } = useHanhDong(d.ma);
  const cuoi = k.hoi_thoai.map((t) => t.ai).lastIndexOf("agent");
  return (
    <>
      {k.hoi_thoai.map((t, i) => {
        if (t.ai === "nguoi") return <BongMoTa key={i} moTa={t.noi_dung} />;
        if (i !== cuoi)
          return (
            <section key={i} className="bong-agent" aria-label="Agent trả lời">
              <p>{t.noi_dung}</p>
              <ChanTin t={t} />
            </section>
          );
        return (
          <section key={i} className="bong-agent" aria-label="Agent báo cáo">
            <h2 className="tieu-de-the">{tieuDeKetQua(k)}</h2>
            <ChipDem k={k} />
            <p>{t.noi_dung}</p>
            <button type="button" className="nut-chu" onClick={xemVong}>
              Xem agent đã làm gì qua từng vòng
            </button>
            {loi && <p className="bao-loi">{loi}</p>}
            <ChanTin t={t}>
              {k.hoan_tac && (
                <button
                  type="button"
                  className="nut nut-nho"
                  disabled={dangGui}
                  onClick={() => gui("hoan-tac")}
                  title={`Quay lại bản ${k.hoan_tac.ve_ban}; lưu thành bản mới, không xoá bản nào`}
                >
                  Hoàn tác
                </button>
              )}
            </ChanTin>
          </section>
        );
      })}
      {cuoi < 0 && (
        <section className="bong-agent" aria-label="Agent báo cáo">
          <h2 className="tieu-de-the">{tieuDeKetQua(k)}</h2>
          <ChipDem k={k} />
        </section>
      )}
    </>
  );
}

function SuaBangLoi({
  ma,
  goiY,
  noiDung,
  setNoiDung,
  oNhap,
}: {
  ma: string;
  goiY: string[];
  noiDung: string;
  setNoiDung: (s: string) => void;
  oNhap: RefObject<HTMLTextAreaElement | null>;
}) {
  const { dangGui, loi, gui } = useHanhDong(ma);
  return (
    <>
      {goiY.length > 0 && (
        <div className="goi-y-nhanh">
          <span className="chu-phu nho">Gợi ý sửa nhanh</span>
          <div className="hang-chip">
            {goiY.map((g) => (
              <button
                key={g}
                type="button"
                className="chip"
                title={g}
                onClick={() => {
                  setNoiDung(g);
                  oNhap.current?.focus();
                }}
              >
                <span>{g}</span>
              </button>
            ))}
          </div>
        </div>
      )}
      <form
        className="o-sua"
        onSubmit={async (e) => {
          e.preventDefault();
          if (await gui("nhan", { noi_dung: noiDung })) setNoiDung("");
        }}
      >
        <label htmlFor="sua-bang-loi">Sửa bằng lời</label>
        <textarea
          id="sua-bang-loi"
          ref={oNhap}
          rows={2}
          value={noiDung}
          onChange={(e) => setNoiDung(e.target.value)}
          placeholder="Ví dụ: thêm một cửa sổ ở phòng ngủ 2"
        />
        {loi && <p className="bao-loi">{loi}</p>}
        <div className="hang-giua">
          <span className="chu-phu nho-hon">Agent sửa rồi tự kiểm tra lại</span>
          <button type="submit" className="nut nut-chinh-nho nut-vua" disabled={!noiDung.trim() || dangGui}>
            {dangGui ? "Đang gửi…" : "Gửi"}
          </button>
        </div>
      </form>
    </>
  );
}

function AnhRender({ k }: { k: KQ }) {
  const [chon, setChon] = useState(0);
  if (k.anh_render.length === 0)
    return (
      <p className="trong the">
        {k.dang_xuat ? "Đang render ảnh, xong sẽ hiện ở đây." : "Bản này chưa có ảnh render."}
      </p>
    );
  const a = k.anh_render[Math.min(chon, k.anh_render.length - 1)];
  return (
    <div className="cot-anh">
      <figure className="anh-lon">
        <img src={a.url} alt={`${a.ten}, phiên bản ${k.phien_ban}`} />
        <figcaption className="the-goc trai">
          {a.nhe ? `${a.ten} · ảnh agent dùng để tự chấm` : `${a.ten} · phiên bản ${k.phien_ban}`}
        </figcaption>
      </figure>
      {k.anh_render.length > 1 && (
        <div className="luoi-anh" role="group" aria-label="Chọn ảnh">
          {k.anh_render.map((r, i) => (
            <button key={r.goc} type="button" className="the-anh" aria-pressed={i === chon} onClick={() => setChon(i)}>
              <img src={r.url} alt="" />
              <span className="tieu-de-buoc">{r.ten}</span>
            </button>
          ))}
        </div>
      )}
      <p className="chu-phu nho">
        {a.nhe
          ? k.dang_xuat
            ? "Đang render ảnh đầy đủ (phối cảnh 3/4 và tầm mắt người) cùng bản vẽ; xong sẽ thay ảnh này."
            : "Ảnh đầy đủ được render khi xuất file."
          : "Ảnh render tự động khi xuất file, cùng lúc với bản vẽ và bảng khối lượng."}
      </p>
    </div>
  );
}

function BaoCao({ k, vongRef }: { k: KQ; vongRef: RefObject<HTMLElement | null> }) {
  return (
    <div className="cot-anh">
      <section className="the khoi">
        <h2>Kết quả kiểm tra phiên bản {k.phien_ban}</h2>
        <div className="bang-kiem">
          {k.nhom.map((n) => (
            <div key={n.ten} className="dong-kiem">
              <span className="ten-kiem">{n.ten}</span>
              <span className="chi-tiet-kiem">{hoaDau(n.chi_tiet)}</span>
              <span className={`nhan nhan-${n.muc.replace("_", "-")}`}>{nhanMuc(n.muc)}</span>
            </div>
          ))}
        </div>
        {k.anh && k.anh.tieu_chi.length > 0 && (
          <details className="nhan-xet-anh">
            <summary>Agent tự chấm ảnh thế nào</summary>
            <ul>
              {k.anh.tieu_chi.map((t) => (
                <li key={t.ten}>
                  <strong>
                    {hoaDau(t.ten)} {so(t.diem, 2)}/10
                  </strong>
                  {t.nhan_xet && `: ${t.nhan_xet}`}
                </li>
              ))}
            </ul>
            {k.anh.can_sua.length > 0 && (
              <p>
                <strong>Còn nên sửa:</strong> {k.anh.can_sua.join(" ")}
              </p>
            )}
          </details>
        )}
        {!k.da_xuat && (
          <p className="chu-phu nho">
            {k.dang_xuat
              ? "Đang xuất file: lúc xong sẽ kiểm thêm các luật đọc trên file IFC."
              : "Đây là kết quả kiểm tra lúc agent dựng mô hình."}
          </p>
        )}
      </section>
      <section className="the khoi" ref={vongRef} tabIndex={-1} aria-labelledby="tieu-de-vong">
        <h2 id="tieu-de-vong">Agent đã sửa gì qua từng vòng</h2>
        {k.cac_vong.map((l, i) => (
          <div key={i} className="luot-sua">
            {k.cac_vong.length > 1 && <h3>{l.tieu_de}</h3>}
            {l.vong.map((v) => (
              <div key={v.vong} className="dong-vong">
                <span className="tieu-de-buoc">Vòng {v.vong}</span>
                <span className="chu-phu">{v.tim_thay}</span>
                <span>{v.da_sua}</span>
              </div>
            ))}
            {l.vong.length === 0 && <p className="chu-phu nho">Không dựng vòng nào.</p>}
          </div>
        ))}
      </section>
    </div>
  );
}

function DangChon({ c, nhoAgent }: { c: CauKien | null; nhoAgent: (c: CauKien) => void }) {
  if (!c)
    return (
      <section className="the khoi">
        <span className="nhan-muc">ĐANG CHỌN</span>
        <p className="chu-phu nho">Bấm vào một cấu kiện trong hình 3D để xem thông số và nhờ agent sửa riêng nó.</p>
      </section>
    );
  const dong: [string, string][] = [...c.thong_so, ...(c.vat_lieu ? ([["Vật liệu", c.vat_lieu]] as [string, string][]) : [])];
  return (
    <section className="the khoi" aria-live="polite">
      <div className="dau-chon">
        <span className="nhan-muc">ĐANG CHỌN</span>
        <h2 className="tieu-de-chon">{c.ten}</h2>
        <span className="chu-phu nho">
          {[c.loai, c.tang, c.id].filter(Boolean).join(" · ")}
        </span>
      </div>
      {dong.length > 0 && (
        <dl className="bang-gia-dinh">
          {dong.map(([k, v]) => (
            <div key={k}>
              <dt>{k}</dt>
              <dd>{v}</dd>
            </div>
          ))}
        </dl>
      )}
      <button type="button" className="nut nut-nho" onClick={() => nhoAgent(c)}>
        Nhờ agent sửa {c.loai ? c.loai.toLocaleLowerCase("vi-VN") : "cấu kiện"} này
      </button>
    </section>
  );
}

function DanhSachVanDe({ tieuDe, ds, muc }: { tieuDe: string; ds: VanDeCon[]; muc: "loi" | "canh-bao" }) {
  const [du, setDu] = useState(false);
  if (ds.length === 0) return null;
  const hien = du ? ds : ds.slice(0, 4);
  return (
    <section className="the khoi">
      <h2>
        {tieuDe} ({ds.length})
      </h2>
      {hien.map((v, i) => (
        <article key={i} className={`van-de van-de-${muc}`}>
          <span className="loai-van-de">{v.nhom_ten.toLocaleUpperCase("vi-VN")}</span>
          <span className="chi-tiet-van-de">
            {hoaDau(v.noi_dung)}
            {v.doi_tuong.length > 0 && ` (ở ${v.doi_tuong.slice(0, 4).join(", ")})`}
          </span>
        </article>
      ))}
      {ds.length > hien.length && (
        <button type="button" className="nut-chu" onClick={() => setDu(true)}>
          Xem thêm {ds.length - hien.length}
        </button>
      )}
    </section>
  );
}

function TaiVe({ d, k }: { d: DuAn; k: KQ }) {
  const xuat = [...d.viec].reverse().find((v) => v.loai === "xuat");
  return (
    <section className="the khoi">
      <h2>Tải về</h2>
      <div className="luoi-tai">
        {k.tai_ve.map((f) => (
          <a key={f.url} className="o-tai" href={f.url} download={tenTai(f.url, d.ma)}>
            <span className="tieu-de-buoc">{f.ten}</span>
            <span className="chu-phu nho-hon">{f.dinh_dang}</span>
          </a>
        ))}
      </div>
      {k.dang_xuat ? (
        <p className="dang-xuat" role="status">
          Đang xuất bản vẽ, bảng khối lượng và ảnh render, khoảng một phút…
        </p>
      ) : !k.da_xuat && xuat?.trang_thai === "loi" ? (
        <p className="bao-loi">Xuất file gặp lỗi: {xuat.thong_diep ?? "không rõ"}</p>
      ) : null}
      <span className="chu-phu nho-hon">Mọi file đều xuất từ cùng một mô hình IFC phiên bản {k.phien_ban}.</span>
    </section>
  );
}

export default function KetQua({ d }: { d: DuAn }) {
  const k = d.ket_qua!;
  const [the, setThe] = useState<The>("3d");
  const [chon, setChon] = useState<CauKien | null>(null);
  const [noiDung, setNoiDung] = useState("");
  const oNhap = useRef<HTMLTextAreaElement>(null);
  const vongRef = useRef<HTMLElement>(null);

  const xemVong = () => {
    setThe("bc");
    requestAnimationFrame(() => {
      vongRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      vongRef.current?.focus({ preventScroll: true });
    });
  };
  const nhoAgent = (c: CauKien) => {
    setNoiDung(nhoSua(c));
    oNhap.current?.focus();
  };

  return (
    <div className="man-du-an man-ket-qua">
      <aside className="cot-trai hep" aria-label="Hội thoại với agent">
        <HoiThoai d={d} k={k} xemVong={xemVong} />
        <SuaBangLoi ma={d.ma} goiY={goiYNhanh(k)} noiDung={noiDung} setNoiDung={setNoiDung} oNhap={oNhap} />
      </aside>

      <main className="cot-giua" aria-label="Kết quả">
        <div role="tablist" aria-label="Các loại kết quả" className="thanh-the">
          {THE.map(([t, ten]) => (
            <button
              key={t}
              type="button"
              role="tab"
              id={`the-${t}`}
              aria-selected={the === t}
              aria-controls={`bang-${t}`}
              onClick={() => setThe(t)}
            >
              {ten}
            </button>
          ))}
        </div>
        {/* thẻ 3D luôn giữ trình xem (đổi thẻ không tải lại, giữ góc nhìn); hai thẻ kia chỉ dựng khi mở */}
        <div role="tabpanel" id="bang-3d" aria-labelledby="the-3d" hidden={the !== "3d"}>
          <Suspense fallback={<div className="xem-3d"><p className="phu-giua">Đang tải trình xem 3D…</p></div>}>
            <Xem3D url={k.mo_hinh_3d} phienBan={k.phien_ban} onChon={setChon} />
          </Suspense>
        </div>
        <div role="tabpanel" id="bang-anh" aria-labelledby="the-anh" hidden={the !== "anh"}>
          {the === "anh" && <AnhRender k={k} />}
        </div>
        <div role="tabpanel" id="bang-bc" aria-labelledby="the-bc" hidden={the !== "bc"}>
          {the === "bc" && <BaoCao k={k} vongRef={vongRef} />}
        </div>
      </main>

      <aside className="cot-phai hep" aria-label="Thông tin">
        {the === "3d" && <DangChon c={chon} nhoAgent={nhoAgent} />}
        <DanhSachVanDe tieuDe="Lỗi" ds={k.loi} muc="loi" />
        <DanhSachVanDe tieuDe="Cảnh báo" ds={k.canh_bao} muc="canh-bao" />
        <TaiVe d={d} k={k} />
        <p className="chu-phu nho-hon mien-tru">
          Kiểm tra quy chuẩn và kết cấu chỉ là sơ bộ. Cần kỹ sư có chứng chỉ kiểm tra trước khi xin phép hay thi công.
        </p>
      </aside>
    </div>
  );
}
