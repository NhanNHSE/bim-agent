// Các dòng của bảng chi phí: tên phần, và hạng mục (tên, khối lượng, đơn vị, ô đơn giá, thành tiền).
import type { ReactNode } from "react";
import { millions, quantityText, unitText } from "../../lib/format";
import type { CostLine } from "../../lib/project/types";
import { PriceField } from "./PriceField";

/** Dòng tên của một phần, kèm tiền cả phần. */
export function SectionHeader({ name, subtotal }: { name: string; subtotal: number }) {
  return (
    <div role="row" className="dong-phan">
      <span role="rowheader">{name}</span>
      <span role="cell" className="so chu-phu">
        {millions(subtotal)}
      </span>
    </div>
  );
}

/** `note`: dòng nhỏ dưới tên (cách tính khối lượng, hoặc nút sửa và xoá của hạng mục tự thêm). */
export function CostRow({ r, note, savePrice }: {
  r: CostLine;
  note: ReactNode;
  savePrice: (price: number | null) => Promise<string | null>;
}) {
  return (
    <div role="row" className="dong-kl">
      <span role="cell">
        <span className="ten-hm">{r.ten}</span>
        <span className="cach-tinh">{note}</span>
      </span>
      <span role="cell" className="so">
        {quantityText(r.khoi_luong, r.don_vi)}
      </span>
      <span role="cell">{unitText(r.don_vi)}</span>
      <span role="cell" className="so">
        <PriceField r={r} save={savePrice} />
      </span>
      <span role="cell" className="so dam">
        {r.don_gia === null ? "–" : millions(r.thanh_tien)}
      </span>
    </div>
  );
}
