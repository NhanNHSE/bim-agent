// Màn 4, thẻ "Khối lượng & chi phí" (bản phác BanVe). Khối lượng đo từ IFC; đơn giá sửa thẳng trong bảng, máy chủ tính
// lại tiền và ghi lại file Excel ngay, không chạy agent.
import { useEffect, useRef, useState } from "react";
import { guiJson, layJson } from "../api";
import {
  docGia,
  donVi,
  nhomPhan,
  tenTai,
  type ChiPhi,
  type DongChiPhi,
  type DuAn,
  type KetQua as KQ,
} from "../lib/du-an";
import { so, tien } from "../lib/so";
import { ChuaXuat } from "./BanVe";

type Luu = (doi: Record<string, number | null>) => Promise<string | null>;

const gia = (x: number | null) => (x === null ? "" : so(x, 0));
/** Cùng số chữ số lẻ trong một cột để các số thẳng hàng: khối lượng 2 chữ số (đếm cái, bộ thì không), tiền 1 chữ số. */
const kl = (x: number, dv: string) =>
  ["cái", "bộ"].includes(dv) ? so(x, 0) : x.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const trieu = (dong: number) => (dong / 1e6).toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

function OGia({ r, luu }: { r: DongChiPhi; luu: Luu }) {
  const [chu, setChu] = useState(gia(r.don_gia));
  const [loi, setLoi] = useState<string | null>(null);
  useEffect(() => setChu(gia(r.don_gia)), [r.don_gia]);

  const xong = async () => {
    const v = docGia(chu);
    if (v === undefined) {
      setLoi("Gõ số đồng, ví dụ 1.950.000");
      return;
    }
    setLoi(null);
    // ô trống: về giá mẫu nếu đã sửa, còn không thì để nguyên
    if (v === r.don_gia || (v === null && !r.da_sua)) {
      setChu(gia(r.don_gia));
      return;
    }
    setLoi(await luu({ [r.ma]: v }));
  };

  const idLoi = `loi-gia-${r.ma}`;
  return (
    <span className="o-gia-boc">
      <input
        className={`o-gia${r.da_sua ? " da-sua" : ""}`}
        inputMode="numeric"
        autoComplete="off"
        value={chu}
        placeholder={r.don_gia === null ? "chưa có giá" : undefined}
        aria-label={`Đơn giá ${r.ten}, đồng mỗi ${donVi(r.don_vi)}`}
        aria-invalid={loi ? true : undefined}
        aria-describedby={loi ? idLoi : undefined}
        title={r.da_sua ? "Giá bạn sửa" : r.nguon ? `Giá mẫu: ${r.nguon}` : undefined}
        onChange={(e) => setChu(e.target.value)}
        onBlur={xong}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
          if (e.key === "Escape") {
            setChu(gia(r.don_gia));
            setLoi(null);
          }
        }}
      />
      {loi && (
        <span id={idLoi} className="loi-o">
          {loi}
        </span>
      )}
      {r.da_sua && !loi && (
        <button type="button" className="nut-chu ve-mau" onClick={() => luu({ [r.ma]: null })}>
          Về giá mẫu {gia(r.don_gia_mau)}
        </button>
      )}
    </span>
  );
}

