// Ô đơn giá sửa được ngay trong bảng chi phí.
import { useEffect, useState } from "react";
import { formatNumber, parsePrice, unitText } from "../../lib/format";
import type { CostLine } from "../../lib/project/types";

const priceText = (x: number | null) => (x === null ? "" : formatNumber(x, 0));

/** `save(null)`: về giá mẫu. */
export function PriceField({ r, save }: { r: CostLine; save: (price: number | null) => Promise<string | null> }) {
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
    setError(await save(v));
  };

  const errorId = `loi-gia-${r.ma}`;
  const source = r.da_sua ? "Giá bạn sửa" : r.tu_them ? "Giá bạn nhập" : r.nguon ? `Giá mẫu: ${r.nguon}` : undefined;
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
        title={source}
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
        <button type="button" className="nut-chu ve-mau" onClick={() => save(null)}>
          Về giá mẫu {priceText(r.don_gia_mau)}
        </button>
      )}
    </span>
  );
}
