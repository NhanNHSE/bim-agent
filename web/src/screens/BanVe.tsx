// Màn 4 (bản phác BanVe): bản vẽ 2D và khối lượng, chi phí của bản đã xuất. Không có cột hội thoại; thanh thẻ ở trên.
import { useEffect, useLayoutEffect, useRef, useState, type PointerEvent } from "react";
import { tenTai, type DuAn, type KetQua as KQ, type ToBanVe } from "../lib/du-an";
import { tien } from "../lib/so";
import { Link } from "../router";
import KhoiLuong from "./KhoiLuong";
import ThanhThe, { duongThe } from "./ThanhThe";

/** Bản này chưa có bản vẽ / bảng khối lượng: đang xuất, xuất lỗi hay chưa xuất. */
export function ChuaXuat({ d, k, cai }: { d: DuAn; k: KQ; cai: string }) {
  const xuat = [...d.viec].reverse().find((v) => v.loai === "xuat");
  return (
    <section className="the khoi chua-xuat">
      <h2>{cai} của phiên bản {k.phien_ban} chưa có</h2>
      {k.dang_xuat ? (
        <p className="dang-xuat" role="status">
          Đang xuất bản vẽ, bảng khối lượng và ảnh render, mất vài phút. Xong sẽ tự hiện ở đây.
        </p>
      ) : xuat?.trang_thai === "loi" ? (
        <p className="bao-loi">Xuất file gặp lỗi: {xuat.thong_diep ?? "không rõ"}</p>
      ) : (
        <p className="chu-phu">Bản vẽ, bảng khối lượng và chi phí có sau khi xuất file từ mô hình.</p>
      )}
    </section>
  );
}

const MUC = [1, 1.5, 2, 3];

/** Một tờ: vừa khung lúc mở; phóng to thì cuộn hoặc kéo chuột để xem chỗ khác. */
function XemTo({ to }: { to: ToBanVe }) {
  const khung = useRef<HTMLDivElement>(null);
  const [muc, setMuc] = useState(0);
  const [vua, setVua] = useState(0); // bề rộng ảnh lúc vừa khung (px)
  const [tiLe, setTiLe] = useState(Math.SQRT2); // rộng / cao của tờ (A3 ngang ≈ √2)
  const [loi, setLoi] = useState(false);
  const tam = useRef<[number, number] | null>(null); // tâm nhìn (tỉ lệ) giữ nguyên khi đổi mức phóng
  const keo = useRef<{ x: number; y: number; l: number; t: number } | null>(null);
  const [dangKeo, setDangKeo] = useState(false);

  useEffect(() => {
    const el = khung.current;
    if (!el) return;
    const tinh = () => setVua(Math.max(0, Math.min(el.clientWidth - 32, (el.clientHeight - 32) * tiLe)));
    tinh();
    const ro = new ResizeObserver(tinh);
    ro.observe(el);
    return () => ro.disconnect();
  }, [tiLe]);

  useLayoutEffect(() => {
    const el = khung.current;
    if (!el || !tam.current) return;
    el.scrollLeft = tam.current[0] * el.scrollWidth - el.clientWidth / 2;
    el.scrollTop = tam.current[1] * el.scrollHeight - el.clientHeight / 2;
    tam.current = null;
  }, [muc]);

  const doiMuc = (m: number) => {
    const el = khung.current;
    if (el && el.scrollWidth > 0)
      tam.current = [
        (el.scrollLeft + el.clientWidth / 2) / el.scrollWidth,
        (el.scrollTop + el.clientHeight / 2) / el.scrollHeight,
      ];
    setMuc(Math.max(0, Math.min(MUC.length - 1, m)));
  };

  const batDauKeo = (e: PointerEvent<HTMLDivElement>) => {
    if (e.pointerType !== "mouse" || e.button !== 0 || muc === 0) return;
    const el = e.currentTarget;
    keo.current = { x: e.clientX, y: e.clientY, l: el.scrollLeft, t: el.scrollTop };
    el.setPointerCapture(e.pointerId);
    setDangKeo(true);
  };
  const thaKeo = () => {
    keo.current = null;
    setDangKeo(false);
  };
  const keoDi = (e: PointerEvent<HTMLDivElement>) => {
    const k = keo.current;
    if (!k) return;
    e.currentTarget.scrollLeft = k.l - (e.clientX - k.x);
    e.currentTarget.scrollTop = k.t - (e.clientY - k.y);
  };

  const phongTo = muc > 0;
  return (
    <main className="xem-to" aria-label={`Tờ ${to.so} · ${to.ten}`}>
      <div
        ref={khung}
        className={`khung-to${phongTo ? " dang-phong" : ""}${dangKeo ? " dang-keo" : ""}`}
        tabIndex={phongTo ? 0 : -1}
        aria-label={phongTo ? "Tờ bản vẽ đang phóng to; dùng phím mũi tên hoặc kéo chuột để xem chỗ khác" : undefined}
        onPointerDown={batDauKeo}
        onPointerMove={keoDi}
        onPointerUp={thaKeo}
        onPointerCancel={thaKeo}
      >
        <div className="giay">
          {to.anh && !loi ? (
            <img
              src={to.anh}
              alt={`${to.so} · ${to.ten}`}
              draggable={false}
              style={vua ? { width: vua * MUC[muc] } : { maxWidth: "100%" }}
              onLoad={(e) => {
                const i = e.currentTarget;
                if (i.naturalWidth && i.naturalHeight) setTiLe(i.naturalWidth / i.naturalHeight);
              }}
              onError={() => setLoi(true)}
            />
          ) : (
            <p className="phu-giua">Không hiện được ảnh tờ này. Tải bản PDF ở bên phải để xem.</p>
          )}
        </div>
      </div>
      <div role="group" aria-label="Phóng to thu nhỏ" className="nhom-phong">
        <button type="button" aria-label="Thu nhỏ" disabled={!phongTo} onClick={() => doiMuc(muc - 1)}>
          −
        </button>
        <button
          type="button"
          className="muc-phong"
          disabled={!phongTo}
          onClick={() => doiMuc(0)}
          aria-label={phongTo ? `Đang phóng ${MUC[muc] * 100}%, bấm để về vừa khung` : "Đang vừa khung"}
        >
          {phongTo ? `${MUC[muc] * 100}%` : "Vừa khung"}
        </button>
        <button type="button" aria-label="Phóng to" disabled={muc === MUC.length - 1} onClick={() => doiMuc(muc + 1)}>
          +
        </button>
      </div>
    </main>
  );
}