function Bang({ b, luu, dangLuu }: { b: ChiPhi; luu: Luu; dangLuu: boolean }) {
  return (
    <main className="the khoi bang-kl" aria-label="Bảng khối lượng và chi phí">
      <div className="dau-bang">
        <h2>Khối lượng và chi phí · phiên bản {b.phien_ban}</h2>
        <span className="chu-phu nho" aria-live="polite">
          {dangLuu ? "Đang tính lại…" : "Khối lượng đo từ mô hình IFC · bấm vào ô đơn giá để sửa"}
        </span>
      </div>
      <div className="cuon-ngang">
        <div role="table" aria-label="Khối lượng và chi phí" className="luoi-kl">
          <div role="row" className="dong-kl dau">
            <span role="columnheader">Hạng mục</span>
            <span role="columnheader" className="so">
              Khối lượng
            </span>
            <span role="columnheader">Đơn vị</span>
            <span role="columnheader" className="so">
              Đơn giá (đồng)
            </span>
            <span role="columnheader" className="so">
              Thành tiền (triệu đồng)
            </span>
          </div>
          {nhomPhan(b.dong).map((n) => (
            <div key={n.phan} role="rowgroup">
              <div role="row" className="dong-phan">
                <span role="rowheader">{n.phan}</span>
                <span role="cell" className="so chu-phu">
                  {trieu(n.cong)}
                </span>
              </div>
              {n.dong.map((r) => (
                <div key={r.ma} role="row" className="dong-kl">
                  <span role="cell">
                    <span className="ten-hm">{r.ten}</span>
                    <span className="cach-tinh">{r.cach_tinh}</span>
                  </span>
                  <span role="cell" className="so">
                    {kl(r.khoi_luong, r.don_vi)}
                  </span>
                  <span role="cell">{donVi(r.don_vi)}</span>
                  <span role="cell" className="so">
                    <OGia r={r} luu={luu} />
                  </span>
                  <span role="cell" className="so dam">
                    {r.don_gia === null ? "–" : trieu(r.thanh_tien)}
                  </span>
                </div>
              ))}
            </div>
          ))}
          <div role="row" className="dong-tong">
            <span role="rowheader">Cộng trước thuế</span>
            <span role="cell" className="so">
              {trieu(b.truoc_thue)} triệu đồng
            </span>
          </div>
          <div role="row" className="dong-tong">
            <span role="rowheader">Thuế GTGT {so(b.vat * 100, 0)}%</span>
            <span role="cell" className="so">
              {trieu(b.thue)} triệu đồng
            </span>
          </div>
          <div role="row" className="dong-tong cuoi">
            <span role="rowheader">Tổng cộng</span>
            <span role="cell" className="so">
              {trieu(b.tong)} triệu đồng
            </span>
          </div>
        </div>
      </div>
    </main>
  );
}

function TomTat({ d, b, luu, dangLuu, canhBao }: { d: DuAn; b: ChiPhi; luu: Luu; dangLuu: boolean; canhBao: string[] }) {
  const [hoiLai, setHoiLai] = useState(false);
  const [loi, setLoi] = useState<string | null>(null);
  const daSua = b.dong.filter((r) => r.da_sua);
  const dc = b.doi_chieu;
  const thieu = b.thieu_gia.map((m) => b.dong.find((r) => r.ma === m)?.ten ?? m);

  const veMauHet = async () => {
    if (!hoiLai) return setHoiLai(true);
    setHoiLai(false);
    setLoi(await luu(Object.fromEntries(daSua.map((r) => [r.ma, null]))));
  };

  return (
    <aside className="cot-phai" aria-label="Tóm tắt chi phí">
      <section className="the khoi tom-tat-chi-phi">
        <span className="chu-phu nho">Chi phí ước tính</span>
        <span className="so-lon lon-hon">{tien(b.tong)}</span>
        <span className="nho chu-dam">
          Khoảng {tien(b.tren_m2)} cho mỗi m² sàn ({so(b.dien_tich_san, 0)} m²), đã gồm thuế.
        </span>
        {dc?.chi_phi_m2 && dc.ti_le ? (
          <p className="chu-phu nho-hon" title={dc.van_ban}>
            Bộ Xây dựng công bố chi phí xây dựng nhà ở loại này khoảng {tien(dc.chi_phi_m2)}/m² (bình quân cả nước);
            bảng này bằng {Math.round(dc.ti_le * 100)}% mức đó.
          </p>
        ) : null}
      </section>
      <section className="the khoi">
        <h2>Chưa tính trong bảng</h2>
        <p className="nho chu-dam">Nội thất rời, sân vườn, cổng và tường rào, chi phí thiết kế, xin phép và quản lý dự án.</p>
      </section>
      <section className="the khoi">
        <h2>Đơn giá</h2>
        <p className="nho chu-dam">
          Bảng đơn giá mẫu: {b.bang_gia}. Bạn sửa được từng dòng ngay trong bảng; chi phí tính lại ngay, không cần chạy
          agent.
        </p>
        {daSua.length > 0 && (
          <div className="da-sua-gia">
            <span className="nho">Bạn đã sửa {daSua.length} dòng.</span>
            <button type="button" className="nut-chu nho" disabled={dangLuu} onClick={veMauHet}>
              {hoiLai ? "Bấm lần nữa để xoá giá đã sửa" : "Về toàn bộ giá mẫu"}
            </button>
          </div>
        )}
        {loi && <p className="bao-loi">{loi}</p>}
        <a className="nut nut-nho canh-trai" href={b.xlsx} download={tenTai(b.xlsx, d.ma)}>
          Tải bảng (.xlsx)
        </a>
      </section>
      {thieu.length > 0 && (
        <p className="luu-y nho">Chưa có đơn giá: {thieu.join(", ")}. Các dòng này chưa tính vào tổng.</p>
      )}
      {canhBao.map((c) => (
        <p key={c} className="luu-y nho" role="status">
          {c}
        </p>
      ))}
      <p className="chu-phu nho-hon mien-tru">Ước tính để tham khảo, không thay dự toán do đơn vị có chuyên môn lập.</p>
    </aside>
  );
}

