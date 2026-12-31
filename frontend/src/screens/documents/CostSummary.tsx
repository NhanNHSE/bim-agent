// Cột phải của bảng chi phí: tổng, phần chưa tính, đơn giá.
import { useState } from "react";
import { formatMoney, formatNumber } from "../../lib/format";
import { downloadName } from "../../lib/project/text";
import type { CostData, Project } from "../../lib/project/types";
import type { SavePrices } from "./useCosts";

export function CostSummary({ project, table, savePrices, openAddForm, saving, warnings }: {
  project: Project;
  table: CostData;
  savePrices: SavePrices;
  openAddForm: () => void;
  saving: boolean;
  warnings: string[];
}) {
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const editedLines = table.dong.filter((r) => r.da_sua);
  const benchmark = table.doi_chieu;
  const missing = table.thieu_gia.map((m) => table.dong.find((r) => r.ma === m)?.ten ?? m);

  const resetAllPrices = async () => {
    if (!confirming) return setConfirming(true);
    setConfirming(false);
    setError(await savePrices(Object.fromEntries(editedLines.map((r) => [r.ma, null]))));
  };

  return (
    <aside className="cot-phai" aria-label="Tóm tắt chi phí">
      <section className="the khoi tom-tat-chi-phi">
        <span className="chu-phu nho">Chi phí ước tính</span>
        <span className="so-lon lon-hon">{formatMoney(table.tong)}</span>
        {table.tong_tu_them > 0 && (
          <span className="nho chu-dam">Trong đó hạng mục tự thêm: {formatMoney(table.tong_tu_them)}.</span>
        )}
        <span className="nho chu-dam">
          {table.tong_tu_them > 0 ? "Phần nhà khoảng" : "Khoảng"} {formatMoney(table.tren_m2)} cho mỗi m² sàn (
          {formatNumber(table.dien_tich_san, 0)} m²), đã gồm thuế.
        </span>
        {benchmark?.chi_phi_m2 && benchmark.ti_le ? (
          <p className="chu-phu nho-hon" title={benchmark.van_ban}>
            Bộ Xây dựng công bố chi phí xây dựng nhà ở loại này khoảng {formatMoney(benchmark.chi_phi_m2)}/m² (bình quân cả nước);{" "}
            {table.tong_tu_them > 0 ? "phần nhà" : "bảng này"} bằng {Math.round(benchmark.ti_le * 100)}% mức đó.
          </p>
        ) : null}
      </section>
      <section className="the khoi">
        <h2>Ngoài mô hình</h2>
        <p className="nho chu-dam">
          Mô hình không có nội thất rời, sân vườn, cổng và tường rào, chi phí thiết kế, xin phép và quản lý dự án. Muốn
          tính thì thêm vào cuối bảng.
        </p>
        <button type="button" className="nut nut-nho canh-trai" onClick={openAddForm}>
          Thêm hạng mục
        </button>
      </section>
      <section className="the khoi">
        <h2>Đơn giá</h2>
        <p className="nho chu-dam">
          Bảng đơn giá mẫu: {table.bang_gia}. Bạn sửa được từng dòng ngay trong bảng; chi phí tính lại ngay, không cần chạy
          agent.
        </p>
        {editedLines.length > 0 && (
          <div className="da-sua-gia">
            <span className="nho">Bạn đã sửa {editedLines.length} dòng.</span>
            <button type="button" className="nut-chu nho" disabled={saving} onClick={resetAllPrices}>
              {confirming ? "Bấm lần nữa để xoá giá đã sửa" : "Về toàn bộ giá mẫu"}
            </button>
          </div>
        )}
        {error && <p className="bao-loi">{error}</p>}
        <a className="nut nut-nho canh-trai" href={table.xlsx} download={downloadName(table.xlsx, project.ma)}>
          Tải bảng (.xlsx)
        </a>
      </section>
      {missing.length > 0 && (
        <p className="luu-y nho">Chưa có đơn giá: {missing.join(", ")}. Các dòng này chưa tính vào tổng.</p>
      )}
      {warnings.map((c) => (
        <p key={c} className="luu-y nho" role="status">
          {c}
        </p>
      ))}
      <p className="chu-phu nho-hon mien-tru">Ước tính để tham khảo, không thay dự toán do đơn vị có chuyên môn lập.</p>
    </aside>
  );
}