function BanVe({ d, k }: { d: DuAn; k: KQ }) {
  const [chon, setChon] = useState(0);
  const bv = k.ban_ve;
  if (!bv || bv.to.length === 0) return <ChuaXuat d={d} k={k} cai="Bản vẽ" />;
  const to = bv.to[Math.min(chon, bv.to.length - 1)];
  return (
    <div className="ba-vung">
      <nav aria-label="Danh sách tờ bản vẽ" className="the ds-to">
        <span className="chu-phu nho dau-ds">Bộ bản vẽ · {bv.to.length} tờ</span>
        {bv.to.map((t, i) => (
          <button
            key={t.so}
            type="button"
            className="o-to"
            aria-current={t === to ? "true" : undefined}
            onClick={() => setChon(i)}
          >
            <span className="so-to">{t.so}</span>
            <span className="ten-to">{t.ten}</span>
          </button>
        ))}
      </nav>

      <XemTo key={`${k.phien_ban}-${to.so}`} to={to} />

      <aside className="cot-phai hep" aria-label="Thông tin tờ bản vẽ">
        <section className="the khoi">
          <h2>
            {to.so} · {to.ten}
          </h2>
          <dl className="bang-gia-dinh">
            <div>
              <dt>Tỉ lệ</dt>
              <dd>{to.ti_le ? `1:${to.ti_le}` : "Bảng, không theo tỉ lệ"}</dd>
            </div>
            <div>
              <dt>Khổ giấy</dt>
              <dd>{bv.kho}</dd>
            </div>
            <div>
              <dt>Sinh từ</dt>
              <dd>
                Phiên bản {k.phien_ban}
                {bv.ngay && `, ${bv.ngay}`}
              </dd>
            </div>
          </dl>
          <div className="hang-nut">
            {to.pdf && (
              <a className="nut nut-chinh-nho nut-vua" href={to.pdf} download={tenTai(to.pdf, d.ma)}>
                Tải tờ này (PDF)
              </a>
            )}
            {to.dxf && (
              <a className="nut nut-vua" href={to.dxf} download={tenTai(to.dxf, d.ma)} aria-label="Tải tờ này (DXF)">
                DXF
              </a>
            )}
          </div>
          <div className="hang-nut">
            {bv.pdf && (
              <a className="nut nut-vua" href={bv.pdf} download={tenTai(bv.pdf, d.ma)}>
                Tải cả bộ {bv.to.length} tờ (PDF)
              </a>
            )}
            {bv.dxf && (
              <a className="nut nut-vua" href={bv.dxf} download={tenTai(bv.dxf, d.ma)} aria-label="Tải cả bộ (DXF)">
                DXF
              </a>
            )}
          </div>
        </section>
        <section className="the khoi">
          <h2>Bản vẽ được sinh tự động</h2>
          <p className="nho chu-dam">
            Mọi tờ đều cắt ra từ mô hình 3D. Sửa mô hình thì cả bộ bản vẽ, khối lượng và chi phí cập nhật theo. Không
            sửa tay trên bản vẽ.
          </p>
        </section>
        {k.chi_phi && (
          <section className="the khoi tom-tat-chi-phi">
            <span className="chu-phu nho">Chi phí ước tính</span>
            <span className="so-lon">{tien(k.chi_phi.tong)}</span>
            <span className="chu-phu nho-hon">Phần thô và hoàn thiện cơ bản. Ước tính, không thay dự toán.</span>
            <Link href={duongThe(d.ma, "khoi-luong")} className="nho">
              Xem bảng khối lượng
            </Link>
          </section>
        )}
      </aside>
    </div>
  );
}

export default function ManBanVe({ d, the }: { d: DuAn; the: "ban-ve" | "khoi-luong" }) {
  const k = d.ket_qua!;
  return (
    <div className="man-ban-ve">
      <ThanhThe ma={d.ma} the={the} />
      {the === "ban-ve" ? <BanVe d={d} k={k} /> : <KhoiLuong d={d} k={k} />}
    </div>
  );
}
