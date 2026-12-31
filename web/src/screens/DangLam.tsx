// Màn 2: theo dõi agent từng bước (bản phác DangLam). Cũng dùng khi agent tạm dừng, gặp lỗi hoặc đã xong.
import { useState, type ReactNode } from "react";
import { hoaDau, tachGiaDinh, tienDo, type Buoc, type DuAn, type PhatHien, type VongKiem } from "../lib/du-an";
import { useHanhDong } from "../lib/useHanhDong";

const LY_DO_TAM_DUNG: Record<string, string> = {
  het_luot: "hết lượt gọi AI trong ngày của gói miễn phí",
  loi_ai: "gọi AI bị lỗi",
};

function IconBuoc({ trangThai }: { trangThai: Buoc["trang_thai"] }) {
  if (trangThai === "xong")
    return (
      <svg width="22" height="22" viewBox="0 0 22 22" role="img" aria-label="Đã xong" className="icon-buoc">
        <circle cx="11" cy="11" r="10" fill="#067647" />
        <path d="M6.5 11.5 L9.5 14.5 L15.5 8" fill="none" stroke="#FFFFFF" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
    );
  if (trangThai === "loi")
    return (
      <svg width="22" height="22" viewBox="0 0 22 22" role="img" aria-label="Chưa được, làm lại" className="icon-buoc">
        <circle cx="11" cy="11" r="10" fill="#B42318" />
        <path d="M11 6 V12.5 M11 15.5 V16" stroke="#FFFFFF" strokeWidth="2.2" strokeLinecap="round" />
      </svg>
    );
  if (trangThai === "chay")
    return (
      <svg width="22" height="22" viewBox="0 0 22 22" role="img" aria-label="Đang chạy" className="icon-buoc dang-chay">
        <circle cx="11" cy="11" r="9.5" fill="#E8EFFA" stroke="#1F5FBF" strokeWidth="2" />
        <circle cx="11" cy="11" r="4" fill="#1F5FBF" />
      </svg>
    );
  return (
    <svg width="22" height="22" viewBox="0 0 22 22" role="img" aria-label="Chưa chạy" className="icon-buoc">
      <circle cx="11" cy="11" r="9.5" fill="none" stroke="#9AA3AF" strokeWidth="2" />
    </svg>
  );
}

export function BongMoTa({ moTa }: { moTa: string }) {
  const [du, setDu] = useState(false);
  const dai = moTa.length > 360;
  return (
    <div className="bong-nguoi">
      <p className={dai && !du ? "cat-bot" : undefined}>{moTa}</p>
      {dai && (
        <button type="button" className="nut-chu" onClick={() => setDu(!du)} aria-expanded={du}>
          {du ? "Thu gọn" : "Xem đủ mô tả"}
        </button>
      )}
    </div>
  );
}

function DanhSachBuoc({ buoc }: { buoc: Buoc[] }) {
  if (buoc.length === 0) return <p className="chu-phu nho">Agent chưa bắt đầu.</p>;
  return (
    <ol className="ds-buoc">
      {buoc.map((b, i) => (
        <li key={i} className={`buoc-${b.trang_thai}`} aria-current={b.trang_thai === "chay" ? "step" : undefined}>
          <IconBuoc trangThai={b.trang_thai} />
          <div className="noi-dung-buoc">
            <span className="tieu-de-buoc">{b.tieu_de}</span>
            {b.chi_tiet && <span className="chi-tiet-buoc">{b.chi_tiet}</span>}
          </div>
          {b.luc && <span className="luc">{b.luc.slice(0, 5)}</span>}
        </li>
      ))}
    </ol>
  );
}

