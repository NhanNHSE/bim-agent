// Thẻ "Báo cáo kiểm tra".
import { capitalize, formatNumber } from "../../lib/format";
import { checkLabel } from "../../lib/project/text";
import type { ProjectResult } from "../../lib/project/types";

export function CheckReport({ result }: { result: ProjectResult }) {
  return (
    <div className="cot-anh">
      <section className="the khoi">
        <h2>Kết quả kiểm tra phiên bản {result.phien_ban}</h2>
        {result.chua_kiem && (
          <p className="luu-y">
            <strong>{result.chua_kiem.nhan}.</strong> {result.chua_kiem.chi_tiet}
          </p>
        )}
        <div className="bang-kiem">
          {result.nhom.map((n) => (
            <div key={n.ten} className="dong-kiem">
              <span className="ten-kiem">{n.ten}</span>
              <span className="chi-tiet-kiem">{capitalize(n.chi_tiet)}</span>
              <span className={`nhan nhan-${n.muc.replace("_", "-")}`}>{checkLabel(n.muc)}</span>
            </div>
          ))}
        </div>
        {result.anh && result.anh.tieu_chi.length > 0 && (
          <details className="nhan-xet-anh">
            <summary>Agent tự chấm ảnh thế nào</summary>
            <ul>
              {result.anh.tieu_chi.map((t) => (
                <li key={t.ten}>
                  <strong>
                    {capitalize(t.ten)} {formatNumber(t.diem, 2)}/10
                  </strong>
                  {t.nhan_xet && `: ${t.nhan_xet}`}
                </li>
              ))}
            </ul>
            {result.anh.can_sua.length > 0 && (
              <p>
                <strong>Còn nên sửa:</strong> {result.anh.can_sua.join(" ")}
              </p>
            )}
          </details>
        )}
        {!result.da_xuat && (
          <p className="chu-phu nho">
            {result.dang_xuat
              ? "Đang xuất file: lúc xong sẽ kiểm thêm các luật đọc trên file IFC."
              : "Đây là kết quả kiểm tra lúc agent dựng mô hình."}
          </p>
        )}
      </section>
      <section className="the khoi" id="cac-vong" tabIndex={-1} aria-labelledby="tieu-de-vong">
        <h2 id="tieu-de-vong">Agent đã sửa gì qua từng vòng</h2>
        {result.cac_vong.map((l, i) => (
          <div key={i} className="luot-sua">
            {result.cac_vong.length > 1 && <h3>{l.tieu_de}</h3>}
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
