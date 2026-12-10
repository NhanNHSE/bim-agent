// Một dự án ở /du-an/<mã>: chọn màn theo trạng thái (đang làm / hỏi lại / kết quả), cập nhật trực tiếp qua SSE.
import { DauTrang, KhongCo } from "../App";
import { chonMan, nhanDauTrang, theHopLe, type DuAn } from "../lib/du-an";
import { useDuAn } from "../lib/useDuAn";
import { Link } from "../router";
import DangLam from "./DangLam";
import HoiLai from "./HoiLai";
import KetQua from "./KetQua";
import ManBanVe from "./BanVe";
import ChuyenSau from "./ChuyenSau";

/** Công tắc "Chế độ chuyên sâu" ở đầu trang (bản phác): bật là sang màn 5, tắt là về hình 3D. */
function CongTac({ ma, bat }: { ma: string; bat: boolean }) {
  return (
    <Link
      href={bat ? `/du-an/${ma}` : `/du-an/${ma}/chuyen-sau`}
      className="cong-tac"
      aria-label={bat ? "Chế độ chuyên sâu đang bật. Bấm để về kết quả" : "Chế độ chuyên sâu đang tắt. Bấm để bật"}
    >
      <span className={`nen-cong-tac${bat ? " bat" : ""}`} aria-hidden="true">
        <span />
      </span>
      Chế độ chuyên sâu
    </Link>
  );
}

function kieuNhan(d: DuAn): string {
  if (d.trang_thai === "dang_lam") return "dang";
  if (d.trang_thai === "hoi_lai" || d.trang_thai === "tam_dung") return "canh-bao";
  return d.muc.replace("_", "-");
}

export default function DuAnMan({ ma, the }: { ma: string; the?: string }) {
  const { duAn, loi, matKetNoi } = useDuAn(ma);
  const path = `/du-an/${ma}`;
  const t = theHopLe(the);

  if (t === null) {
    return (
      <>
        <DauTrang path={path} />
        <KhongCo />
      </>
    );
  }

  if (loi) {
    return (
      <>
        <DauTrang path={path} />
        <KhongCo tieuDe="Không mở được dự án" ta={loi} />
      </>
    );
  }
  if (!duAn) {
    return (
      <>
        <DauTrang path={path} duAn={{ tieuDe: "Đang tải…" }} />
        <main className="trang-giua" aria-busy="true">
          <p className="chu-phu">Đang tải dự án…</p>
        </main>
      </>
    );
  }
  const man = chonMan(duAn);
  const chuyenSau = man === "ket_qua" && t === "chuyen-sau";
  const nhap = chuyenSau && duAn.nhap;
  const nhan = nhap
    ? `Phiên bản ${duAn.ket_qua!.phien_ban} · có thay đổi chưa kiểm tra`
    : man === "ket_qua"
      ? `${duAn.nhan} · phiên bản ${duAn.ket_qua!.phien_ban}`
      : nhanDauTrang(duAn);
  const phai =
    man === "ket_qua" ? (
      <>
        <CongTac ma={ma} bat={chuyenSau} />
        {!chuyenSau && (
          <Link href="/" className="nut nut-nho">
            Dự án mới
          </Link>
        )}
      </>
    ) : undefined;
  return (
    <>
      <title>{`${duAn.tieu_de} · BIM Agent`}</title>
      <DauTrang path={path} duAn={{ tieuDe: duAn.tieu_de, nhan, kieu: nhap ? "canh-bao" : kieuNhan(duAn), phai }} />
      {matKetNoi && (
        <p className="bao-loi bang-mat-ket-noi" role="status">
          Mất kết nối với máy chủ, đang thử lại… Việc của agent vẫn chạy tiếp trên máy.
        </p>
      )}
      {man === "hoi_lai" ? (
        <HoiLai d={duAn} />
      ) : man !== "ket_qua" ? (
        <DangLam d={duAn} />
      ) : t === "chuyen-sau" ? (
        <ChuyenSau d={duAn} />
      ) : t === "ban-ve" || t === "khoi-luong" ? (
        <ManBanVe d={duAn} the={t} />
      ) : (
        <KetQua d={duAn} the={t} />
      )}
    </>
  );
}
