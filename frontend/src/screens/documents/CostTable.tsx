// Bảng khối lượng và chi phí: các phần đo từ mô hình, hạng mục tự thêm, rồi các dòng tổng.
import { formatNumber, millions } from "../../lib/format";
import { groupBySection } from "../../lib/project/text";
import type { CostData } from "../../lib/project/types";
import { CostRow, SectionHeader } from "./CostRow";
import { OwnItems } from "./OwnItems";
import type { OwnItemCommands, SavePrices } from "./useCosts";

export function CostTable({ table, savePrices, ownItems, adding, setAdding, saving }: {
  table: CostData;
  savePrices: SavePrices;
  ownItems: OwnItemCommands;
  adding: boolean;
  setAdding: (open: boolean) => void;
  saving: boolean;
}) {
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
          {groupBySection(table.dong.filter((r) => !r.tu_them)).map((n) => (
            <div key={n.phan} role="rowgroup">
              <SectionHeader name={n.phan} subtotal={n.cong} />
              {n.dong.map((r) => (
                <CostRow key={r.ma} r={r} note={r.cach_tinh} savePrice={(v) => savePrices({ [r.ma]: v })} />
              ))}
            </div>
          ))}
          <OwnItems table={table} commands={ownItems} adding={adding} setAdding={setAdding} />
          <TotalRow name="Cộng trước thuế" amount={table.truoc_thue} />
          <TotalRow name={`Thuế GTGT ${formatNumber(table.vat * 100, 0)}%`} amount={table.thue} />
          <TotalRow name="Tổng cộng" amount={table.tong} final />
        </div>
      </div>
    </main>
  );
}

function TotalRow({ name, amount, final }: { name: string; amount: number; final?: boolean }) {
  return (
    <div role="row" className={`dong-tong${final ? " cuoi" : ""}`}>
      <span role="rowheader">{name}</span>
      <span role="cell" className="so">
        {millions(amount)} triệu đồng
      </span>
    </div>
  );
}