function NhaKhung() {
  // Khối nhà nét đứt (bản phác): chỗ cho ảnh xem trước khi chưa render.
  return (
    <svg viewBox="60 50 520 390" role="img" aria-label="Chưa có ảnh xem trước" className="nha-khung">
      <polygon points="300,152 549.4,296 327.7,424 78.3,280" fill="#DDE5D6" stroke="#C3CDBA" strokeWidth="1" />
      <polygon points="161.4,280 327.7,376 327.7,260.8 161.4,164.8" fill="#F7F8FA" stroke="#7D8796" strokeWidth="1.5" strokeDasharray="6 5" />
      <polygon points="327.7,376 466.3,296 466.3,180.8 327.7,260.8" fill="#EDF0F4" stroke="#7D8796" strokeWidth="1.5" strokeDasharray="6 5" />
      <polygon points="300,72 488.4,180.8 327.7,132.8 300,116.8" fill="#E3E7ED" stroke="#7D8796" strokeWidth="1.5" strokeDasharray="6 5" />
      <polygon points="300,72 139.3,164.8 300,116.8" fill="#E3E7ED" stroke="#7D8796" strokeWidth="1.5" strokeDasharray="6 5" />
      <polygon points="139.3,164.8 327.7,273.6 327.7,132.8 300,116.8" fill="#F2F4F7" stroke="#7D8796" strokeWidth="1.5" strokeDasharray="6 5" />
      <polygon points="327.7,273.6 488.4,180.8 327.7,132.8" fill="#E8EBF0" stroke="#7D8796" strokeWidth="1.5" strokeDasharray="6 5" />
    </svg>
  );
}

function XemTruoc({ d, dangLam }: { d: DuAn; dangLam: boolean }) {
  const chay = d.buoc.find((b) => b.trang_thai === "chay");
  const { xong, tong } = tienDo(d.buoc);
  const phanTram = tong ? Math.round((100 * xong) / tong) : 0;
  const soAnh = d.anh_xem?.match(/v(\d{3})\/phoi_canh/)?.[1];
  const diem = soAnh ? d.cham[String(Number(soAnh))] : undefined;
  return (
    <div className="xem-truoc">
      {d.anh_xem ? <img src={d.anh_xem} alt={`Ảnh xem trước bản v${soAnh}`} /> : <NhaKhung />}
      {dangLam && (
        <div className="the-noi" role="status">
          <span className="tieu-de-buoc">{chay?.tieu_de ?? "Đang làm"}</span>
          <span className="chi-tiet-buoc">
            {!moBan(d) && <>Vòng {Math.max(d.vong, 1)} / {d.vong_toi_da} · </>}bước {Math.min(xong + 1, tong)} / {tong}
          </span>
          <div className="thanh-tien-do" role="progressbar" aria-label="Tiến độ ước tính" aria-valuemin={0} aria-valuemax={100} aria-valuenow={phanTram}>
            <div style={{ width: `${phanTram}%` }} />
          </div>
        </div>
      )}
      <span className="huy-hieu">
        {d.anh_xem
          ? `Ảnh xem trước nhẹ · bản v${soAnh}${diem !== undefined ? ` · tự chấm ${String(diem).replace(".", ",")}/10` : ""}`
          : moBan(d) ? "Hình 3D hiện khi dựng xong" : "Ảnh xem trước hiện sau bước render"}
      </span>
    </div>
  );
}

function TuQuyet({ d }: { d: DuAn }) {
  const ds = d.gia_dinh.length ? d.gia_dinh : (d.yeu_cau.tu_quyet ?? []);
  return (
    <section className="the khoi">
      <h2>Agent đã tự quyết</h2>
      <p className="chu-phu nho">Mô tả không nói tới những điều này. Bạn sửa được bất cứ lúc nào.</p>
      {ds.length === 0 ? (
        <p className="chu-phu nho">Chưa có. Agent ghi lại ở bước hiểu mô tả.</p>
      ) : (
        <dl className="bang-gia-dinh">
          {ds.map((s, i) => {
            const [k, v] = tachGiaDinh(s);
            return (
              <div key={i} className={k ? undefined : "ca-dong"}>
                {k && <dt>{k}</dt>}
                <dd>{v}</dd>
              </div>
            );
          })}
        </dl>
      )}
      {(d.yeu_cau.chua_dung_duoc?.length ?? 0) > 0 && (
        <p className="luu-y">
          Thư viện chưa dựng được: {d.yeu_cau.chua_dung_duoc!.join("; ")}. Mô hình sẽ thiếu những phần này.
        </p>
      )}
    </section>
  );
}

