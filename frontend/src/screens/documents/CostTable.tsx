// Bảng khối lượng và chi phí, ô đơn giá sửa được.
import { useEffect, useState } from "react";
import { formatNumber, parsePrice, unitText } from "../../lib/format";
import { groupBySection } from "../../lib/project/text";
import type { CostData, CostLine } from "../../lib/project/types";

export type SavePrices = (changes: Record<string, number | null>) => Promise<string | null>;
const priceText = (x: number | null) => (x === null ? "" : formatNumber(x, 0));

/** Cùng số chữ số lẻ trong một cột để các số thẳng hàng: khối lượng 2 chữ số (đếm cái, bộ thì không), tiền 1 chữ số. */
const quantityText = (x: number, unit: string) =>
  ["cái", "bộ"].includes(unit)
    ? formatNumber(x, 0)
    : x.toLocaleString("vi-VN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const millions = (dong: number) =>
  (dong / 1e6).toLocaleString("vi-VN", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

function PriceField({ r, savePrices }: { r: CostLine; savePrices: SavePrices }) {
  const [text, setText] = useState(priceText(r.don_gia));
  const [error, setError] = useState<string | null>(null);
  useEffect(() => setText(priceText(r.don_gia)), [r.don_gia]);

  const commit = async () => {
    const v = parsePrice(text);
    if (v === undefined) {
      setError("Gõ số đồng, ví dụ 1.950.000");
      return;
    }
    setError(null);
    // ô trống: về giá mẫu nếu đã sửa, còn không thì để nguyên
    if (v === r.don_gia || (v === null && !r.da_sua)) {
      setText(priceText(r.don_gia));
      return;
    }
    setError(await savePrices({ [r.ma]: v }));
  };

  const errorId = `loi-gia-${r.ma}`;
  return (
    <span className="o-gia-boc">
      <input
        className={`o-gia${r.da_sua ? " da-sua" : ""}`}
        inputMode="numeric"
        autoComplete="off"
        value={text}
        placeholder={r.don_gia === null ? "chưa có giá" : undefined}
        aria-label={`Đơn giá ${r.ten}, đồng mỗi ${unitText(r.don_vi)}`}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? errorId : undefined}
        title={r.da_sua ? "Giá bạn sửa" : r.nguon ? `Giá mẫu: ${r.nguon}` : undefined}
        onChange={(e) => setText(e.target.value)}
        onBlur={commit}
        onKeyDown={(e) => {
          if (e.key === "Enter") e.currentTarget.blur();
          if (e.key === "Escape") {
            setText(priceText(r.don_gia));
            setError(null);
          }
        }}
      />
      {error && (
        <span id={errorId} className="loi-o">
          {error}
        </span>
      )}
      {r.da_sua && !error && (
        <button type="button" className="nut-chu ve-mau" onClick={() => savePrices({ [r.ma]: null })}>
          Về giá mẫu {priceText(r.don_gia_mau)}
        </button>
      )}
    </span>
  );
}

export function CostTable({ table, savePrices, saving }: { table: CostData; savePrices: SavePrices; saving: boolean }) {
  return (
    <main className="the khoi bang-kl" aria-label="Bảng khối lượng và chi phí">
      <div className="dau-bang">
        <h2>Khối lượng và chi phí · phiên bản {table.phien_ban}</h2>
        <span className="chu-phu nho" aria-live="polite">
          {saving ? "Đang tính lại…" : "Khối lượng đo từ mô hình IFC · bấm vào ô đơn giá để sửa"}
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
          {groupBySection(table.dong).map((n) => (
            <div key={n.phan} role="rowgroup">
              <div role="row" className="dong-phan">
                <span role="rowheader">{n.phan}</span>
                <span role="cell" className="so chu-phu">
                  {millions(n.cong)}
                </span>
              </div>
              {n.dong.map((r) => (
                <div key={r.ma} role="row" className="dong-kl">
                  <span role="cell">
                    <span className="ten-hm">{r.ten}</span>
                    <span className="cach-tinh">{r.cach_tinh}</span>
                  </span>
                  <span role="cell" className="so">
                    {quantityText(r.khoi_luong, r.don_vi)}
                  </span>
                  <span role="cell">{unitText(r.don_vi)}</span>
                  <span role="cell" className="so">
                    <PriceField r={r} savePrices={savePrices} />
                  </span>
                  <span role="cell" className="so dam">
                    {r.don_gia === null ? "–" : millions(r.thanh_tien)}
                  </span>
                </div>
              ))}
            </div>
          ))}
          <div role="row" className="dong-tong">
            <span role="rowheader">Cộng trước thuế</span>
            <span role="cell" className="so">
              {millions(table.truoc_thue)} triệu đồng
            </span>
          </div>
          <div role="row" className="dong-tong">
            <span role="rowheader">Thuế GTGT {formatNumber(table.vat * 100, 0)}%</span>
            <span role="cell" className="so">
              {millions(table.thue)} triệu đồng
            </span>
          </div>
          <div role="row" className="dong-tong cuoi">
            <span role="rowheader">Tổng cộng</span>
            <span role="cell" className="so">
              {millions(table.tong)} triệu đồng
            </span>
          </div>
        </div>
      </div>
    </main>
  );
}