export default function KhoiLuong({ d, k }: { d: DuAn; k: KQ }) {
  const [bang, setBang] = useState<ChiPhi | null>(null);
  const [loiTai, setLoiTai] = useState<string | null>(null);
  const [lanTai, setLanTai] = useState(0);
  const [dangLuu, setDangLuu] = useState(false);
  const [canhBao, setCanhBao] = useState<string[]>([]);
  const lanGui = useRef(0); // chỉ nhận kết quả của lần sửa sau cùng

  const goc = `/api/du-an/${encodeURIComponent(d.ma)}`;
  useEffect(() => {
    if (!k.da_xuat) return;
    let huy = false;
    setLoiTai(null);
    layJson<ChiPhi>(`${goc}/chi-phi/${k.phien_ban}`)
      .then((b) => !huy && setBang(b))
      .catch((e: Error) => !huy && setLoiTai(e.message));
    return () => {
      huy = true;
    };
  }, [goc, k.phien_ban, k.da_xuat, lanTai]);

  const luu: Luu = async (doi) => {
    const lan = ++lanGui.current;
    setDangLuu(true);
    try {
      const b = await guiJson<ChiPhi>(`${goc}/don-gia?phien_ban=${k.phien_ban}`, { don_gia: doi }, "PUT");
      if (lan === lanGui.current && b.dong) {
        setBang(b);
        setCanhBao(b.canh_bao ?? []);
      }
      return null;
    } catch (e) {
      return e instanceof Error ? e.message : String(e);
    } finally {
      if (lan === lanGui.current) setDangLuu(false);
    }
  };

  if (!k.da_xuat) return <ChuaXuat d={d} k={k} cai="Bảng khối lượng" />;
  if (loiTai)
    return (
      <section className="the khoi chua-xuat">
        <p className="bao-loi">{loiTai}</p>
        <button type="button" className="nut nut-nho canh-trai" onClick={() => setLanTai((x) => x + 1)}>
          Thử lại
        </button>
      </section>
    );
  if (!bang || bang.phien_ban !== k.phien_ban)
    return (
      <p className="the khoi chu-phu chua-xuat" aria-busy="true">
        Đang tải bảng khối lượng…
      </p>
    );
  return (
    <div className="ba-vung">
      <Bang b={bang} luu={luu} dangLuu={dangLuu} />
      <TomTat d={d} b={bang} luu={luu} dangLuu={dangLuu} canhBao={canhBao} />
    </div>
  );
}