function TheVanDe({ f, dangLam, cuoi }: { f: PhatHien; dangLam: boolean; cuoi: boolean }) {
  return (
    <article className={`van-de van-de-${f.muc.replace("_", "-")}`}>
      <span className="loai-van-de">
        {f.muc === "loi" ? "LỖI" : "CẢNH BÁO"} · {f.nhom_ten.toLocaleUpperCase("vi-VN")}
      </span>
      <span className="tieu-de-buoc">{hoaDau(f.noi_dung)}</span>
      {(f.nguon || f.doi_tuong.length > 0) && (
        <span className="chi-tiet-van-de">
          {f.doi_tuong.length > 0 && `Ở: ${f.doi_tuong.join(", ")}. `}
          {f.nguon && `Điều khoản: ${f.nguon}.`}
        </span>
      )}
      {f.da_sua ? (
        <span className="da-sua">Đã sửa ở vòng {f.da_sua.vong} (bản v{String(f.da_sua.phien_ban).padStart(3, "0")})</span>
      ) : cuoi && dangLam && f.muc === "loi" ? (
        <span className="dang-sua">Agent đang sửa</span>
      ) : null}
    </article>
  );
}

function VanDe({ vong, dangLam }: { vong: VongKiem[]; dangLam: boolean }) {
  return (
    <section className="the khoi">
      <h2>Vấn đề tìm thấy</h2>
      {vong.length === 0 && <p className="chu-phu nho">Chưa dựng mô hình vòng nào. Mỗi vòng dựng, agent kiểm đủ bộ luật.</p>}
      {vong.map((v, i) => {
        const cuoi = i === vong.length - 1;
        const hien = v.phat_hien.slice(0, 6);
        return (
          <div key={v.vong} className="vong-kiem">
            <h3>
              Vòng {v.vong} · bản v{String(v.phien_ban).padStart(3, "0")}
              <span className="chu-phu">
                {v.dem.loi ? ` · ${v.dem.loi} lỗi` : " · không còn lỗi"}
                {v.dem.canh_bao ? `, ${v.dem.canh_bao} cảnh báo` : ""}
              </span>
            </h3>
            {hien.map((f, j) => (
              <TheVanDe key={j} f={f} dangLam={dangLam} cuoi={cuoi} />
            ))}
            {v.phat_hien.length > hien.length && (
              <p className="chu-phu nho">và {v.phat_hien.length - hien.length} vấn đề khác</p>
            )}
          </div>
        );
      })}
    </section>
  );
}

function NhanAgent({ ma, nhan, goiY }: { ma: string; nhan: string; goiY: string }) {
  const [noiDung, setNoiDung] = useState("");
  const { dangGui, loi, gui } = useHanhDong(ma);
  return (
    <form
      className="truong"
      onSubmit={async (e) => {
        e.preventDefault();
        if (await gui("nhan", { noi_dung: noiDung })) setNoiDung("");
      }}
    >
      <label htmlFor="nhan-agent">{nhan}</label>
      <textarea id="nhan-agent" rows={3} value={noiDung} onChange={(e) => setNoiDung(e.target.value)} placeholder={goiY} />
      {loi && <p className="bao-loi">{loi}</p>}
      <button type="submit" className="nut nut-chinh-nho" disabled={!noiDung.trim() || dangGui}>
        {dangGui ? "Đang gửi…" : "Gửi cho agent"}
      </button>
    </form>
  );
}

/** Việc gần nhất là dựng căn mẫu hay file có sẵn (không phải agent thiết kế). */
const moBan = (d: DuAn) => [...d.viec].reverse().find((v) => v.loai !== "xuat")?.loai === "mo_ban";

function ThongBao({ d }: { d: DuAn }): ReactNode {
  const viecCuoi = [...d.viec].reverse().find((v) => v.loai !== "xuat");
  if (d.trang_thai === "tam_dung" && moBan(d))
    return (
      <p className="luu-y" role="status">
        Đang dựng thì dừng. Bản thiết kế vẫn còn; bấm “Chạy tiếp” để dựng lại.
      </p>
    );
  if (d.trang_thai === "tam_dung") {
    const lyDo = d.tam_dung ? LY_DO_TAM_DUNG[d.tam_dung.ly_do] : null;
    return (
      <p className="luu-y" role="status">
        Agent tạm dừng{lyDo ? `: ${lyDo}` : ""}. Mọi bước đã làm đều được lưu; bấm “Chạy tiếp” để làm tiếp từ chỗ đang dở.
      </p>
    );
  }
  if (d.trang_thai === "loi")
    return (
      <p className="bao-loi" role="alert">
        {viecCuoi?.thong_diep ?? "Agent gặp lỗi."}
      </p>
    );
  if (d.trang_thai === "xong") {
    const end = d.ket_thuc;
    const text =
      end?.ly_do === "dat"
        ? `Agent đã xong: bản v${String(end.phien_ban).padStart(3, "0")} đạt mọi luật.${end.tom_tat ? ` ${end.tom_tat}` : ""}`
        : end?.ly_do === "dung"
          ? "Đã dừng theo yêu cầu của bạn. Nhắn cho agent nếu muốn làm tiếp."
          : `Agent đã dừng: ${end?.chi_tiet ?? d.nhan}.`;
    return (
      <p className={end?.ly_do === "dat" ? "bao-xong" : "luu-y"} role="status">
        {text}
      </p>
    );
  }
  return null;
}

export default function DangLam({ d }: { d: DuAn }) {
  const agentChay = d.viec.some((v) => v.loai !== "xuat" && (v.trang_thai === "dang_chay" || v.trang_thai === "cho"));
  const dangLam = d.trang_thai === "dang_lam";
  const { dangGui, loi, gui } = useHanhDong(d.ma);
  const khongAI = moBan(d);

  return (
    <div className="man-du-an man-dang-lam">
      <aside className="cot-trai" aria-label="Hội thoại với agent">
        <BongMoTa moTa={d.mo_ta} />
        <section className="the khoi">
          <div className="hang-giua">
            <h2>{khongAI ? "Dựng bản có sẵn" : dangLam ? "Agent đang làm" : "Các bước agent đã làm"}</h2>
            {d.vong > 0 && (
              <span className="chu-phu nho">
                Vòng {d.vong} / {d.vong_toi_da}
              </span>
            )}
          </div>
          <DanhSachBuoc buoc={d.buoc} />
          {loi && <p className="bao-loi">{loi}</p>}
          <div className="hang">
            {agentChay && (
              <button type="button" className="nut nut-do" disabled={dangGui} onClick={() => gui("dung")}>
                {khongAI ? "Dừng" : "Dừng agent"}
              </button>
            )}
            {(d.trang_thai === "tam_dung" || d.trang_thai === "loi") && (
              <button type="button" className="nut nut-chinh-nho" disabled={dangGui} onClick={() => gui("chay-tiep")}>
                Chạy tiếp
              </button>
            )}
          </div>
        </section>
        {d.trang_thai === "xong" && (
          <section className="the khoi">
            <NhanAgent
              ma={d.ma}
              nhan="Muốn sửa gì? Nhắn bằng lời"
              goiY="Ví dụ: thêm một phòng làm việc ở tầng 2, đổi mái sang ngói xám."
            />
          </section>
        )}
      </aside>

      <main className="cot-giua" aria-label="Xem trước mô hình">
        <ThongBao d={d} />
        <XemTruoc d={d} dangLam={dangLam} />
        <p className="chu-phu nho">
          Mỗi lúc chỉ chạy một việc nặng để máy không quá tải. Bạn có thể đóng trang; việc vẫn chạy trên máy, mở lại là
          thấy tiếp.
        </p>
      </main>

      <aside className="cot-phai" aria-label="Giả định và vấn đề">
        {!khongAI && <TuQuyet d={d} />}
        <VanDe vong={d.van_de} dangLam={dangLam} />
      </aside>
    </div>
  );
}
